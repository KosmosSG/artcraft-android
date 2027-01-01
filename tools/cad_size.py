"""Read APKs as archives. Never load or execute release code."""
import hashlib
import sys
import zipfile
import subprocess
from pathlib import Path
from collections import defaultdict


def inventory(path):
    entries = {}
    groups = defaultdict(list)
    print(path, Path(path).stat().st_size, 'bytes')
    with zipfile.ZipFile(path) as z:
        for item in z.infolist():
            name = item.filename
            assert name not in entries, name
            entries[name] = item.compress_size
            if name.startswith(('lib/', 'assets/')):
                data = z.read(item)
                groups[hashlib.sha256(data).digest()].append(name)
                if name.startswith('lib/'):
                    import tempfile
                    with tempfile.NamedTemporaryFile() as f:
                        f.write(data)
                        f.flush()
                        sections = subprocess.check_output(['readelf','-SW',f.name],text=True)
                        print(name, 'ZIP method', item.compress_type, 'raw', len(data), 'packed', item.compress_size)
                        for line in sections.splitlines():
                            if any(k in line for k in ('.debug_', '.symtab', '.strtab', '.text ', '.rodata ')):
                                print(line)
    print('Identical payloads', [v for v in groups.values() if len(v)>1])
    return entries


if __name__ == '__main__':
    before, after = map(inventory, sys.argv[1:])
    delta = [(after.get(n,0)-before.get(n,0),n) for n in set(before)|set(after)]
    print('Largest compressed byte changes')
    for size, name in sorted(delta,key=lambda x: -abs(x[0]))[:20]:
        print(size, name)
