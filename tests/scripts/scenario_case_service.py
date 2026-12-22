"""case_service: web ekranı olmadan doğrulama, kaydetme ve denetim izi kuralları."""
import sys, os, tempfile, json
run=sys.argv[1]
os.chdir(tempfile.gettempdir()); sys.path.insert(0, run)
import warnings; warnings.filterwarnings('ignore')
import main, models, database, case_service as cs
def ok(c,m): print(('OK   ' if c else 'FAIL ')+m)
db=database.SessionLocal(); user=db.query(models.User).filter_by(username='admin').first()
p=models.Project(title='P'); db.add(p); db.flush()
vis=models.Visit(project_id=p.id,name='Başlangıç',code='baslangic',order_index=1); db.add(vis)   # proje oluşturulurken eklenen varsayılan ziyaret
s=models.Section(project_id=p.id,title='S',order_index=1); db.add(s); db.flush()
def var(n,t,**k):
    v=models.Variable(section_id=s.id,var_name=n,label=n.title(),var_type=t,order_index=1,**k); db.add(v); db.flush(); return v
num=var('yas','numeric',min_val=18,max_val=90); cho=var('cins','single_choice',choices_json=json.dumps({'options':[{'code':0,'label':'Kadın'},{'code':1,'label':'Erkek'}]})); dt=var('tarih','date'); tx=var('not','text')
V=[num,cho,dt,tx]
c=cs.create_case(db,user,p.id,'  TR 01 '); db.commit()
ok(c.case_code=='tr-01','vaka kodu düzenlenir')
try: cs.create_case(db,user,p.id,'tr-01'); ok(False,'tekrar kod reddedilir')
except cs.CaseCodeTaken as e: ok(e.code=='tr-01','tekrar kod reddedilir')
def vals(): db.expire_all(); return {v.variable_id:v.value for v in c.values}
def logs(): return db.query(models.AuditLog).filter(models.AuditLog.variable_id.isnot(None)).order_by(models.AuditLog.id).all()
r=cs.save_values(db,user,c,vis,V,{num.id:'45,5',cho.id:'7',dt.id:'2026-01-05'}); db.commit()
ok(len(r.errors)==1 and vals()=={} and not logs(),'bir hata varsa hiçbir değer ve kayıt yazılmaz')
ok(r.submitted[num.id]=='45,5','ham değer hata ekranı için döner')
r=cs.save_values(db,user,c,vis,V,{num.id:' 45,5 ',cho.id:'1',dt.id:'2026-01-05',tx.id:''}); db.commit()
ok(not r.errors and vals()=={num.id:'45.5',cho.id:'1',dt.id:'2026-01-05'},'geçerli değerler kaydedilir, virgül noktaya çevrilir, boş alan satır açmaz')
ok([l.event for l in logs()]==['value_set']*3 and logs()[1].new_value=='1 = Erkek','denetim izine etiketiyle yazılır')
n=len(logs()); cs.save_values(db,user,c,vis,V,{num.id:'45,5',cho.id:'1',dt.id:'2026-01-05'}); db.commit()
ok(len(logs())==n,'değişmeyen değer kayıt üretmez')
r=cs.save_values(db,user,c,vis,[num],{num.id:'120'}); ok(len(r.errors)==1,'aralık dışı değer onaysız reddedilir'); db.rollback()
r=cs.save_values(db,user,c,vis,[num],{num.id:'120'},{num.id}); db.commit()
ok(vals()[num.id]=='120' and 'doğruladı' in (logs()[-1].detail or '') and logs()[-1].old_value=='45.5','onaylanan aralık dışı değer notuyla kaydedilir')
cs.save_values(db,user,c,vis,[num],{}); db.commit(); ok(vals()[num.id] is None and logs()[-1].event=='value_cleared','değer silinir ve kaydı tutulur')
r=cs.save_values(db,user,c,vis,[num],{num.id:'50'},missing={num.id}); db.commit(); row=[v for v in c.values if v.variable_id==num.id][0]
ok(row.value is None and row.is_missing and logs()[-1].event=='value_missing' and logs()[-1].new_value=='Veri yok','"Veri yok": değer yazılmaz, işaret ve kayıt tutulur')
n=len(logs()); cs.save_values(db,user,c,vis,[num],{},missing={num.id}); db.commit(); ok(len(logs())==n,'aynı "Veri yok" ikinci kez kayıt üretmez')
cs.save_values(db,user,c,vis,[num],{num.id:'50'}); db.commit(); db.expire_all(); row=[v for v in c.values if v.variable_id==num.id][0]
ok(row.value=='50' and not row.is_missing and logs()[-1].old_value=='Veri yok' and logs()[-1].event=='value_changed','"Veri yok" yerine değer girilince işaret kalkar')
for bad in ('nan','inf','abc','1e999'): ok(cs.validate_value(num,bad,True)[1] is not None,f'sayısal alan reddeder: {bad}')
for bad in ('20260105','2026-02-30','05.01.2026'): ok(cs.validate_value(dt,bad,False)[1] is not None,f'tarih alanı reddeder: {bad}')
