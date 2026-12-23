"""Zaman noktaları, "Veri yok", ziyaret kilidi ve dışa aktarma dosyaları."""
import sys, os, tempfile, io, zipfile, csv, re, sqlite3, math
run=sys.argv[1]
os.chdir(tempfile.gettempdir()); sys.path.insert(0, run)
import warnings; warnings.filterwarnings('ignore')
import main, models, database, visit_service
import pyreadstat
from fastapi.testclient import TestClient as T
def ok(c,m): print(('OK   ' if c else 'FAIL ')+m)
def client(): return T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin':'http://testserver'})
def q(f):
    with database.SessionLocal() as db: return f(db)
from urllib.parse import unquote
def err(r): return unquote(r.headers['location']) if 'error=' in r.headers.get('location','') else None
m=client(); m.post('/login',data={'username':'admin','password':'3687765a'})
m.post('/sites/create',data={'name':'Ankara'}); m.post('/projects/create',data={'title':'Şeker "Takip"'}); m.post('/projects/create',data={'title':'Başka'})
P='/project/1'
m.post(P+'/sections/create',data={'title':'Demografi'}); m.post(P+'/sections/create',data={'title':'Lab'})
BL=1
def var(sec,name,label,typ,**k): m.post(f'{P}/sections/{sec}/variables/create',data={'visit_ids':BL,**dict(label=label,var_name=name,var_type=typ,**k)}); return q(lambda db:db.query(models.Variable).filter_by(var_name=name).first().id)
yas=var(1,'yas','Yaş','numeric',unit='yıl'); cins=var(1,'cins','Cinsiyet','single_choice',choice_codes=['0','1'],choice_labels=['Kadın','Erkek'])
crea=var(2,'crea','Kreatinin','numeric',unit='mg/dL',min_val='0',max_val='10'); tar=var(2,'tarih','Tarih','date'); notu=var(2,'aciklama','Not','text')
def visits(): return q(lambda db:[(v.id,v.name,v.code) for v in db.query(models.Visit).filter_by(project_id=1).order_by(models.Visit.order_index)])
def plan(): return q(lambda db:{k:set(v) for k,v in visit_service.schedule(db,db.get(models.Project,1)).items()})
bl=visits()[0][0]
ok(visits()==[(bl,'Başlangıç','baslangic')] and plan()[bl]=={yas,cins,crea,tar,notu},'yeni çalışma tek zaman noktasıyla başlar, değişkenler ona bağlanır')
m.post(P+'/cases/create',data={'case_code':'V1'}); m.post(P+'/cases/create',data={'case_code':'V2'}); m.post(P+'/cases/create',data={'case_code':'V3'})
ok('Zaman noktaları"' not in m.get(P+'/cases/1').text and 'Tüm zaman noktaları' not in m.get(P+'/cases').text,'tek zaman noktasında ekranlarda zaman noktası seçimi görünmez')
m.post(P+'/cases/3/save',data={'section_id':1,f'var_{yas}':'70'}); ok(q(lambda db:db.query(models.CaseValue).count())==1,'tek zaman noktasında visit_id olmadan kayıt çalışır')

