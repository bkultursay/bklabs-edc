"""Uygulamadaki HER adresi otomatik tarar: giriş yapmamış veya projeye yetkisi olmayan biri hiçbir şeye erişememeli.
Yeni bir route yetki kontrolü olmadan eklenirse bu senaryo onu yakalar."""
import sys, os, tempfile
run=sys.argv[1]
os.chdir(tempfile.gettempdir()); sys.path.insert(0, run)
import warnings; warnings.filterwarnings('ignore')
import main, models, database
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient as T
def ok(c,m): print(('OK   ' if c else 'FAIL ')+m)
def client(): return T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin':'http://testserver'})
def q(f):
    with database.SessionLocal() as db: return f(db)
def snapshot():
    """Tüm tabloların içeriği: yetkisiz isteğin hiçbir şeyi değiştirmediğini kanıtlamak için."""
    with database.engine.connect() as c:
        return {t.name:sorted(map(repr,c.execute(t.select()).all())) for t in models.Base.metadata.sorted_tables}

m=client(); m.post('/login',data={'username':'admin','password':'3687765a'})
m.post('/sites/create',data={'name':'Ankara'})
for t in ('GizliProje','DigerProje'): m.post('/projects/create',data={'title':t})
gizli,diger=q(lambda db:[p.id for p in db.query(models.Project).order_by(models.Project.id)])
sid=q(lambda db:db.query(models.Site).first().id)
m.post(f'/project/{gizli}/sections/create',data={'title':'Lab'})
m.post(f'/project/{gizli}/sections/create',data={'title':'Klinik'})   # taşıma işleminin etkisi olsun diye ikinci bölüm
sec=q(lambda db:db.query(models.Section).first().id)
for n in ('crea','hb'):
    m.post(f'/project/{gizli}/sections/{sec}/variables/create',data={'label':n,'var_name':n,'var_type':'numeric','display_style':'radio','unit':'','min_val':'','max_val':''})
var=q(lambda db:db.query(models.Variable).first().id)
m.post(f'/project/{gizli}/cases/create',data={'case_code':'gizlivaka'})
m.post(f'/project/{gizli}/cases/create',data={'case_code':'gizlivaka2'})
case,locked=q(lambda db:[c.id for c in db.query(models.Case).order_by(models.Case.id)])
m.post(f'/project/{gizli}/cases/{locked}/toggle-lock')   # dışa aktarma yalnızca kilitli vakada çalışır
ok(q(lambda db:db.get(models.Case,locked).locks and not db.get(models.Case,case).locks),'biri açık biri kilitli iki vaka var')
def register(name,role):
    m.post('/invites/create',data={'project_id':diger,'site_id':sid,'email':'','role':role})
    tok=q(lambda db:db.query(models.InviteToken).order_by(models.InviteToken.id.desc()).first().token)
    c=client(); c.post('/register',data={'token':tok,'full_name':name,'email':name+'@x.com','phone':'','username':name,'password':'uzunsifre123','password2':'uzunsifre123','ack_no_identifiers':'1'})
    c=client(); c.post('/login',data={'username':name,'password':'uzunsifre123'}); return c
koord=register('koord','coordinator'); aras=register('aras','researcher')
ok(koord.get('/dashboard').status_code==200 and aras.get('/dashboard').status_code==200 and var and case and sec,'hazırlık tamam')

m.post(f'/project/{gizli}/visits/create',data={'name':'3. ay'}); m.post(f'/project/{gizli}/visits/create',data={'name':'6. ay'})
vis=q(lambda db:db.query(models.Visit).filter_by(project_id=gizli,name='3. ay').first().id); base=q(lambda db:db.query(models.Visit).filter_by(project_id=gizli).order_by(models.Visit.id).first().id)
m.post(f'/project/{gizli}/protocol/notes/create',data={'text':'gizlivaka notu'}); m.post(f'/project/{gizli}/protocol/files/create',files={'upload':('gizlivaka.pdf',b'%PDF-1.4 x','application/pdf')})
m.post('/invites/create',data={'project_id':gizli,'site_id':sid,'email':'bekleyen'})
ids={'note_id':1,'file_id':1,'invite_id':q(lambda db:db.query(models.InviteToken).filter_by(project_id=gizli).one().id),'project_id':gizli,'visit_id':vis,'section_id':sec,'var_id':var,'case_id':case,'site_id':sid,'user_id':q(lambda db:db.query(models.User).filter_by(username='aras').first().id),'slug':'baslarken','kind':'docx'}
# Her alanı dolduran ortak form: istek, eksik alan yüzünden değil yetki yüzünden reddedilmeli
form={'visit_id':str(base),'code':'sizma','cell':[f'{base}:{var}',f'{vis}:{var}'],'shown_visits':[str(vis)],'shown_vars':[str(var)],'title':'SIZMA','name':'SIZMA','label':'SIZMA','var_name':'sizma','var_type':'numeric','display_style':'radio','unit':'','min_val':'','max_val':'','direction':'down','case_code':'sizma',
      'summary':'SIZMA','inclusion':'','exclusion':'','section_id':str(sec),'role':'coordinator','project_id':str(gizli),'site_id':str(sid),'email':'s@x.com','case_ids':str(locked),'var_crea':'9','crea':'9',
      'full_name':'SIZMA','username':'sizma','phone':'','user_id':str(ids['user_id']),'note_id':'1','text':'SIZMA','allow':'1','visit_ids':str(base),'current_password':'x','new_password':'x','confirm_password':'x'}
