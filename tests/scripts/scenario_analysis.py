"""Analiz sayfası: kim açabilir, hangi veri girer, sonuçlar R ile aynı mı, dosyalar doğru mu?

R_REF değerleri demo_data/sagkalim.csv üzerinde R 4.6.0 ile hesaplanmıştır (t.test, wilcox.test, aov, TukeyHSD, kruskal.test,
chisq.test(correct=FALSE), fisher.test, mcnemar.test, cor.test, prop.trend.test; Jonckheere z = cor.test(kendall, exact=FALSE)). Örnek veri değişirse yeniden üretilmelidir.
"""
import sys, os, io, json, re, tempfile
run=sys.argv[1]; os.chdir(tempfile.gettempdir()); sys.path.insert(0, run)
import warnings; warnings.filterwarnings('ignore')
import main, models, database, demo
from fastapi.testclient import TestClient as T
def ok(c,m): print(('OK   ' if c else 'FAIL ')+m)
def client(): return T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin':'http://testserver'})
def q(f):
    with database.SessionLocal() as db: return f(db)

# --- 1) yetki (asıl sistemde)
m=client(); m.post('/login',data={'username':'admin','password':'3687765a'}); m.post('/sites/create',data={'name':'Ankara'})
for t in ('CalismaA','CalismaB'): m.post('/projects/create',data={'title':t})
pa,pb=q(lambda db:[p.id for p in db.query(models.Project).order_by(models.Project.id)]); sid=q(lambda db:db.query(models.Site).first().id)
def register(name,role,pid):
    m.post('/invites/create',data={'project_id':pid,'site_id':sid,'email':'','role':role}); tok=q(lambda db:db.query(models.InviteToken).order_by(models.InviteToken.id.desc()).first().token)
    client().post('/register',data={'token':tok,'full_name':name.title(),'email':name+'@x.com','phone':'','username':name,'password':'uzunsifre123','password2':'uzunsifre123','ack_no_identifiers':'1'})
    c=client(); c.post('/login',data={'username':name,'password':'uzunsifre123'}); return c
koord,aras,diger=register('koord','coordinator',pa),register('aras','researcher',pa),register('diger','researcher',pb)
uid=lambda n:q(lambda db:db.query(models.User).filter_by(username=n).first().id)
def opens(c,p): return (c.get(f'/project/{p}/analysis').status_code, c.post(f'/project/{p}/analysis/run',json={}).status_code, c.post(f'/project/{p}/analysis/download/docx',json={}).status_code)
YES,NO=(200,409,409),(303,303,303)   # 409: yetki geçti, istek gövdesi boş olduğu için reddedildi
ok(opens(m,pa)==YES and opens(koord,pa)==YES,'master ve çalışmanın koordinatörü açar'); ok(opens(koord,pb)==NO,'koordinatör başka çalışmada açamaz')
ok(opens(aras,pa)==NO and '/analysis"' not in aras.get(f'/project/{pa}/cases').text,'araştırmacı izin olmadan açamaz, menüde görmez'); ok(opens(client(),pa)==NO,'giriş yapmadan açılmaz')
r=koord.post(f'/projects/{pa}/members/{uid("aras")}/analysis',data={'allow':'1'}); ok(opens(aras,pa)==NO,'koordinatör izin veremez'); ok('Analiz izni ver' not in koord.get(f'/project/{pa}/members').text and 'Analiz izni ver' in m.get(f'/project/{pa}/members').text,'izin düğmesi yalnızca master admine görünür')
aras.post(f'/projects/{pa}/members/{uid("aras")}/analysis',data={'allow':'1'}); ok(opens(aras,pa)==NO,'araştırmacı kendine izin veremez')
[m.post(f'/projects/{pa}/members/{uid(x)}/analysis',data={'allow':'1'}) for x in ('aras','diger')]; ok(opens(aras,pa)==YES and '/analysis"' in aras.get(f'/project/{pa}/cases').text,'master izin verince açılır, menüye gelir'); ok(opens(diger,pa)==NO,'üye olmayana izin verilemez')
log=lambda:q(lambda db:[(a.event,a.detail) for a in db.query(models.AuditLog).filter(models.AuditLog.event.like('analysis%')).order_by(models.AuditLog.id)])
ok(log()==[('analysis_granted','Aras (aras)')],f'izin denetim izinde {log()}')
m.post(f'/projects/{pa}/members/{uid("aras")}/analysis',data={'allow':'1'}); ok(len(log())==1,'değişmeyen izin yeniden yazılmaz')
koord.post(f'/projects/{pa}/members/add',data={'user_id':uid('aras')}); ok(opens(aras,pa)==YES,'zaten üye olan yeniden eklenmez, izin kaybolmaz')
m.post(f'/projects/{pa}/members/{uid("aras")}/analysis',data={'allow':''}); ok(opens(aras,pa)==NO and log()[-1][0]=='analysis_revoked','izin geri alınınca hemen kapanır ve kaydedilir')

