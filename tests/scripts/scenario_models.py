"""Regresyon, Cox, Kaplan-Meier, ROC ve R kodu: sonuçlar R ile aynı mı, hatalı seçimler açıklamalı mı, tur örnekleri çalışıyor mu?

R_REF değerleri demo_data/sagkalim.csv üzerinde R 4.6.0 ile hesaplanmıştır (lm, glm, MASS::polr, brant, survival::coxph + cox.zph, survfit, survdiff,
rms::rcs / anova / summary, pROC). Ekrandaki “R kodu” düğmesinin verdiği betikler de aynı sürümde çalıştırılıp karşılaştırılmıştır.
"""
import sys, os, io, json, re, tempfile
run=sys.argv[1]; os.chdir(tempfile.gettempdir()); sys.path.insert(0, run)
import warnings; warnings.filterwarnings('ignore')
import main, demo_tour
import numpy as np, stats_models as sm
from fastapi.testclient import TestClient as T
def ok(c,m): print(('OK   ' if c else 'FAIL ')+m)
c=T(main.app, follow_redirects=False, base_url='http://testserver', headers={'origin':'http://testserver'})
c.post('/demo/start',data={'role':'koordinator'}); page=c.get('/project/3/analysis').text
S=json.loads(re.search(r'id="an-setup">(.*?)</script>',page,re.S).group(1)); ID={v['label']:v for v in S['variables']}; VIS={v['name']:v['id'] for v in S['visits']}
def v(label,visit='Başlangıç',**k): return {'var':ID[label]['id'],'visit':VIS[visit],**k}
def post(path='run',lang='en',space=S['space'],**k): return c.post('/project/3/analysis/'+path,json={'lang':lang,'space':space,**k})
def run_(**k): r=post(**k); return r.json()
def text(j): return '\n'.join(' '.join(r) for t in j.get('tables',[]) for r in t['rows'])+'\n'+'\n'.join(n for t in j.get('tables',[]) for n in t['notes'])+'\n'+'\n'.join(j.get('warnings',[]))+j.get('error','')
K=v('Kompozit sonlanım (ölüm, LVAD veya nakil)','Son durum'); NY=v('NYHA sınıfı'); BNP=v('NT-proBNP',transform='log10')
TM=dict(kind='dates',first=v('Kayıt tarihi'),second=v('Son görülme tarihi','Son durum'))
X=[v('LVEF',form='rcs4',step=1),v('Yaş',unit='custom',unit_value='10',step=2),v('Cinsiyet',step=2),v('NYHA sınıfı',ref='1',step=3),dict(BNP,step=3)]

