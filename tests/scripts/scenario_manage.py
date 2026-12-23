"""Üyeler ve merkezler, protokol güncellemeleri, form önizleme ve bölüm/soru sırası."""
import sys, os, tempfile, re, sqlite3
run=sys.argv[1]
os.chdir(tempfile.gettempdir()); sys.path.insert(0, run)
import warnings; warnings.filterwarnings('ignore')
import main, models, database, auth
from fastapi.testclient import TestClient as T
def ok(c,m): print(('OK   ' if c else 'FAIL ')+m)
def client(): return T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin':'http://testserver'})
def q(f):
    with database.SessionLocal() as db: return f(db)
def flat(r): return re.sub(r'\s+',' ',r.text)
m=client(); m.post('/login',data={'username':'admin','password':'3687765a'})
m.post('/projects/create',data={'title':'Bir'}); m.post('/projects/create',data={'title':'İki'})
ok(m.post('/projects/create',data={'title':'  '}).headers['location'].startswith('/dashboard?error=') and q(lambda db:db.query(models.Project).count())==2,'adsız çalışma oluşmaz')
M='/project/1/members'
r=m.post('/sites/create',data={'name':'Ankara','back':1}); ok(r.headers['location'].startswith(M),'merkez eklenince çalışmanın sayfasına dönülür'); m.post('/sites/create',data={'name':'Bursa','back':1})
ok(m.post('/sites/create',data={'name':'X','back':'http://kotu.example'}).status_code==422,'dönüş adresi yalnızca çalışma numarası olabilir')
def mk(db):
    for n,role,site,pids in (('koord','admin',None,[1,2]),('ayse','researcher',1,[1]),('bora','researcher',2,[2]),('cem','researcher',2,[])):
        u=models.User(username=n,email=n+'@x.tr',password_hash=auth.hash_password('Deneme1234'),full_name=n.title()+' Kişi',role=role,site_id=site); db.add(u); db.flush()
        for p in pids: db.add(models.ProjectMember(project_id=p,user_id=u.id))
    db.commit()
q(mk)
def uid(n): return q(lambda db:db.query(models.User).filter_by(username=n).one().id)
def login(n): c=client(); c.post('/login',data={'username':n,'password':'Deneme1234'}); return c
k=login('koord'); a=login('ayse')
t=flat(k.get(M)); ok('Ayse Kişi' in t and 'Cem Kişi' not in t and re.search(r'<option value="\d+">Bora Kişi',t),'koordinatör: üyeler ve yalnızca kendi çalışmalarındaki araştırmacı eklenebilir')
ok('Cem Kişi' in m.get('/dashboard').text and 'Ayse Kişi' not in m.get('/dashboard').text and 'Cem Kişi' not in k.get('/dashboard').text,'çalışması olmayan hesap yalnızca master adminin listesinde')
k.post('/projects/1/members/add',data={'user_id':uid('cem')}); ok('Cem Kişi' not in k.get(M).text,'koordinatör yönetemediği kişiyi ekleyemez')
k.post('/projects/1/members/add',data={'user_id':uid('bora')}); ok('Bora Kişi' in k.get(M).text and '/project/1' in login('bora').get('/project/1').text,'kayıtlı kişi eklenir'); ok(q(lambda db:db.query(models.AuditLog).filter_by(event='member_added',project_id=1).count())==1,'üye ekleme denetim izinde')
k.post(f'/projects/1/members/{uid("bora")}/remove'); ok(login('bora').get('/project/1').status_code==303 and login('bora').get('/project/2').status_code==200,'çıkarılan kişi yalnızca bu çalışmaya giremez')
k.post(f'/projects/1/members/{uid("koord")}/remove'); ok(k.get(M).status_code==200,'koordinatör kendini veya başka koordinatörü çıkaramaz')
ok('Çalışmadan çıkar' in m.get(M).text and 'Koordinatör yap' not in k.get(M).text and 'Analiz izni ver' not in k.get(M).text and 'Merkezi düzenle' not in k.get(M).text,'master düğmeleri koordinatörde yok')

# --- davet ve şifre bağlantısı
r=k.post('/invites/create',data={'project_id':1,'site_id':2,'email':'Dr. Ayşe  Yıl','role':'coordinator'},headers={'accept':'application/json'}); url=r.json()['url']; inv=q(lambda db:(lambda i:(i.id,i.email,i.role,i.token))(db.query(models.InviteToken).one()))
ok(url.endswith('/register?token='+inv[3]) and inv[1]=='Dr. Ayşe Yıl' and inv[2]=='researcher','davet bağlantısı doğrudan döner; not saklanır; koordinatör rolü verilemez')
t=flat(k.get(M)); ok('Dr. Ayşe Yıl' in t and url in t and 'Davet, son gün' in t,'bekleyen davet listede')
a.post(f'/invites/{inv[0]}/cancel'); ok(q(lambda db:db.query(models.InviteToken).count())==1,'araştırmacı daveti iptal edemez'); k.post(f'/invites/{inv[0]}/cancel'); ok(q(lambda db:db.query(models.InviteToken).count())==0 and 'name="token"' not in client().get(url).text,'davet iptal edilir')
r=k.post(f'/users/{uid("ayse")}/reset-link',data={'back':1},headers={'accept':'application/json'}); ok(r.json()['url'] in k.get(M).text and 'Şifre bağlantısı bekliyor' in k.get(M).text,'şifre bağlantısı döner ve listede durur')
r=k.post(f'/users/{uid("cem")}/reset-link',data={'back':1},headers={'accept':'application/json'}); ok(r.status_code==303,'yönetemediği kişi için bağlantı dönmez')

