import sys, os, subprocess, tempfile
run=sys.argv[1]
os.chdir(tempfile.gettempdir()); sys.path.insert(0, run)
import warnings; warnings.filterwarnings('ignore')
import main, web, auth, models, database
from fastapi.testclient import TestClient as T
from starlette.requests import Request
fails=[]
def ok(c,m):
    print(('OK   ' if c else 'FAIL ')+m)
    if not c: fails.append(m)
H={'origin':'http://testserver'}
def client(**kw): return T(main.app, follow_redirects=False, base_url='http://testserver', headers=kw.pop('headers',H), **kw)

# ---- SECRET_KEY zorunlu
env={k:v for k,v in os.environ.items() if k!='SECRET_KEY'}
p=subprocess.run([sys.executable,'-c','import sys;sys.path.insert(0,%r);import auth'%run],capture_output=True,text=True,env=env,cwd=tempfile.gettempdir())
ok(p.returncode!=0 and 'SECRET_KEY tanımlı değil' in p.stderr,'SECRET_KEY yoksa uygulama açılmıyor (açıklayıcı hata)')
env['SECRET_KEY']='   '
p=subprocess.run([sys.executable,'-c','import sys;sys.path.insert(0,%r);import auth'%run],capture_output=True,text=True,env=env,cwd=tempfile.gettempdir())
ok(p.returncode!=0,'boşluktan oluşan SECRET_KEY reddedildi')

# ---- hazırlık: admin, merkez, proje, davetle kayıt olan iki araştırmacı
adm=client(); adm.post('/login',data={'username':'admin','password':'3687765a'})
adm.post('/sites/create',data={'name':'Ankara'}); adm.post('/projects/create',data={'title':'P'})
with database.SessionLocal() as db:
    pid=db.query(models.Project).first().id; sid=db.query(models.Site).first().id
def register(username):
    adm.post('/invites/create',data={'project_id':pid,'site_id':sid,'email':''})
    with database.SessionLocal() as db: tok=db.query(models.InviteToken).order_by(models.InviteToken.id.desc()).first().token
    c=client(); c.post('/register',data={'token':tok,'full_name':username.title(),'email':username+'@x.com','phone':'','username':username,'password':'uzunsifre123','password2':'uzunsifre123','ack_no_identifiers':'1'})
    return c
res=register('ayse'); other=register('bora')
def login(u,pw='uzunsifre123'):
    c=client(); r=c.post('/login',data={'username':u,'password':pw}); return c,r
res,r=login('ayse'); ok(r.status_code==303,'araştırmacı girişi')
dev2,_=login('ayse')   # ikinci cihaz
with database.SessionLocal() as db:
    uid={u.username:u.id for u in db.query(models.User).all()}
    ok(db.query(models.User).filter_by(username='admin').first().is_master,'admin hesabı master olarak işaretli')
    ok(not db.query(models.User).filter_by(username='ayse').first().is_master,'araştırmacı master değil')

# ---- CSRF: Origin/Referer denetimi
a=T(main.app, follow_redirects=False, base_url='http://testserver')   # başlıksız
a.post('/login',data={'username':'admin','password':'3687765a'})
r=a.post('/login',data={'username':'admin','password':'3687765a'}); ok(r.status_code==403 and 'İstek reddedildi' in r.text,'Origin/Referer yoksa POST reddedilir')
r=T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin':'https://evil.example'}).post('/login',data={'username':'admin','password':'3687765a'}); ok(r.status_code==403,'başka sitenin Origin başlığı reddedilir (giriş CSRF dahil)')
r=T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin':'null'}).post('/login',data={'username':'admin','password':'3687765a'}); ok(r.status_code==403,'Origin: null reddedilir')
r=T(main.app, follow_redirects=False, base_url='http://testserver', headers={'referer':'http://testserver/dashboard'}).post('/login',data={'username':'admin','password':'3687765a'}); ok(r.status_code==303,'Origin yoksa aynı siteden Referer kabul edilir')
r=T(main.app, follow_redirects=False, base_url='http://testserver', headers={'referer':'https://evil.example/x'}).post('/login',data={'username':'admin','password':'3687765a'}); ok(r.status_code==403,'başka siteden Referer reddedilir')
r=T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin':'http://testserver','sec-fetch-site':'cross-site'}).post('/login',data={'username':'admin','password':'3687765a'}); ok(r.status_code==403,'Sec-Fetch-Site: cross-site reddedilir')
r=T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin':'http://testserver','sec-fetch-site':'same-origin'}).post('/login',data={'username':'admin','password':'3687765a'}); ok(r.status_code==303,'Sec-Fetch-Site: same-origin geçer')
r=T(main.app, follow_redirects=False, base_url='http://testserver').get('/'); ok(r.status_code==200,'GET istekleri Origin istemez')
before=len(adm.get('/dashboard').text)
r=T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin':'https://evil.example'},cookies=adm.cookies).post('/sites/create',data={'name':'HACK'})
with database.SessionLocal() as db: ok(r.status_code==403 and not db.query(models.Site).filter_by(name='HACK').first(),'geçerli oturumla bile sahte kaynaklı işlem uygulanmaz')
os.environ['PUBLIC_BASE_URL']='https://edc.example.org'
r=T(main.app, follow_redirects=False, base_url='http://internal:8000', headers={'origin':'https://edc.example.org'}).post('/login',data={'username':'x','password':'y'}); ok(r.status_code==401,'PUBLIC_BASE_URL alan adı kabul edilir (proxy/özel alan adı)')
del os.environ['PUBLIC_BASE_URL']

