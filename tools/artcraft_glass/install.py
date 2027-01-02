"""Add a glass stage after the app-specific source generation, before compilation."""
from pathlib import Path
import sys,re,shlex
builder=Path(sys.argv[1]).resolve()
app=sys.argv[2]
p=builder/'lib/build-common.sh'
s=p.read_text()
for anchor in ['bash "$GITHUB_WORKSPACE/patches/wordcraft/audit-android-lock.sh"', 'if needs_apk2 "$APP"; then APK_CMD=', 'rm -rf "$ANDROID_DIR/jniLibs"', 'if CARGO_APK_RELEASE_KEYSTORE=']:
    if s.count(anchor)==1:break
else:raise RuntimeError('Unknown Android build command')
i=s.rindex('\n',0,s.index(anchor))+1
script=Path(__file__).resolve().with_name('stage.py')
cmd=shlex.join(['python3',str(script),str(builder/'source'/app),app])
p.write_text(s[:i]+cmd+' || exit 1\n'+s[i:])
print('Installed',cmd,'before',anchor)
