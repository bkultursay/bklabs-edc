"""Kendi verim: herkese açık mı, çalışma verisi izinsize kapalı mı, sonuçlar çalışma verisiyle aynı mı, hiçbir şey saklanmıyor mu?

Karşılaştırma: demo_data/sagkalim.csv hem 200 vakalık çalışmada hem de "yüklenmiş dosya" olarak analiz edilir. Çalışma verisinin
sonuçları R ile doğrulandığı için (scenario_models.py) aynı çıkan sonuç da doğrulanmış olur.
"""
import sys, os, io, json, re, tempfile, csv, copy
run=sys.argv[1]; os.chdir(tempfile.gettempdir()); sys.path.insert(0, run)
import warnings; warnings.filterwarnings('ignore')
import main, own_data, models, database, demo
import openpyxl
from fastapi.testclient import TestClient as T
def ok(c,m): print(('OK   ' if c else 'FAIL ')+m)
def client(): return T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin':'http://testserver'})
def visitor(role): c=client(); c.post('/demo/start',data={'role':role}); return c

# --- 1) erişim
a=client(); ok(a.get('/kendi-verim').status_code==303 and a.post('/kendi-verim/run',json={}).status_code==303,'girişsiz açılmaz')
r=visitor('arastirmaci'); k=visitor('koordinator'); ad=visitor('admin')
p=r.get('/kendi-verim?p=1').text; ok('Dosya saklanmaz' in p and 'Çalışma verisi' not in p,'izni olmayan araştırmacı yalnızca kendi verisini görür')
ok('href="/kendi-verim?p=1"' in r.get('/project/1/cases').text and r.get('/project/1/analysis').status_code==303,'araştırmacıda Analiz doğrudan Kendi verim, çalışma verisi kapalı')
for c,n in ((k,'koordinatör'),(ad,'admin')):
    s=c.get('/project/1/analysis').text; o=c.get('/kendi-verim?p=1').text
    ok('href="/kendi-verim?p=1"' in s and 'href="/project/1/analysis"' in o and 'aria-current="page">Kendi verim' in o,f'{n}: iki veri arasında geçiş var')
ok(r.get('/kendi-verim?p=999').status_code==200 and 'Boş Çalışma' not in k.get('/kendi-verim?p=2').text.split('<main')[1],'yetkisiz çalışma numarası sızıntı yapmaz')
ok('"demo": true' in p,'demoda yükleme kapalı (sayfa ayarı)')

# asıl sistem: çalışması olmayan üye
import auth
with database.SessionLocal() as db:
    db.add(models.User(username='yalniz',email='y@x.tr',password_hash=auth.hash_password('Deneme1234'),full_name='Yalnız Üye',role='researcher'))
    db.commit()
c=client(); c.post('/login',data={'username':'yalniz','password':'Deneme1234'})
ok(c.get('/kendi-verim').status_code==200 and '"demo": false' in c.get('/kendi-verim').text,'çalışması olmayan üye kullanabilir')
ok('href="/kendi-verim"' in c.get('/dashboard').text,'çalışma dışındaki menüde Analiz var')

# --- 2) çalışma verisiyle aynı sonuç
page=k.get('/project/3/analysis').text; S=json.loads(re.search(r'id="an-setup">(.*?)</script>',page,re.S).group(1)); ID={v['label']:v for v in S['variables']}; VIS={v['name']:v['id'] for v in S['visits']}
rows=list(csv.DictReader(open(os.path.join(run,'demo_data','sagkalim.csv'),encoding='utf-8')))
PLAN=[('yas','Yaş',None),('cinsiyet','Cinsiyet',None),('nyha','NYHA sınıfı','Başlangıç'),('lvef','LVEF','Başlangıç'),('ay3_lvef','LVEF','3. ay'),('nt_probnp','NT-proBNP','Başlangıç'),('peak_vo2','Peak VO₂','Başlangıç'),('kayit_tarihi','Kayıt tarihi',None),('son_son_gorulme','Son görülme tarihi','Son durum'),('son_kompozit','Kompozit sonlanım (ölüm, LVAD veya nakil)','Son durum')]
cols,own,st=[],{},{}
many=lambda v: len(v['visits'])>1
for i,(name,label,visit) in enumerate(PLAN,1):
    v=ID[label]; lock={'3. ay':'ay3','Son durum':'son'}.get(visit,'baslangic'); vals=[None if x[name] in ('','YOK') or lock not in x['durum'].split('+') else x[name] for x in rows]; opts=[{'code':o[0],'label':o[1],'raws':[o[0]]} for o in v['options']]
    cols.append(dict(id=i,name=name,label=f'{label}, {visit}' if many(v) else label,unit=v['unit'],type=v['type'],ordered=False,options=opts,missing=['YOK'],big='',order='',values=vals)); own[name]={'var':i,'visit':1}; st[name]={'var':v['id'],'visit':VIS[visit or 'Başlangıç']}