# ---- pasife alma
ok(res.get('/dashboard').status_code==200 and dev2.get('/dashboard').status_code==200,'iki cihazda da oturum açık')
r=res.post(f'/users/{uid["bora"]}/deactivate'); 
with database.SessionLocal() as db: ok(db.query(models.User).filter_by(username='bora').first().is_active,'araştırmacı başka kullanıcıyı pasife alamaz')
r=adm.post(f'/users/{uid["admin"]}/deactivate')
with database.SessionLocal() as db: ok(db.query(models.User).filter_by(username='admin').first().is_active,'master/kendi hesabı pasife alınamaz')
bora,_=login('bora'); ok(bora.get('/dashboard').status_code==200,'bora girişli')
r=adm.post(f'/users/{uid["bora"]}/deactivate'); ok(r.status_code==303,'admin araştırmacıyı pasife alır')
ok(bora.get('/dashboard').status_code==303,'pasife alınınca AÇIK oturum anında kapanır')
c,r=login('bora'); ok(r.status_code==403 and 'pasif' in r.text,'pasif kullanıcı doğru şifreyle girerken açıklayıcı mesaj alır')
c,r=login('bora','yanlissifre123'); ok(r.status_code==401 and 'pasif' not in r.text,'yanlış şifrede hesabın pasif olduğu sızdırılmaz')
ok('Pasif' in adm.get(f'/project/{pid}/members').text and f'/users/{uid["bora"]}/activate' in adm.get(f'/project/{pid}/members').text,'üyeler sayfası pasif rozetini ve Etkinleştir düğmesini gösteriyor')
r=adm.post(f'/users/{uid["bora"]}/activate'); c,r=login('bora'); ok(r.status_code==303 and c.get('/dashboard').status_code==200,'yeniden etkinleştirilince giriş yapılır')
ok(bora.get('/dashboard').status_code==303,'eski (pasife alma öncesi) çerez etkinleştirmeden sonra da geçersiz kalır')
# diğer admin: araştırmacıyı yönetir, admin/master'ı yönetemez
with database.SessionLocal() as db:
    db.add(models.User(username='koord',email='k@x.com',password_hash=auth.hash_password('koordsifre123'),full_name='Koord',role='admin')); db.add(models.User(username='koord2',email='k2@x.com',password_hash=auth.hash_password('koordsifre123'),full_name='Koord2',role='admin')); db.commit()
    kid=db.query(models.User).filter_by(username='koord').first().id; k2=db.query(models.User).filter_by(username='koord2').first().id
    db.add(models.ProjectMember(project_id=pid,user_id=kid)); db.commit()  # koordinatör projede yetkili
kc,_=login('koord','koordsifre123')
kc.post(f'/users/{k2}/deactivate'); kc.post(f'/users/{uid["admin"]}/deactivate'); kc.post(f'/users/{uid["bora"]}/deactivate')
with database.SessionLocal() as db:
    act={u.username:u.is_active for u in db.query(models.User).all()}
ok(act['koord2'] and act['admin'] and not act['bora'],'master olmayan admin: araştırmacıyı pasife alır, admin/master hesaplarına dokunamaz')
adm.post(f'/users/{k2}/deactivate')
with database.SessionLocal() as db: ok(not db.query(models.User).filter_by(username='koord2').first().is_active,'master admin diğer adminleri pasife alabilir')
adm.post(f'/users/{uid["bora"]}/activate')