# --- ekleme / düzenleme / sıralama kuralları
m.post(P+'/visits/create',data={'name':'6. ay','code':'ay6'}); m.post(P+'/visits/create',data={'name':'3. Ay Viziti'}); m.post(P+'/visits/create',data={'name':'Final'})
ok([v[2] for v in visits()]==['baslangic','ay6','3_ay_viziti','final'],'kısa kod verilmezse addan türetilir')
ok(err(m.post(P+'/visits/create',data={'name':'final'})) and err(m.post(P+'/visits/create',data={'name':'X','code':'ay6'})) and err(m.post(P+'/visits/create',data={'name':'X','code':'a-b'})) and err(m.post(P+'/visits/create',data={'name':'  '})),'aynı ad, aynı kod, bozuk kod ve boş ad reddedilir')
v6,v3,vf=[v[0] for v in visits()[1:]]
m.post(f'{P}/visits/{v3}/edit',data={'name':'3. ay','code':'ay3'}); m.post(f'{P}/visits/{v3}/move',data={'direction':'up'})
ok([v[2] for v in visits()]==['baslangic','ay3','ay6','final'],'ad/kod düzenlenir, sıra değişir')
m.post(f'{P}/visits/{v3}/move',data={'direction':'up'}); m.post(f'{P}/visits/{bl}/move',data={'direction':'down'})
ok(visits()[0][0]==bl,'başlangıç hep ilk kalır'); ok(err(m.post(f'{P}/visits/{bl}/delete')),'başlangıç silinemez')
ok(plan()[v3]==set(),'yeni zaman noktası boş gelir')
ok('3. ay' not in m.get(P+'/cases/1').text,'işaretli değişkeni olmayan zaman noktası veri girişinde görünmez')
m.post('/project/2/visits/create',data={'name':'yabancı'}); yab=q(lambda db:db.query(models.Visit).filter_by(name='yabancı').first().id)
m.post(f'{P}/visits/{yab}/edit',data={'name':'ele geçti','code':'x'}); m.post(f'{P}/visits/{yab}/delete'); ok(q(lambda db:db.get(models.Visit,yab).name)=='yabancı','başka projenin zaman noktası bu projeden değiştirilemez')

# --- işaretleme tablosu
allv=[bl,v3,v6,vf]; allx=[yas,cins,crea,tar,notu]
def table(cells,vs=allv,xs=allx): return m.post(P+'/visits/schedule',data={'shown_visits':vs,'shown_vars':xs,'cell':[f'{a}:{b}' for a,b in cells]})
base=[(bl,x) for x in (yas,cins,crea)]
r=table(base+[(v3,crea),(v3,tar),(v6,crea)]); ok('Not' in (err(r) or '') and plan()[v3]==set(),'hiçbir yerde işaretli olmayan değişkenle kaydedilmez')
cells=base+[(bl,tar),(bl,notu),(v3,crea),(v3,tar),(v6,crea)]
table(cells); ok(plan()=={bl:{yas,cins,crea,tar,notu},v3:{crea,tar},v6:{crea},vf:set()},'tablo kaydedilir')
table([c for c in cells if c!=(bl,yas)]+[(yab,crea),(v3,999)]); ok(yas in plan()[bl] and plan()[v3]=={crea,tar},'veri girilmiş hücrenin işareti kaldırılamaz; yabancı kimlikler yok sayılır')
yeni=var(2,'yeni','Yeni','text'); table(cells); ok(yeni in plan()[bl] and yeni not in plan()[v3],'tablo açıkken eklenen değişken kayıtta silinmez; yeni değişken yalnızca başlangıçta')
m.post(f'{P}/variables/{yeni}/delete'); ok(q(lambda db:db.query(models.VisitVariable).filter_by(variable_id=yeni).count())==0,'silinen değişkenin işaretleri de silinir')

