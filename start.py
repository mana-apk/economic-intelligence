"""One-command local install/start (Python 3.11+). No npm required."""
from pathlib import Path
import sys,os,subprocess,shutil,secrets,venv
root=Path(__file__).resolve().parent;os.chdir(root)
if not (root/'.env').exists():
 password=secrets.token_urlsafe(24);(root/'.env').write_text('EIP_ADMIN_USER=admin\nEIP_ADMIN_PASSWORD='+password+'\nEIP_WORKER=1\n',encoding='utf8');print('Username: admin\nPassword: '+password+'\nStore these privately. Existing users are not reset.',flush=True)
else:print('Existing .env retained; use your existing login credentials.',flush=True)
if not (root/'src/fonts/Vazir.woff2').is_file():
 subprocess.run([sys.executable,'scripts/install-fonts.py'],check=True)
shutil.copytree(root/'public',root/'dist',dirs_exist_ok=True);shutil.copytree(root/'src',root/'dist/src',dirs_exist_ok=True)
py=root/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
if not py.exists():venv.EnvBuilder(with_pip=True).create(root/'.venv')
subprocess.check_call([str(py),'-m','pip','install','-r','requirements.txt'])
print('Open http://127.0.0.1:8000 — login via Settings.',flush=True)
subprocess.check_call([str(py),'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8000','--no-access-log'])