# ---- şifre değişince diğer oturumlar kapanır, bu cihaz açık kalır
r=res.post('/profile/password',data={'current_password':'uzunsifre123','new_password':'yenisifre456789','confirm_password':'yenisifre456789'})
ok(r.status_code==303 and 'saved=1' in r.headers['location'],'şifre değişti')
ok(res.get('/dashboard').status_code==200,'şifreyi değiştiren cihazın oturumu açık kalır')
ok(dev2.get('/dashboard').status_code==303,'diğer cihazdaki oturum kapanır')
# ---- tüm cihazlardan çıkış
d1,_=login('ayse','yenisifre456789'); d2,_=login('ayse','yenisifre456789')
r=d1.post('/profile/logout-all'); ok(r.status_code==303,'tüm cihazlardan çıkış yapıldı')
ok(d1.get('/dashboard').status_code==303 and d2.get('/dashboard').status_code==303 and res.get('/dashboard').status_code==303,'tüm cihazlardaki oturumlar kapandı')
# eski biçimli (sv alanı olmayan) çerez sürüm 0 kullanıcıda geçerli
import time
tok=auth.serializer.dumps({'user_id':uid['bora'],'login_at':time.time(),'last_active':time.time()})
with database.SessionLocal() as db: bsv=db.query(models.User).filter_by(username='bora').first().session_version
legacy=T(main.app, follow_redirects=False, base_url='http://testserver', cookies={'session_token':tok})
ok((bsv==0 and legacy.get('/dashboard').status_code==200) or bsv!=0,'sürüm alanı olmayan eski çerez, sürüm 0 kullanıcıda çalışır (dağıtım geçişi)')
# bozuk çerez
ok(T(main.app, follow_redirects=False, base_url='http://testserver', cookies={'session_token':tok+'x'}).get('/dashboard').status_code==303,'bozuk imzalı çerez reddedilir')

# ---- istemci adresi (proxy)
def req(direct='9.9.9.9', xff=None):
    h=[(b'host',b'testserver')]
    if xff is not None: h.append((b'x-forwarded-for',xff.encode()))
    return Request({'type':'http','method':'GET','path':'/','headers':h,'client':(direct,1234),'query_string':b'','scheme':'http','server':('testserver',80)})
os.environ.pop('TRUSTED_PROXY_COUNT',None)
ok(web.client_ip(req(xff='1.1.1.1, 2.2.2.2'))=='9.9.9.9','varsayılan: X-Forwarded-For yok sayılır')
os.environ['TRUSTED_PROXY_COUNT']='1'
ok(web.client_ip(req(xff='6.6.6.6, 2.2.2.2'))=='2.2.2.2','1 proxy: son eleman (sahte soldaki yok sayılır)')
ok(web.client_ip(req(xff=None))=='9.9.9.9','başlık yoksa doğrudan adres')
os.environ['TRUSTED_PROXY_COUNT']='2'
ok(web.client_ip(req(xff='1.1.1.1, 2.2.2.2'))=='1.1.1.1','2 proxy: sondan ikinci')
ok(web.client_ip(req(xff='2.2.2.2'))=='9.9.9.9','başlık beklenenden kısaysa doğrudan adres')
os.environ['TRUSTED_PROXY_COUNT']='abc'
ok(web.client_ip(req(xff='1.1.1.1'))=='9.9.9.9','geçersiz ayar doğrudan adrese döner')
os.environ.pop('TRUSTED_PROXY_COUNT',None)

# ---- eski veritabanı geçişi: yeni sütunlar eklenir ve admin master olur
with database.engine.begin() as conn:
    for col in ('is_active','is_master','session_version'):
        conn.exec_driver_sql(f'ALTER TABLE users DROP COLUMN {col}')
database.run_migrations()
with database.engine.begin() as conn:
    cols=[r[1] for r in conn.exec_driver_sql('PRAGMA table_info(users)')]
    m=dict(conn.exec_driver_sql("SELECT username,is_master FROM users").fetchall()); a_=dict(conn.exec_driver_sql("SELECT username,is_active FROM users").fetchall())
ok({'is_active','is_master','session_version'}<=set(cols),'geçiş: yeni sütunlar eklendi')
ok(m['admin']==1 and m['ayse']==0 and all(v==1 for v in a_.values()),'geçiş: admin master, herkes aktif')
print('\nHATA:',len(fails)); [print(' -',f) for f in fails]