# --- veri girişi
def save(case,vis,sec,**vals): return m.post(f'{P}/cases/{case}/save',data={'visit_id':vis,'section_id':sec,**{k.replace('x','_',1) if 0 else k:v for k,v in vals.items()}})
def val(case,vis,x): return q(lambda db:next(((c.value,c.is_missing) for c in db.query(models.CaseValue).filter_by(case_id=case,visit_id=vis,variable_id=x)),None))
save(1,bl,1,**{f'var_{yas}':'64',f'var_{cins}':'1'}); save(1,bl,2,**{f'var_{crea}':'1,1',f'var_{tar}':'2026-01-10',f'var_{notu}':'=A1'})
save(1,v3,2,**{f'var_{crea}':'1.4',f'var_{notu}':'kaçak'}); save(1,v6,2,**{f'na_{crea}':'1',f'var_{crea}':'9'})
ok(val(1,bl,crea)==('1.1',False) and val(1,v3,crea)==('1.4',False),'aynı değişken iki zaman noktasında ayrı saklanır')
ok(val(1,v3,notu) is None,'o zaman noktasında toplanmayan değişken gönderilse de kaydedilmez')
ok(val(1,v6,crea)==(None,True),'"Veri yok" değerden ayrı saklanır')
n=q(lambda db:db.query(models.CaseValue).count())
for bad in ({},{'visit_id':vf},{'visit_id':yab},{'visit_id':'z'},{'visit_id':v3,'section_id':1}): m.post(f'{P}/cases/1/save',data={'section_id':2,f'var_{crea}':'5',f'var_{yas}':'5',**bad})
ok(q(lambda db:db.query(models.CaseValue).count())==n and val(1,bl,crea)[0]=='1.1','belirsiz, etkin olmayan veya yabancı zaman noktasına kayıt yapılmaz')
r=save(1,v3,2,**{f'var_{crea}':'99',f'na_{tar}':'1'}); ok(r.status_code==422 and val(1,v3,tar) is None and re.search(rf'name="na_{tar}" value="1"[^>]*checked',re.sub(r'\s+',' ',r.text)),'hatalı kayıtta hiçbir şey yazılmaz, "Veri yok" işareti ekranda korunur')
t=m.get(f'{P}/cases/1?visit_id={v3}').text
ok(f'name="var_{crea}"' in t and f'name="var_{notu}"' not in t and 'Demografi' not in t,'ziyaret formunda yalnızca işaretli değişkenler ve bölümler var')
ok('2 alan boş' not in t and 'confirmLock(1)' in t and 'confirmLock(0)' in m.get(f'{P}/cases/1?visit_id={v6}').text,'kilit uyarısı boş alanları sayar, "Veri yok" boş sayılmaz')
t=re.sub(r'\s+',' ',m.get(P+'/cases').text); ok('title="3. ay: 1/2' in t and 'title="6. ay: 1/1' in t and 'title="Başlangıç: 5/5' in t and 'Final' not in t,'vaka matrisi zaman noktası bazında doluluk gösterir')
t=re.sub(r'\s+',' ',m.get(f'{P}/cases?visit_id={v3}').text); ok('title="Lab: 1/2' in t and 'Demografi:' not in t,'zaman noktası seçilince bölümler görünür')

# --- kilit
def lock(case,vis): return m.post(f'{P}/cases/{case}/toggle-lock',data={'visit_id':vis})
m.post(f'{P}/cases/1/toggle-lock',data={}); ok(q(lambda db:db.query(models.VisitLock).count())==0,'çok zaman noktalı çalışmada hangi ziyaret belirtilmezse kilitlenmez')
lock(1,bl); save(1,bl,1,**{f'var_{yas}':'99'}); save(1,v3,2,**{f'var_{crea}':'1.5'})
ok(val(1,bl,yas)[0]=='64' and val(1,v3,crea)[0]=='1.5','başlangıç kilitliyken değişmez, 3. ay açık kalır')
t=m.get(P+'/cases').text; ok(t.count('(kilitli)')==1,'kilitli zaman noktası listede görünür')
cnt=lambda s,extra='': len(re.findall(r'<th scope="row"><a href="/project/1/cases/\d+">',m.get(f'{P}/cases?status={s}{extra}').text))
ok(cnt('locked')==0 and cnt('incomplete')==3 and cnt('locked',f'&visit_id={bl}')==1 and cnt('incomplete',f'&visit_id={bl}')==2 and cnt('incomplete',f'&visit_id={v3}')==3,'durum filtresi seçili zaman noktasına göre çalışır')
ok(err(m.post(f'{P}/visits/{v3}/delete')) and err(m.post(f'{P}/visits/{v6}/delete')),'veri (veya "Veri yok") girilmiş zaman noktası silinemez')
a=q(lambda db:[(l.event,l.visit_name) for l in db.query(models.AuditLog)]); ok(('case_locked','Başlangıç') in a and ('value_set','3. ay') in a and ('value_missing','6. ay') in a,'denetim izinde zaman noktası yazar'); ok('3. ay' in m.get(P+'/audit').text,'denetim izi ekranında zaman noktası görünür')

