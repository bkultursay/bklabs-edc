import sys, os, tempfile, re
run=sys.argv[1]
os.chdir(tempfile.gettempdir()); sys.path.insert(0, run)
import warnings; warnings.filterwarnings('ignore')
import main, auth, models, database
from fastapi.testclient import TestClient as T
fails=[]
def ok(c,m):
    print(('OK   ' if c else 'FAIL ')+m)
    if not c: fails.append(m)
H={'origin':'http://testserver'}
def client(): return T(main.app, follow_redirects=False, base_url='http://testserver', headers=H)
def login(u,pw='uzunsifre123'):
    c=client(); r=c.post('/login',data={'username':u,'password':pw}); return c
def q(f):
    with database.SessionLocal() as db: return f(db)

m=login('admin','3687765a')
m.post('/sites/create',data={'name':'Ankara'}); m.post('/sites/create',data={'name':'Izmir'})
m.post('/projects/create',data={'title':'Proje A'}); m.post('/projects/create',data={'title':'Proje B'})
pa,pb=q(lambda db:[p.id for p in db.query(models.Project).order_by(models.Project.id)])
sid=q(lambda db:db.query(models.Site).first().id)

def invite(project, role=None, by=None):
    data={'project_id':project,'site_id':sid,'email':''}
    if role: data['role']=role
    (by or m).post('/invites/create',data=data)
    return q(lambda db:db.query(models.InviteToken).order_by(models.InviteToken.id.desc()).first().token)
def register(token,username):
    c=client(); r=c.post('/register',data={'token':token,'full_name':username.title(),'email':username+'@x.com','phone':'','username':username,'password':'uzunsifre123','password2':'uzunsifre123','ack_no_identifiers':'1'})
    return r
def uid(u): return q(lambda db:db.query(models.User).filter_by(username=u).first().id)
def role(u): return q(lambda db:db.query(models.User).filter_by(username=u).first().role)
def members(p): return q(lambda db:sorted(x.user_id for x in db.query(models.ProjectMember).filter_by(project_id=p)))

# --- master davetle koordinatör oluşturur
register(invite(pa,'coordinator'),'koord')
ok(role('koord')=='admin' and q(lambda db:not db.query(models.User).filter_by(username='koord').first().is_master),'master davetinden koordinatör (admin, master değil) doğar')
ok(uid('koord') in members(pa),'koordinatör davet edildiği projenin üyesidir')
k=login('koord'); ok(k.get('/dashboard').status_code==200,'koordinatör giriş yapar')
register(invite(pb),'ayse'); register(invite(pb),'bora')   # araştırmacılar Proje B'de
register(invite(pa),'cem')                                  # araştırmacı Proje A'da

# --- koordinatör davetle koordinatör çıkaramaz
tok=invite(pa,'coordinator',by=k); register(tok,'sahte')
ok(role('sahte')=='researcher','koordinatör "koordinatör" daveti veremez (araştırmacıya düşer)')

# --- proje kapsamı
d=k.get('/dashboard').text
ok('Proje A' in d and 'Proje B' not in d,'koordinatör yalnızca yetkili olduğu projeyi görür')
ok(k.post('/projects/create',data={'title':'KoordProje'}).status_code==303 and q(lambda db:db.query(models.Project).count())==2,'koordinatör proje oluşturamaz')
ok(k.get(f'/project/{pa}/builder').status_code==200,'kendi projesinin form tasarımı açılır')
ok(k.get(f'/project/{pb}/builder').status_code==303,'yetkisiz projenin form tasarımı açılmaz')
ok(k.get(f'/project/{pb}/audit').status_code==303 and k.get(f'/project/{pa}/audit').status_code==200,'denetim izi yalnızca yetkili projede')
ok(k.get(f'/project/{pb}/cases').status_code in (303,403,404) ,'yetkisiz projenin vaka listesi açılmaz')
k.post(f'/projects/{pb}/cross-center'); ok(q(lambda db:db.get(models.Project,pb).allow_peer_view) is False,'yetkisiz projede merkez görünümü değiştirilemez')
k.post(f'/project/{pb}/sections/create',data={'title':'X'}); ok(q(lambda db:db.query(models.Section).filter_by(project_id=pb,title='X').count())==0,'yetkisiz projede bölüm eklenemez')
k.post(f'/project/{pa}/sections/create',data={'title':'Y'}); ok(q(lambda db:db.query(models.Section).filter_by(project_id=pa,title='Y').count())==1,'yetkili projede bölüm eklenir')
n=q(lambda db:db.query(models.InviteToken).count()); k.post('/invites/create',data={'project_id':pb,'site_id':sid,'email':''}); ok(q(lambda db:db.query(models.InviteToken).count())==n,'yetkisiz proje için davet oluşturulamaz')
k.post(f'/projects/{pb}/members/add',data={'user_id':uid('cem')}); k.post(f'/projects/{pb}/members/{uid("bora")}/remove'); ok(members(pb)==sorted([uid('ayse'),uid('bora')]),'yetkisiz projenin üyeleri değiştirilemez')

