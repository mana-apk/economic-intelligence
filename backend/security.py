import hashlib,hmac,secrets,os,time,socket,ssl,http.client,ipaddress
from urllib.parse import urlsplit
from fastapi import HTTPException,Depends
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from . import db
bearer=HTTPBearer(auto_error=False)
def password_hash(password,salt=None):
 salt=salt or secrets.token_hex(16)
 return salt+':'+hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def verify(password,stored):return hmac.compare_digest(password_hash(password,stored.split(':')[0]),stored)
def bootstrap():
 user=os.getenv('EIP_ADMIN_USER','admin'); pw=os.getenv('EIP_ADMIN_PASSWORD','')
 if not db.get('users',user) and len(pw)>=12:db.put('users',{'id':user,'role':'admin','password':password_hash(pw)})
def issue(user):
 token=secrets.token_urlsafe(32); key=hashlib.sha256(token.encode()).hexdigest()
 db.put('sessions',{'id':key,'user':user['id'],'expires':time.time()+3600},user['id']);return token
def current(credentials:HTTPAuthorizationCredentials=Depends(bearer)):
 if credentials is None:raise HTTPException(401,'Login required')
 key=hashlib.sha256(credentials.credentials.encode()).hexdigest(); s=db.get('sessions',key)
 if not s or s['expires']<time.time():raise HTTPException(401,'Session expired or invalid')
 u=db.get('users',s['user'])
 if not u:raise HTTPException(401,'Invalid user')
 return {'id':u['id'],'role':u['role'],'session':key}
def admin(u=Depends(current)):
 if u['role']!='admin':raise HTTPException(403,'Admin required')
 return u
def url_parts(url):
 p=urlsplit(url)
 if p.scheme!='https' or not p.hostname or p.username or p.password or p.fragment or p.port not in (None,443):raise ValueError('Only public HTTPS port 443 is permitted')
 return p
def resolve_public(host):
 ips=list({x[4][0] for x in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)})
 if not ips or any(not ipaddress.ip_address(i).is_global for i in ips):raise ValueError('Non-public address blocked')
 return sorted(ips)[0]
class PinnedHTTPS(http.client.HTTPSConnection):
 def __init__(self,host,ip):super().__init__(host,443,timeout=12,context=ssl.create_default_context());self.ip=ip
 def connect(self):self.sock=self._context.wrap_socket(socket.create_connection((self.ip,443),self.timeout),server_hostname=self.host)
def fetch(url,headers=None):
 p=url_parts(url); ip=resolve_public(p.hostname); c=PinnedHTTPS(p.hostname,ip)
 try:
  c.request('GET',(p.path or '/')+('?' + p.query if p.query else ''),headers={'User-Agent':'EIP-MVP/0.2','Accept-Encoding':'identity',**(headers or {})})
  r=c.getresponse()
  if r.status!=200:raise ValueError('Upstream HTTP '+str(r.status))
  data=r.read(8_000_001)
  if len(data)>8_000_000:raise ValueError('Upstream payload too large')
  return data
 finally:c.close()
