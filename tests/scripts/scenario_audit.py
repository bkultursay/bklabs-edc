import sys, os, shutil, re, time, json
run=sys.argv[1]  # test koşucusu uygulamanın temiz bir kopyasını hazırlar (bkz. tests/test_scripts.py)
import tempfile; os.chdir(tempfile.gettempdir()); sys.path.insert(0, run); 
import warnings; warnings.filterwarnings('ignore')
import main, auth, models, database, audit
from fastapi.testclient import TestClient as T
fails=[]
def ok(c,m):
    print(('OK   ' if c else 'FAIL ')+m)
    if not c: fails.append(m)
def client(): return T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin': 'http://testserver'})
adm=client(); adm.post('/login',data={'username':'admin','password':'3687765a'})
adm.post('/sites/create',data={'name':'Ankara'}); adm.post('/projects/create',data={'title':'P'})
with database.SessionLocal() as db:
    pid=db.query(models.Project).first().id; sid=db.query(models.Site).first().id
adm.post('/invites/create',data={'project_id':pid,'site_id':sid,'email':''})
with database.SessionLocal() as db: tok=db.query(models.InviteToken).first().token
res=client(); res.post('/register',data={'token':tok,'full_name':'Ayşe Yılmaz','email':'ayse@x.com','phone':'','username':'ayse','password':'uzunsifre123','password2':'uzunsifre123','ack_no_identifiers':'1'})
res.post('/login',data={'username':'ayse','password':'uzunsifre123'})
adm.post(f'/project/{pid}/sections/create',data={'title':'Lab'})
with database.SessionLocal() as db: sec=db.query(models.Section).first().id
def mk(**kw):
    d=dict(label='Kreatinin',var_name='creat',var_type='numeric',unit='mg/dL',min_val='',max_val='',display_style='radio'); d.update(kw)
    return adm.post(f'/project/{pid}/sections/{sec}/variables/create',data=d)
mk(min_val='0.2',max_val='3')
mk(label='Cinsiyet',var_name='sex',var_type='single_choice',choice_codes=['0','1'],choice_labels=['Kadın','Erkek'])
mk(label='Not',var_name='note',var_type='text')
with database.SessionLocal() as db:
    V={v.var_name:v.id for v in db.query(models.Variable).all()}
print('vars',V)
def rows(**f):
    with database.SessionLocal() as db:
        q=db.query(models.AuditLog)
        for k,v in f.items(): q=q.filter(getattr(models.AuditLog,k)==v)
        return q.order_by(models.AuditLog.id).all()

# vaka oluştur
res.post(f'/project/{pid}/cases/create',data={'case_code':'T 001'})
with database.SessionLocal() as db: cid=db.query(models.Case).first().id
r=rows(event='case_created'); ok(len(r)==1 and r[0].case_code=='t-001' and r[0].user_username=='ayse' and r[0].user_name=='Ayşe Yılmaz' and r[0].site_name=='Ankara','vaka oluşturma kaydı (kullanıcı adı, ad, merkez)')

def save(c,**vals):
    d={'section_id':sec,'next_action':'stay'}; d.update({f'var_{V[k]}':v for k,v in vals.items()}); return c.post(f'/project/{pid}/cases/{cid}/save',data=d)
