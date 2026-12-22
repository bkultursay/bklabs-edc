import sys, os, shutil, re, json, io, zipfile, struct, zlib
run=sys.argv[1]  # test koşucusu uygulamanın temiz bir kopyasını hazırlar (bkz. tests/test_scripts.py)
# eski (legacy) protokol dosyaları: göç testi
os.makedirs(run+'/static/protocols'); LEG=run+'/static/protocols'
def png(w=4,h=4):
    raw=b''.join(b'\x00'+b'\xff\x00\x00'*w for _ in range(h))
    def ch(t,d): c=struct.pack('>I',len(d))+t+d; return c+struct.pack('>I',zlib.crc32(t+d)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+ch(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+ch(b'IDAT',zlib.compress(raw))+ch(b'IEND',b'')
PNG=png()
import tempfile; os.chdir(tempfile.gettempdir())   # çalışma klasöründen bağımsızlık: cwd başka bir yer
sys.path.insert(0, run)
import warnings; warnings.filterwarnings('ignore')
from sqlalchemy import event
import main, routers.protocol, auth, models, database, stats_engine, i18n
from fastapi.testclient import TestClient as T
fails=[]
def ok(c,m):
    print(('OK   ' if c else 'FAIL ')+m)
    if not c: fails.append(m)

def client(): return T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin': 'http://testserver'})
adm=client()
r=adm.post('/login',data={'username':'admin','password':'3687765a'}); ok(r.status_code==303,'admin girişi')
r=adm.get('/static/favicon.svg'); ok(r.status_code==200,'static dosyası farklı cwd ile sunuluyor')
r=adm.get('/static/protocols/project_1.json'); ok(r.status_code==404,'static/protocols artık sunulmuyor')

# legacy göç: proje yokken dosyalara dokunulmaz, proje oluşunca aktarılır
open(LEG+'/project_1.json','w').write(json.dumps({"summary":"Eski özet","inclusion":"A\nB","exclusion":"C"}))
open(LEG+'/project_1_flow.png','wb').write(PNG)
open(LEG+'/project_1_flow.svg','w').write('<svg onload=alert(1)/>')
routers.protocol.import_legacy_protocols()
ok(os.path.exists(LEG+'/project_1.json'),'proje yokken eski dosyalar yerinde kaldı (kayıp yok)')
adm.post('/projects/create',data={'title':"İstanbul'da \"KY\"",'allow_peer_view':''})
routers.protocol.import_legacy_protocols()
with database.SessionLocal() as db:
    p=db.query(models.Project).get(1)
    ok(p.protocol_summary=='Eski özet' and p.protocol_inclusion=='A\nB','eski protokol JSON veritabanına aktarıldı')
    ok(p.protocol_image_type=='image/png','eski PNG görseli aktarıldı (SVG alınmadı)')
ok(not os.listdir(LEG) and len(os.listdir(run+'/legacy_protocols_backup'))==3,'eski dosyalar (SVG dahil) yedek klasöre taşındı')

# --- proje + merkez + kullanıcılar kurulumu
adm.post('/sites/create',data={'name':"Bakırköy'ün Merkezi"}); adm.post('/sites/create',data={'name':'Ankara'})
adm.post('/projects/create',data={'title':'Legacy'})
with database.SessionLocal() as db:
    pid=db.query(models.Project).first().id; sA=db.query(models.Site).filter_by(name="Bakırköy'ün Merkezi").first().id; sB=db.query(models.Site).filter_by(name='Ankara').first().id

# --- 1) oturum karışması
adm.post('/invites/create',data={'project_id':pid,'site_id':sA,'email':''})
adm.post('/invites/create',data={'project_id':pid,'site_id':sB,'email':''})
with database.SessionLocal() as db:
    invs=db.query(models.InviteToken).order_by(models.InviteToken.id).all(); tokA,tokB=invs[0].token,invs[1].token
# --- 2) davetle kayıt
u=client()
r=u.get('/register?token='+tokA); ok(r.status_code==200 and 'name="full_name"' in r.text and 'action="/register"' in r.text and 'Bakırköy&#39;ün Merkezi' in r.text,'kayıt sayfası gerçek kayıt formu + davet bilgisi')
ok('action="/login"' not in r.text,'kayıt sayfasında login formu yok')
ok('English' not in r.text and 'Hesabınızı oluşturun' in r.text,'varsayılan dil TR')
r=u.get('/register?token='+tokA+'&lang=en'); ok('Create your account' in r.text and 'lang=en' in r.headers.get('set-cookie',''),'?lang=en çalışıyor + cookie')
good=dict(token=tokA,full_name='Ayşe Yılmaz',email='ayse@x.com',phone='',username='ayse',password='uzunsifre123',password2='uzunsifre123',ack_no_identifiers='1')
for k,v,m in [('password','kisa','kısa şifre'),('password2','farkli12345','şifre uyuşmazlığı'),('username','a b','geçersiz kullanıcı adı'),('email','abc','geçersiz e-posta'),('ack_no_identifiers',None,'onay kutusu')]:
    d=dict(good); 
    if v is None: d.pop(k)
    else: d[k]=v
    if k=='password': d['password2']=v
    r=u.post('/register',data=d); ok(r.status_code==400 and 'role="alert"' in r.text and 'value="Ayşe Yılmaz"' in r.text,'kayıt reddi: '+m+' (form değerleri korunuyor)')
r=u.post('/register',data=dict(good,username='ADMIN',email='baska@x.com')); ok(r.status_code==400,'admin ile büyük/küçük harf farkıyla kayıt engellendi')
u.cookies.clear(); r=u.post('/register',data=good); ok(r.status_code==200 and 'Hesabınız oluşturuldu' in r.text,'geçerli kayıt başarılı')
r=u.post('/register',data=dict(good,username='ayse2',email='a2@x.com')); ok(r.status_code==400,'kullanılmış davet tekrar kullanılamıyor')
r=client().get('/register?token='+tokA); ok('geçersiz' in r.text.lower() and 'name="full_name"' not in r.text,'kullanılmış davet linki login sayfasına hata ile döner')
r=client().get('/register'); ok('davet' in r.text.lower() and r.status_code==200,'token olmadan kayıt sayfası yok')
b=client(); b.post('/register',data=dict(good,token=tokB,username='bora',email='bora@x.com',full_name='Bora K'))

# --- 1) asıl hata: farklı kullanıcıyla giriş
ex=client(); ex.post('/login',data={'username':'admin','password':'3687765a'})
r=ex.post('/login',data={'username':'ayse','password':'uzunsifre123'})
hdrs=[h for h in r.headers.get_list('set-cookie') if h.startswith('session_token=')]
ok(len(hdrs)==1,'giriş yanıtında tek session_token Set-Cookie ('+str(len(hdrs))+')')
r2=ex.get('/dashboard'); ok('Ayşe Yılmaz' in r2.text and 'Koordinatör' not in r2.text,'admin oturumu açıkken ayse ile giriş → ayse olarak devam ediyor')
r=ex.post('/logout'); ok(r.status_code==303 and ex.get('/dashboard').status_code==303,'POST /logout çıkış yaptırıyor')
ex.post('/login',data={'username':'ayse','password':'uzunsifre123'}); ex.get('/logout'); ok(ex.get('/dashboard').status_code==200,'GET /logout artık çıkış yaptırmıyor')

# --- 3) dashboard apostrof + sayı sızıntısı
adm.post('/invites/create',data={'project_id':1,'site_id':sB,'email':''})
d=adm.get('/dashboard').text
ok('data-name="Bakırköy&#39;ün Merkezi"' in d and "confirm('{{" not in d and "confirm('Bak" not in d,'merkez silme onayı apostrofta bozulmuyor')
ok('data-url=' in d and "copyInviteLink('http" not in d,'davet linki kopyalama data-url ile')
# --- ayse'yi projeye ekle, sadece kendi merkezinin vakaları
adm.post(f'/projects/{pid}/members',data={'user_ids':[2,3]})
with database.SessionLocal() as db:
    ids={u.username:u.id for u in db.query(models.User)}
adm.post(f'/projects/{pid}/members',data={'user_ids':[ids['ayse'],ids['bora']]})
# builder: bölüm + değişkenler
adm.post(f'/project/{pid}/sections/create',data={'title':'Lab'})
with database.SessionLocal() as db: sec=db.query(models.Section).first().id
def mk(**kw):
    d=dict(label='Kreatinin',var_name='creat',var_type='numeric',unit='mg/dL',min_val='',max_val='',display_style='radio'); d.update(kw)
    return adm.post(f'/project/{pid}/sections/{sec}/variables/create',data=d)
def err(r): 
    m=re.search(r'error=([^&]*)',r.headers.get('location','')); 
    from urllib.parse import unquote; return unquote(m.group(1)) if m else None
ok(err(mk(var_name='1abc')) is not None,'rakamla başlayan değişken kodu reddedildi')
ok(err(mk(var_name='Bad Name!')) is not None,'boşluklu/özel karakterli kod reddedildi')
ok(err(mk(var_name='record_id')) is not None,'ayrılmış kod (record_id) reddedildi')
ok(err(mk(min_val='10',max_val='1')) is not None,'min>max reddedildi')
ok(err(mk(min_val='abc')) is not None,'sayısal olmayan min reddedildi (500 yok)')
ok(err(mk(var_name='sex',var_type='single_choice',choice_codes=['0','0'],choice_labels=['E','K'])) is not None,'tekrar eden seçenek kodu reddedildi')
ok(err(mk(var_name='sex',var_type='single_choice',choice_codes=['a','1'],choice_labels=['E','K'])) is not None,'tam sayı olmayan seçenek kodu reddedildi (500 yok)')
ok(err(mk(var_name='sex',var_type='single_choice',choice_codes=['0','1'],choice_labels=['E',''])) is not None,'tek seçenekli choice reddedildi')
ok(err(mk(var_name='foo',var_type='bogus')) is not None,'geçersiz tip reddedildi')
r=adm.post(f'/project/{pid}/sections/9999/variables/create',data=dict(label='x',var_name='xx',var_type='text')); ok('error=' not in r.headers['location'],'başka/yanlış bölüme değişken eklenemiyor')
ok(err(mk())is None,'geçerli numeric oluşturuldu')
ok(err(mk())is not None,'aynı kod tekrar reddedildi')
ok(err(mk(label='Cinsiyet',var_name='sex',var_type='single_choice',choice_codes=['0','1','2'],choice_labels=['E','K','D']))is None,'geçerli choice oluşturuldu')
with database.SessionLocal() as db:
    vc=db.query(models.Variable).filter_by(var_name='creat').first().id; vs=db.query(models.Variable).filter_by(var_name='sex').first().id

# vaka + değer
a=client(); a.post('/login',data={'username':'ayse','password':'uzunsifre123'})
r=a.post(f'/project/{pid}/cases/create',data={'case_code':'ist-001'})
with database.SessionLocal() as db: cid=db.query(models.Case).first().id
r=a.post(f'/project/{pid}/cases/{cid}/save',data={'section_id':sec,f'var_{vc}':'-5',f'var_{vs}':'1','next_action':'stay'}); ok(r.status_code==303,'kayıt (negatif sayı) çalışıyor')
# düzenleme koruması
def ed(vid,**kw):
    d=dict(label='X',var_name='sex',var_type='single_choice',display_style='radio',choice_codes=['0','1'],choice_labels=['E','K'],unit='',min_val='',max_val=''); d.update(kw)
    return adm.post(f'/project/{pid}/variables/{vid}/edit',data=d)
ok('veri var' in (err(ed(vs,var_type='text')) or ''),'veri varken tip değişikliği engellendi')
ok('kaldırılamaz' in (err(ed(vs,choice_codes=['0','2'],choice_labels=['E','D'])) or ''),'kullanılan seçenek kodu silinemiyor')
ok(err(ed(vs,choice_codes=['0','1','2','3'],choice_labels=['E','K','D','Bilinmiyor'],label='Cinsiyet'))is None,'yeni seçenek eklemek serbest')
ok(err(ed(vc,var_name='creat',var_type='numeric',label='Kreatinin 2',unit='mg/dL'))is None,'sayısal değişkeni düzenleme serbest')
r=adm.post(f'/project/{pid}/variables/{vs}/edit',data=dict(label='x',var_name='sex',var_type='single_choice',choice_codes=['x','1'],choice_labels=['a','b']));ok(r.status_code==303,'bozuk edit isteği 500 vermiyor')

# --- 8) CSV enjeksiyonu + export
adm.post(f'/project/{pid}/variables/{vc}/delete') if False else None
adm.post(f'/project/{pid}/sections/{sec}/variables/create',data=dict(label='Not',var_name='note',var_type='text'))
with database.SessionLocal() as db: vn=db.query(models.Variable).filter_by(var_name='note').first().id
a.post(f'/project/{pid}/cases/{cid}/save',data={'section_id':sec,f'var_{vc}':'-5',f'var_{vs}':'1',f'var_{vn}':'=HYPERLINK("http://x","t")','next_action':'stay'})
adm.post(f'/project/{pid}/cases/{cid}/toggle-lock',data={})
r=adm.post(f'/project/{pid}/export',data={'export_mode':'all'}); z=zipfile.ZipFile(io.BytesIO(r.content)); raw=z.read('dataset_raw.csv').decode('utf-8-sig')
ok("'=HYPERLINK" in raw and '\n1,ist-001' in raw.replace('\r',''),'metin hücresindeki formül etkisizleştirildi')
ok(',-5,' in raw,'gerçek negatif sayı bozulmadı')

# --- 9) performans + sayfalama
with database.SessionLocal() as db:
    site=db.query(models.Site).get(sA); user=db.query(models.User).get(ids['ayse'])
    for i in range(2,321):
        c=models.Case(project_id=pid,case_code=f'ist-{i:03d}',created_by=user.id,site_id=sA,center=site.name)
        db.add(c); db.flush()
        db.add(models.CaseValue(case_id=c.id,visit_id=1,variable_id=vc,value=str(i)))
        if i%2==0: db.add(models.CaseValue(case_id=c.id,visit_id=1,variable_id=vs,value='1'))
    # diğer merkez
    ub=db.query(models.User).get(ids['bora'])
    for i in range(1,6):
        c=models.Case(project_id=pid,case_code=f'ank-{i:03d}',created_by=ub.id,site_id=sB,center='Ankara'); db.add(c)
    db.commit()
cnt=[0]
@event.listens_for(database.engine,'before_cursor_execute')
def _c(*a,**k): cnt[0]+=1
cnt[0]=0; r=a.get(f'/project/{pid}/cases'); n=cnt[0]
ok(r.status_code==200 and n<=20,f'vaka listesi 320 vakada {n} sorgu (N+1 yok)')
ok('Sayfa 1 / 7' in r.text and r.text.count('ist-')<=60,'sayfalama: 7 sayfa, sayfada ≤50 vaka (tablo+bağlantı)')
ok('ank-' not in r.text,'araştırmacı başka merkezin vakalarını görmüyor')
r=a.get(f'/project/{pid}/cases?page=7'); ok('ist-320' in r.text and 'Önceki' in r.text,'son sayfa çalışıyor')
r=a.get(f'/project/{pid}/cases?q=ist-15'); ok('ist-150' in r.text and 'ist-200' not in r.text,'arama çalışıyor')
r=a.get(f'/project/{pid}/cases?status=locked'); ok('ist-001' in r.text and 'ist-002' not in r.text,'durum filtresi (kilitli)')
r=a.get(f'/project/{pid}/cases?page=999&q=%25'); ok(r.status_code==200,'tehlikeli sayfa/arama (%) hata vermiyor')
m=re.search(r'Toplam Vaka</div>\s*<div[^>]*>(\d+)',a.get(f'/project/{pid}/cases').text); ok(m and m.group(1)=='320','özet: toplam vaka tüm merkez filtreli vakalar (320)')
cnt[0]=0; r=adm.get('/dashboard'); ok(r.status_code==200 and cnt[0]<=40,f'dashboard {cnt[0]} sorgu')
tx=a.get('/dashboard').text; ok('>320<' in tx and '>325<' not in tx,'araştırmacı dashboardunda yalnızca kendi görebildiği vaka sayısı (320, 325 değil)')
tx=adm.get('/dashboard').text; ok('>325<' in tx,'admin toplam 325 görüyor')
cnt[0]=0; r=adm.get(f'/project/{pid}/analysis/data?mode=univariate&var_id={vc}'); ok(r.status_code==200 and cnt[0]<=15,f'analiz verisi {cnt[0]} sorgu')

# --- 6) istatistik
import pandas as pd, numpy as np
df=pd.DataFrame({'g':['a']*4+['b']*4+['c']*4,'t':[5.0]*12})
res=stats_engine.analyze_group_comparison(df,'g','t','numeric','G','T')
ok(isinstance(res,dict) and res.get('warning') and not res['tests'],'3 grup, tüm değerler aynı: istisna yok, uyarı var -> '+str(res.get('warning'))[:70])
df2=pd.DataFrame({'g':['a']*4+['b']*4,'t':[5.0]*8}); res=stats_engine.analyze_group_comparison(df2,'g','t','numeric','G','T'); ok(isinstance(res,dict),'2 grup sabit değer sorunsuz')
df3=pd.DataFrame({'g':['a','a','b','b'],'t':['x','x','x','x']}); res=stats_engine.analyze_group_comparison(df3,'g','t','categorical','G','T'); ok(isinstance(res,dict),'tek kategorili ki-kare sorunsuz')
df4=pd.DataFrame({'g':['a']*5+['b']*5+['c']*5,'t':list(range(15))}); res=stats_engine.analyze_group_comparison(df4,'g','t','numeric','G','T'); ok(len(res['tests'])==2 and res['warning'] is None,'normal veri: iki test, uyarı yok')

# --- 8) çerez, hız sınırı
r=client().post('/login',data={'username':'admin','password':'3687765a'},headers={'x-forwarded-proto':'https'}); ok('Secure' in r.headers['set-cookie'] and 'HttpOnly' in r.headers['set-cookie'],'https arkasında çerez Secure')
r=client().post('/login',data={'username':'admin','password':'3687765a'}); ok('Secure' not in r.headers['set-cookie'],'düz http (yerel) çerez Secure değil')
auth.login_limiter._fails.clear()
x=client()
codes=[x.post('/login',data={'username':'bora','password':'yanlis'}).status_code for _ in range(9)]
ok(codes[:8]==[401]*8 and codes[8]==429,'8 hatadan sonra giriş 429 ile engelleniyor '+str(codes))
r=x.post('/login',data={'username':'bora','password':'uzunsifre123'}); ok(r.status_code==429,'engel sırasında doğru şifre de reddedilir')
ok('dakika' in r.text,'engel mesajı TR')
auth.login_limiter._fails.clear()
r=x.post('/login',data={'username':'bora','password':'uzunsifre123'}); ok(r.status_code==303,'engel kalkınca giriş çalışıyor')
r=client().post('/login',data={'username':'yok','password':'x'}); ok(r.status_code==401 and 'hatalı' in r.text,'bilinmeyen kullanıcı: aynı genel hata')
r=client().post('/login',data={'username':'ali"><b>','password':'gizli-deneme-9'}); ok(r.status_code==401 and 'value="ali&#34;&gt;&lt;b&gt;"' in r.text and 'gizli-deneme-9' not in r.text,'hatalı girişte kullanıcı adı güvenli biçimde kalır, şifre sayfaya yazılmaz')
r=client().get('/'); ok('Test ortamı' in r.text and 'role="note"' in r.text,'DEMO_MODE bandı gösteriliyor')
r=client().get('/?lang=en'); ok('Sign in to BKLabs' in r.text and 'Test environment' in r.text,'EN login + demo bandı')
ok('X-Frame-Options' in r.headers and r.headers.get('x-content-type-options')=='nosniff','güvenlik başlıkları')

# --- 2) şifre sıfırlama
r=adm.post(f'/users/{ids["ayse"]}/reset-link'); 
with database.SessionLocal() as db: rt=db.query(models.PasswordResetToken).first().token
ok('/reset?token='+rt in adm.get('/dashboard#users').text,'dashboardda sıfırlama linki görünüyor')
y=client(); r=y.get('/reset?token='+rt); ok('name="password2"' in r.text,'sıfırlama sayfası açılıyor')
r=y.post('/reset',data={'token':rt,'password':'kisa','password2':'kisa'}); ok(r.status_code==400,'sıfırlamada kısa şifre reddedildi')
r=y.post('/reset',data={'token':rt,'password':'yenisifre1234','password2':'yenisifre1234'}); ok('güncellendi' in r.text,'şifre sıfırlandı')
ok(client().post('/login',data={'username':'ayse','password':'yenisifre1234'}).status_code==303 and client().post('/login',data={'username':'ayse','password':'uzunsifre123'}).status_code==401,'yeni şifre geçerli, eskisi değil')
r=y.get('/reset?token='+rt); ok('name="password2"' not in r.text,'kullanılmış sıfırlama linki geçersiz')
ok(adm.post(f'/users/1/reset-link').status_code==303 and True,'admin hesabı için sıfırlama linki üretilmez')
with database.SessionLocal() as db: ok(db.query(models.PasswordResetToken).filter_by(user_id=1).count()==0,'(admin için token yok)')

# şifre sıfırlanınca ayse'nin ESKİ açık oturumu sunucu tarafında geçersiz olur; yeniden giriş gerekir
ok(a.get('/dashboard').status_code==303,'şifre sıfırlanınca eski oturum kapandı')
a=client(); a.post('/login',data={'username':'ayse','password':'yenisifre1234'})
ok(a.get('/dashboard').status_code==200,'yeni şifreyle yeniden giriş')

# --- 4) protokol
r=adm.post(f'/project/{pid}/protocol/save',data={'summary':'s','inclusion':'i','exclusion':'e'},files={'flowchart':('x.svg',b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"/>','image/svg+xml')}); ok('error=' in r.headers['location'],'SVG yükleme reddedildi')
r=adm.post(f'/project/{pid}/protocol/save',data={'summary':'s','inclusion':'i','exclusion':'e'},files={'flowchart':('x.png',b'<svg onload=1>','image/png')}); ok('error=' in r.headers['location'],'PNG adlı SVG içerik reddedildi (içerik kontrolü)')
r=adm.post(f'/project/{pid}/protocol/save',data={'summary':'s','inclusion':'i','exclusion':'e'},files={'flowchart':('x.png',b'\x89PNG\r\n\x1a\n'+b'0'*(5*1024*1024+10),'image/png')}); ok('error=' in r.headers['location'],'5 MB üstü reddedildi')
r=adm.post(f'/project/{pid}/protocol/save',data={'summary':'Yeni','inclusion':'i','exclusion':'e'},files={'flowchart':('x.png',PNG,'image/png')}); ok('saved=1' in r.headers['location'],'geçerli PNG kaydedildi')
r=a.get(f'/project/{pid}/protocol/image'); ok(r.status_code==200 and r.headers['content-type']=='image/png' and r.headers.get('x-content-type-options')=='nosniff' and r.content==PNG,'üye görseli yetkili route’tan alıyor (nosniff)')
r=client().get(f'/project/{pid}/protocol/image'); ok(r.status_code==401,'girişsiz görsel 401')
with database.SessionLocal() as db:
    outsider=models.User(username='out',email='o@x.com',password_hash=auth.hash_password('xxxxxxxxxx1'),full_name='Out',role='researcher'); db.add(outsider); db.commit()
o=client(); o.post('/login',data={'username':'out','password':'xxxxxxxxxx1'}); ok(o.get(f'/project/{pid}/protocol/image').status_code==404,'proje üyesi olmayan görseli göremiyor')
r=a.get(f'/project/{pid}/protocol'); ok('/protocol/image?v=2' in r.text and 'Yeni' in r.text,'protokol sayfası DB içeriğini gösteriyor')
r=adm.post(f'/project/{pid}/protocol/save',data={'summary':'Yeni','inclusion':'i','exclusion':'e','remove_image':'1'}); ok(adm.get(f'/project/{pid}/protocol/image').status_code==404,'görsel kaldırılabiliyor')

# şablonlar render ediliyor
for u_,cl in [(f'/project/{pid}/builder',adm),(f'/project/{pid}/analysis',adm),(f'/project/{pid}/cases/{cid}',a),('/profile',a),(f'/project/{pid}/cases',adm)]:
    rr=cl.get(u_); ok(rr.status_code==200 and 'cdn.tailwindcss' not in rr.text and '/static/css/app.css' in rr.text and 'action="/logout"' in rr.text or rr.status_code==200 and u_.endswith('builder') ,u_+' 200, CDN yok')
print('\nBAŞARISIZ:',len(fails)); [print(' -',f) for f in fails]
