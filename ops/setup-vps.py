from pathlib import Path
import secrets,sys,subprocess
root=Path(__file__).resolve().parents[1];p=root/'.env'
if not p.exists():
 p.write_text('EIP_ADMIN_USER=admin\nEIP_ADMIN_PASSWORD='+secrets.token_urlsafe(24)+'\nPOSTGRES_PASSWORD='+secrets.token_hex(24)+'\nEIP_WORKER=1\n');p.chmod(0o600);print('Created .env. Keep it private; admin password is in that file.')
elif 'POSTGRES_PASSWORD=' not in p.read_text():
 with p.open('a') as f:f.write('\nPOSTGRES_PASSWORD='+secrets.token_hex(24)+'\n')
subprocess.run([sys.executable,str(root/'scripts/install-fonts.py')],check=True)
print('Now: docker compose up -d --build')
