"""Rehberli turların adımları. Metin değiştirmek için yalnızca bu dosyayı düzenleyin.

Her adım: hangi sayfa (url), sayfadaki hangi öğe (hedef: CSS seçici), başlık ve metin. Adreslerdeki {..} alanları örnek
çalışmanın kimlikleriyle doldurulur (IDS). tests/scripts/scenario_demo.py her adımın sayfasını ve hedefini denetler.
"""
ROLE_CARDS = [
    {"key": "arastirmaci", "title": "Araştırmacı", "text": "Hasta ekler ve veri girer.",
     "learn": ["Vaka açma ve değer girme", "Aralık uyarısı ve “Veri yok” işareti", "3. ay takibi ve kilitli kayıt", "Kendi dosyanızla analiz"]},
    {"key": "koordinator", "title": "Koordinatör", "text": "Yetkili olduğu çalışmayı yönetir.",
     "learn": ["Form ve zaman noktaları", "Davet, kilitleme, dışa aktarma", "Regresyon, Cox, Kaplan-Meier, ROC ve denetim izi"]},
    {"key": "admin", "title": "Admin", "text": "Tüm sistemi yönetir.",
     "learn": ["Çalışma ve merkez ekleme", "Koordinatör atama, üyelik ve analiz izni", "Regresyon, Cox, Kaplan-Meier, ROC"]},
]

# Örnek çalışma her zaman boş bir veritabanına aynı sırayla kurulduğu için kimlikler sabittir (testle doğrulanır)
IDS = {
    "p": 1, "baslangic": 1, "ay3": 2, "eko": 2, "lab": 4, "kreatinin": 10,
    "a001": 1, "a002": 2, "a004": 4,
    "takip": 3,  # 200 vakalık takip çalışması
}

_CASES = "/project/{p}/cases"
_ANALYSIS = "/project/{takip}/analysis"

# Turda hazır gelen seçimler. Adresin sonundaki #cox gibi ek hem sekmeyi hem bu seçimi açar (static/js/analysis.js).
# Değişkenler "ad" veya "ad@zaman noktası kodu" biçimindedir; kodsuz yazılan başlangıçtır.
EXAMPLES = {
    "table1": {"vars": ["yas", "cinsiyet", "iskemik", "nyha", "lvef", "nt_probnp", "peak_vo2"], "group": "kompozit@son"},
    "regression": {
        "outcome": "kompozit@son", "nested": True,
        "vars": [("yas", {"step": "1", "unit": "custom", "unit_value": "10"}), ("cinsiyet", {"step": "1"}), ("lvef", {"step": "2", "form": "rcs3"}),
                 ("nt_probnp", {"step": "2", "transform": "log10"}), ("peak_vo2", {"step": "3"})],
    },
    "cox": {
        "outcome": "kompozit@son",
        "vars": [("yas", {"unit": "custom", "unit_value": "10"}), "cinsiyet", ("nt_probnp", {"transform": "log10"}), ("peak_vo2", {"form": "rcs3"})],
    },
    "km": {"outcome": "kompozit@son", "group": ("peak_vo2", {"transform": "tertile"}), "tick": "6", "xlim": "36", "times": "12; 24"},
    "roc": {"outcome": "kompozit@son", "vars": [("peak_vo2", {"cut_off": "14"}), "nt_probnp"], "model": ["yas", "peak_vo2", ("nt_probnp", {"transform": "log10"})]},
}

# Koordinatör ve admin turlarının ortak analiz bölümü
_ANALYSIS_STEPS = [
    {"url": _ANALYSIS + "#table1", "target": "[data-tour=analysis]", "title": "Analiz",
     "text": "200 vakalık ikinci örnek çalışma. Her sekme bir analiz türü. Değişkenleri soldan seçip “Analiz et” deyin; burada örnek bir Tablo 1 hazır."},
    {"url": _ANALYSIS + "#regression", "target": "[data-tour=analysis-result]", "title": "Regresyon",
     "text": "Model türü sonuca göre seçilir: lineer, lojistik veya ordinal. Bu örnekte kademeli modeller var; her adımın katkısı LRT ile sınanır."},
    {"url": _ANALYSIS + "#cox", "target": "[data-tour=analysis-result]", "title": "Cox regresyonu",
     "text": "Süre, kayıt ve son görülme tarihinden hesaplanır. Orantılı hazard testi sonuçla birlikte gelir. Aşağı kaydırıp grafiklere bakın."},
    {"url": _ANALYSIS + "#km", "target": "[data-tour=analysis-result]", "title": "Kaplan-Meier",
     "text": "Eksen aralığını ve sonunu soldan değiştirin. Güven aralığı ve risk tablosunu grafiğin üstünden açıp kapatabilirsiniz."},
    {"url": _ANALYSIS + "#roc", "target": "[data-tour=analysis-result]", "title": "ROC",
     "text": "İki belirteç ve bir lojistik model karşılaştırılıyor. Eşik değerinin duyarlılık ve özgüllüğü grafiğin altındaki tabloda."},
    {"url": _ANALYSIS + "#roc", "target": "[data-tour=r-code]", "title": "R kodu ve yapay zekâ",
     "text": "Her analizin R kodunu alıp kendi bilgisayarınızda çalıştırabilirsiniz. Yanındaki düğme, hasta verisi içermeyen bir metni yapay zekâ asistanınız için hazırlar."},
]

