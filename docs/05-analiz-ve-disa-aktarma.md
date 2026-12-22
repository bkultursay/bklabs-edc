---
baslik: Analiz ve dışa aktarma
kimler: Herkes
guncelleme: 2026-12-22
ozet: Yerleşik istatistik ekranı ve verinin ZIP olarak indirilmesi.
---

## Analiz & İstatistik

Proje sol menüsündeki **Analiz & İstatistik** sayfasında temel analizleri tarayıcıdan yapabilirsiniz. Sayfanın üstündeki **Sadece Kilitli Vakaları Dahil Et** kutusu işaretliyse yalnızca kilitlenmiş (tamamlanmış) vakalar hesaba girer. Yayına gidecek sonuçlar için bu kutuyu işaretli tutun.

Birden çok zaman noktası olan çalışmalarda bu sayfa **yalnızca Başlangıç** verilerini kullanır; kilit koşulu da Başlangıç kilidine bakar.

!!! note "Eksik veri"
    Boş ve "Veri yok" işaretli alanlar hesaplamaya alınmaz. Gözlem sayısını (n) her zaman sonuç tablosundan kontrol edin; her değişkende farklı olabilir.

### Tek Değişken (Descriptives)

Bir değişkeni seçin.

- **Sayısal değişken:** Gözlem sayısı, ortalama, standart sapma, medyan, çeyrekler arası genişlik (IQR), en küçük ve en büyük değer, çarpıklık, basıklık ve normallik için Shapiro-Wilk testi.
- **Kategorik (Tek Seçim) değişken:** Her seçeneğin sayısı ve yüzdesi.

### Grup Karşılaştırması

**Grup Değişkeni (Kategorik)** ve **Hedef Değişken** seçin.

| Durum | Uygulanan testler |
|---|---|
| Hedef sayısal, 2 grup | Student t, Welch t ve Mann-Whitney U |
| Hedef sayısal, 3 ve üzeri grup | Tek yönlü ANOVA (p < 0,05 ise Tukey ikili karşılaştırması) ve Kruskal-Wallis (Bonferroni düzeltmeli Mann-Whitney ikili karşılaştırması) |
| Hedef kategorik | Pearson ki-kare; 2×2 tabloda ayrıca Fisher kesin testi |

Beklenen hücre sıklığı düşükse ekranda bir **Uyarı** satırı çıkar; bu durumda ki-kare sonucuna güvenmeyin, Fisher testine bakın. Bir test veri yetersizliği ya da tüm değerlerin aynı olması nedeniyle hesaplanamazsa satırda **hesaplanamadı** notu görünür.

!!! tip "Parametrik mi, parametrik olmayan mı?"
    Shapiro-Wilk sonucu ve örneklem büyüklüğü hangisini seçeceğinize yardımcı olur. Normal dağılmayan küçük örneklemde Mann-Whitney veya Kruskal-Wallis sonucuna bakın. Ekran test seçmenizi sizin yerinize yapmaz.

### Korelasyon Matrisi

En az iki sayısal değişken seçin. Pearson, Spearman ve Kendall korelasyon katsayıları ile p değerleri, ısı haritası ve seçtiğiniz iki değişken için dağılım grafiği gösterilir.

Bu ekran keşif ve ön bakış içindir. Nihai makale analizlerinizi dışa aktardığınız veriyle, kendi istatistik yazılımınızda yapmanız önerilir.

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