routes=[(r.path,meth) for r in main.app.routes if isinstance(r,APIRoute) for meth in r.methods if meth!='HEAD']
def call(c,path,meth):
    url=path.format(**ids)
    return c.get(url,params={'variables':str(var),'var':str(var)}) if meth=='GET' else c.request(meth,url,data={**form,'direction':'right' if '/sections/' in path else 'down'})
PUBLIC={'/','/login','/register','/reset','/logout','/tur'}   # /tur: DEMO_MODE açıkken herkese açık (bkz. scenario_demo.py)
before=snapshot()
leaks=[]; n422=[]
for path,meth in routes:
    if path in PUBLIC: continue
    r=call(client(),path,meth)
    if r.status_code==422: n422.append((meth,path))
    if r.status_code not in (303,401,403,404,422): leaks.append((meth,path,r.status_code))
ok(not leaks,f'giriş yapmadan {len(routes)} adresin hiçbiri açılmıyor {leaks}')
ok(not n422,f'tarama formu tüm adreslerde geçerli (yetki kontrolüne ulaşılıyor) {n422}')
ok(snapshot()==before,'giriş yapmadan hiçbir veri değişmiyor')
proj=[(p,mt) for p,mt in routes if '{project_id}' in p or p.startswith('/invites/')]   # davet, projeyi formdan alır
ok(len(proj)>=20,f'proje kapsamlı {len(proj)} adres tarandı')
for who,c in (('yetkisiz koordinatör',koord),('yetkisiz araştırmacı',aras)):
    leaks=[]
    for path,meth in proj:
        r=call(c,path,meth)
        if r.status_code not in (303,401,403,404) or 'GizliProje' in r.text or 'gizlivaka' in r.text: leaks.append((meth,path,r.status_code))
    ok(not leaks,f'{who}: başka projenin hiçbir adresi açılmıyor {leaks}')
    after=snapshot(); ok(after==before,f'{who}: başka projede hiçbir veri değişmiyor {[k for k in after if after[k]!=before[k]]}')
# projenin ÜYESİ olan araştırmacı yalnızca aşağıdaki adresleri kullanabilir; yeni eklenen her adres varsayılan olarak yönetim sayılır
MEMBER={'/project/{project_id}','/project/{project_id}/protocol','/project/{project_id}/protocol/files/{file_id}','/project/{project_id}/protocol/read','/project/{project_id}/cases','/project/{project_id}/cases/create','/project/{project_id}/cases/{case_id}',
        '/project/{project_id}/cases/{case_id}/save'}   # analiz: ayrıca izin ister (scenario_analysis.py)
with database.SessionLocal() as db: db.add(models.ProjectMember(project_id=gizli,user_id=ids['user_id'])); db.commit()
ok(aras.get(f'/project/{gizli}/cases').status_code==200,'üye araştırmacı çalışmaya girer'); before=snapshot(); leaks=[]
for path,meth in proj:
    if path not in MEMBER:
        r=call(aras,path,meth)
        if r.status_code!=303 or r.headers['location']!='/dashboard': leaks.append((meth,path,r.status_code))
ok(not leaks,f'üye araştırmacı yönetim adreslerinin hiçbirine giremez {leaks}'); ok(snapshot()==before,'üye araştırmacı yönetim adresleriyle veri değiştiremez')
r=call(m,'/project/{project_id}/export','POST'); ok(r.status_code==200 and 'zip' in r.headers.get('content-type',''),'aynı dışa aktarma isteği yetkili kişide dosya veriyor (kontrol)')
# kontrol: aynı tarama yetkili kişide gerçekten etki ediyor (test boşa çalışmıyor)
r=call(m,'/project/{project_id}/sections/create','POST'); ok(snapshot()!=before,'aynı istek yetkili kişide veri değiştiriyor (kontrol)')
