"""Demo alanları: yalıtım, roller, örnek çalışma, tur adımları. En önemlisi: demo asıl sisteme hiçbir yoldan dokunamaz."""
import sys, os, tempfile, re, time, json, io, zipfile
run=sys.argv[1]
os.chdir(tempfile.gettempdir()); sys.path.insert(0, run)
os.environ['FEEDBACK_URL']='https://forms.gle/ornek'
import warnings; warnings.filterwarnings('ignore')
import main, models, database, demo, demo_seed, demo_tour, auth, web
from routers import demo_area
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient as T
def ok(c,m): print(('OK   ' if c else 'FAIL ')+m)
def client(): return T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin':'http://testserver'})
def snap(factory):
    with factory() as db: return {t.name:sorted(map(repr,db.execute(t.select()).all())) for t in models.Base.metadata.sorted_tables}
real=lambda: snap(database.SessionLocal)
def area(c): return demo.from_token(c.cookies.get('demo_token'))
def inside(c,f):
    with demo.session_factory(area(c))() as db: return f(db)

# --- asıl sistemde bir hasta kaydı olsun (demodaki proje 1 / vaka 1 ile aynı kimlikte)
m=client(); m.post('/login',data={'username':'admin','password':'3687765a'}); m.post('/sites/create',data={'name':'Asıl Merkez'}); m.post('/projects/create',data={'title':'ASILPROJE'})
m.post('/project/1/sections/create',data={'title':'S'}); m.post('/project/1/sections/1/variables/create',data=dict(label='x',var_name='x',var_type='numeric')); m.post('/project/1/cases/create',data={'case_code':'asilvaka'}); m.post('/project/1/cases/1/save',data={'section_id':1,'var_1':'5'})
base=real()

# --- giriş
c=client(); t=c.get('/').text; ok('href="/tur"' in t and 'Demoyu dene' in t,'giriş sayfasında demo bağlantısı var'); ok('Try the demo' in client().get('/?lang=en').text,'İngilizce giriş sayfasında da var')
t=c.get('/tur').text; ok(all(f'{r} olarak gir' in t for r in ('Araştırmacı','Koordinatör','Admin')) and 'xvag247' in t,'tur sayfasında üç rol ve atıf var')
t0=time.time(); r=c.post('/demo/start',data={'role':'koordinator'}); ok(r.status_code==303 and r.headers['location']=='/dashboard?tur=1','demo açılır'); print('     ilk açılış (şablon dahil) sn:',round(time.time()-t0,2))
ck=[x for x in r.headers.get_list('set-cookie')]; ok(any('demo_token' in x and 'HttpOnly' in x for x in ck) and not any('session_token' in x for x in ck),'demo çerezi HttpOnly, asıl oturum çerezi verilmez')
t=c.get('/dashboard').text; ok('İleri Kalp Yetersizliği' in t and 'ASILPROJE' not in t and 'Demo alanı: <strong>Koordinatör' in t and 'Boş Çalışma' not in t,'koordinatör yalnızca yetkili örnek çalışmayı görür')
ok('forms.gle/ornek' in t and '&#34;' not in t.split('tour-config">')[1].split('</script>')[0],'görüş bağlantısı ve tur ayarı sayfada')

# --- kişiye özel, birbirinden bağımsız
d=client(); d.post('/demo/start',data={'role':'admin'}); ok(area(c).id!=area(d).id,'her ziyaretçiye ayrı alan')
d.post('/projects/create',data={'title':'YALNIZDDE'}); ok('YALNIZDDE' in d.get('/dashboard').text and inside(c,lambda db:db.query(models.Project).filter_by(title='YALNIZDDE').count())==0,'birinin değişikliği diğerinde görünmez')
ok('Boş Çalışma' in d.get('/dashboard').text,'admin tüm çalışmaları görür')
d.post('/demo/start',data={'role':'arastirmaci'}); ok(d.get('/project/1/builder').status_code==303 and d.get('/project/1/cases').status_code==200,'rol değişince yetkiler değişir')
d.post('/demo/start',data={'role':'admin'}); ok('YALNIZDDE' in d.get('/dashboard').text,'rol değişince veriler aynı kalır')