# --- 1) R ile karşılaştırma
R_REF=[
 ('lineer: RCS, kısmi F, LRT, AIC/BIC, VIF, etkileşim',dict(mode='regression',outcome=v('Peak VO₂'),vars=X,nested=True,interaction=[0,2]),
  ['−0.09 (−1.07, 0.89) 0.531','0.485','−0.83 (−1.15, −0.51) <0.001','−2.11 (−3.35, −0.87) <0.001','−1.61 (−2.69, −0.53) 0.004','Adjusted R² −0.005 0.097 0.241','Residual standard error 2.789 2.642 2.423','AIC 925.1 906.8 877.0','BIC 941.3 929.4 909.4','χ² = 22.30 2 <0.001 F(2, 182) = 11.46','χ² = 35.75 3 <0.001 F(3, 179) = 12.50','F(3, 176) = 0.91, p = 0.436','NYHA sınıfı, Başlangıç 1.17']),
 ('lojistik: OR, Wald, LRT, AIC/BIC, etkileşim',dict(mode='regression',outcome=K,vars=X,nested=True,interaction=[1,2]),
  ['0.77 (0.31, 1.94) 0.928','0.798','1.47 (1.08, 2.01) 0.015','1.40 (0.67, 2.91) 0.374','1.91 (0.63, 5.81) 0.256','2.20 (0.80, 6.05) 0.127','AIC 237.8 235.2 235.0','BIC 250.7 254.6 264.1','χ² = 6.55 2 0.038','χ² = 6.26 3 0.100','χ² = 1.18, df = 1, p = 0.278']),
 ('medyandan bölünmüş sonuç, 1 SS, T3 referans',dict(mode='regression',outcome=v('Peak VO₂',transform='median'),vars=[v('Yaş',unit='sd'),v('NT-proBNP',transform='tertile',ref='2')]),['0.52 (0.37, 0.73) <0.001','4.46 (2.00, 9.95) <0.001','3.98 (1.82, 8.67) <0.001','AIC 239.4']),
 ('ordinal ve Brant',dict(mode='regression',outcome=NY,vars=[v('LVEF',unit='sd'),v('Yaş'),v('Cinsiyet')]),['0.52 (0.39, 0.70) <0.001','0.70 (0.37, 1.32) 0.270','AIC 384.1','BIC 400.6','−187.04','χ² = 1.13, df = 3 0.769']),
 ('Cox: HR, C-indeksi, zph, LRT, etkileşim',dict(mode='cox',time=TM,outcome=K,vars=X,nested=True,interaction=[1,2]),
  ['188 / 57','0.90 (0.42, 1.92) 0.949','0.836','1.30 (1.02, 1.66) 0.036','2.20 (0.91, 5.35) 0.081','2.44 (1.05, 5.66) 0.039','0.527 0.566 0.657','AIC 557.3 556.6 550.3','BIC 563.5 566.9 566.7','χ² = 4.70 2 0.095','χ² = 12.33 3 0.006','χ² = 2.59, df = 1, p = 0.107','χ² = 7.75, df = 1 0.005','χ² = 6.74, df = 2 0.034','χ² = 18.58, df = 8 0.017']),
 ('Kaplan-Meier: medyan, 12/24 ay, log-rank, trend, ikili',dict(mode='km',time=TM,outcome=K,group=NY,ordered=True,options=dict(tick='6',xlim='24',times=['12','24'])),
  ['III 94 29 not reached (37.3, —) 82.6% (75.2, 90.7) 68.6% (59.3, 79.4)','IV 27 12 23.0 (14.5, —) 66.0% (50.1, 86.9) 43.3% (24.0, 78.0)','27.7 months (95% CI 24.8, 30.0)','χ² = 10.012 2 0.007','χ² = 8.368 1 0.004','II − III 0.164 0.491','III − IV 0.047 0.141']),
 ('ROC: AUC, DeLong, Youden, model',dict(mode='roc',outcome=K,vars=[v('Peak VO₂',cut_off='14'),v('NT-proBNP')],model=[v('Peak VO₂'),BNP,v('Yaş')]),
  ['0.678 (0.592, 0.764)','0.582 (0.488, 0.677)','0.700 (0.615, 0.784)','1.645 0.100','−0.988 0.323','−2.303 0.021','≤ 14.55 (Youden) 77.8','51.6 (42.5, 60.6) 40.8','≤ 14 (user-defined) 68.5','≥ 3487 (Youden) 29.6','≥ 0.315 (Youden) 61.1']),
]
for name,req,want in R_REF:
    r=post(**req); j=r.json(); t=text(j); miss=[x for x in want if x not in t]; ok(r.status_code==200 and not miss,f'R ile aynı: {name} {miss}{j.get("error","")}')
raw=json.dumps([run_(**r[1]) for r in R_REF]); ok('sk-a-' not in raw and 'demo-' not in raw,'yanıtta vaka kodu yok')