r=save(res,creat='1.2',sex='1',note='x')
ok(r.status_code==303,'kayıt 303 (%d)'%r.status_code)
n=len(rows()); sets=rows(event='value_set'); ok(len(sets)==3,'3 alan ilk girişte value_set (%d)'%len(sets))
sx=[x for x in sets if x.variable_code=='sex'][0]; ok(sx.old_value is None and sx.new_value=='1 = Erkek','tek seçim "kod = etiket" biçiminde')
# değişmeyen kayıt
save(res,creat='1.2',sex='1',note='x'); ok(len(rows())==n,'değişmeyen kayıt satır üretmiyor')
# değiştir
save(res,creat='1.5',sex='1',note='x'); ch=rows(event='value_changed'); ok(len(ch)==1 and ch[0].old_value=='1.2' and ch[0].new_value=='1.5','değer değişikliği eski->yeni')
# aralık dışı
save(res,creat='9',sex='1',note='x',**{}) 
r0=len(rows(event='value_changed'))
d={'section_id':sec,'next_action':'stay',f'var_{V["creat"]}':'9',f'var_{V["sex"]}':'1',f'var_{V["note"]}':'x',f'ack_{V["creat"]}':'1'}
res.post(f'/project/{pid}/cases/{cid}/save',data=d); ch=rows(event='value_changed'); ok(len(ch)==2 and 'aralığın dışında' in (ch[-1].detail or ''),'aralık dışı onay notu')
# silme
save(res,creat='9',sex='1',note='',**{}); 
d[f'var_{V["note"]}']=''; res.post(f'/project/{pid}/cases/{cid}/save',data=d)
cl=rows(event='value_cleared'); ok(len(cl)==1 and cl[0].old_value=='x' and cl[0].new_value is None,'değer silme kaydı')
# kilit
adm.post(f'/project/{pid}/cases/{cid}/toggle-lock'); adm.post(f'/project/{pid}/cases/{cid}/toggle-lock')
ok([x.event for x in rows() if x.event.startswith('case_l') or x.event=='case_unlocked']==['case_locked','case_unlocked'],'kilitle/aç kayıtları')
res.post(f'/project/{pid}/cases/{cid}/toggle-lock'); ok(len(rows(event='case_locked'))==1,'araştırmacı kilitleyemez, kayıt yok')
# kilitliyken kayıt reddedilir ve günlük artmaz
adm.post(f'/project/{pid}/cases/{cid}/toggle-lock'); n=len(rows()); save(adm,creat='1'); ok(len(rows())==n,'kilitli vakada değişiklik/kayıt yok'); adm.post(f'/project/{pid}/cases/{cid}/toggle-lock')
# hatalı doğrulama günlük yazmaz
n=len(rows()); r=save(res,creat='abc'); ok(len(rows())==n,'doğrulama hatasında günlük yazılmadı')
# arşiv / silme / geri yükleme
adm.post(f'/project/{pid}/variables/{V["creat"]}/delete'); a=rows(event='variable_archived'); ok(len(a)==1 and a[0].variable_code=='creat','veri olan değişken arşiv kaydı')
adm.post(f'/project/{pid}/variables/{V["creat"]}/restore'); ok(len(rows(event='variable_restored'))==1,'geri yükleme kaydı')
adm.post(f'/project/{pid}/variables/{V["note"]}/delete'); 
ok(len(rows(event='variable_deleted'))+len(rows(event='variable_archived'))>=2,'veri yoksa silme veya arşiv kaydı')

# kullanıcı adı değişse de günlük eski adı korur
with database.SessionLocal() as db:
    u=db.query(models.User).filter_by(username='ayse').first(); u.full_name='Yeni Ad'; db.commit()
ok(rows(event='case_created')[0].user_name=='Ayşe Yılmaz','kullanıcı adı değişince günlükteki ad korunuyor')

