---
baslik: Analiz ve dışa aktarma
kimler: Herkes
guncelleme: 2026-12-22
ozet: Yerleşik istatistik ekranı ve verinin ZIP olarak indirilmesi.
---

## Analiz & İstatistik

Proje sol menüsündeki **Analiz & İstatistik** sayfasında kod yazmadan analiz yapabilirsiniz. Soldan değişkenleri seçip **Analiz et** deyin.

- Yalnızca **kilitli** veriler kullanılır ve **tüm merkezler** birlikte analiz edilir.
- Sonuçlar hiçbir yere kaydedilmez. Saklamak istediğinizi indirin.
- Sonucun üstünde çalışmadaki vaka sayısı, kaç vakanın neden çıkarıldığı ve kaçının analize girdiği yazar.

### Kimler analiz yapabilir?

Master admin, çalışmanın koordinatörü ve master admin'in izin verdiği araştırmacılar. İzin için master admin **Çalışmalar** listesinde **Analiz izni** düğmesini kullanır. Koordinatör izin veremez. İzni olmayanlar menüde bu bağlantıyı görmez.

### Analiz türleri

| Sekme | Ne yapar? |
|---|---|
| **Tablo 1** | Seçilen değişkenlerin özeti; istenirse gruplara göre ve p değeriyle. |
| **Tek değişken** | Tanımlayıcı istatistikler, histogram, kutu ve violin grafiği veya bar grafik. |
| **Grup karşılaştırması** | Sayısal sonuçta iki grup için Student t, Welch t ve Mann-Whitney; daha fazla grup için ANOVA (Tukey) ve Kruskal-Wallis (Bonferroni düzeltmeli ikili karşılaştırma). Kategorik sonuçta Pearson ki-kare ve Fisher; 2×2 tabloda odds oranı. |
| **Eşleştirilmiş test** | Aynı hastanın iki ölçümü: eşleştirilmiş t ve Wilcoxon; kategorik değişkende McNemar. |
| **Korelasyon** | Pearson, Spearman ve Kendall. İki değişken seçilirse saçılım grafiği çizilir. |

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

### Eksik veri

Bütün testlerde yalnızca seçilen değişkenlerin hepsi dolu olan vakalar kullanılır (complete-case). **Tablo 1**'de iki seçenek vardır: her değişken kendi dolu vakalarıyla veya yalnızca tüm değişkenleri dolu vakalarla. "Veri yok" işareti eksik sayılır.

### İndirme ve dil

Tablolar **Word** ve **Excel**, grafikler **PNG** ve **SVG** olarak iner. **Türkçe / English** düğmesi tablo ve grafik dilini değiştirir; değişken adları forma yazıldığı gibi kalır.

!!! tip "Parametrik mi, parametrik olmayan mı?"
    Sayfa iki sonucu yan yana verir, sizin yerinize seçmez. Shapiro-Wilk sonucu ve örneklem büyüklüğü karar vermenize yardımcı olur. Tablo 1'de seçim dağılıma göre otomatik yapılabilir.

## Veriyi dışa aktarma (koordinatör)

Dışa aktarma yalnızca koordinatör ve master admin hesabında vardır ve **yalnızca kilitli verileri** içerir.

1. **Vaka Matrisi** sayfasını açın.
2. İndirmek istediğiniz vakaların kutularını işaretleyip **Seçili Kilitlileri İndir (.zip)** deyin, ya da hepsi için **Tüm Kilitlileri İndir (.zip)** düğmesine basın.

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