# --- 2) örnek veriyle hesap (demo alanı, koordinatör)
c=client(); c.post('/demo/start',data={'role':'koordinator'}); page=c.get('/project/3/analysis').text
S=json.loads(re.search(r'id="an-setup">(.*?)</script>',page,re.S).group(1)); ID={v['label']:v for v in S['variables']}; VIS={v['name']:v['id'] for v in S['visits']}
def v(label,visit='Başlangıç',transform='none',cut=''): return {'var':ID[label]['id'],'visit':VIS[visit],'transform':transform,'cut':cut}
def post(path='run',lang='en',space=S['space'],**k): return c.post('/project/3/analysis/'+path,json={'lang':lang,'space':space,**k})
def run(mode,vars,**k): r=post(mode=mode,vars=vars,**k); return r.json()
def cells(j,i=None): return [' '.join(row) for t in (j['tables'] if i is None else [j['tables'][i]]) for row in t['rows']]
KOMP='Kompozit sonlanım (ölüm, LVAD veya nakil)'
R_REF=[
 ('t, Welch, Mann-Whitney',dict(mode='compare',vars=[v('Peak VO₂')],group=v('Cinsiyet')),['t = 1.807 190 0.072','t = 1.758 79.4 0.083','U = 4094.0  0.079','0.82 −0.11, 1.75']),
 ('eşit değerli Mann-Whitney',dict(mode='compare',vars=[v('CRP')],group=v('Periferik ödem')),['U = 5058.5  0.071']),
 ('ANOVA, Tukey, Kruskal',dict(mode='compare',vars=[v('Peak VO₂')],group=v('NYHA sınıfı')),['F = 12.876 2, 189 <0.001','H = 20.619 2 <0.001','II − III 1.41 0.44, 2.38 0.002','III − IV 1.37 0.05, 2.70 0.040','III − IV 0.034 0.103']),
 ('log10(x+1) ve tertil',dict(mode='compare',vars=[v('NT-proBNP',transform='log10')],group=v('Yaş',transform='tertile')),['F = 0.106 2, 193 0.900']),
 ('ki-kare, Fisher, OR',dict(mode='compare',vars=[v(KOMP,'Son durum')],group=v('Peak VO₂',transform='cut',cut='14')),['χ² = 9.770 1 0.002','Odds ratio 0.36 0.18, 0.69']),
 ('3x4 ki-kare',dict(mode='compare',vars=[v('NYHA sınıfı')],group=v('Kreatinin',transform='quartile')),['χ² = 8.549 6 0.201']),
 ('eşleştirilmiş t, Wilcoxon',dict(mode='paired',vars=[v('LVEF'),v('LVEF','3. ay')]),['t = 9.505 184 <0.001','W = 1861.5  <0.001']),
 ('McNemar',dict(mode='paired',vars=[v('Periferik ödem'),v('Periferik ödem','3. ay')]),['χ² = 14.881 1 <0.001']),
 ('Bowker',dict(mode='paired',vars=[v('NYHA sınıfı'),v('NYHA sınıfı','3. ay')]),['χ² = 40.730 3 <0.001']),
 ('korelasyon',dict(mode='correlation',vars=[v('NT-proBNP',transform='log10'),v('CRP'),v('Peak VO₂')]),['−0.291 <0.001 −0.272 <0.001 −0.188 <0.001']),
 ('çarpıklık, basıklık',dict(mode='describe',vars=[v('NT-proBNP')]),['2154 ± 2136','1432 [831–2787]','Skewness 2.62','Excess kurtosis 8.90']),
]
for name,req,want in R_REF:
    j=run(**req); text='\n'.join(cells(j)) if 'tables' in j else str(j); miss=[x for x in want if x not in text]; ok(not miss,f'R ile aynı: {name} {miss}')

