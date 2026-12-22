---
baslik: Çalışma kurulumu
kimler: Yönetici
guncelleme: 2026-12-22
ozet: Merkez, çalışma, form, davet ve protokol sayfasını hazırlama.
---

Bu sayfadaki adımlar master admin veya koordinatör hesabıyla yapılır. Önerilen sıra: merkezler, çalışma, form, davetler.

**Kim neyi yapar?** Çalışmayı yalnızca **Master Admin** oluşturur. Koordinatör, kendisine yetki verilen çalışmalarda form, davet, kilit, dışa aktarma ve Denetim İzi işlemlerini yapar; başka çalışmaları görmez. **Merkezler** tüm çalışmalarda ortaktır: koordinatör merkez ekleyebilir, merkezi yeniden adlandırma ve silme yalnızca Master Admin'dedir.

### Koordinatör ekleme (Master Admin)

- **Davetle:** Davet bağlantısı oluştururken **Rol** alanından *Koordinatör*'ü seçin. Kişi bağlantıyla kayıt olunca o çalışmanın koordinatörü olur. Başka çalışmalara **Üyeler** düğmesiyle yetki verirsiniz.
- **Mevcut kullanıcıyı yükseltme:** **Araştırmacılar & Merkezler** tablosunda kişinin satırındaki **Koordinatör yap** bağlantısını kullanın. Geri almak için **Araştırmacı yap**. Rol değişince kişinin açık oturumu kapanır; yeniden giriş yapar.

## 1. Merkezleri ekleyin

**Araştırmacılar & Merkezler** bölümünde ("Çalışmalar" panelinin sol menüsü):

- Yeni merkez için adı yazıp **+ Merkez Ekle** düğmesine basın. Aynı isimde iki merkez olamaz.
- Merkez adını değiştirmek için **Adı Güncelle**, silmek için **Sil** düğmesini kullanın. Merkeze bağlı üye veya vaka varsa silinemez; önce onları başka merkeze taşıyın.
- Kayıtlı bir araştırmacıyı bir merkeze atamak için kullanıcı satırında merkezi seçip **Kaydet** deyin.

## 2. Çalışmayı oluşturun

**Çalışmalar** bölümünde **Yeni Proje** düğmesine basın.

- **Proje Adı:** Çalışmanın adı.
- **Merkezler Arası Görünüm:** Varsayılan olarak kapalıdır; araştırmacılar yalnızca kendi merkezlerinin vakalarını görür. Açılırsa araştırmacılar tüm merkezlerin vakalarını **salt okunur** görür. Bu ayarı daha sonra çalışma listesindeki **Merkez Görünümü** düğmesine basarak değiştirebilirsiniz.

Çalışma listesinde her satırda üye sayısı, form bölümü sayısı, değişken ve vaka sayısı görünür. Çalışmanın üyelerini **Üyeler** düğmesiyle belirler, **Yetkileri Kaydet** ile kaydedersiniz.

## 3. Formu tasarlayın

Çalışma satırındaki **Form Tasarla** düğmesi (ya da proje sol menüsünde **Form Tasarımı**) form tasarımcısını açar. Form, **bölümlerden** (sekmeler) ve her bölümün içindeki **değişkenlerden** oluşur.

### Bölüm ekleme

Üstteki kutuya bölüm adını ("Demografik", "Laboratuvar" gibi) yazıp **Bölüm Ekle** deyin. Bölüm sırasını sekmedeki **‹ ›** düğmeleriyle değiştirebilirsiniz; **×** düğmesi bölümü siler.

### Değişken ekleme

Bir bölümü seçip sol paneldeki alanları doldurun:

| Alan | Açıklama |
|---|---|
| Form Etiketi | Veri giriş ekranında görünen ad. |
| Değişken Kodu | Dışa aktarılan dosyadaki sütun adı. Küçük harfle başlamalı; yalnızca İngilizce küçük harf, rakam ve alt çizgi (`_`) içermeli; en fazla 64 karakter olmalıdır. Projede benzersizdir. `record_id`, `case_code`, `entered_by`, `created_at`, `visit_order`, `visit_code` ve `visit_name` ayrılmıştır. |
| Değişken Tipi | Sayısal, Tek Seçim, Tarih, Kısa Metin. |
| Birim | İsteğe bağlı (mmHg, mg/dL gibi). Yalnızca sayısal değişkenlerde anlamlıdır. |
| Min / Max Uyarı Sınırı | İsteğe bağlı. Sınır dışı değer girilince uyarı çıkar; araştırmacı değeri kontrol ettiğini onaylayarak yine de kaydedebilir. |
| Görünüm Tipi | Tek seçimde radyo düğmeleri veya açılır liste. |
| Seçenekler | **Kod = Etiket** biçiminde en az iki seçenek. Kodlar benzersiz tam sayılar olmalıdır (örneğin 0 = Yok, 1 = Var). |

**Değişkeni Ekle** ile kaydedin. Değişkenin sırasını satırdaki **↑ ↓** okları, ayarlarını **Düzenle** düğmesi değiştirir. **Formu Önizle** düğmesi formun araştırmacıya nasıl görüneceğini gösterir.

!!! note "Veri girildikten sonra"
    Verisi girilmiş bir değişkenin **tipi değiştirilemez** ve kullanılmış bir seçenek kodu silinemez. Bu, kayıtlı verinin bozulmasını önler. Etiketi, birimi ve sınırları her zaman değiştirebilirsiniz.

### Değişken veya bölüm silme