STEPS = {
    "arastirmaci": [
        {"url": "/project/{p}", "target": "[data-tour=waiting]", "title": "Özet",
         "text": "Çalışmanızı açınca burası gelir. Yarım kalan kayıtlarınız listede durur; “Vakayı aç” ile kaldığınız yerden devam edersiniz."},
        {"url": _CASES, "target": "[data-tour=matrix]", "title": "Vakalar",
         "text": "Her satır bir hasta. Noktalar doluluğu gösterir: yeşil tamam, yarım sarı eksik, içi boş gri başlanmamış. Yalnızca kendi merkezinizin hastalarını görürsünüz."},
        {"url": _CASES, "target": "[data-tour=new-case]", "title": "Yeni hasta",
         "text": "Yeni hastayı buradan açarsınız. Ad veya T.C. numarası değil, kısa bir kod kullanın."},
        {"url": _CASES + "/{a004}?visit_id={baslangic}&section_id={eko}", "target": "#case-data-form", "title": "Veri girişi",
         "text": "Yarım kalmış bir kayıt. Bölümler üstteki sekmelerde. Sekme değiştirince girdikleriniz kaybolmaz; alttaki Kaydet hepsini birden kaydeder."},
        {"url": _CASES + "/{a004}?visit_id={baslangic}&section_id={lab}", "target": "[data-field='{kreatinin}']", "title": "Aralık uyarısı",
         "text": "Buraya 50 yazmayı deneyin. Beklenmeyen değerde uyarı çıkar; değer doğruysa onaylayıp kaydedebilirsiniz."},
        {"url": _CASES + "/{a004}?visit_id={baslangic}&section_id={lab}", "target": "[data-field='{kreatinin}'] [data-tour=missing]", "title": "Veri yok",
         "text": "Test yapılmadıysa alanı boş bırakmak yerine bunu işaretleyin. Böylece unutulmadığı anlaşılır."},
        {"url": _CASES + "/{a004}?visit_id={ay3}", "target": "[data-tour=visits]", "title": "Takip verisi",
         "text": "3. ay verisini buradan açarsınız. Burada yalnızca tekrarlanan alanlar vardır; yaş yeniden sorulmaz."},
        {"url": _CASES + "/{a001}?visit_id={baslangic}", "target": "[data-tour=locked]", "title": "Kilitli kayıt",
         "text": "Kilitli kaydı görebilir ama değiştiremezsiniz. Düzeltme gerekirse koordinatör kilidi açar."},
        {"url": "/kendi-verim?p={p}", "target": "[data-tour=own]", "title": "Kendi verinizi analiz edin",
         "text": "Kendi Excel dosyanızla aynı analizleri yapabilirsiniz. Dosya saklanmaz. Demoda dosya yüklenmez; “Örnek dosyayla dene”ye basıp adımları izleyin."},
    ],
    "koordinator": [
        {"url": "/dashboard", "target": "[data-tour=projects]", "title": "Çalışmalarınız",
         "text": "Yalnızca size yetki verilen çalışmaları görürsünüz."},
        {"url": "/project/{p}/builder", "target": "[data-tour=add-variable]", "title": "Form tasarımı",
         "text": "Form, bölümlerden ve sorulardan oluşur. Buradan bir soru eklemeyi deneyin."},
        {"url": "/project/{p}/visits", "target": "#schedule-form", "title": "Zaman noktaları",
         "text": "Hangi sorunun ne zaman sorulacağını bu tablodan işaretlersiniz."},
        {"url": "/project/{p}/protocol", "target": "[data-tour=protocol-notes]", "title": "Protokol güncellemeleri",
         "text": "Protokolde bir şey değişince buraya not ekleyin; üyeler Özet sayfasında görür. PDF ve görseller de bu sayfaya yüklenir."},
        {"url": "/project/{p}/members", "target": "[data-tour=invite]", "title": "Araştırmacı daveti",
         "text": "Araştırmacıyı bağlantıyla davet edersiniz. Merkezi siz seçersiniz, şifresini kendisi belirler."},
        {"url": "/project/{p}", "target": "[data-tour=waiting]", "title": "Özet",
         "text": "Kilitlenmeyi bekleyen ve yarım kalan vakalar burada. Verisi tamam olanı bu listeden kilitleyebilirsiniz."},
        {"url": _CASES + "/{a002}?visit_id={ay3}", "target": "[data-tour=lock]", "title": "Kilitleme",
         "text": "Tamamlanan ziyareti kilitlersiniz. Bu hastada Başlangıç kilitli, 3. ay hâlâ açık."},
        {"url": _CASES, "target": "[data-tour=export]", "title": "Dışa aktarma",
         "text": "Yalnızca kilitli veriler iner: SPSS, CSV ve R dosyaları birlikte gelir."},
        *_ANALYSIS_STEPS,
        {"url": "/project/{p}/audit", "target": "[data-tour=audit]", "title": "Denetim izi",
         "text": "Soldan kişiyi seçin: neyi, ne zaman değiştirdiği eski ve yeni değerle görünür. Kilit açıldıktan sonra yapılan değişiklik ayrıca işaretlenir."},
    ],
    "admin": [
        {"url": "/dashboard", "target": "[data-tour=projects]", "title": "Tüm çalışmalar",
         "text": "Admin bütün çalışmaları görür. Koordinatör ise “Boş Çalışma”yı görmez, çünkü ona yetki verilmedi."},
        {"url": "/dashboard", "target": "[data-tour=new-project]", "title": "Yeni çalışma",
         "text": "Yeni çalışmayı yalnızca admin oluşturur."},
        {"url": "/project/{p}/members", "target": "[data-tour=add-site]", "title": "Merkez ekleme",
         "text": "Merkezler tüm çalışmalarda ortaktır. Kişiler bu sayfada merkezlerine göre sıralanır."},
        {"url": "/project/{p}/members", "target": "[data-tour=invite]", "title": "Davet",
         "text": "Merkezin yanındaki “Davet et” tek kullanımlık bağlantı oluşturur. Admin, araştırmacı yerine koordinatör de davet edebilir."},
        {"url": "/project/{p}/members", "target": "[data-tour=edit-person]", "title": "Kişi ayarları",
         "text": "“Düzenle” kutusunda merkez, şifre bağlantısı, koordinatör yapma ve pasife alma var. Pasife alınan kişinin erişimi hemen kapanır, girdiği veriler kalır."},
        {"url": "/project/{p}/members", "target": "[data-tour=edit-person]", "title": "Analiz izni",
         "text": "Aynı kutudan verilir. Analiz tüm merkezleri kapsar; koordinatör dışında kimin analiz yapabileceğine yalnızca admin karar verir."},
        *_ANALYSIS_STEPS,
    ],
}


def steps_for(role: str) -> list:
    return [
        {**step, "url": step["url"].format(**IDS), "target": step["target"].format(**IDS)} for step in STEPS[role]
    ]


def examples(project, visits) -> dict:
    """EXAMPLES içindeki adları bu çalışmanın kimliklerine çevirir. Demo dışında ve öteki çalışmalarda boştur."""
    if project.id != IDS["takip"]:
        return {}
    ids = {v.var_name: v.id for sec in project.sections for v in sec.variables}
    codes = {v.code: v.id for v in visits}
    base = visits[0].id

    def one(item):
        name, more = item if isinstance(item, tuple) else (item, {})
        name, _, code = name.partition("@")
        return {"var": ids[name], "visit": codes[code] if code else base, **more}
    try:
        return {mode: {k: [one(x) for x in v] if isinstance(v, list) else one(v) if k in ("group", "outcome") else v for k, v in ex.items()}
                for mode, ex in EXAMPLES.items()}
    except KeyError:                     # ziyaretçi örnek formdan bir değişkeni silmiş olabilir
        return {}
