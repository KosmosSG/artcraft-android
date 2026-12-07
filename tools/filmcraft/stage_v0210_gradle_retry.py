#!/usr/bin/env python3
"""Patch only the pinned disposable builder's Gradle packaging block."""
import sys
from pathlib import Path
OLD = "if (\n    cd \"$ANDROID_DIR/android\" &&\n    JAVA_HOME=\"$GRADLE_JDK\" \\\n    ARTCRAFT_KEYSTORE=\"$ROOT/$KEY\" \\\n    ARTCRAFT_KEYSTORE_PASSWORD=\"$KEY_PASSWORD\" \\\n    ARTCRAFT_KEY_ALIAS=\"artcraftbuilder\" \\\n    ARTCRAFT_KEY_PASSWORD=\"$KEY_PASSWORD\" \\\n    ./gradlew --console=plain \"$GRADLE_TASK\"\n) 2>&1 | tee -a \"$ROOT/$LOG\"; then\n    :\nelse\n    status=$?\n    fail \"Gradle $GRADLE_TASK failed (exit $status). Log: $ROOT/$LOG\"\nfi"
NEW = "# Retry only Gradle packaging, not the already compiled native Rust library.\n# Per-attempt logs prevent a stale HTTP 429 from masking a later compiler error.\ngradle_retry_log=\"$(mktemp)\"\ngradle_packaged=false\nfor gradle_attempt in 1 2 3; do\n    if (\n        cd \"$ANDROID_DIR/android\" &&\n        JAVA_HOME=\"$GRADLE_JDK\" \\\n        ARTCRAFT_KEYSTORE=\"$ROOT/$KEY\" \\\n        ARTCRAFT_KEYSTORE_PASSWORD=\"$KEY_PASSWORD\" \\\n        ARTCRAFT_KEY_ALIAS=\"artcraftbuilder\" \\\n        ARTCRAFT_KEY_PASSWORD=\"$KEY_PASSWORD\" \\\n        ./gradlew --console=plain \"$GRADLE_TASK\"\n    ) 2>&1 | tee \"$gradle_retry_log\" | tee -a \"$ROOT/$LOG\"; then\n        gradle_packaged=true\n        break\n    else\n        status=$?\n        if [[ \"$gradle_attempt\" -lt 3 ]] &&\n           grep -Eq 'Received status code 429|HTTP[^[:alnum:]]+429|429 Too Many Requests' \"$gradle_retry_log\" &&\n           ! grep -Eq '(^|[[:space:]])error:|Compilation failed|compileReleaseJavaWithJavac.*FAILED' \"$gradle_retry_log\"; then\n            delay=$((gradle_attempt * 60))\n            echo \"Maven rate limit: retrying Gradle only in ${delay}s (attempt $gradle_attempt/3)\" | tee -a \"$ROOT/$LOG\"\n            sleep \"$delay\"\n        else\n            rm -f \"$gradle_retry_log\"\n            fail \"Gradle $GRADLE_TASK failed (exit $status). Log: $ROOT/$LOG\"\n        fi\n    fi\ndone\nrm -f \"$gradle_retry_log\"\n[[ \"$gradle_packaged\" == true ]] || fail \"Gradle packaging did not succeed\""

def patch(source):
    if source.count(OLD) != 1 or NEW in source:
        raise ValueError("Unexpected Gradle packaging anchor; refusing to patch")
    return source.replace(OLD, NEW, 1)

if __name__ == "__main__":
    p = Path(sys.argv[1])
    if p.name != "build-common.sh" or p.parent.parent.name != "filmcraft-builder":
        raise ValueError("Only disposable FilmCraft builder may be modified")
    p.write_text(patch(p.read_text()))