# --- YALITIM: demodan her adrese istek atılır; asıl veritabanı değişmez, asıl oturum çerezi üretilmez
F={'title':'SIZMA','name':'SIZMA','code':'sz','label':'SIZMA','var_name':'sizma','var_type':'text','direction':'down','case_code':'sizma','summary':'SIZMA','section_id':'1','visit_id':'1','var_1':'99','role':'coordinator','project_id':'1','site_id':'1','email':'s@x.com',
   'full_name':'SIZMA','username':'admin','password':'3687765a','password2':'3687765a','token':'x','current_password':'3687765a','new_password':'yenisifre12345','confirm_password':'yenisifre12345','export_mode':'all','ack_no_identifiers':'1','allow_peer_view':'true'}
routes=[(r.path,x) for r in main.app.routes if isinstance(r,APIRoute) for x in r.methods if r.path not in ('/demo/exit','/demo/reset','/demo/start','/logout')]
leak=[]; bad=[]
for role in demo.ROLES:
    z=client(); z.post('/demo/start',data={'role':role})
    for path,x in routes:
        r=z.request(x,path.format(project_id=1,case_id=1,section_id=1,var_id=1,user_id=1,site_id=1,visit_id=1,slug='baslarken',kind='docx',invite_id=1,note_id=1,file_id=1),**({} if x=='GET' else {'data':F}))
        if r.status_code>=500: bad.append((role,path,r.status_code))
        if 'session_token' in ' '.join(r.headers.get_list('set-cookie')) or 'ASILPROJE' in r.text or 'asilvaka' in r.text: leak.append((role,path))
ok(not leak,f'demodaki hiçbir yanıt asıl oturum çerezi veya asıl veri içermez {leak}'); ok(not bad,f'demoda hiçbir adres 500 vermez {bad}')
ok(real()==base,'demodan gelen hiçbir istek asıl veritabanını değiştirmez')
z.post('/demo/exit'); ok(z.get('/dashboard').headers['location']=='/','demodan çıkan hesapsız kişi asıl sisteme giremez')
# davetle kayıt demoda oturum üretemez (demo kullanıcı no = asıl kullanıcı no saldırısı)
z=client(); z.post('/demo/start',data={'role':'admin'}); z.post('/invites/create',data={'project_id':1,'site_id':1,'email':''}); tok=inside(z,lambda db:db.query(models.InviteToken).first().token)
r=z.post('/register',data={**F,'token':tok,'username':'saldiri','password':'uzunsifre123','password2':'uzunsifre123'}); ok(r.status_code==403 and 'session_token' not in z.cookies,'demoda kayıt ve giriş kapalı'); ok(client().get('/register?token='+tok).status_code!=200 or 'form-register' not in client().get('/register?token='+tok).text,'demo daveti asıl sistemde geçersiz')
# demo çerezi asıl oturum yerine, asıl oturum çerezi demo yerine geçmez
x=client(); x.cookies.set('session_token',c.cookies.get('demo_token')); ok(x.get('/dashboard').headers.get('location')=='/','demo çerezi asıl oturum olarak kullanılamaz')
x=client(); x.cookies.set('demo_token',m.cookies.get('session_token')); ok(x.get('/dashboard').status_code==410,'asıl oturum çerezi demo olarak kullanılamaz')
for bad_id in ('../edc','sablon','0'*32,'..%2f..%2fedc'):
    x=client(); x.cookies.set('demo_token',demo._serializer.dumps({'id':bad_id,'role':'admin','t':time.time()})); ok(x.get('/dashboard').status_code==410,f'geçersiz alan kimliği reddedilir: {bad_id[:8]}')
x=client(); x.cookies.set('demo_token',c.cookies.get('demo_token')[:-2]+'xx'); ok(x.get('/dashboard').status_code==410,'imzası bozuk çerez reddedilir')

# --- kendi hesabı olan biri demoya girip çıkar
m.post('/demo/start',data={'role':'arastirmaci'}); t=m.get('/dashboard').text; ok('ASILPROJE' not in t and 'Demo Araştırmacı' in t,'hesabı olan kişi demoda kendi verisini görmez')
m.post('/project/1/cases/4/save',data={'visit_id':1,'section_id':2,'var_6':'20'}); ok(real()==base,'demodaki kayıt asıl çalışmaya yazılmaz')
r=m.post('/logout'); ok('ASILPROJE' in m.get('/dashboard').text and 'class="demo-bar"' not in m.get('/dashboard').text,'çıkınca kendi hesabına döner, oturumu açık kalır')