# --- 3) hangi veri girer
j=run('compare',[v(KOMP,'Son durum')],group=v('Peak VO₂',transform='median')); f=[r[1] for r in j['flow']['rows']]; ok(f==[200,8,8,184],f'akış: 200 vaka, 8 kilitsiz, 8 eksik, 184 analiz {f}')
T1=[v(x) for x in ('Yaş','NT-proBNP','CRP','Peak VO₂','Cinsiyet')]
a,b=run('table1',T1,complete=True),run('table1',T1,complete=False); ok([r[1] for r in a['flow']['rows']][3]==182 and [r[1] for r in b['flow']['rows']][3]==200,'Tablo 1: complete-case 182, mevcut veriyle 200 vaka')
ok([r[1] for r in b['tables'][0]['rows'][:4]]==['200','196','193','192'],'mevcut veriyle her satırda kendi n değeri'); ok('n' not in a['tables'][0]['head'],'complete-case tablosunda n sütunu yok')
j=run('table1',[v('Yaş'),v('Cinsiyet')],group=v(KOMP,'Son durum'),complete=True); ok('Hayır (n = 133)' in ' '.join(j['tables'][0]['head']) or 'n = ' in j['tables'][0]['head'][2],'gruplu tablo başlığında n'); ok(re.search(r'\d\x1e1$',j['tables'][0]['rows'][0][-1]),'p değerinin üst simgesi teste bağlı')
raw=json.dumps([run(**r[1]) for r in R_REF])+json.dumps(S); ok('sk-a-' not in raw and 'Araştırmacısı' not in raw and 'demo-' not in raw,'yanıtta vaka kodu ve kişi bilgisi yok')

# --- 4) dönüşüm ve hatalar
z=run('describe',[v('CRP',transform='log10')]); ok(z['tables'] and any('log10(x + 1)' in n for n in z['tables'][0]['notes']) and 'inf' not in json.dumps(z).lower(),'0 içeren CRP logaritması sorunsuz')
err=lambda **k:(lambda r:(r.status_code,r.json().get('error','')))(post(**k))
for name,req,word in [('metin/tarih',dict(mode='describe',vars=[{'var':ID['Son görülme tarihi']['id'],'visit':VIS['Son durum']}]),'kullanılamaz'),('toplanmadığı zaman noktası',dict(mode='describe',vars=[v('Yaş','3. ay')]),'toplanmıyor'),
    ('bölünmemiş sayısal grup',dict(mode='compare',vars=[v('LVEF')],group=v('Yaş')),'bölme değeri'),('boş bölme değeri',dict(mode='describe',vars=[v('Yaş',transform='cut',cut='')]),'sayı olarak'),('nan bölme değeri',dict(mode='describe',vars=[v('Yaş',transform='cut',cut='nan')]),'sayı olarak'),
    ('kategoriğe log',dict(mode='describe',vars=[v('Cinsiyet',transform='ln')]),'uygulanamaz'),('aynı değişken',dict(mode='compare',vars=[v('Cinsiyet')],group=v('Cinsiyet')),'farklı'),('tek değişkenli korelasyon',dict(mode='correlation',vars=[v('Yaş')]),'en az iki'),
    ('kategorik korelasyon',dict(mode='correlation',vars=[v('Yaş'),v('Cinsiyet')]),'sayısal'),('paired medyan',dict(mode='paired',vars=[v('LVEF',transform='median'),v('LVEF','3. ay','median')]),'kullanılamaz'),('farklı tip paired',dict(mode='paired',vars=[v('LVEF'),v('Periferik ödem')]),'aynı olmalı'),
    ('bilinmeyen mod',dict(mode='x',vars=[]),'seçin'),('bozuk seçim',dict(mode='describe',vars=['a']),'seçin'),('başka projenin değişkeni',dict(mode='describe',vars=[{'var':1,'visit':4}]),'bulunamadı')]:
    s,e=err(**req); ok(s==400 and word in e,f'{name}: açıklamalı hata ({e[:60]})')