- Hiç veri girilmemiş bir değişken **Sil** ile tamamen silinir.
- Verisi girilmiş bir değişken silinmez, **arşivlenir**: veriler saklanır, ancak değişken formda, analizde ve dışa aktarmada görünmez. Arşivlenenler sayfanın altındaki **Arşivlenen Değişkenler** listesinde durur ve **Geri Yükle** ile geri getirilir.
- Bölüm silindiğinde aynı kural uygulanır: içinde verisi olan değişkenler varsa bölüm de arşivlenir.

### Zaman noktaları (tekrarlı ölçüm)

Aynı hastadan belirli zamanlarda tekrar veri topluyorsanız proje sol menüsündeki **Zaman Noktaları** sayfasını kullanın. Tek seferlik veri toplayan çalışmalarda bu sayfaya hiç dokunmanız gerekmez.

1. Her çalışma **Başlangıç** ile gelir. "3. ay", "6. ay", "Final" gibi zaman noktalarını ekleyin. Tarih veya gün girilmez, gecikme hesaplanmaz.
2. **Kısa kod** isteğe bağlıdır ve dışa aktarılan sütun adlarının sonuna eklenir: `ay3` yazarsanız `kreatinin_ay3` olur.
3. Alttaki tabloda her değişken için hangi zaman noktalarında veri girileceğini işaretleyip **Tabloyu Kaydet** deyin. **tümü** bağlantısı bölümün tamamını seçer.

- Yeni zaman noktasını eklerken **"3. ay ile aynı değişkenler"** gibi bir seçenekle işaretleri başka bir zaman noktasından alabilirsiniz. Yalnızca hangi alanların toplandığı kopyalanır, hastaların değerleri kopyalanmaz.
- Boş başlayan zaman noktası en az bir değişken işaretlenene kadar vaka formunda görünmez.
- **Yalnızca 3. ayda toplanan yeni bir değişken** için Form Tasarımı'nda değişkeni eklerken **Zaman Noktası** listesinden "3. ay"ı seçin. Seçmezseniz Başlangıç'a eklenir.
- Başlangıç'ta da toplanan bir ölçüm (örneğin kreatinin) için yeni değişken açmayın, tabloda işaretleyin. Ayrı değişken açarsanız ölçümler zaman içinde karşılaştırılamaz.
- Veri girilmiş bir işaret kaldırılamaz (soluk görünür); verisi veya kilidi olan zaman noktası silinemez. Başlangıç silinemez ama adı değiştirilebilir.

## 4. Araştırmacıları davet edin

**Davet Bağlantıları** bölümünde:

1. Projeyi ve merkezi seçin. İsterseniz kimin için olduğunu hatırlamak amacıyla **E-posta Notu** alanını doldurun. Bu not yalnızca sizin içindir; bağlantıyı o adrese kısıtlamaz, bağlantıya sahip herkes kayıt olabilir.
2. **Davet Linki Oluştur** düğmesine basın.
3. Listede **Linki Kopyala** ile bağlantıyı kopyalayıp kişiye iletin.

Bağlantı **7 gün** geçerli ve tek kullanımlıktır. Listede durumu **Aktif**, **Kullanıldı** veya **Süresi Doldu** olarak görürsünüz. Davetle kayıt olan kişi, davet edildiği çalışmaya ve merkeze otomatik eklenir. Davet bağlantısı oluşturabilmek için önce en az bir merkez eklenmiş olmalıdır.

## 5. Şifre sıfırlama bağlantısı

Şifresini unutan bir araştırmacı için **Araştırmacılar & Merkezler** tablosundaki **Sıfırlama bağlantısı** düğmesine basın. Oluşan bağlantı 24 saat geçerli ve tek kullanımlıktır; **Bekleyen Şifre Sıfırlama Bağlantıları** listesinden **Linki Kopyala** ile kopyalayıp kişiye iletin. Yeni bir bağlantı oluşturulursa eskisi geçersiz olur. Koordinatör hesapları için sıfırlama bağlantısını yalnızca Master Admin üretir. Koordinatör, yalnızca kendi çalışmalarındaki araştırmacılar için üretebilir.

## 6. Hesabı pasife alma

Çalışmadan ayrılan bir kişinin erişimini kapatmak için **Araştırmacılar & Merkezler** tablosunda kişinin satırındaki **Pasife Al** düğmesini kullanın.

- Pasif kullanıcı giriş yapamaz; açık oturumları **hemen** kapanır.
- Vakaları ve [Denetim İzi](/yardim/denetim-izi) kayıtları olduğu gibi korunur. Hesap silinmez.
- Satırda **Pasif** rozeti görünür; **Etkinleştir** düğmesiyle istediğiniz zaman geri açabilirsiniz. Etkinleştirilen kişi yeniden giriş yapmalıdır.
- **Master Admin** hesabı ve kendi hesabınız pasife alınamaz. Koordinatör hesaplarını yalnızca Master Admin pasife alabilir; koordinatör yalnızca kendi çalışmalarındaki araştırmacıları pasife alabilir.

## 7. Protokol ve kriterler sayfası

Proje sol menüsündeki **Protokol & Kriterler** sayfasını tüm üyeler görür; yalnızca koordinatör **Protokolü Düzenle** düğmesiyle değiştirebilir.

- **Çalışma Özeti:** Amaç, tasarım ve veri girişi için kısa hatırlatmalar.
- **Dahil Edilme / Dışlama Kriterleri:** Her satıra bir madde yazın.
- **Akış Şeması Görseli:** PNG, JPG veya WEBP; en fazla 5 MB. SVG dosyaları güvenlik nedeniyle kabul edilmez.
