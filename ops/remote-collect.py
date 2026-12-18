import os,json,time,urllib.request
base=os.environ['EIP_API_URL'].rstrip('/');assert base.startswith('https://') and base.endswith('/api/v1')
def req(path,body=None,token=None):
 h={'Content-Type':'application/json'}
 if token:h['Authorization']='Bearer '+token
 with urllib.request.urlopen(urllib.request.Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers=h),timeout=30) as r:return json.load(r)
token=req('/auth/login',{'username':os.environ['EIP_ADMIN_USER'],'password':os.environ['EIP_ADMIN_PASSWORD']})['access_token']
j=req('/jobs',{'type':'collect_all'},token); jid=j['id']
try:
 for _ in range(110):
  jobs=req('/jobs?limit=200',token=token)['items'];j=next((x for x in jobs if x['id']==jid),None)
  if j and j['status'] not in ('queued','running','cancelling'):
   print('Collection:',j['status'],j['progress']);raise SystemExit(0 if j['status']=='completed' else 1)
  time.sleep(15)
 raise SystemExit('Collection timeout')
finally:req('/auth/logout',{},token)