table([c for c in cells if c not in ((v3,crea),(v6,crea),(v3,tar))]); ok(plan()[v3]=={crea} and plan()[v6]=={crea},'veri veya "Veri yok" girilmiş işaret kaldırılamaz, boş olan kaldırılır'); table(cells)
# --- analiz: seçilen zaman noktasının yalnızca kilitli değerleri
def an(v): return m.post(P+'/analysis/run',json={'mode':'describe','space':'','vars':[{'var':crea,'visit':v}]}).json()
j=an(bl); ok([r[1] for r in j['flow']['rows']][0]==3 and [r[1] for r in j['flow']['rows']][3]==1,f"analiz başlangıçta yalnızca kilitli vakayı alır {j['flow']['rows']}")
j=an(v3); ok([r[1] for r in j['flow']['rows']][3]==0 and not j['tables'],'kilitli olmayan 3. ay değeri analize girmez')

# --- dışa aktarma
lock(1,v6); lock(2,v3)
def export(**d): 
    r=m.post(P+'/export',data=d or {'export_mode':'all'}); return r
def rows(z,n): return list(csv.DictReader(io.StringIO(z.read(n).decode('utf-8-sig'))))
z=zipfile.ZipFile(io.BytesIO(export().content))
ok(set(z.namelist())=={'dataset_raw.csv','dataset_labeled.csv','dataset.sav','dataset_long_raw.csv','dataset_long_labeled.csv','dataset_long.sav','data_dictionary.csv','missing_data.csv','load_data.R'},'paketin dosyaları tam')
w=rows(z,'dataset_raw.csv')
ok(list(w[0])==['record_id','case_code','entered_by','created_at','yas','cins','crea_baslangic','crea_ay3','crea_ay6','tarih_baslangic','tarih_ay3','aciklama'],'wide sütun adları: tek seferlikler eksiz, tekrarlananlar ekli')
ok([r['case_code'] for r in w]==['v1','v2'],'yalnızca en az bir kilitli zaman noktası olan vakalar')
ok(w[0]['yas']=='64' and w[0]['crea_baslangic']=='1.1' and w[0]['crea_ay3']=='NA' and w[0]['crea_ay6']=='NA','kilitli olmayan 3. ay değeri (1.5) dosyaya girmez; "Veri yok" NA')
ok(w[0]['aciklama']=="'=A1" and rows(z,'dataset_labeled.csv')[0]['cins']=='Erkek','formül etkisiz, etiketli dosyada etiket')
l=rows(z,'dataset_long_raw.csv'); ok([(r['case_code'],r['visit_code']) for r in l]==[('v1','baslangic'),('v1','ay6'),('v2','ay3')] and l[0]['crea']=='1.1' and l[1]['yas']=='NA','long: vaka x kilitli zaman noktası')
s={(r['case_code'],r['visit'],r['var_name']):r['status'] for r in rows(z,'missing_data.csv')}
ok(s[('v1','6. ay','crea')]=='Veri yok' and s[('v2','3. ay','crea')]=='Boş' and 'kilitli değil' in s[('v1','3. ay','')] and ('v1','Başlangıç','yas') not in s,'eksik veri listesi "Veri yok", "Boş" ve kilitsizi ayırır')
d={r['var_name']:r for r in rows(z,'data_dictionary.csv')}; ok(d['crea']['visits']=='Başlangıç | 3. ay | 6. ay' and d['crea']['wide_columns']=='crea_baslangic | crea_ay3 | crea_ay6','sözlükte zaman noktaları var')
def sav(z,n): open('x.sav','wb').write(z.read(n)); return pyreadstat.read_sav('x.sav')
df,meta=sav(z,'dataset.sav')
ok(list(df.columns)==list(w[0]) and df['yas'][0]==64 and df['crea_baslangic'][0]==1.1 and math.isnan(df['crea_ay6'][0]),'.sav: sayılar sayı, eksikler eksik')
ok(meta.variable_value_labels['cins']=={0.0:'Kadın',1.0:'Erkek'} and meta.column_names_to_labels['crea_ay3']=='Kreatinin (mg/dL) - 3. ay','.sav: Türkçe değer ve değişken etiketleri')
ok(str(df['tarih_baslangic'][0])=='2026-01-10' and meta.original_variable_types['tarih_baslangic'].startswith('DATE') and df['aciklama'][0]=='=A1','.sav: tarih gerçek tarih, metin olduğu gibi')
dl,_=sav(z,'dataset_long.sav'); ok(len(dl)==3 and list(dl['visit_name'])==['Başlangıç','6. ay','3. ay'],'.sav long')
ok(len(rows(zipfile.ZipFile(io.BytesIO(export(export_mode='selected',case_ids='2').content)),'dataset_raw.csv'))==1 and err(export(export_mode='selected',case_ids='3')),'seçili dışa aktarma; kilitsiz vaka seçilemez')
# tek zaman noktalı çalışma: ek yok, long yok
m.post('/projects/create',data={'title':'Kesit'}); P3='/project/3'; m.post(P3+'/sections/create',data={'title':'S'}); s3=q(lambda db:db.query(models.Section).filter_by(project_id=3).first().id)
long_name='a'*64
for nm in ('with',long_name): m.post(f'{P3}/sections/{s3}/variables/create',data=dict(label=nm,var_name=nm,var_type='date' if nm=='with' else 'numeric'))
m.post(P3+'/cases/create',data={'case_code':'k1'}); kc=q(lambda db:db.query(models.Case).filter_by(project_id=3).first().id); m.post(f'{P3}/cases/{kc}/toggle-lock',data={})
z=zipfile.ZipFile(io.BytesIO(m.post(P3+'/export',data={'export_mode':'all'}).content)); df,_=sav(z,'dataset.sav')
ok('dataset_long.sav' not in z.namelist() and 'with' in rows(z,'dataset_raw.csv')[0] and 'with_' in df.columns and long_name in df.columns,'tek zaman noktası: ek yok, long yok; SPSS ayrılmış adı düzeltilir; tümü boş sütun hata vermez')

