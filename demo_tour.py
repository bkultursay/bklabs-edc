"""Rehberli turların adımları. Metin değiştirmek için yalnızca bu dosyayı düzenleyin.

Her adım: hangi sayfa (url), sayfadaki hangi öğe (hedef: CSS seçici), başlık ve metin. Adreslerdeki {..} alanları örnek
çalışmanın kimlikleriyle doldurulur (IDS). tests/scripts/scenario_demo.py her adımın sayfasını ve hedefini denetler.
"""
ROLE_CARDS = [
    {"key": "arastirmaci", "title": "Araştırmacı", "text": "Hasta ekler ve veri girer.",
     "learn": ["Vaka açma ve değer girme", "Aralık uyarısı ve “Veri yok” işareti", "3. ay takibi ve kilitli kayıt"]},
    {"key": "koordinator", "title": "Koordinatör", "text": "Yetkili olduğu çalışmayı yönetir.",
     "learn": ["Form ve zaman noktaları", "Davet, kilitleme, dışa aktarma", "Analiz ve denetim izi"]},
    {"key": "admin", "title": "Admin", "text": "Tüm sistemi yönetir.",
     "learn": ["Çalışma ve merkez ekleme", "Koordinatör atama, üyelik ve analiz izni", "Hesabı pasife alma"]},
]

# Örnek çalışma her zaman boş bir veritabanına aynı sırayla kurulduğu için kimlikler sabittir (testle doğrulanır)
IDS = {
    "p": 1, "baslangic": 1, "ay3": 2, "eko": 2, "lab": 4, "kreatinin": 10,
    "a001": 1, "a002": 2, "a004": 4,
    "takip": 3,  # 200 vakalık takip çalışması
}

_CASES = "/project/{p}/cases"

STEPS = {
    "arastirmaci": [
        {"url": _CASES, "target": "[data-tour=matrix]", "title": "Vaka matrisi",
         "text": "Her satır bir hasta. Noktalar doluluğu gösterir: yeşil tamam, sarı kısmen, gri boş. Yalnızca kendi merkezinizin hastalarını görürsünüz."},
        {"url": _CASES, "target": "[data-tour=new-case]", "title": "Yeni hasta",
         "text": "Yeni hastayı buradan açarsınız. Ad veya T.C. numarası değil, kısa bir kod kullanın."},
        {"url": _CASES + "/{a004}?visit_id={baslangic}&section_id={eko}", "target": "#case-data-form", "title": "Veri girişi",
         "text": "Yarım kalmış bir kayıt. Soldan bölüm seçip alanları doldurun, sonra kaydedin."},
        {"url": _CASES + "/{a004}?visit_id={baslangic}&section_id={lab}", "target": "[data-field='{kreatinin}']", "title": "Aralık uyarısı",
         "text": "Buraya 50 yazmayı deneyin. Beklenmeyen değerde uyarı çıkar; değer doğruysa onaylayıp kaydedebilirsiniz."},
        {"url": _CASES + "/{a004}?visit_id={baslangic}&section_id={lab}", "target": "[data-field='{kreatinin}'] [data-tour=missing]", "title": "Veri yok",
         "text": "Test yapılmadıysa alanı boş bırakmak yerine bunu işaretleyin. Böylece unutulmadığı anlaşılır."},
        {"url": _CASES + "/{a004}?visit_id={ay3}", "target": "[data-tour=visits]", "title": "Takip verisi",
         "text": "3. ay verisi ayrı sekmeye girilir. Burada yalnızca tekrarlanan alanlar vardır; yaş yeniden sorulmaz."},
        {"url": _CASES + "/{a001}?visit_id={baslangic}", "target": "[data-tour=locked]", "title": "Kilitli kayıt",
         "text": "Kilitli kaydı görebilir ama değiştiremezsiniz. Düzeltme gerekirse koordinatör kilidi açar."},
    ],
    "koordinator": [
        {"url": "/dashboard", "target": "[data-tour=projects]", "title": "Çalışmalarınız",
         "text": "Yalnızca size yetki verilen çalışmaları görürsünüz."},
        {"url": "/project/{p}/builder", "target": "[data-tour=add-variable]", "title": "Form tasarımı",
         "text": "Form, bölümlerden ve değişkenlerden oluşur. Buradan bir değişken eklemeyi deneyin."},
        {"url": "/project/{p}/visits", "target": "#schedule-form", "title": "Zaman noktaları",
         "text": "Hangi değişkenin ne zaman girileceğini bu tablodan işaretlersiniz."},
        {"url": "/dashboard#invites", "target": "[data-tour=invite]", "title": "Araştırmacı daveti",
         "text": "Araştırmacıyı bağlantıyla davet edersiniz. Merkezi siz seçersiniz, şifresini kendisi belirler."},
        {"url": _CASES + "/{a002}?visit_id={ay3}", "target": "[data-tour=lock]", "title": "Kilitleme",
         "text": "Tamamlanan ziyareti kilitlersiniz. Bu hastada Başlangıç kilitli, 3. ay hâlâ açık."},
        {"url": _CASES, "target": "[data-tour=export]", "title": "Dışa aktarma",
         "text": "Yalnızca kilitli veriler iner: SPSS, CSV ve R dosyaları birlikte gelir."},
        {"url": "/project/{takip}/analysis", "target": "[data-tour=analysis]", "title": "Analiz",
         "text": "200 vakalık ikinci örnek çalışma. Değişken ve grup seçip “Analiz et” deyin; tabloyu Word, grafiği PNG olarak indirebilirsiniz."},
        {"url": "/project/{p}/audit", "target": "[data-tour=audit]", "title": "Denetim izi",
         "text": "Kim, neyi, ne zaman değiştirdi: eski ve yeni değer burada durur."},
    ],
    "admin": [
        {"url": "/dashboard", "target": "[data-tour=projects]", "title": "Tüm çalışmalar",
         "text": "Admin bütün çalışmaları görür. Koordinatör ise “Boş Çalışma”yı görmez, çünkü ona yetki verilmedi."},
        {"url": "/dashboard", "target": "[data-tour=new-project]", "title": "Yeni çalışma",
         "text": "Yeni çalışmayı yalnızca admin oluşturur."},
        {"url": "/dashboard#users", "target": "[data-tour=add-site]", "title": "Merkez ekleme",
         "text": "Merkezler tüm çalışmalarda ortaktır."},
        {"url": "/dashboard#users", "target": "[data-tour=promote]", "title": "Koordinatör atama",
         "text": "Kayıtlı bir araştırmacıyı koordinatör yapabilir, isterseniz geri alabilirsiniz."},
        {"url": "/dashboard", "target": "[data-tour=members]", "title": "Üyeler",
         "text": "Kimin hangi çalışmaya erişeceğini buradan belirlersiniz."},
        {"url": "/dashboard", "target": "[data-tour=analysts]", "title": "Analiz izni",
         "text": "Analiz tüm merkezleri kapsar. Koordinatör dışında kimin analiz yapabileceğine yalnızca admin karar verir."},
        {"url": "/dashboard#users", "target": "[data-tour=deactivate]", "title": "Pasife alma",
         "text": "Ayrılan kişinin erişimi hemen kapanır, girdiği veriler kalır."},
    ],
}


def steps_for(role: str) -> list:
    return [
        {**step, "url": step["url"].format(**IDS), "target": step["target"].format(**IDS)} for step in STEPS[role]
    ]
