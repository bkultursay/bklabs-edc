---
baslik: Analiz ve dışa aktarma
kimler: Herkes
guncelleme: 2026-12-23
ozet: Yerleşik istatistik ekranı ve verinin ZIP olarak indirilmesi.
---

## Analiz

Sol menüdeki **Analiz** sayfasında kod yazmadan analiz yapabilirsiniz. Soldan değişkenleri seçip **Analiz et** deyin.

- Yalnızca **kilitli** veriler kullanılır ve **tüm merkezler** birlikte analiz edilir.
- Sonuçlar hiçbir yere kaydedilmez. Saklamak istediğinizi indirin.
- Sonucun üstünde çalışmadaki vaka sayısı, kaç vakanın neden çıkarıldığı ve kaçının analize girdiği yazar.

### Kimler analiz yapabilir?

Master admin, çalışmanın koordinatörü ve master admin'in izin verdiği araştırmacılar. İzin için master admin **Üyeler ve merkezler** sayfasında kişinin **Düzenle** kutusundaki **Analiz izni ver** düğmesini kullanır. Koordinatör izin veremez. İzni olmayanlar çalışma verisini analiz edemez; **Analiz** onlarda doğrudan [Kendi verim](#kendi-verim) sayfasını açar.

### Kendi verim

Kendi Excel (.xlsx), CSV veya SPSS (.sav) dosyanızla aynı analizleri yapabilirsiniz. Bütün üyelere açıktır. Çalışma verisini analiz etme izniniz varsa sayfa başlığının yanındaki **Çalışma verisi / Kendi verim** düğmesiyle geçersiniz; iki veri birleştirilmez.

**Dosyanız saklanmaz.** Dosya tarayıcınızda açılır. Sunucuya yalnızca o analizde kullandığınız sütunlar gider ve sonuç hesaplanınca silinir. Sayfadan ayrılınca hazırlık da silinir; site sizi önce uyarır.

Dosyanızı hazırlarken:

- İlk satırda sütun adları olsun, her satır bir hasta olsun. 3. ay ölçümü yeni satıra değil yeni sütuna yazılır.
- Var için 1, yok için 0 yazın. Boş hücre "yok" değil, eksik veri sayılır.
- Her hücreye tek bilgi yazın: 120/80 yerine sistolik ve diyastolik diye iki sütun.
- Birimi hücreye değil sütun adına yazın: kreatinin (mg/dL).
- Ad, T.C. numarası, telefon, e-posta ve adres sütunlarını silin.

Sonra üç adım vardır:

1. **Dosya:** En çok 5 MB ve 10.000 satır. Örnek Excel dosyasını indirip biçimine bakabilirsiniz.
2. **Sütunlar:** Kullanacağınız sütunları, tabloda görünecek adlarını, birimlerini, türlerini ve kategori etiketlerini seçin. Kimlik bilgisi olabilecek sütunlar kendiliğinden çıkarılır.
3. **Kontrol:** Site sorunlu hücreleri Excel'deki satır numarasıyla gösterir: sayı sütununda metin, 999 gibi eksik veri kodları, farklı yazılmış kategoriler, belirsiz tarihler. Hepsini yanıtlayınca analiz başlar. Hücreler sitede düzeltilmez; Excel'de düzeltip dosyayı yeniden yükleyebilirsiniz.

R kodu bu sayfada kendi dosyanızı okur ve hazırlıkta yaptığınız seçimleri uygular.

!!! warning "Kimlik denetimi kusursuz değildir"
    Site T.C. numarası, telefon ve e-postayı tanır, kişi adına benzeyen sütunları ayırır. Notların içine yazılmış bir adı ise kaçırabilir. Dosyayı seçmeden önce siz de bakın.

### Analiz türleri

