import hashlib,hmac,secrets,os,time,socket,ssl,http.client,ipaddress,base64,struct,re,threading
from urllib.parse import urlsplit
from fastapi import HTTPException,Depends
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from . import db
bearer=HTTPBearer(auto_error=False)
SESSION_TTL=1800
AUTH_LOCK=threading.RLock()
HOSTS={'api.bls.gov','api.kraken.com','api.worldbank.org','data-api.ecb.europa.eu','api.coingecko.com','pro-api.coingecko.com','api.exchange.coinbase.com','api.stlouisfed.org','arzhaam.ir','www.federalreserve.gov','www.bls.gov','api.massive.com','api.twelvedata.com','cdn.tsetmc.com','search.codal.ir','data.sec.gov','data.alpaca.markets'}
def password_hash(password,salt=None):
 salt=salt or secrets.token_hex(16)
 return 'scrypt-v3:'+salt+':'+hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=32768,r=8,p=3,maxmem=128*1024*1024).hex()
def verify(password,stored):
 try:
  if stored.startswith('scrypt-v3:'):return hmac.compare_digest(password_hash(password,stored.split(':')[1]),stored)
  salt,digest=stored.split(':');return hmac.compare_digest(hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex(),digest)
 except (ValueError,TypeError):return False

def production():return os.getenv('EIP_PRODUCTION','0')=='1'
def totp_secret():return os.getenv('EIP_ADMIN_TOTP_SECRET','').strip().upper()
def bootstrap():
 user=os.getenv('EIP_ADMIN_USER','admin'); pw=os.getenv('EIP_ADMIN_PASSWORD','')
 if not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',user):raise RuntimeError('Invalid admin username')
 if production():
  if not db.URL.startswith('postgresql'):raise RuntimeError('Production requires PostgreSQL')
  if not totp_secret() or len(base64.b32decode(totp_secret(),casefold=True))<20:raise RuntimeError('Production requires valid admin TOTP secret')
  origin=urlsplit(os.getenv('EIP_PUBLIC_ORIGIN',''))
  if origin.scheme!='https' or not origin.hostname or origin.username or origin.password or origin.path not in ('','/') or origin.query or origin.fragment:raise RuntimeError('Production requires exact HTTPS origin')
 if not db.get('users',user) and len(pw)>=16:db.put('users',{'id':user,'role':'admin','password':password_hash(pw)})
 if production() and not db.get('users',user):raise RuntimeError('Admin not configured')
 # Other legacy admin accounts cannot authenticate until explicitly migrated.

def check_totp(user,code):
 if user['role']!='admin':return True
 if user['id']!=os.getenv('EIP_ADMIN_USER','admin'):return False
 secret=totp_secret()
 if not secret:return not production()
 if not isinstance(code,str) or not re.fullmatch(r'\d{6}',code):return False
 try:key=base64.b32decode(secret,casefold=True)
 except Exception:return False
 with AUTH_LOCK:
  counter=int(time.time())//30; last=db.get('totp_v3',user['id']) or {'counter':-1}
  for n in (counter-1,counter,counter+1):
   mac=hmac.new(key,struct.pack('>Q',n),hashlib.sha1).digest();off=mac[-1]&15
   expected=f'{(struct.unpack(">I",mac[off:off+4])[0]&0x7fffffff)%1000000:06d}'
   if n>last['counter'] and hmac.compare_digest(code,expected):db.put('totp_v3',{'id':user['id'],'counter':n});return True
 return False

def authenticate(username,password,code):
 with AUTH_LOCK:
  # Persistent per-account throttle, including nonexistent users; cap unknown accounts via IP middleware.
  u=db.get('users',username); lock=db.get('login_v3',username) if u else None; now=time.time()
  if lock and lock.get('until',0)>now:raise HTTPException(429,'Login temporarily limited')
  valid=verify(password,u['password']) if u else verify(password,_dummy())
  if not u or not valid or not check_totp(u,code):
   if u:
    count=(lock.get('count',0) if lock and now-lock.get('time',0)<900 else 0)+1
    db.put('login_v3',{'id':username,'count':count,'time':now,'until':now+300 if count>=5 else 0})
   db.audit('login_failed',username if u else 'unknown');raise HTTPException(401,'Invalid credentials or verification code')
  db.remove('login_v3',username)
  if not u['password'].startswith('scrypt-v3:'):
   u['password']=password_hash(password);db.put('users',u)
  db.audit('login',username);return u
_DUMMY=None
def _dummy():
 global _DUMMY
 if _DUMMY is None:_DUMMY=password_hash(secrets.token_urlsafe(24))
 return _DUMMY

def issue(user):
 for s in db.allrows('sessions_v3',user['id']):db.remove('sessions_v3',s['id'])
 token=secrets.token_urlsafe(32); key=hashlib.sha256(token.encode()).hexdigest()
 db.put('sessions_v3',{'id':key,'user':user['id'],'expires':time.time()+SESSION_TTL},user['id']);return token

def current(credentials:HTTPAuthorizationCredentials=Depends(bearer)):
 if credentials is None or len(credentials.credentials)>128:raise HTTPException(401,'Login required')
 key=hashlib.sha256(credentials.credentials.encode()).hexdigest(); s=db.get('sessions_v3',key)
 if not s or s['expires']<time.time():raise HTTPException(401,'Session expired or invalid')
 u=db.get('users',s['user'])
 if not u:raise HTTPException(401,'Invalid user')
 return {'id':u['id'],'role':u['role'],'session':key}
def data_access(credentials:HTTPAuthorizationCredentials=Depends(bearer)):
 if production() or os.getenv('EIP_PRIVATE_DATA','0')=='1':return current(credentials)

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
 return sorted(ips,key=lambda x:(':' in x,x))[0]
class PinnedHTTPS(http.client.HTTPSConnection):
 def __init__(self,host,ip):super().__init__(host,443,timeout=10,context=ssl.create_default_context());self.ip=ip
 def connect(self):self.sock=self._context.wrap_socket(socket.create_connection((self.ip,443),self.timeout),server_hostname=self.host)
def fetch(url,headers=None):
 p=url_parts(url)
 if p.hostname not in HOSTS:raise ValueError('Unapproved provider host')
 ip=resolve_public(p.hostname);c=PinnedHTTPS(p.hostname,ip)
 try:
  c.request('GET',(p.path or '/')+('?' + p.query if p.query else ''),headers={'User-Agent':'EIP/0.6','Accept-Encoding':'identity','Cache-Control':'no-cache',**(headers or {})})
  r=c.getresponse()
  if r.status!=200:raise ValueError('Upstream HTTP '+str(r.status))
  if r.getheader('Content-Encoding','identity').lower()!='identity':raise ValueError('Unexpected encoding')
  data=r.read(8_000_001)
  if len(data)>8_000_000:raise ValueError('Upstream payload too large')
  return data
 finally:c.close()
