"""Özet sayfası, giriş sonrası yönlendirme, tek sayfada bütün bölümler ve değişen alanların kaydı."""
import sys, os, tempfile, re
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
ok(m.get('/').headers['location']=='/dashboard','çalışması olmayan kişi çalışma listesine gider')
m.post('/projects/create',data={'title':'Bir'}); P='/project/1'
ok(m.get('/').headers['location']==P,'tek çalışma: doğrudan özet açılır')
t=m.get(P).text; ok('Formu tasarla' in t and 'data-tour="new-case"' not in t,'formu boş çalışmada özet forma yönlendirir')
m.post(P+'/sections/create',data={'title':'Demografi'}); m.post(P+'/sections/create',data={'title':'Lab'})
def var(sec,name,typ='numeric',**k): m.post(f'{P}/sections/{sec}/variables/create',data=dict(label=name,var_name=name,var_type=typ,**k)); return q(lambda db:db.query(models.Variable).filter_by(var_name=name).one().id)
yas=var(1,'yas'); az=var(1,'az','single_choice',choice_codes=[0,1,2,3],choice_labels=list('ABCD')); cok=var(1,'cok','single_choice',choice_codes=[0,1,2,3,4],choice_labels=list('ABCDE'))
crea=var(2,'crea',min_val='0',max_val='10'); tarih=var(2,'tarih','date')
ok('Henüz vaka yok' in m.get(P).text,'vakasız özet')
r=m.post(P+'/cases/create',data={'case_code':'v 1'}); C=r.headers['location']; m.post(P+'/cases/create',data={'case_code':'v 2'})
r=m.post(P+'/cases/create',data={'case_code':'v 1'}); t=m.get(r.headers['location']).text; ok('zaten kullanılıyor' in t and 'class="ui-box" hidden' not in t,'aynı kod: kutu açık kalır, nedeni yazar')

# --- form
t=flat(m.get(C+'?section_id=2')); ok(all(f'data-field="{i}"' in t for i in (yas,az,cok,crea,tarih)) and re.search(r'id="panel-1"[^>]*hidden',t) and not re.search(r'id="panel-2"[^>]*hidden',t),'bütün bölümler aynı sayfada, istenen sekme açık')
ok(t.count('type="radio"')==4 and t.count('<select')==1,'4 seçeneğe kadar yan yana düğme, 5 ve üstü açılır liste')
ok('Sonraki vaka: v-2' in t and 'Önceki vaka' not in t and 'Sonraki vaka' not in m.get(P+'/cases/2').text,'önceki ve sonraki vaka')
def val(v,case=1): return q(lambda db:(lambda r:(r.value,r.is_missing) if r else None)(db.query(models.CaseValue).filter_by(case_id=case,variable_id=v).first()))
def save(fields,**k): return m.post(C+'/save',data={'section_id':'2','fields':','.join(map(str,fields)),**k})
r=save([yas,crea],**{f'var_{yas}':'61,5',f'var_{crea}':'1.2',f'var_{az}':'2'}); ok(r.status_code==303 and 'section_id=2' in r.headers['location'] and val(yas)==('61.5',False) and val(crea)==('1.2',False) and val(az) is None,'tek kayıtta iki bölüm; listede olmayan alan yazılmaz; virgüllü sayı')
save([az],**{f'var_{az}':'2'}); ok(val(yas)==('61.5',False) and val(az)==('2',False),'gönderilmeyen alanın kayıtlı değeri korunur (aynı anda giriş)')
n=q(lambda db:db.query(models.AuditLog).count()); r=save([]); ok(r.status_code==303 and q(lambda db:db.query(models.AuditLog).count())==n,'boş liste hiçbir şeyi değiştirmez')
save(['x','999',''],var_999='1'); ok(q(lambda db:db.query(models.CaseValue).count())==3,'tanınmayan alan kimlikleri yok sayılır')
r=save([yas,crea],**{f'var_{yas}':'70',f'var_{crea}':'55'}); t=flat(r); ok(r.status_code==422 and val(yas)==('61.5',False) and re.search(rf'data-field="{yas}"[^>]*data-saved="61.5"',t) and re.search(rf'name="var_{yas}" value="70"',t),'hata: hiçbiri yazılmaz; ekranda yeni değer, sayaçta kayıtlı değer durur')
r=save([crea],**{f'var_{crea}':'55',f'ack_{crea}':'1'}); ok(val(crea)==('55',False),'onaylanan aralık dışı değer kaydedilir')
save([crea],**{f'na_{crea}':'1'}); ok(val(crea)==(None,True),'"Veri yok" işareti')