# --- zaman noktası silme
m.post(f'{P}/visits/{vf}/delete'); ok(len(visits())==3,'boş zaman noktası silinir')
m.post(P+'/visits/create',data={'name':'Gecici'}); vg=visits()[-1][0]
g=var(2,'gecici','Geçici','text'); table([(vg,g)],[bl,vg],[g]); ok(plan()[vg]=={g} and g not in plan()[bl],'değişken yalnızca sonraki ziyarette toplanabilir')
m.post(f'{P}/visits/{vg}/delete'); ok(g in plan()[bl],'tek zaman noktası silinen değişken başlangıca döner')

# --- seçilen zaman noktasına doğrudan değişken ekleme, işaret kopyalama
b=m.get(P+'/builder?section_id=2').text; ok('name="visit_ids"' in b and 'Başlangıç, 3. ay, 6. ay' in b,'çok zaman noktasında seçim ve toplandığı yerler görünür'); ok('name="visit_ids"' not in m.get(P3+'/builder').text,'tek zaman noktasında seçim görünmez')
r=m.post(P+'/sections/2/variables/create',data=dict(label='Yan etki',var_name='yan',var_type='text',visit_ids=[v3,v6])); yan=q(lambda db:db.query(models.Variable).filter_by(var_name='yan').first().id)
ok(yan in plan()[v3] and yan not in plan()[bl] and yan in plan()[v6],'soru aynı anda birden çok zaman noktasına eklenir')
r=m.post(f'{P}/variables/{yan}/edit',data=dict(label='Yan etki',var_name='yan',var_type='text',visit_ids=[v3])); ok(yan in plan()[v3] and yan not in plan()[v6],'düzenlerken zaman noktası değişir')
r=m.post(f'{P}/variables/{yan}/edit',data=dict(label='Yan etki',var_name='yan',var_type='text')); ok(err(r) and yan in plan()[v3],'zaman noktasız bırakılamaz')
r=m.post(f'{P}/variables/{crea}/edit',data=dict(label='Kreatinin',var_name='crea',var_type='numeric',unit='mg/dL',min_val='0,1',max_val='10',visit_ids=[v3])); ok(not err(r) and crea in plan()[bl],'verisi olan zaman noktasının işareti düzenlemede kalkmaz')
n=q(lambda db:db.query(models.Variable).count()); r=m.post(P+'/sections/2/variables/create',data=dict(label='K',var_name='kacak',var_type='text',visit_ids=[bl,yab])); ok(err(r) and q(lambda db:db.query(models.Variable).count())==n,'başka projenin zaman noktasına değişken eklenemez')
nv=q(lambda db:db.query(models.CaseValue).count()); m.post(P+'/visits/create',data={'name':'9. ay','copy_from':v3}); m.post(P+'/visits/create',data={'name':'12. ay','copy_from':yab}); v9,v12=[v[0] for v in visits()[-2:]]
ok(plan()[v9]==plan()[v3] and plan()[v9] and plan()[v12]==set() and q(lambda db:db.query(models.CaseValue).count())==nv,'işaretler kopyalanır, değerler kopyalanmaz; yabancı kaynak yok sayılır')
w=rows(zipfile.ZipFile(io.BytesIO(export().content)),'dataset_raw.csv')[0]; ok('yan_ay3' in w and 'yan' not in w,'yalnızca sonraki ziyarette toplanan değişken ekli adla çıkar')