| Sekme | Ne yapar? |
|---|---|
| **Tablo 1** | Seçilen değişkenlerin özeti; istenirse gruplara göre ve p değeriyle. |
| **Tek değişken** | Tanımlayıcı istatistikler, histogram, kutu ve violin grafiği veya bar grafik. |
| **Grup karşılaştırması** | Sayısal sonuçta iki grup için Student t, Welch t ve Mann-Whitney; daha fazla grup için ANOVA (Tukey) ve Kruskal-Wallis (Bonferroni düzeltmeli ikili karşılaştırma). Kategorik sonuçta Pearson ki-kare ve Fisher; 2×2 tabloda odds oranı. |
| **Eşleştirilmiş test** | Aynı hastanın iki ölçümü: eşleştirilmiş t ve Wilcoxon; kategorik değişkende McNemar. |
| **Korelasyon** | Pearson, Spearman ve Kendall. İki değişken seçilirse saçılım grafiği çizilir. |
| **Regresyon** | Sonuca göre lineer, lojistik veya ordinal model. Tek ve çok değişkenli sonuçlar yan yana. |
| **Cox** | Sağkalım süresi için HR, C-indeksi ve orantılı hazard testi. |
| **Kaplan-Meier** | Sağkalım eğrisi, risk tablosu, medyan sağkalım ve log-rank. |
| **ROC** | AUC, eşik değerleri ve belirteçlerin karşılaştırması. |

Tarih ve metin alanları analize girmez; listede soluk görünür.

### Değişkeni dönüştürme

Sayısal bir değişken seçince yanında dönüşüm kutusu çıkar.

- **log10, ln, log2:** Hepsi x + 1 üzerinden hesaplanır; böylece CRP veya BNP'deki 0 değerleri sorun çıkarmaz.
- **Değere göre ikiye böl:** Yazdığınız değer ve üstü ikinci grup olur.
- **Medyan, tertil, quartil:** Sınırlar tablonun altında yazar.

### Değişken türetme

Bir gruplamayı birden çok tabloda kullanacaksanız **Değişken türet** düğmesiyle bir kez tanımlayın. Yeni değişken bütün sekmelerin listesine eklenir.

| Tür | Örnek |
|---|---|
| Medyan, tertil, quartil | LVEF tertilleri: Düşük, Orta, Yüksek |
| Kendi sınır değerlerim | 30; 40 yazınca <30, 30 – <40 ve ≥40 |
| Kategorileri birleştir | NYHA I-II ile III-IV |
| İki ölçüm arasındaki değişim | 3. ay LVEF eksi Başlangıç LVEF, fark veya yüzde |
| İki tarih arasındaki süre | Kayıttan son görülmeye takip süresi, gün veya ay |

- Pencerede grupların aralığını ve hasta sayısını eklemeden önce görürsünüz.
- Medyan, tertil ve quartil sınırları o an **kilitli ve dolu olan tüm vakalardan** hesaplanır. Yeni vaka kilitlendikçe sınırlar değişebilir.
- Türetilen değişkenler kaydedilmez; sayfa yenilenince silinir. Asıl veriyi değiştirmez.

### Tablo 1'de post-hoc ve p (trend)

İkiden çok grup varsa ve genel p 0,05'in altındaysa ikili karşılaştırmalar düzeltilerek yapılır. Hücredeki harf, o grubun hangi gruptan farklı olduğunu gösterir; açıklaması dipnottadır.

**p (trend)** yalnızca sıralı gruplarda hesaplanır. Tertil, quartil ve sınır değerleriyle kurulan gruplar sıralı sayılır. NYHA gibi bir değişkende **Gruplar sıralı** kutusunu işaretleyin.

Tabloyu LVEF gruplarına böldüyseniz LVEF satırında p yerine "—" yazar: gruplar zaten LVEF'e göre kurulduğu için o testin anlamı yoktur.

### Regresyon

Model türünü siz seçmezsiniz, sonuç değişkeni belirler:

| Sonuç | Model | Etki |
|---|---|---|
| Sayısal | Lineer regresyon (GLM, gaussian) | β |
| İki seçenekli | Lojistik regresyon (GLM, binomial) | OR |
| Sıralı, üç veya daha fazla seçenek | Ordinal regresyon (orantılı odds) | OR |