FILE=dict(name='kohort.xlsx',kind='xlsx',sheet='Hastalar',header=1,rows=len(rows),columns=cols)
def req(m,**kw):
    def walk(x): return dict(m[x[0]],**x[1]) if isinstance(x,tuple) else m[x[1:]].copy() if isinstance(x,str) and x[:1]=='@' else {a:walk(b) for a,b in x.items()} if isinstance(x,dict) else [walk(b) for b in x] if isinstance(x,list) else x
    return {'lang':'en',**walk(kw)}
def used(body,file=FILE):
    ids=set(int(x) for x in re.findall(r'"var": (\d+)',json.dumps(body))); return {**body,'file':{**file,'columns':[x for x in file['columns'] if x['id'] in ids]}}
def go(body,path='run',cl=c,file=FILE): return cl.post('/kendi-verim/'+path,json=used(body,file))
TIME=dict(kind='dates',first='@kayit_tarihi',second='@son_son_gorulme'); DER=[dict(id='d1',name='LVEF change',kind='change',first='@lvef',second='@ay3_lvef')]
CASES=[('Tablo 1',dict(mode='table1',vars=['@yas','@cinsiyet','@nyha','@lvef',('nt_probnp',{'transform':'log10'})],group='@son_kompozit')),
 ('tertil karşılaştırması',dict(mode='compare',vars=['@peak_vo2'],group=('lvef',{'transform':'tertile'}))),('eşleştirilmiş',dict(mode='paired',vars=['@lvef','@ay3_lvef'])),
 ('değişim',dict(mode='describe',vars=[{'var':'d1','visit':0}],derived=DER)),('korelasyon',dict(mode='correlation',vars=['@yas','@lvef','@peak_vo2'])),
 ('lojistik',dict(mode='regression',outcome='@son_kompozit',vars=[('lvef',{'form':'rcs4'}),'@yas','@cinsiyet'])),('Cox',dict(mode='cox',time=TIME,outcome='@son_kompozit',vars=['@yas','@cinsiyet','@nyha'])),
 ('Kaplan-Meier',dict(mode='km',time=TIME,outcome='@son_kompozit',group='@nyha',options=dict(tick='6',times=['12']))),('ROC',dict(mode='roc',outcome='@son_kompozit',vars=['@peak_vo2','@nt_probnp']))]
for name,m in CASES:
    x=k.post('/project/3/analysis/run',json={**req(st,**m),'space':S['space']}); y=go(req(own,**m)); X,Y=x.json(),y.json()
    rowsof=lambda j:[t['rows'] for t in j.get('tables',[])]
    ok(x.status_code==y.status_code==200 and rowsof(X)==rowsof(Y) and (X['figures']==Y['figures'] or name=='eşleştirilmiş'),f'aynı sonuç: {name} {Y.get("error","")}{X.get("error","")}')
    ok('locked' not in json.dumps(Y) and 'study' not in json.dumps(Y['flow']) and len(Y['flow']['rows'])==3,f'{name}: kilit ve çalışma sözü yok')
j=go({**req(own,mode='compare',vars=['@peak_vo2'],group=('lvef',{'transform':'tertile'})),'lang':'tr'}).json(); ok('kilit' not in json.dumps(j,ensure_ascii=False) and 'Dosyadaki hasta' in json.dumps(j,ensure_ascii=False),'Türkçe metinlerde de yok')
f2=copy.deepcopy(FILE); f2['columns'][2]['ordered']=True; ok('trend' in json.dumps(go(req(own,mode='compare',vars=['@peak_vo2'],group='@nyha'),file=f2).json()).lower(),'sıralı işaretlenen kategoride eğilim testi')
d=go({**req(own,derived=[dict(id='d1',name='x',kind='tertile',source='@lvef')]),'id':'d1'},'derive').json(); ok(len(d['groups'])==3 and d['unlocked']==0,'türetme önizlemesi')