ok(c.post('/project/3/analysis/run',content=b'{bozuk',headers={'content-type':'application/json'}).status_code in (400,409),'bozuk istek 500 vermez')
ok(post(mode='describe',vars=[v('Yaş')],space='').status_code==409,'başka alanın sayfasından gelen istek reddedilir')
virgul=run('describe',[v('Kreatinin',transform='cut',cut='1,5')]); ok('≥1.5' in ' '.join(cells(virgul)),'bölme değeri virgülle yazılabilir')

# sabit, tek grupta ve çok küçük veri hata vermez
from openpyxl import load_workbook as load
import numpy as np, analysis_engine as E, analysis_data as D
from analysis_text import Words, TEXT
class V: pass
def fake(vals,typ='numeric',opts=None):
    x=V(); x.id=id(x); x.var_type=typ; x.label='X'; x.unit=''; x.choices_json=json.dumps({'options':[{'code':i,'label':o} for i,o in enumerate(opts or [])]}); y=V(); y.id=1; y.name='B'
    return D.Pick(x,y,raw=[None if a is None else str(a) for a in vals],locked=[True]*len(vals))
w=Words('tr')
g=['a','b','c']
for name,fn in [('sabit değer, 3 grup',lambda:E.compare(fake([5]*9),fake([0,1,2]*3,'single_choice',g),9,w)),('sabit değer, 2 grup',lambda:E.compare(fake([5]*8),fake([0,1]*4,'single_choice',g),8,w)),('tek grup',lambda:E.compare(fake([1,2,3]),fake([0]*3,'single_choice',g),3,w)),
    ('tek kişilik grup',lambda:E.compare(fake([1,2,3,4]),fake([0,0,0,1],'single_choice',g),4,w)),('tek kategori',lambda:E.compare(fake([0]*4,'single_choice',g),fake([0,1]*2,'single_choice',g),4,w)),('hiç veri yok',lambda:E.describe(fake([None]*4),4,w)),
    ('değişmeyen ölçüm',lambda:E.paired(fake([1,2,3]),fake([1,2,3]),3,w)),('sabit korelasyon',lambda:E.correlation([fake([1,1,1,1]),fake([1,2,3,4])],4,w)),('boş tablo 1',lambda:E.table1([fake([None]*3)],None,3,w,False,'auto')),('sabit tablo 1',lambda:E.table1([fake([5]*6)],fake([0,1]*3,'single_choice',g),6,w,True,'auto'))]:
    try: rep=fn(); json.dumps(rep.as_dict(),allow_nan=False); ok(True,f'{name}: hata yok')
    except Exception as ex: ok(False,f'{name}: {type(ex).__name__} {ex}')
try: D.build(fake([-1,2]),[0,1],w); p=fake([-1,2]); p.transform='log10'; D.build(p,[0,1],w); ok(False,'negatif log')
except D.AnalysisError as ex: ok('negatif' in str(ex),'negatif değerin logaritması açıklamayla reddedilir')
p=fake([1,1,1,1,1,2]); p.transform='quartile'
try: D.build(p,range(6),w); ok(False,'tekrarlı quartil')
except D.AnalysisError as ex: ok('bölünemiyor' in str(ex),'bölünemeyen quartil açıklamayla reddedilir')
ok(all(len(t)==2 and all(t) for t in TEXT.values()),'her metnin Türkçesi ve İngilizcesi var')

# --- 5) türetilen değişkenler, post-hoc, eğilim
LV,D3=v('LVEF'),dict(var='d3')
DEF=[dict(id='d1',name='LVEF grubu',kind='tertile',source=LV,labels=['Düşük','Orta','Yüksek']),dict(id='d2',name='NYHA grubu',kind='merge',source=v('NYHA sınıfı'),groups=[dict(label='I-II',codes=['1','2']),dict(label='III-IV',codes=['3','4'])]),
 dict(id='d3',name='LVEF değişimi',kind='change',first=LV,second=v('LVEF','3. ay')),dict(id='d4',name='Yanıt',kind='cuts',source=D3,cuts=['5'],labels=['Yok','Var']),dict(id='d5',name='Takip süresi',kind='interval',unit='months',first=v('Kayıt tarihi'),second=v('Son görülme tarihi','Son durum')),
 dict(id='d6',name='LVEF sınıfı',kind='cuts',source=LV,cuts=['20','25,5']),dict(id='d7',name='BNP değişimi',kind='change',method='percent',first=v('NT-proBNP'),second=v('NT-proBNP','3. ay'))]