Açıklayıcı değişkenleri işaretleyince her birinin altında ayarları çıkar:

- **Doğrusal veya eğri (RCS):** Eğri seçerseniz ilişkinin doğrusal olup olmadığı ayrıca test edilir (non-linearite). Tablodaki etki Q1'den Q3'e geçişin etkisidir.
- **Etki birimi:** 1 birim, 1 standart sapma veya sizin yazdığınız birim (ör. yaş için 10 yıl).
- **Referans:** Kategorik değişkende hangi grupla karşılaştırılacağı.

Tek değişkenli sonuçlar her değişkenin kendi dolu vakalarıyla, çok değişkenli sonuçlar tüm değişkenleri dolu vakalarla hesaplanır. Kaç vaka kullanıldığı tabloda yazar.

**Kademeli modeller** kutusunu işaretlerseniz her değişkenin hangi modelde ekleneceğini seçersiniz. Bütün modeller aynı vakalarla kurulur, metrikleri (AIC, BIC, R² veya C-istatistiği) yan yana verilir ve LRT ile karşılaştırılır.

**Etkileşim** kutusu iki değişken arasındaki etkileşimi test eder ve etkiyi her alt grupta ayrı verir.

Sayfa değişkenleri sizin yerinize elemez. Olay sayısı azsa, değişkenler birbirini tekrar ediyorsa veya bir varsayım bozuluyorsa sarı kutuda uyarır.

### Cox ve Kaplan-Meier

Takip süresi **kayıt tarihi** ile **son görülme tarihi** arasındaki gündür. Olay geçiren hastada son görülme tarihi olay tarihi olmalıdır. Süreyi forma hazır girdiyseniz **Hazır süre değişkeni** seçeneğini kullanın.

Kaplan-Meier grafiğinde:

- **Eksen aralığı** işaretlerin kaç ayda bir konacağını, **Eksen sonu** grafiğin nerede biteceğini belirler. Eksen sonu yalnızca grafiği keser; hesaplar tüm takip süresiyle yapılır.
- Güven aralığı, risk tablosu, sansür işaretleri ve kümülatif olay oranı grafiğin üstündeki kutulardan açılıp kapatılır.
- İkiden çok grupta ikili log-rank sonuçları Bonferroni ile düzeltilir.

### ROC

Bir veya birden çok sayısal belirteç seçin. Youden eşiği kendiliğinden gelir; kendi eşiğinizi belirtecin altına yazabilirsiniz. Belirteçler DeLong testiyle karşılaştırılır. **Lojistik modelin ROC eğrisini ekle** bölümünden birkaç değişkeni birlikte kullanan bir modelin eğrisini de çizebilirsiniz.

Aynı veriden bulunan eşik iyimserdir; başka bir hasta grubunda doğrulanmalıdır.

### R kodu ve yapay zekâ

Her sonucun üstünde iki düğme vardır:

- **R kodu:** Aynı analizin R betiği. **Tüm Kilitlileri İndir (.zip)** ile inen paketi bir klasöre açın, betiği aynı klasörde çalıştırın.
- **Yapay zekâ için kopyala:** Değişken adları, özet sonuçlar ve R kodundan oluşan bir metin. Asistana yapıştırıp sonuna isteğinizi yazın (ör. "forest plot'u dergi formatına getir").

İkisi de hasta düzeyinde veri içermez. Asistanın verdiği kod sitede değil, kendi bilgisayarınızda çalışır.

!!! warning "Asistana veri dosyası yüklemeyin"
    İndirdiğiniz ZIP'teki dosyalar hasta düzeyindedir. Yapay zekâ asistanına yalnızca bu düğmenin hazırladığı metni verin.

### Eksik veri

