"""Local-only launcher. Python 3.11+; dependency installation requires internet."""
from pathlib import Path
import sys,os,subprocess,secrets,venv
root=Path(__file__).resolve().parent;os.chdir(root)
if not (root/'.env').exists():
 fd=os.open(root/'.env',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w') as f:f.write('EIP_PRODUCTION=0\nEIP_PRIVATE_DATA=1\nEIP_ADMIN_USER=admin\nEIP_ADMIN_PASSWORD='+secrets.token_urlsafe(24)+'\nEIP_WORKER=1\n')
 print('Created private .env. Read administrator password from this file.',flush=True)
py=root/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
if not py.exists():venv.EnvBuilder(with_pip=True).create(root/'.venv')
subprocess.check_call([str(py),'-m','pip','install','-r','requirements.txt'])
print('Open http://127.0.0.1:8000 — login via Settings.',flush=True)
subprocess.check_call([str(py),'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8000','--no-access-log'])
