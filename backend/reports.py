import io,csv,json,os,secrets,hashlib,time
from openpyxl import Workbook
from reportlab.pdfgen import canvas
from . import db
FIELDS=['category','metric','en','unit','value','date','source','received','published','validation']
def safe_cell(x):return "'"+x if isinstance(x,str) and x.startswith(('=','+','-','@','\t','\r')) else x
def generate(report):
 rows=db.observations(report['category'],start=report['from'],end=report['to'],sources=report['sources'],metrics=report['metrics']); fmt=report['format']; path=db.DATA/'reports';path.mkdir(exist_ok=True);target=path/(report['id']+'.'+fmt.lower())
 if fmt=='JSON':target.write_text(json.dumps({'items':rows,'count':len(rows)},ensure_ascii=False),encoding='utf8')
 elif fmt=='CSV':
  with target.open('w',encoding='utf-8-sig',newline='') as f:
   w=csv.writer(f);w.writerow(FIELDS);w.writerows([[safe_cell(r[k]) for k in FIELDS] for r in rows])
 elif fmt=='XLSX':
  wb=Workbook();ws=wb.active;ws.title='Observations';ws.append(FIELDS);ws.freeze_panes='A2'
  for r in rows:ws.append([safe_cell(r[k]) for k in FIELDS])
  for c in ws.columns:ws.column_dimensions[c[0].column_letter].width=24
  wb.save(target)
 elif fmt=='PDF':
  c=canvas.Canvas(str(target));y=800;c.setFont('Helvetica',10);c.drawString(35,y,'Economic Intelligence Platform | Observations');y-=24;c.drawString(35,y,f"{report['from']} to {report['to']} | {len(rows)} rows");y-=22
  if not rows:c.drawString(35,y,'No observations in selected range.')
  for r in rows:
   if y<45:c.showPage();c.setFont('Helvetica',9);y=800
   c.drawString(35,y,f"{r['date']} | {r['metric']} | {r['value']:.8g} {r['unit']} | {r['source']}"[:105]);y-=14
  c.save()
 report.update(status='ready',count=len(rows),completedAt=db.now());db.put('reports',report,report['owner'])
def generate_safe(r):
 try:generate(r)
 except Exception:r['status']='failed';db.put('reports',r,r['owner'])