# erişim
anon=client()
r=anon.get(f'/project/{pid}/audit'); ok(r.status_code==303 and r.headers['location']=='/','girişsiz -> /')
r=res.get(f'/project/{pid}/audit'); ok(r.status_code==303 and r.headers['location']=='/dashboard','araştırmacı erişemez')
r=adm.get(f'/project/{pid}/audit'); ok(r.status_code==200 and 'Denetim izi</h1>' in r.text and '<s>1.2</s>' in r.text,'admin sayfası 200 + içerik')
ok('Ayşe Yılmaz' in r.text,'sayfada eski ad görünüyor')
ok('Denetim izi' not in res.get(f'/project/{pid}/cases').text,'araştırmacı menüsünde Denetim İzi yok')
ok('/audit' in adm.get(f'/project/{pid}/cases').text,'admin menüsünde Denetim İzi bağlantısı var')
r=adm.get('/project/9999/audit'); ok(r.status_code==303,'olmayan proje -> yönlendirme')
# filtreler
r=adm.get(f'/project/{pid}/audit'); ok('Vaka oluşturuldu' not in r.text and 'değer girildi' not in r.text and 'Vaka oluşturuldu' in adm.get(f'/project/{pid}/audit?kind=all').text,'Değişiklikler ilk girişleri gizler, Tüm kayıtlar gösterir')
r=adm.get(f'/project/{pid}/audit?q=zzz'); ok('eşleşen kayıt yok' in r.text,'vaka kodu filtresi boş sonuç')
r=adm.get(f'/project/{pid}/audit?q=t-0'); ok('t-001' in r.text,'vaka kodu kısmi eşleşme')
r=adm.get(f'/project/{pid}/audit?q=%25_'); ok(r.status_code==200,'LIKE joker karakterleri çökertmiyor')
with database.SessionLocal() as db: uid=db.query(models.User).filter_by(username='ayse').first().id
r=adm.get(f'/project/{pid}/audit?user_id={uid}'); ok('t-001' in r.text,'kullanıcı filtresi')
r=adm.get(f'/project/{pid}/audit?period=ozel&date_from=2099-01-01'); ok('eşleşen kayıt yok' in r.text,'tarih filtresi (gelecek)')
today=audit.to_local(rows()[0].created_at).strftime('%Y-%m-%d')
r=adm.get(f'/project/{pid}/audit?period=ozel&date_from={today}&date_to={today}'); ok('t-001' in r.text,'bugünün tarih aralığı kayıtları içeriyor')
r=adm.get(f'/project/{pid}/audit?date_from=bozuk&page=abc'); ok(r.status_code in (200,422),'bozuk parametre çökertmiyor (%d)'%r.status_code)
r=adm.get(f'/project/{pid}/audit?page=999'); ok(r.status_code==200,'taşan sayfa numarası')
# kilit açıldıktan sonra + CSV
import csv as _csv, io as _io
res.post(f'/project/{pid}/cases/create',data={'case_code':'k1'})
with database.SessionLocal() as db: k1=db.query(models.Case).filter_by(case_code='k1').one().id; kv=db.query(models.Variable).filter_by(var_type='numeric',is_archived=False).first().id
def put(v): return res.post(f'/project/{pid}/cases/{k1}/save',data={'fields':str(kv),f'var_{kv}':v})
def page(**k): return adm.get(f'/project/{pid}/audit',params={'q':'k1',**k}).text
put('1'); put('2'); t=page(); ok('Kilit açıldıktan sonra' not in t and '<s>1</s>' in t,'kilitlenmemiş kayıtta uyarı yok')
adm.post(f'/project/{pid}/cases/{k1}/toggle-lock',data={'want':'lock'}); adm.post(f'/project/{pid}/cases/{k1}/toggle-lock',data={'want':'unlock'}); put(''); put('2.5'); t=page()
ok(t.count('Kilit açıldıktan sonra değiştirildi')==1 and t.count('Kilit açıldıktan sonra girildi')==1,'kilit açıldıktan sonra silinen ve yeniden girilen değer işaretlenir, Değişiklikler listesinde görünür'); ok('<s>1</s>' in t and t.index('Kilit açıldıktan')<t.index('<s>1</s>'),'kilitten önceki değişiklik işaretlenmez')
with database.SessionLocal() as db: db.query(models.AuditLog).filter_by(case_code='k1').update({'visit_id':None}); db.commit()
ok(page().count('Kilit açıldıktan sonra')==2,'visit_id olmayan eski kayıtlarda zaman noktası adına bakılır')
r=adm.get(f'/project/{pid}/audit/csv',params={'q':'k1'}); R=list(_csv.reader(_io.StringIO(r.content.decode('utf-8-sig')),delimiter=';')); ok('attachment' in r.headers['content-disposition'] and len(R)==1+4 and R[-1][11]=='2.5' and R[-1][12]=='evet' and R[1][12]=='','CSV ekrandaki listeyle aynı, işaret sütunu var')
with database.SessionLocal() as db: aid=db.query(models.User).filter_by(username='admin').first().id
t=page(user_id=aid); ok('Kilit açıldı' in t and '<s>1</s>' not in t,'kişi seçilince yalnızca onun yaptıkları'); ok(res.get(f'/project/{pid}/audit/csv').status_code==303,'araştırmacı CSV indiremez')
# XSS
save(adm,note='<script>alert(1)</script>') if False else None
res.post(f'/project/{pid}/cases/create',data={'case_code':'x2'})
with database.SessionLocal() as db: cid2=db.query(models.Case).filter_by(case_code='x2').first().id
# note değişkeni silinmiş olabilir: yeni text değişken
mk(label='Metin2',var_name='txt2',var_type='text')
with database.SessionLocal() as db: V['txt2']=db.query(models.Variable).filter_by(var_name='txt2').first().id
res.post(f'/project/{pid}/cases/{cid2}/save',data={'section_id':sec,'next_action':'stay',f'var_{V["txt2"]}':'<script>alert(1)</script>'})
r=adm.get(f'/project/{pid}/audit?kind=all'); ok('<script>alert(1)' not in r.text and '&lt;script&gt;' in r.text,'XSS: değer kaçışlı gösteriliyor')
# değişmezlik: audit için GET dışı yöntem yok
bad=[ (m,r.path) for r in main.app.routes if 'audit' in getattr(r,'path','') for m in (getattr(r,'methods',None) or []) if m not in ('GET','HEAD')]
ok(not bad,'audit rotalarında değiştirme/silme yöntemi yok %s'%bad)
# sayfalama
with database.SessionLocal() as db:
    for i in range(130): db.add(models.AuditLog(project_id=pid,user_id=1,user_name='Bot',case_code='bulk',event='value_set',variable_label='L',variable_code='l',new_value=str(i)))
    db.commit()