# --- süresi dolan / silinen alan: istek işlenmez, asıl sisteme düşmez
m.post('/demo/start',data={'role':'admin'}); demo.clear_all(); r=m.post('/project/1/cases/1/save',data={'section_id':1,'var_1':'77'})
ok(r.status_code==410 and 'süresi doldu' in r.text and real()==base,'sunucu uyuyunca demo sayfasından gelen kayıt asıl veriye yazılmaz'); ok('demo_token' not in m.cookies and 'ASILPROJE' in m.get('/dashboard').text,'sonraki istekte kendi hesabı açılır')
old=demo.Area('a'*32,'admin',time.time()-demo.LIFETIME-5); ok(demo.from_token(demo.to_token(old)) is None,'24 saati geçen çerez geçersiz')

# --- örnek çalışma
s=client(); s.post('/demo/start',data={'role':'koordinator'}); spec=demo_seed.load_definition()
ok(inside(s,lambda db:db.query(models.Case).filter_by(project_id=1).count())==20 and inside(s,lambda db:db.query(models.Variable).join(models.Section).filter(models.Section.project_id==1).count())==15,'20 vaka, 15 değişken'); ok(inside(s,lambda db:db.query(models.Case).filter_by(project_id=3).count())==200,'takip çalışması: 200 vaka')
def miss(db): return [(v.is_missing) for v in db.query(models.CaseValue).join(models.Case).filter(models.Case.case_code=='demo-a-003',models.CaseValue.is_missing==True)]
ok(len(inside(s,miss))==2,'demo-a-003: iki "Veri yok"')
t=re.sub(r'\s+',' ',s.get('/project/1/cases').text); ok([int(x) for x in re.findall(r'<span class="n">(\d+)</span></a>',t.split('<main')[1])[:4]]==[20,2,1,17],'süzgeçler: 20 vaka, 2 eksik, 1 kilit bekleyen, 17 kilitli')
t=re.sub(r'\s+',' ',s.get('/project/1').text); ok('Sizi bekleyen 3 vaka' in t and t.index('demo-a-003')<t.index('demo-a-002')<t.index('demo-a-004') and t.count('>Kilitle<')==1,'özet: bekleyen üç vaka, kilitlenecek olan önde')
p=s.get('/project/1/protocol').text; ok('sentetik veriler' in p and '10.1093/eschf/xvag247' in p and 'uydurma' not in p,'protokol sayfasında sentetik veri notu ve atıf')
ok('uydurma' not in s.get('/tur').text+json.dumps(demo_tour.STEPS,ensure_ascii=False),'"uydurma" sözcüğü geçmez')
ok(s.get('/project/3/analysis').status_code==200 and s.get('/project/3/protocol').text.count('sentetik') and 'uydurma' not in s.get('/project/3/protocol').text,'takip çalışmasında analiz açılır (hesaplar: scenario_analysis.py)')
z=zipfile.ZipFile(io.BytesIO(s.post('/project/1/export',data={'export_mode':'all'}).content)); ok('dataset_long.sav' in z.namelist() and len(z.read('dataset_raw.csv').decode().strip().splitlines())==20,'dışa aktarma çalışır (19 kilitli vaka)')
r=client(); r.post('/demo/start',data={'role':'arastirmaci'}); t=r.get('/project/1/cases').text; ok('demo-a-001' in t and 'demo-b-001' not in t,'araştırmacı yalnızca kendi merkezini görür')

# --- tur adımları: her sayfa açılır, gösterilecek öğe sayfada vardır
from html.parser import HTMLParser
class P(HTMLParser):
    def __init__(s): super().__init__(); s.a=[]
    def handle_starttag(s,t,a): s.a.append(dict(a))
def has(html,sel):
    p=P(); p.feed(html); part=sel.split(' ')[-1]
    if part[0]=='#': return any(a.get('id')==part[1:] for a in p.a)
    k,v=re.match(r"\[([\w-]+)='?([\w-]+)'?\]",part).groups(); return any(a.get(k)==v for a in p.a)