# --- protokol güncellemesi
N='/project/1/protocol'
k.post(N+'/notes/create',data={'text':'Peak VO2 <b>3. ayda</b>'}); ok('Peak VO2 &lt;b&gt;' in a.get('/project/1').text and 'Okudum' in m.get('/project/1').text and 'Okudum' not in k.get('/project/1').text,'güncelleme üyelerin özetinde (kaçışlı), yazanın kendisinde değil')
k.post(N+'/notes/create',data={'text':'İkinci not'}); t=flat(a.get('/project/1')); ok('İkinci not' in t and 'okunmamış 2 güncelleme' in t,'en yeni not ve sayı')
r=a.post(N+'/read',data={'note_id':2}); ok('Okudum' not in a.get('/project/1').text and 'Okudum' in m.get('/project/1').text,'Okudum yalnızca o kişiden kaldırır'); a.post(N+'/read',data={'note_id':1}); ok('Okudum' not in a.get('/project/1').text,'eski not okununca yenisi geri gelmez')
a.post(N+'/notes/create',data={'text':'kaçak'}); a.post(N+'/notes/1/delete'); ok(q(lambda db:db.query(models.ProtocolNote).count())==2,'araştırmacı not ekleyemez, silemez'); m.post('/project/2/protocol/notes/1/delete'); ok(q(lambda db:db.query(models.ProtocolNote).count())==2,'başka çalışmanın adresinden silinemez')
t=k.get(N).text; ok('Metni düzenle' in t and 'Metni düzenle' not in a.get(N).text and 'Güncelleme ekle' not in a.get(N).text and 'İkinci not' in a.get(N).text,'araştırmacı protokolü yalnızca okur')
n=q(lambda db:db.query(models.AuditLog).filter_by(event='protocol_edited').count()); k.post(N+'/save',data={'summary':'a\r\nb'}); k.post(N+'/save',data={'summary':'a\r\nb'}); ok(q(lambda db:db.query(models.AuditLog).filter_by(event='protocol_edited').count())==n+1,'metin değişikliği bir kez kaydedilir')

# --- form tasarımı
B='/project/1'
for s in ('A','B','C'): k.post(B+'/sections/create',data={'title':s})
k.post(B+'/sections/1/delete'); k.post(B+'/sections/create',data={'title':'D'})
def secs(): return q(lambda db:[s.title for s in db.get(models.Project,1).sections])
k.post(B+'/sections/4/move',data={'direction':'left'}); ok(secs()==['B','D','C'],'bölüm silindikten sonra da sıralama doğru'); k.post(B+'/sections/2/move',data={'direction':'left'}); ok(secs()==['B','D','C'],'ilk bölüm öne alınamaz')
k.post(B+'/sections/2/rename',data={'title':'  Yeni   ad '}); k.post(B+'/sections/2/rename',data={'title':'  '}); m.post('/project/2/sections/2/rename',data={'title':'kaçak'}); ok(secs()[0]=='Yeni ad','bölüm adı değişir; boş ad ve yabancı çalışma reddedilir')
for n in ('x','y','z'): k.post(B+'/sections/2/variables/create',data=dict(label=n.upper(),var_name=n,var_type='numeric',max_val='10,5'))
k.post(B+'/variables/1/delete'); k.post(B+'/sections/2/variables/create',data=dict(label='W',var_name='w',var_type='numeric')); k.post(B+'/variables/4/move',data={'direction':'up'})
ok(q(lambda db:[v.var_name for v in db.get(models.Section,2).variables])==['y','w','z'],'soru sırası silmeden sonra da doğru')
t=k.get(B+'/builder?section_id=2').text; ok('"max": "10,5"' in t and '"case_code": 0' in t,'sınır virgülle, ayrılmış adlar sayfaya verilir')
n=q(lambda db:(db.query(models.Case).count(),db.query(models.AuditLog).count())); t=k.get(B+'/builder/preview').text; ok('Form önizleme' in t and 'data-preview' in t and 'name="var_2"' in t and 'toggle-lock' not in t and q(lambda db:(db.query(models.Case).count(),db.query(models.AuditLog).count()))==n,'önizleme gerçek form gibi, vaka oluşturmaz')
ok(a.get(B+'/builder/preview').status_code==303,'araştırmacı önizlemeyi açamaz')

# --- eski veritabanındaki akış şeması dosyaya dönüşür
path=os.path.join(tempfile.mkdtemp(),'eski.db'); c=sqlite3.connect(path); eng=database.engine
from sqlalchemy import create_engine
e2=create_engine('sqlite:///'+path); models.Base.metadata.create_all(e2)
c.executescript("ALTER TABLE projects ADD COLUMN protocol_image BLOB; ALTER TABLE projects ADD COLUMN protocol_image_type VARCHAR; ALTER TABLE projects ADD COLUMN protocol_image_version INTEGER DEFAULT 0;")
c.execute("INSERT INTO projects(id,title,protocol_image,protocol_image_type) VALUES(7,'E',?,'image/jpeg')",(b'\xff\xd8\xff123',)); c.commit(); c.close()
database.engine=e2
try: database.run_migrations(); database.run_migrations()
finally: database.engine=eng
c=sqlite3.connect(path); ok(c.execute('SELECT project_id,name,content_type,data FROM protocol_files').fetchall()==[(7,'akis-semasi.jpg','image/jpeg',b'\xff\xd8\xff123')] and c.execute('SELECT protocol_image FROM projects').fetchone()==(None,),'eski akış şeması bir kez dosyalara taşınır')