r=adm.get(f'/project/{pid}/audit?kind=all'); ok('Sayfa 1 /' in r.text and 'Sonraki' in r.text,'sayfalama görünür')
r=adm.get(f'/project/{pid}/audit?kind=all&page=2&q=bulk'); ok(r.status_code==200 and 'Önceki' in r.text,'2. sayfa')
# performans: 40 alanlık bölüm kaydı
for i in range(40): mk(label=f'V{i}',var_name=f'bulkv{i}',var_type='numeric')
with database.SessionLocal() as db: bv=[v.id for v in db.query(models.Variable).filter(models.Variable.var_name.like('bulkv%')).all()]
res.post(f'/project/{pid}/cases/create',data={'case_code':'perf'})
with database.SessionLocal() as db: cid3=db.query(models.Case).filter_by(case_code='perf').first().id
d={'section_id':sec,'next_action':'stay'}; d.update({f'var_{i}':str(k) for k,i in enumerate(bv)})
t=time.time(); res.post(f'/project/{pid}/cases/{cid3}/save',data=d); dt=time.time()-t
ok(len(rows(case_code='perf',event='value_set'))==40 and dt<2,'40 alanlık kayıt: 40 günlük satırı, %.2f sn'%dt)
# başka proje günlüğü karışmaz
adm.post('/projects/create',data={'title':'P2'})
with database.SessionLocal() as db: p2=db.query(models.Project).filter_by(title='P2').first().id
r=adm.get(f'/project/{p2}/audit'); ok('t-001' not in r.text and 'Henüz kayıt yok' in r.text,'projeler arası günlük karışmıyor')
print('\nHATA:',len(fails)); [print(' -',f) for f in fails]