Bütün testlerde yalnızca seçilen değişkenlerin hepsi dolu olan vakalar kullanılır (complete-case). **Tablo 1**'de iki seçenek vardır: her değişken kendi dolu vakalarıyla veya yalnızca tüm değişkenleri dolu vakalarla. "Veri yok" işareti eksik sayılır.

### İndirme ve dil

Tablolar **Word** ve **Excel**, grafikler **PNG** ve **SVG** olarak iner. **Türkçe / English** düğmesi tablo ve grafik dilini değiştirir; değişken adları forma yazıldığı gibi kalır.

!!! tip "Parametrik mi, parametrik olmayan mı?"
    Sayfa iki sonucu yan yana verir, sizin yerinize seçmez. Shapiro-Wilk sonucu ve örneklem büyüklüğü karar vermenize yardımcı olur. Tablo 1'de seçim dağılıma göre otomatik yapılabilir.

## Veriyi dışa aktarma (koordinatör)

Dışa aktarma yalnızca koordinatör ve master admin hesabında vardır ve **yalnızca kilitli verileri** içerir.

1. **Vakalar** sayfasını açın.
2. Hepsi için **Kilitlileri indir** düğmesine basın. Yalnızca bazılarını istiyorsanız önce kutularını işaretleyin; düğme **Seçilen 3 vakayı indir** gibi değişir. Dosyalar tek bir .zip olarak iner.

| Dosya | İçerik |
|---|---|
| `dataset.sav` | SPSS dosyası. SPSS, jamovi ve JASP gibi programlarda açılır; değişken ve seçenek etiketleri hazırdır. |
| `dataset_raw.csv` | Vaka başına bir satır (wide). Seçenekler kod olarak (0, 1 gibi) yazılır. |
| `dataset_labeled.csv` | Aynı tablo; seçenekler etiketiyle (Yok, Var gibi) yazılır. |
| `data_dictionary.csv` | Her değişkenin kodu, etiketi, tipi, birimi, seçenekleri ve toplandığı zaman noktaları. |
| `missing_data.csv` | Eksik veri listesi: hangi vakada, hangi zaman noktasında, hangi alan. |
| `load_data.R` | Tabloları R'a okutan, etiketleri ve tarihleri hazırlayan betik. |

Birden çok zaman noktası olan çalışmalarda ayrıca `dataset_long.sav`, `dataset_long_raw.csv` ve `dataset_long_labeled.csv` bulunur.

### Wide mı, long mu?

| Biçim | Satır | Ne için uygun |
|---|---|---|
| Wide (`dataset`) | Vaka başına bir satır: `crea_baslangic`, `crea_ay3` | Eşleştirilmiş testler, tekrarlı ölçüm ANOVA |
| Long (`dataset_long`) | Vaka ve zaman noktası başına bir satır | Karma modeller, zaman grafikleri |

- Yalnızca Başlangıç'ta toplanan değişkenler (yaş, cinsiyet gibi) wide tabloda kendi adıyla yer alır. Long tabloda yalnızca Başlangıç satırında doludur; `load_data.R` bunları diğer satırlara da taşır.
- Kilitli olmayan zaman noktası wide tabloda boş kalır, long tabloda satır olarak yer almaz.

### Eksik veriler

Hem boş alanlar hem de "Veri yok" işaretliler CSV'de `NA`, SPSS dosyasında eksik değerdir. Hangisinin hangisi olduğunu `missing_data.csv` gösterir: **Veri yok**, **Boş** veya **Zaman noktası kilitli değil**.

CSV dosyaları Excel'de Türkçe karakterler bozulmadan açılacak şekilde (UTF-8) hazırlanır. Dışa aktarılan dosyada merkez adı sütunu yoktur.

!!! warning "İndirilen dosya sizin sorumluluğunuzdadır"
    ZIP içindeki veriyi paylaşılan bilgisayarlarda, e-postada veya kontrolsüz bulut klasörlerinde saklamayın. Ayrıntı için [Veri güvenliği](/yardim/veri-guvenligi) sayfasına bakın.