j=run('table1',[v('Yaş'),v('Cinsiyet'),v('Diyabet'),v('NYHA sınıfı'),LV,v('NT-proBNP'),v('Peak VO₂'),v('Periferik ödem'),dict(var='d5')],group=dict(var='d1'),derived=DEF); t=j['tables'][0]; row={re.split(r'[,:(]',r[0])[0].strip():[x.replace('\x1e','^') for x in r] for r in t['rows']}; note=' '.join(t['notes'])
ok(t['head'][3:]==['Düşük (n = 54)','Orta (n = 64)','Yüksek (n = 82)','p','p for trend'],f"tertil grupları R ile aynı sayıda, eğilim sütunu var {t['head'][3:]}")
ok(row['LVEF'][-2:]==['—','—'] and 'No p value for LVEF' in note,'gruplayan değişken satırda, p verilmez')
ok(row['Peak VO₂'][-2].startswith('0.034^') and row['Peak VO₂'][-1].startswith('0.162^') and row['Peak VO₂'][4].endswith('^a') and '^' not in row['Peak VO₂'][5],'post-hoc harfi ve Jonckheere R ile aynı')
ok(row['NT-proBNP'][-1].startswith('0.036^') and row['Periferik ödem'][-1].startswith('0.088^') and row['Diyabet'][-1].startswith('0.228^') and row['NYHA sınıfı'][-1].startswith('<0.001^'),'Jonckheere, Cochran-Armitage ve linear-by-linear R ile aynı')
ok('21.7 [13.8–31.4]' in row['Takip süresi'][2],'takip süresi (ay) R ile aynı'); ok('Düşük: <21; Orta: 21 – <25; Yüksek: ≥25' in note and 'n = 200' in note and 'a: vs Düşük, p < 0.05' in note and 'Post-hoc correction' in note,'dipnotta sınırlar, harfler ve düzeltme')
nums=[(int(m),t_) for m,t_ in re.findall(r'(\d+): ([^;]+)',[n for n in t['notes'] if n.startswith('1: ')][0])]; marks={int(x) for r in t['rows'] for c_ in r[-2:] for x in re.findall('\x1e(\\d+)',c_)}; ok([n for n,_ in nums]==list(range(1,len(nums)+1)) and marks=={n for n,_ in nums},f'tablodaki her rakamın dipnotu var, fazlası yok {marks}')
ok('Kadın' in ' '.join(r[0] for r in t['rows']) and not any(r[0]=='Erkek' for r in t['rows']) and any(r[0]=='Diyabet, n (%)' for r in t['rows']),'iki seçenekli değişken tek satır')
j2=run('table1',[v('Cinsiyet')],both_levels=True); ok([r[0] for r in j2['tables'][0]['rows']][1:]==['Erkek','Kadın'],'istenirse iki satır')
g1=[r[1] for r in run('compare',[v('Peak VO₂')],group=dict(var='d1'),derived=DEF)['tables'][0]['rows']]; g2=[r[1] for r in run('compare',[v('Yaş')],group=dict(var='d1'),derived=DEF)['tables'][0]['rows']]; ok(g2==['54','64','82'] and g1==['53','60','79'],f'sınırlar öteki değişkenin eksiğinden etkilenmez {g1}')
j=run('compare',[v('NYHA sınıfı')],group=dict(var='d1'),derived=DEF); x='\n'.join(cells(j)); ok('Düşük − Orta 0.062 0.185' in x and 'Düşük − Yüksek <0.001 0.003' in x and 'χ² = 13.875' in x,'kategorik post-hoc R ile aynı')
j=run('table1',[v('Yaş')],group=v('NYHA sınıfı')); ok('p for trend' not in j['tables'][0]['head'],'sırası belirtilmeyen grupta eğilim yok'); j=run('table1',[v('Yaş')],group=v('NYHA sınıfı'),ordered=True); ok('p for trend' in j['tables'][0]['head'],'sıralı işaretlenince var'); j=run('table1',[v('Yaş')],group=dict(var='d2'),derived=DEF,ordered=True); ok('p for trend' not in j['tables'][0]['head'],'iki grupta eğilim sütunu yok')
pr=lambda i,defs=DEF:c.post('/project/3/analysis/derive',json={'space':S['space'],'id':i,'derived':defs}); ok([g['n'] for g in pr('d4').json()['groups']]==[147,38] and [g['n'] for g in pr('d6').json()['groups']]==[43,93,64] and [g['n'] for g in pr('d2').json()['groups']]==[72,128],'önizleme: türetilenden türetme, çoklu sınır, birleştirme'); ok('−23,0 [−40,9 – 3,9]' in pr('d7').json()['summary'],'yüzde değişim R ile aynı')
for name,bad,word in [('adsız',dict(DEF[0],name=' '),'ad verin'),('bilinmeyen tür',dict(DEF[0],kind='x'),'türünü'),('kategoriden tertil',dict(DEF[0],source=v('Cinsiyet')),'sayısal değişken'),('sayıdan birleştirme',dict(DEF[1],source=LV),'tek seçimli'),('tek grup',dict(DEF[1],groups=DEF[1]['groups'][:1]),'en az iki'),('sırasız sınır',dict(DEF[5],cuts=['30','20']),'sıralı'),('metin sınır',dict(DEF[5],cuts=['a']),'sayı'),('sınırsız',dict(DEF[5],cuts=[]),'sınır değeri'),('aynı ölçüm',dict(DEF[2],second=LV),'farklı ölçüm'),('sayısal tarih',dict(DEF[4],first=LV),'tarih'),('kendinden türeyen',dict(DEF[3],id='d9',source=dict(var='d9')),'yeniden')]:
    r=pr(bad['id'],[x for x in DEF if x['id'] in ('d3',) and bad['id']!='d3']+[bad]); ok(r.status_code==400 and word in r.json().get('error',''),f"{name}: açıklamalı hata ({r.json().get('error','')[:50]})")
