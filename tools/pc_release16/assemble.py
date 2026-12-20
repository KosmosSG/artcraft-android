import base64,zipfile,struct,sys,json
from pathlib import Path
src=Path(sys.argv[1]).read_bytes()
parts=json.loads(Path(sys.argv[2]).read_text())
with zipfile.ZipFile(sys.argv[1]) as archive,open(sys.argv[3],'xb') as f:
 for i,v in enumerate(parts):
  if i%2==0:f.write(base64.b64decode(v,validate=True))
  else:
   z=archive.getinfo(v)
   off=z.header_offset
   begin=off+30+sum(struct.unpack_from('<HH',src,off+26))
   f.write(src[begin:begin+z.compress_size])