# --- kilit
def locks(): return q(lambda db:db.query(models.VisitLock).count())
def lock(want,**k): return m.post(C+'/toggle-lock',data={'want':want,**k})
lock('unlock'); ok(locks()==0,'açık kayıtta "Kilidi aç" etkisiz'); r=lock('lock',back='overview'); ok(locks()==1 and r.headers['location']==P,'özetten kilitlenince özete dönülür')
lock('lock'); ok(locks()==1,'başkası önce kilitlediyse "Kilitle" kilidi açmaz')
r=save([yas],**{f'var_{yas}':'80'}); ok(r.status_code==422 and 'kaydedilmedi' in r.text and val(yas)==('61.5',False),'form açıkken kilitlenen kayıtta kişi uyarılır, veri değişmez')
t=flat(m.get(C)); ok('name="var_' not in t and '61.5' in t and '>C<' in t and '>Veri yok<' in t and 'id="save"' not in t,'kilitli kayıt düz metin: sayı, seçenek adı, "Veri yok"')
t=flat(m.get(P)); ok('Sizi bekleyen 1 vaka' in t and 'girilmedi' in t,'özet: başlanmamış vaka bekliyor')

# --- araştırmacı
def add(db):
    s=models.Site(name='Ankara'); s2=models.Site(name='Bursa'); db.add_all([s,s2]); db.flush()
    u=models.User(username='ar',email='a@x.tr',password_hash=auth.hash_password('Deneme1234'),full_name='Araş Tırmacı',role='researcher',site_id=s.id); db.add(u); db.flush(); db.add(models.ProjectMember(project_id=1,user_id=u.id))
    c=db.get(models.Case,2); c.site_id=s.id; db.get(models.Case,1).site_id=s2.id
    for v in (yas,az,cok,crea,tarih): db.add(models.CaseValue(case_id=2,visit_id=1,variable_id=v,is_missing=True))
    db.commit()
q(add); a=client(); r=a.post('/login',data={'username':'ar','password':'Deneme1234'}); ok(r.headers['location']==P,'araştırmacı girişte doğrudan çalışmasına gider')
t=flat(a.get(P)); ok('Bekleyen vaka yok' in t and 'Kilitle<' not in t and 'Bursa' not in t,'araştırmacıya kilitleme işi ve başka merkez gösterilmez')
ok('Sizi bekleyen 1 vaka' in m.get(P).text and '>Kilitle<' in m.get(P).text,'aynı vaka yöneticide kilit bekler')
nav=t.split('</aside>')[0]; ok('Kurulum' not in nav and '/audit' not in nav and '/builder' not in nav and '/protocol' in nav,'araştırmacı menüsünde kurulum yok')
m.post('/projects/1/cross-center'); t=flat(a.get(P+'/cases/1')); ok('yalnızca okuyabilirsiniz' in t or 'kilitli' in t,'başka merkezin vakası salt okunur'); lock('unlock')
t=flat(a.get(P+'/cases/1')); ok('yalnızca okuyabilirsiniz' in t and 'name="var_' not in t,'başka merkezin açık vakasında da giriş alanı yok'); a.post(C+'/save',data={'fields':str(yas),f'var_{yas}':'1'}); ok(val(yas)==('61.5',False),'başka merkezin vakası değiştirilemez')
ok('Sizi bekleyen' not in a.get(P).text,'düzenleyemediği vaka araştırmacının bekleyenlerinde sayılmaz')
m.post('/projects/create',data={'title':'İki'}); ok(m.get('/').headers['location']=='/dashboard' and 'href="/project/2"' in m.get(P).text,'birden çok çalışma: liste ve menüde geçiş')