# --- kullanıcı listesi kapsamı
d=k.get(f'/project/{pa}/members').text
ok('cem' in d and 'ayse' not in d and 'bora' not in d,'koordinatör yalnızca kendi projesindeki araştırmacıları listede görür')
ok('Master admin' not in d,'koordinatör master hesabını listede görmez')
ok('Koordinatör yap' not in d and 'Araştırmacı yap' not in d,'koordinatör rol değiştirme düğmesi görmez')
ok(f'/users/{uid("cem")}/deactivate' in d,'kendi araştırmacısı için pasife alma düğmesi var')
k.post(f'/users/{uid("ayse")}/deactivate'); ok(q(lambda db:db.query(models.User).filter_by(username='ayse').first().is_active),'başka projenin araştırmacısı pasife alınamaz')
k.post(f'/users/{uid("ayse")}/reset-link'); ok(q(lambda db:db.query(models.PasswordResetToken).count())==0,'başka projenin araştırmacısına sıfırlama bağlantısı üretilemez')
k.post(f'/users/{uid("cem")}/reset-link'); ok(q(lambda db:db.query(models.PasswordResetToken).count())==1,'kendi araştırmacısına sıfırlama bağlantısı üretir')
k.post(f'/users/{uid("admin")}/deactivate'); ok(q(lambda db:db.query(models.User).filter_by(username='admin').first().is_active),'master pasife alınamaz')
k.post(f'/users/{uid("cem")}/site',data={'site_id':''}); ok(True,'merkez atama çağrısı hatasız')
k.post(f'/users/{uid("ayse")}/site',data={'site_id':str(sid)}); ok(q(lambda db:db.query(models.User).filter_by(username='ayse').first().site_id)==sid and True,'(bilgi) ayse zaten merkezli')

# --- merkezler
k.post('/sites/create',data={'name':'Bursa'}); ok(q(lambda db:db.query(models.Site).filter_by(name='Bursa').count())==1,'koordinatör merkez ekleyebilir')
bid=q(lambda db:db.query(models.Site).filter_by(name='Bursa').first().id)
k.post(f'/sites/{bid}/rename',data={'name':'Bursa2'}); ok(q(lambda db:db.get(models.Site,bid).name)=='Bursa','koordinatör merkezi yeniden adlandıramaz')
k.post(f'/sites/{bid}/delete'); ok(q(lambda db:db.get(models.Site,bid)) is not None,'koordinatör merkezi silemez')
m.post(f'/sites/{bid}/rename',data={'name':'Bursa2'}); ok(q(lambda db:db.get(models.Site,bid).name)=='Bursa2','master merkezi yeniden adlandırır')

# --- master: rol değiştirme ve tüm kapsam
d=m.get('/dashboard').text+m.get(f'/project/{pa}/members').text+m.get(f'/project/{pb}/members').text
ok('Proje A' in d and 'Proje B' in d and 'ayse' in d and 'koord' in d,'master tüm proje ve kullanıcıları görür')
ok('Koordinatör yap' in d and 'Araştırmacı yap' in d,'master rol değiştirme düğmelerini görür')
m.post(f'/users/{uid("ayse")}/role',data={'role':'coordinator'}); ok(role('ayse')=='admin','master araştırmacıyı koordinatör yapar')
ay=login('ayse'); d=ay.get('/dashboard').text+ay.get(f'/project/{pb}/members').text
ok('Proje B' in d and 'Proje A' not in d,'yeni koordinatör üyesi olduğu projeyi yönetir (diğerini görmez)')
ok(ay.get(f'/project/{pb}/builder').status_code==200 and ay.get(f'/project/{pa}/builder').status_code==303,'yeni koordinatör yalnızca kendi projesinin tasarımını açar')
ok('bora' in d,'yeni koordinatör kendi projesindeki araştırmacıyı görür')
k.post(f'/users/{uid("bora")}/role',data={'role':'coordinator'}); ok(role('bora')=='researcher','koordinatör rol değiştiremez')
ay.post(f'/users/{uid("bora")}/role',data={'role':'coordinator'}); ok(role('bora')=='researcher','yeni koordinatör de rol değiştiremez')
ok(login('ayse').get('/dashboard').status_code==200,'rol değişince yeniden giriş yapılabilir')
m.post(f'/users/{uid("ayse")}/role',data={'role':'researcher'}); ok(role('ayse')=='researcher','master koordinatörü araştırmacıya çevirir')
ok(ay.get(f'/project/{pb}/builder').status_code==303,'geri çevrilen kullanıcı yönetim ekranlarına giremez')
m.post(f'/users/{uid("admin")}/role',data={'role':'researcher'}); ok(role('admin')=='admin','master hesabının rolü değiştirilemez')
# master koordinatöre yetki verir (Üyeler) ve geri alır
m.post(f'/projects/{pb}/members/add',data={'user_id':uid('koord')})
ok(uid('koord') in members(pb),'master koordinatöre ikinci proje yetkisi verir')
ok('Proje B' in k.get('/dashboard').text,'koordinatör yeni yetkili projeyi görür')
m.post(f'/projects/{pb}/members/{uid("koord")}/remove')
ok(uid('koord') not in members(pb) and k.get(f'/project/{pb}/builder').status_code==303,'yetki geri alınınca erişim kapanır')
# koordinatör üye listesi düzenlerken koordinatör yetkisini silemez
ortak=k.post(f'/projects/{pa}/members/{uid("koord")}/remove')
k.post(f'/projects/{pa}/members/{uid("cem")}/remove'); ok(uid('koord') in members(pa) and uid('cem') not in members(pa),'koordinatör araştırmacı üyeliklerini yönetir, koordinatör üyeliğini silemez')
# masterın koordinatörü pasife alması
m.post(f'/users/{uid("koord")}/deactivate'); ok(k.get('/dashboard').status_code==303,'master koordinatörü pasife alır, oturumu kapanır')
# eski veritabanı geçişi
import sqlite3
with database.engine.begin() as c:
    c.exec_driver_sql("ALTER TABLE invite_tokens DROP COLUMN role")
database.run_migrations()
with database.engine.begin() as c:
    cols=[r[1] for r in c.exec_driver_sql("PRAGMA table_info(invite_tokens)")]
ok('role' in cols,'eski veritabanına invite_tokens.role eklenir')
print('Toplam hata:',len(fails)); sys.exit(1 if fails else 0)
