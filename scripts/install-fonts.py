"""Install Vazir from the user's original archive; the archive is not redistributed."""
from pathlib import Path
import zipfile,sys
root=Path(__file__).resolve().parents[1]
choices=[Path(sys.argv[1])] if len(sys.argv)>1 else [root/'vazir-font-v16.1.0.zip',root.parent/'vazir-font-v16.1.0.zip']
archive=next((x for x in choices if x.is_file()),None)
if not archive:
 print('Vazir archive missing: place original vazir-font-v16.1.0.zip beside README.md.');sys.exit(1)
with zipfile.ZipFile(archive) as z:
 dest=root/'src/fonts';dest.mkdir(parents=True,exist_ok=True)
 for name in ['Vazir.woff2','Vazir-Medium.woff2','Vazir-Bold.woff2','LICENSE']:
  candidate=next(x for x in z.namelist() if x=='vazir-font-v16.1.0/'+name)
  (dest/name).write_bytes(z.read(candidate))
print('Vazir installed.')