for role in demo.ROLES:
    x=client(); x.post('/demo/start',data={'role':role}); miss=[]
    for i,st in enumerate(demo_tour.steps_for(role),1):
        g=x.get(st['url'].split('#')[0])
        late=st['target']=='[data-tour=r-code]' and "'data-tour': 'r-' + kind" in open(run+'/static/js/analysis.js',encoding='utf-8').read()  # sonuçla birlikte tarayıcıda oluşur
        if g.status_code!=200 or not (late or has(g.text,st['target'])): miss.append((i,st['url'],st['target'],g.status_code))
    ok(not miss,f'{role} turu: {i} adımın sayfası ve hedefi var {miss}')
def ids(db):
    V=models.Variable; return (db.query(V).filter_by(var_name='kreatinin').first().id, db.query(V).filter_by(var_name='kreatinin').first().section_id, db.query(V).filter_by(var_name='lvef').first().section_id, [db.query(models.Case).filter_by(case_code=f'demo-a-00{i}').first().id for i in (1,2,4)])
I=demo_tour.IDS; ok(inside(s,ids)==(I['kreatinin'],I['lab'],I['eko'],[I['a001'],I['a002'],I['a004']]),'tur kimlikleri örnek çalışmayla uyuşur')

# --- baştan başlat, rol kurtarma, sınırlar
s.post('/project/1/cases/create',data={'case_code':'gecici'}); eski=area(s); s.post('/demo/reset'); ok(area(s).id!=eski.id and not os.path.exists(eski.path) and inside(s,lambda db:db.query(models.Case).count())==220 and area(s).role=='koordinator','baştan başlat temiz örnek açar, eskisi silinir')
s.post('/demo/start',data={'role':'admin'}); kid=inside(s,lambda db:db.query(models.User).filter_by(username='demo-koordinator').first().id); s.post(f'/users/{kid}/deactivate'); s.post('/demo/start',data={'role':'koordinator'}); ok(s.get('/project/1/builder').status_code==200,'pasife alınan demo rolüne yeniden geçilebilir')
demo.MAX_BYTES=1; r=s.post('/project/1/cases/create',data={'case_code':'x'}); ok(r.status_code==413,'alan büyüklük sınırı'); demo.MAX_BYTES=15*1024*1024
n=len([f for f in os.listdir(demo._DIR) if f.endswith('.db')])-1; demo.MAX_AREAS=n; x=client(); r=x.post('/demo/start',data={'role':'admin'}); ok('full=1' in r.headers['location'] and 'kullanımda' in x.get('/tur?full=1').text,'yer yoksa ve hepsi kullanılıyorsa bekletir')
os.utime(area(c).path if area(c) else eski.path) if False else None
files=sorted(f for f in os.listdir(demo._DIR) if re.fullmatch(r'[0-9a-f]{32}\.db',f)); os.utime(os.path.join(demo._DIR,files[0]),(1,time.time()-3600)); r=x.post('/demo/start',data={'role':'admin'}); ok(r.headers['location']=='/dashboard?tur=1' and files[0] not in os.listdir(demo._DIR),'en uzun süredir kullanılmayan alan yerini bırakır'); demo.MAX_AREAS=60

# --- DEMO_MODE kapalıyken yalnızca hesabı olan girebilir
demo_area.DEMO_MODE=False; x=client(); ok(x.get('/tur').headers['location']=='/' and x.post('/demo/start',data={'role':'admin'}).headers['location']=='/' and 'demo_token' not in x.cookies,'DEMO_MODE kapalıysa hesapsız kişi demoya giremez'); ok(m.get('/tur').status_code==200,'hesabı olan kişi tura girebilir')
ok('/tur"' in m.get('/dashboard').text and '/tur"' in m.get('/yardim').text and '/tur"' in m.get('/project/1/cases').text and '/tur"' in m.get('/profile').text and '/tur"' in m.get('/project/1/cases/1').text,'sol menüde Uygulamalı Tur her sayfada var')
ok(client().post('/demo/start',data={'role':'admin'},headers={'origin':'http://kotu.example'}).status_code==403,'başka siteden demo başlatılamaz')
ok(real()==base,'tüm senaryonun sonunda asıl veritabanı baştaki gibi')
print('     alan boyutu KB:',os.path.getsize(demo._TEMPLATE)//1024)