# --- eski veritabanının taşınması
old=os.path.join(tempfile.gettempdir(),'eski.db')
if os.path.exists(old): os.remove(old)
from sqlalchemy import create_engine
c=sqlite3.connect(old); c.executescript("""
CREATE TABLE users(id INTEGER PRIMARY KEY, username VARCHAR, center VARCHAR, site_id INTEGER);
CREATE TABLE projects(id INTEGER PRIMARY KEY, title VARCHAR); CREATE TABLE visits(id INTEGER PRIMARY KEY, project_id INTEGER, name VARCHAR NOT NULL, order_index INTEGER);
CREATE TABLE sections(id INTEGER PRIMARY KEY, project_id INTEGER, title VARCHAR); CREATE TABLE variables(id INTEGER PRIMARY KEY, section_id INTEGER, var_name VARCHAR);
CREATE TABLE cases(id INTEGER PRIMARY KEY, project_id INTEGER, case_code VARCHAR, center VARCHAR, site_id INTEGER, is_locked BOOLEAN);
CREATE TABLE case_values(id INTEGER PRIMARY KEY, case_id INTEGER, visit_id INTEGER, variable_id INTEGER, value TEXT);
CREATE TABLE audit_log(id INTEGER PRIMARY KEY); CREATE TABLE invite_tokens(id INTEGER PRIMARY KEY);
INSERT INTO projects VALUES(1,'A'),(2,'B'); INSERT INTO visits VALUES(5,1,'Ana Form',1); INSERT INTO sections VALUES(1,1,'S'),(2,2,'T'); INSERT INTO variables VALUES(1,1,'x'),(2,1,'y'),(3,2,'z');
INSERT INTO cases VALUES(1,1,'a',NULL,NULL,1),(2,1,'b',NULL,NULL,0); INSERT INTO case_values VALUES(1,1,5,1,'7');"""); c.commit(); c.close()
real=database.engine; database.engine=create_engine('sqlite:///'+old); models.Base.metadata.create_all(database.engine); database.run_migrations(); database.run_migrations(); database.engine=real
c=sqlite3.connect(old); g=lambda s:c.execute(s).fetchall()
ok(g('SELECT id,project_id,name,code FROM visits')==[(5,1,'Başlangıç','baslangic'),(6,2,'Başlangıç','baslangic')],'eski "Ana Form" Başlangıç olur, ziyareti olmayan projeye eklenir')
ok(g('SELECT visit_id,variable_id FROM visit_variables ORDER BY variable_id')==[(5,1),(5,2),(6,3)] and g('SELECT case_id,visit_id FROM visit_locks')==[(1,5)] and g('SELECT value,is_missing FROM case_values')==[('7',0)],'değişkenler, kilitler ve değerler korunarak taşınır (iki kez çalışınca çoğalmaz)')