# --- 3) indirme ve R kodu
b=req(own,mode='table1',vars=['@yas','@nyha'])
x=openpyxl.load_workbook(io.BytesIO(go(b,'download/xlsx').content)).active; ok('kohort.xlsx' in str(x['A3'].value),'Excel dosyasında verinin adı')
import docx; ok(any('kohort.xlsx' in q.text for q in docx.Document(io.BytesIO(go(b,'download/docx').content)).paragraphs),'Word dosyasında verinin adı')
x=openpyxl.load_workbook(io.BytesIO(k.post('/project/3/analysis/download/xlsx',json={**req(st,mode='table1',vars=['@yas']),'space':S['space']}).content)).active; ok('locked records' in str(x['A3'].value),'çalışma verisinde de verinin adı')
q=go(b,'code').json(); ok('readxl::read_excel("kohort.xlsx", sheet = "Hastalar", skip = 0' in q['code'] and 'sayi(ham[["yas"]], eksik = c("YOK"))' in q['code'] and 'load_data.R' not in q['code'],'R kodu kullanıcının dosyasını okur')
ok(not any(v in q['prompt'] for v in ('2024-06-21','sk-a-001')),'yapay zekâ metninde hasta satırı yok')

# --- 4) bozuk istekler
def bad(change,want='okunamadı',code=400):
    f=copy.deepcopy(FILE); change(f); r=c.post('/kendi-verim/run',json={**b,'file':f}); return r.status_code==code and want in r.json()['error']
C=lambda f:f['columns'][0]
ok(all(bad(x) for x in (lambda f:C(f)['values'].pop(),lambda f:C(f)['values'].__setitem__(0,'abc'),lambda f:C(f)['values'].__setitem__(0,'nan'),lambda f:C(f)['values'].__setitem__(0,5),lambda f:C(f)['values'].__setitem__(0,'1_0'),lambda f:C(f).update(type='text'),lambda f:C(f).update(id='1'),
  lambda f:C(f).update(id=2),lambda f:f['columns'][1]['values'].__setitem__(0,'7'),lambda f:f['columns'][7]['values'].__setitem__(0,'2024-13-01'),lambda f:f['columns'][1].update(options=[]),lambda f:f.update(rows='x'),lambda f:C(f)['values'].__setitem__(0,{})) ),'bozuk sütunlar açıklamayla geri çevrilir')
ok(bad(lambda f:f.update(rows=10001),'10.000'),'satır sınırı sunucuda da var')
ok(c.post('/kendi-verim/run',content=b'['*(own_data.MAX_BODY+10)).status_code==400 and c.post('/kendi-verim/run',content=b'xx').status_code==400 and c.post('/kendi-verim/download/exe',json=used(b)).status_code==404,'çok büyük veya anlamsız istek hata vermeden döner')
ok(c.post('/kendi-verim/run',json=used(b),headers={'origin':'http://baska.example'}).status_code==403,'başka siteden istek kabul edilmez')

# --- 5) demo: yalnızca örnek dosya
ok(r.post('/kendi-verim/run',json=used(b)).status_code==403,'demoda başka dosya reddedilir')
wb=openpyxl.load_workbook(os.path.join(run,'static','ornek',own_data.SAMPLE_FILE)); ok(wb.active.max_row-1==own_data.SAMPLE_ROWS,'örnek dosyanın satır sayısı own_data ile aynı')
n=own_data.SAMPLE_ROWS; sf=dict(name=own_data.SAMPLE_FILE,kind='xlsx',sheet='Hastalar',header=1,rows=n,columns=[dict(id=1,name='yas',label='Yaş',type='numeric',values=[str(40+i%30) for i in range(n)])])
ok(r.post('/kendi-verim/run',json=dict(lang='tr',mode='describe',vars=[dict(var=1,visit=1)],file=sf)).status_code==200,'demoda örnek dosya çalışır')

# --- 6) iz kalmaz
with database.SessionLocal() as db:
    left=[t.name for t in models.Base.metadata.sorted_tables for row in db.execute(t.select()) if 'kohort' in str(row)]
ok(not left and not any(b'kohort' in open(os.path.join(w,x),'rb').read() for w,_,fs in os.walk(run) for x in fs if x.endswith('.db')),'veritabanında dosyadan iz yok')