# --- 2) vaka sayıları: tek değişkenli kendi, çok değişkenli ortak dolu vakalar
j=run_(mode='cox',time=TM,outcome=K,vars=[v('Yaş'),v('Peak VO₂'),v('NT-proBNP')]); rows=j['tables'][0]['rows']; ok([r[1] for r in rows]==['192 / 58','184 / 55','188 / 57'] and [r[1] for r in j['flow']['rows']]==[200,8,12,180],f'n ve olay ayrı gösterilir {[r[1] for r in rows]}')
j=run_(mode='regression',outcome=K,vars=X,nested=True); ok(j['tables'][2]['rows'][0][1:]==['188']*3,'kademeli modellerin hepsi aynı vakalarla')
a,b=[run_(mode='km',time=TM,outcome=K,options=dict(tick='6',xlim=x)) for x in ('','12')]; ok([t['rows'] for t in a['tables']]==[t['rows'] for t in b['tables']] and b['figures'][0]['end']==12 and any('truncated' in n for n in b['tables'][0]['notes']),'eksen sonu yalnızca grafiği keser')
ok(b['figures'][0]['ticks']==[0,6,12] and b['figures'][0]['groups'][0]['risk'][0]==192,'risk tablosu eksen aralığına göre')
u=[run_(mode='regression',outcome=v('Peak VO₂'),vars=[v('Yaş',**k)])['tables'][0]['rows'][0][4] for k in ({},dict(unit='custom',unit_value='10'))]; ok(u[0].startswith('−0.08') and u[1].startswith('−0.78'),f'etki birimi {u}')
e=[run_(mode='regression',outcome=K,event=x,vars=[v('Yaş')])['tables'][0]['rows'][0][4].split()[0] for x in ('1','0')]; ok(abs(float(e[0])*float(e[1])-1)<.02,f'olay seçeneği değişince OR tersine döner {e}')
ln=dict(id='d1',name='Ay',kind='interval',unit='months',first=TM['first'],second=TM['second']); q=[run_(mode='cox',time=t,outcome=K,vars=[v('Yaş')],derived=[ln])['tables'][0]['rows'] for t in (TM,dict(kind='variable',source={'var':'d1'},unit='months'))]; ok(q[0]==q[1],'hazır süre değişkeni aynı sonucu verir')
late=run_(mode='km',time=TM,outcome=K,group=v('LVEF','3. ay',transform='median')); ok('only patients who reached that visit' in text(late),'takip değişkenine göre grupta dipnot'); ok('only patients who reached' not in text(run_(mode='km',time=TM,outcome=K,group=v('LVEF',transform='median'))),'başlangıç grubunda dipnot yok')
f=run_(mode='regression',outcome=K,vars=X,interaction=[0,3]); kinds=[x['kind'] for x in f['figures']]; ok(kinds[:3]==['forest','effects','importance'],f'grafikler {kinds}')

# --- 3) hatalı seçimler açıklamalı 400 verir
err=lambda **k:(lambda r:(r.status_code,r.json().get('error','')))(post(**k))
for name,req,word in [('sonuç yok',dict(mode='regression',vars=X),'Sonuç'),('açıklayıcı yok',dict(mode='regression',outcome=K,vars=[]),'en az bir'),('sonuç açıklayıcı',dict(mode='regression',outcome=K,vars=[K]),'kendisi'),('Cox: süre yok',dict(mode='cox',outcome=K,vars=X),'süre'),
    ('Cox: tarih yok',dict(mode='cox',time=dict(kind='dates'),outcome=K,vars=X),'tarih'),('Cox: hazır süre yok',dict(mode='km',time=dict(kind='variable'),outcome=K),'süre'),('Cox: olay yok',dict(mode='cox',time=TM,vars=X),'Olay'),('Cox: olay NYHA',dict(mode='cox',time=TM,outcome=NY,vars=[v('Yaş')]),'iki seçenekli'),
    ('ROC: kategorik belirteç',dict(mode='roc',outcome=K,vars=[v('Cinsiyet')]),'sayısal'),('ROC: 4 sınıflı sonuç',dict(mode='roc',outcome=NY,vars=[v('LVEF')]),'iki seçenekli'),('ROC: belirteç yok',dict(mode='roc',outcome=K,vars=[]),'belirteç'),('ROC: bozuk eşik',dict(mode='roc',outcome=K,vars=[v('LVEF',cut_off='x')]),'sayı'),
    ('KM: sayısal grup',dict(mode='km',time=TM,outcome=K,group=v('LVEF')),'bölme'),('KM: aralık 0',dict(mode='km',time=TM,outcome=K,options=dict(tick='0')),'0'),('KM: çok küçük aralık',dict(mode='km',time=TM,outcome=K,options=dict(tick='0,1')),'küçük'),('KM: bozuk ay',dict(mode='km',time=TM,outcome=K,options=dict(times=['a'])),'sayı'),
    ('birim 0',dict(mode='regression',outcome=K,vars=[v('Yaş',unit='custom',unit_value='0')]),'0 olamaz'),('birim boş',dict(mode='regression',outcome=K,vars=[v('Yaş',unit='custom')]),'sayı'),('aynı değişken iki kez',dict(mode='regression',outcome=K,vars=[v('Yaş'),v('Yaş')]),'tekrarı'),('tam bağımlı',dict(mode='regression',outcome=K,vars=[v('Yaş'),v('Yaş',transform='log10'),v('Yaş',transform='median')]),''),
    ('etkileşim kendisiyle',dict(mode='regression',outcome=K,vars=X,interaction=[1,1]),'farklı'),('etkileşim dışarıdan',dict(mode='regression',outcome=K,vars=X,interaction=[0,9]),'farklı'),('tek adımlı kademeli',dict(mode='regression',outcome=K,vars=[v('Yaş')],nested=True),'')]:
    s,e=err(**req); ok((s==400 and word.lower() in e.lower() and len(e)>10) if word else s in (200,400),f'{name}: {s} {e[:90]}')
