from pathlib import Path
import secrets,base64,os
root=Path(__file__).resolve().parents[1];p=root/'.env'
if p.exists():raise SystemExit('Existing .env retained. Update missing settings manually.')
fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'w') as f:f.write('EIP_PRODUCTION=1\nEIP_PRIVATE_DATA=1\nEIP_PUBLIC_ORIGIN=https://CHANGE-ME.example\nEIP_ADMIN_USER=admin\nEIP_ADMIN_PASSWORD='+secrets.token_urlsafe(24)+'\nEIP_ADMIN_TOTP_SECRET='+base64.b32encode(secrets.token_bytes(20)).decode()+'\nPOSTGRES_PASSWORD='+secrets.token_hex(24)+'\nEIP_WORKER=1\n')
print('Created .env. Set actual HTTPS origin and enroll admin TOTP before starting. Keep file private.')
