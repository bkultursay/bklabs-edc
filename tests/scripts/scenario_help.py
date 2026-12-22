import sys, os, shutil, re
run=sys.argv[1]  # test koşucusu uygulamanın temiz bir kopyasını hazırlar (bkz. tests/test_scripts.py)
import tempfile; os.chdir(tempfile.gettempdir()); sys.path.insert(0, run); 
import warnings; warnings.filterwarnings('ignore')
import main, auth, models, database, help_docs
from fastapi.testclient import TestClient as T
fails=[]
def ok(c,m):
    print(('OK   ' if c else 'FAIL ')+m)
    if not c: fails.append(m)
def client(): return T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin': 'http://testserver'})

anon=client()
for u in ['/yardim','/yardim/baslarken','/yardim/yok']:
    r=anon.get(u); ok(r.status_code==303 and r.headers['location']=='/','girişsiz %s -> 303 /'%u)

adm=client(); adm.post('/login',data={'username':'admin','password':'3687765a'})
adm.post('/sites/create',data={'name':'A'}); adm.post('/projects/create',data={'title':'P'})
with database.SessionLocal() as db:
    pid=db.query(models.Project).first().id; sid=db.query(models.Site).first().id
adm.post('/invites/create',data={'project_id':pid,'site_id':sid,'email':''})
with database.SessionLocal() as db: tok=db.query(models.InviteToken).first().token
res=client(); r=res.post('/register',data={'token':tok,'full_name':'Ayşe Yılmaz','email':'ayse@x.com','phone':'','username':'ayse','password':'uzunsifre123','password2':'uzunsifre123','ack_no_identifiers':'1'})
ok(r.status_code in (200,303),'araştırmacı kaydı %s'%r.status_code)
r=res.post('/login',data={'username':'ayse','password':'uzunsifre123'}); ok(r.status_code==303,'araştırmacı girişi')

pages=help_docs.list_pages(main.DOCS_DIR)
ok(len(pages)==9,'9 kılavuz sayfası yüklendi (%d)'%len(pages))
for who,c in (('admin',adm),('araştırmacı',res)):
    r=c.get('/yardim'); ok(r.status_code==200 and 'Yardım Merkezi' in r.text,who+': indeks 200')
    for p in pages:
        r=c.get('/yardim/'+p.slug)
        ok(r.status_code==200 and p.title in r.text and 'Son güncelleme' in r.text,who+': /yardim/%s 200'%p.slug)
        ok('<pre' not in r.text.split('<article')[1] if '<article' in r.text else True, who+': '+p.slug+' markdown HTML\'e çevrildi')
for bad in ['yok','../main','..%2fmain','01-baslarken','%2e%2e/main.py','baslarken.md','BASLARKEN','baslarken/']:
    r=adm.get('/yardim/'+bad); ok(r.status_code in (404,307,308) , 'geçersiz slug %r -> %d'%(bad,r.status_code))
r=adm.get('/yardim/yok'); ok(r.status_code==404 and 'Sayfa bulunamadı' in r.text,'404 sayfası gösteriliyor')
# kimler etiketi
r=adm.get('/yardim/calisma-kurulumu'); ok('Yönetici' in r.text,'Kimler için: Yönetici')
# XSS: başlık/gövde kaçışı
ok('<script>alert' not in r.text,'script yok')
# Yardım bağlantısı kenar çubuklarında
for name,url,c in [('dashboard','/dashboard',adm),('profil','/profile',res),('vaka matrisi','/project/%d/cases'%pid,adm),('analiz','/project/%d/analysis'%pid,adm),('protokol','/project/%d/protocol'%pid,adm),('form tasarımı','/project/%d/builder'%pid,adm)]:
    r=c.get(url); ok(r.status_code==200 and 'href="/yardim"' in r.text,'Yardım bağlantısı: '+name+' (%d)'%r.status_code)
adm.post('/project/%d/cases/create'%pid,data={'case_code':'T 1'})
with database.SessionLocal() as db: cid=db.query(models.Case).first().id
r=adm.get('/project/%d/cases/%d'%(pid,cid)); ok('href="/yardim"' in r.text,'Yardım bağlantısı: vaka formu')

# markdown yoksa çökmeme
import importlib, builtins
real=builtins.__import__
def fake(n,*a,**k):
    if n=='markdown' or n.startswith('markdown.'): raise ImportError
    return real(n,*a,**k)
sys.modules.pop('markdown',None); builtins.__import__=fake
try:
    importlib.reload(help_docs); help_docs._CACHE.clear() if hasattr(help_docs,'_CACHE') else None
    pg=help_docs.get_page(main.DOCS_DIR,'baslarken'); ok(pg is not None and '<pre' in pg.html,'markdown yokken düz metin yedeği çalışıyor')
finally:
    builtins.__import__=real; importlib.reload(help_docs)

# --- kılavuz–kod tutarlılık (anti-drift)
import auth as A
docs={p.slug:open(os.path.join(main.DOCS_DIR,f),encoding='utf-8').read() for p in pages for f in os.listdir(main.DOCS_DIR) if f.endswith('-'+p.slug+'.md')}
alltxt='\n'.join(docs.values())
ok(A.MIN_PASSWORD_LENGTH==10 and '10 karakter' in docs['baslarken'],'şifre uzunluğu 10 = kılavuz')
ok(A.SESSION_IDLE_SECONDS==1800 and '30 dakika' in docs['baslarken'],'oturum 30 dk = kılavuz')
ok(A.SESSION_ABSOLUTE_SECONDS==43200 and '12 saat' in docs['baslarken'],'oturum 12 sa = kılavuz')
ok('**7 gün**' in docs['baslarken'] and '**7 gün**' in docs['calisma-kurulumu'],'davet 7 gün = kılavuz')
import inspect
ok('timedelta(days=7)' in inspect.getsource(main.create_invite) if hasattr(main,'create_invite') else 'timedelta(days=7)' in open(run+'/main.py').read(),'davet kodu 7 gün')
ok(re.search(r'timedelta\(hours=24\)',open(run+'/main.py').read()) is not None and '24 saat' in docs['baslarken'],'sıfırlama 24 saat = kılavuz')
ok(main.CASES_PER_PAGE==50 and '50 vaka' in docs['vaka-listesi'],'50 vaka/sayfa = kılavuz')
ok('5 MB' in docs['calisma-kurulumu'] and re.search(r'5\s*\*\s*1024\s*\*\s*1024',open(run+'/main.py').read()) is not None,'protokol görseli 5 MB = kılavuz')
ok(all(n in docs['calisma-kurulumu'] for n in main.RESERVED_VAR_NAMES),'ayrılmış değişken adları kılavuzda')
print('\nHATA:',len(fails)); [print(' -',f) for f in fails]