ok(err(mode='compare',vars=[LV],group=dict(var='d1'),derived=DEF)[0]==400,'sonuçtan türetilen gruba test yapılmaz'); ok(err(mode='describe',vars=[dict(var='d1')])[0]==400,'tanımı gelmeyen türetilen değişken reddedilir')
xs='=1+1"><script>'; j=run('describe',[dict(var='d1')],derived=[dict(DEF[0],name=xs)]); r=post('download/xlsx',mode='describe',vars=[dict(var='d1')],derived=[dict(DEF[0],name=xs)]); ws=load(io.BytesIO(r.content)).active; ok(all(x.data_type!='f' for row in ws.iter_rows() for x in row),'"=" ile başlayan ad Excelde formül olmaz')

# --- 6) indirme, dil
from docx import Document; from openpyxl import load_workbook
req=dict(mode='table1',vars=T1,group=v(KOMP,'Son durum'),complete=True)
for lang,title,num in (('tr','Tablo 1. Temel özellikler','53,8'),('en','Table 1. Baseline characteristics','53.8')):
    screen=post(lang=lang,**req).json(); r=post('download/docx',lang=lang,**req); d=Document(io.BytesIO(r.content)); t=d.tables[0]
    U=lambda rows:[[x.replace('\x1e','') for x in row] for row in rows]
    ok(d.paragraphs[0].text==title and [x.text for x in t.rows[0].cells]==screen['tables'][0]['head'] and [[x.text for x in row.cells] for row in t.rows[1:]]==U(screen['tables'][0]['rows']) and any(r.font.superscript for row in t.rows for c_ in row.cells for r in c_.paragraphs[0].runs),f'Word ({lang}) ekrandaki tabloyla aynı')
    r=post('download/xlsx',lang=lang,**req); s=load_workbook(io.BytesIO(r.content)).active; vals=[[x.value or '' for x in row] for row in s.iter_rows()]; n=len(screen['tables'][0]['head']); ok(all(row in [x[:n] for x in vals] for row in U(screen['tables'][0]['rows'])) and any(num in str(x) for row in vals for x in row),f'Excel ({lang}) ekrandaki tabloyla aynı')
ok(post('download/exe',**req).status_code==404 and 'no-store' in post('download/docx',**req).headers['cache-control'],'bilinmeyen dosya türü 404, dosya önbelleğe alınmaz')
ev=lambda:len(log()); n=q(lambda db:db.query(models.AuditLog).count()); run('describe',[v('Yaş')]); ok(q(lambda db:db.query(models.AuditLog).count())==n,'analiz çalıştırmak hiçbir kayıt bırakmaz')