for bad in ([1],{'a':1},'x',None,[[]]):
    s={err(mode=m,outcome=bad,vars=bad,time=bad,group=bad,model=bad,options=bad,interaction=bad,derived=bad)[0] for m in ('regression','cox','km','roc')}; ok(s<={400},f'bozuk istek 500 vermez {str(bad)[:12]} {s}')

# --- 4) R kodu ve yapay zekâ metni
for name,req,_ in R_REF:
    r=post('code',lang='tr',**req); a=r.json(); code,prompt=a.get('code',''),a.get('prompt','')
    ok(r.status_code==200 and 'source("load_data.R")' in code and code in prompt.replace('```','') + code and code.count('(')==code.count(')') and code.count('"')%2==0,f'R kodu: {name[:20]}')
    ok('sk-a-' not in prompt and 'Hasta düzeyinde' not in prompt and 'hasta düzeyinde veri vermeyeceğim' in prompt and 'Sonuçlar:' in prompt,f'yapay zekâ metni hasta verisi içermez: {name[:20]}')
import zipfile
z=c.post('/project/3/export',data={'export_mode':'all'}); z=z if z.content[:2]==b'PK' else None
code=post('code',**R_REF[4][1]).json()['code']; ok('rcs(lvef_baslangic, c(15, 22, 25, 33))' in code and 'coxph(Surv(' in code and 'I(yas / 10)' in code,'düğümler ve birim kodda açık yazılır')
if z is not None:
    head=zipfile.ZipFile(io.BytesIO(z.content)).read('dataset_raw.csv').decode('utf-8-sig').split('\n')[0].strip().split(','); used=set(re.findall(r'df\$(\w+)',code))-set(re.findall(r'df\$(\w+)(?:\[[^\]]*\])? <-',code)); ok(used<=set(head),f'koddaki sütunlar dışa aktarma dosyasında var {used-set(head)}')
else: ok(False,'dışa aktarma bulunamadı')
for m in ('table1','describe','compare','paired','correlation'):
    q=dict(table1=dict(vars=[v('Yaş'),v('Cinsiyet')],group=K),describe=dict(vars=[v('Yaş')]),compare=dict(vars=[v('Yaş')],group=NY),paired=dict(vars=[v('LVEF'),v('LVEF','3. ay')]),correlation=dict(vars=[v('Yaş'),v('LVEF')]))[m]; ok(post('code',mode=m,**q).status_code==200,f'R kodu: {m}')
for kind in ('docx','xlsx'): ok(all(post('download/'+kind,**r[1]).status_code==200 for r in R_REF),f'{kind} indirilir')

# --- 5) tur örnekleri: hazır seçimler gerçekten sonuç verir
ok(set(S['examples'])==set(demo_tour.EXAMPLES),'demo sayfasında örnek seçimler var'); ok(json.loads(re.search(r'id="an-setup">(.*?)</script>',c.get('/project/1/analysis').text,re.S).group(1))['examples']=={},'öteki çalışmada örnek yok')
for m,ex in S['examples'].items():
    more=dict(time=TM) if m in ('cox','km') else {}; ok(post(mode=m,**ex,**more).status_code==200,f'örnek: {m}')
hashes={s['url'].split('#')[1] for r in ('koordinator','admin') for s in demo_tour.steps_for(r) if '/analysis' in s['url']}; ok({'regression','cox','km','roc'}<=hashes and not any('/analysis' in s['url'] for s in demo_tour.steps_for('arastirmaci')),'yeni analizler koordinatör ve admin turunda, araştırmacıda yok')

# --- 6) uç durumlar: ayrışma, eşit değerler
x=np.arange(20.)
for name,fn in (('tam ayrışma',lambda:sm.logistic(x[:,None],(x>9).astype(float))),('sabit sütun',lambda:sm.linear(np.ones((20,1)),x)),('olaysız Cox',lambda:sm.cox(x[:,None],x+1,np.zeros(20)))):
    try: fn(); ok(False,name)
    except sm.ModelError as ex: ok(True,f'{name}: açıklanabilir hata ({ex})')
    except Exception as ex: ok(False,f'{name}: {type(ex).__name__} {ex}')
