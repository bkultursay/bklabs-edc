---
baslik: Veri girişi
kimler: Herkes
guncelleme: 2026-12-23
ozet: Vaka açma, bölümleri doldurma, kaydetme, uyarılar ve kilitleme.
---

## Yeni vaka açma

**Özet** veya **Vakalar** sayfasında **Yeni vaka** düğmesine basın, vaka kodunu yazıp **Oluştur ve forma git** deyin. Vaka kodu, hastayı sizin dışınızda kimsenin tanıyamayacağı bir kod olmalıdır.

- Kod küçük harfe çevrilir, boşluklar `-` işaretine dönüşür.
- Aynı kod ikinci kez kullanılamaz. Başka bir merkezle çakışmaması için koda baş harflerinizi eklemeniz önerilir (örneğin `001-bk`).

!!! warning "Kimlik bilgisi girmeyin"
    Vaka kodu, ad, soyad, T.C. kimlik numarası, protokol numarası veya telefon gibi kişiyi belirleyen bilgi içermemelidir. Eşleştirme tablosunu sistemin dışında, kurumunuzun güvenli ortamında tutun.

## Formu doldurma

Bölümler formun üstünde sekme olarak durur; her sekmede kaç alanın dolu olduğu (ör. 3 / 8) yazar. Sekmeler arasında istediğiniz gibi geçin: sayfa yenilenmez, girdikleriniz kaybolmaz. Vaka kodunun yanındaki oklar önceki ve sonraki vakayı açar.

| Değişken tipi | Nasıl girilir |
|---|---|
| Sayısal | Sayıyı yazın. Ondalık için nokta veya virgül kullanabilirsiniz. |
| Tek Seçim | Seçeneklerden birini işaretleyin ya da listeden seçin. **Temizle** seçimi kaldırır. |
| Tarih | Tarih seçiciyle seçin veya gün, ay, yıl olarak yazın. |
| Kısa Metin | Serbest metin. Kimlik bilgisi yazmayın. |

Zorunlu alan yoktur; boş bıraktığınız alan eksik görünmeye devam eder.

### Veri yok

Bir bilgi gerçekten yoksa (test yapılmamış, dosyada bulunamamış gibi) alanın sağındaki **Veri yok** kutusunu işaretleyip kaydedin. Böylece alanın unutulmadığı anlaşılır ve alan tamamlanmış sayılır. Alanda değer varsa silinmeden önce onayınız istenir. İşareti kaldırınca alan yeniden açılır.

### Zaman noktaları

Çalışmada birden çok zaman noktası varsa sağ üstte "Başlangıç", "3. ay" gibi seçenekler görünür. Veri girmeden önce doğru zaman noktasında olduğunuzu kontrol edin; her birinde yalnızca o zaman noktasında toplanan alanlar vardır.

## Kaydetme

**Kaydet** düğmesi ekranın altında hep görünür. Yanında kaç değişikliğin kaydedilmediği yazar.

- Tek bir **Kaydet**, bütün sekmelerde yaptığınız değişiklikleri birlikte kaydeder. Klavyeden Ctrl+S (Mac'te Cmd+S) aynı işi yapar.
- **Vazgeç** kaydedilmemiş değişiklikleri geri alır.
- Kaydetmeden sayfadan ayrılmak isterseniz tarayıcı sizi uyarır. Başka bir zaman noktasına veya vakaya geçmek de sayfadan ayrılmaktır.
- Yalnızca değiştirdiğiniz alanlar kaydedilir. İki kişi aynı vakada farklı alanları aynı anda doldurabilir.

### Beklenen aralık dışındaki değerler

Çalışma yöneticisi bir sayısal değişken için alt veya üst sınır tanımlamışsa, bu sınırın dışında bir değer girdiğinizde alanın altında beklenen aralığı yazan bir uyarı çıkar. Değerin doğru olduğundan eminseniz **Değer doğru, kontrol ettim** kutusunu işaretleyip kaydedin. Sınır yalnızca uyarıdır, değeri engellemez.

!!! tip "Hatalı bir değer girdim"
    Alanı düzeltip tekrar kaydetmeniz yeterlidir. Kayıt sırasında yalnızca değiştirdiğiniz alanlar denetlenir.

## Vakayı kilitleme

Bir vakanın verisi tamamlandığında koordinatör formun sağ üstündeki **Kilitle** düğmesiyle vakayı kilitler. Verisi tamam olan vakalar **Özet** sayfasından da kilitlenebilir.

- Kilitli veriyi **kimse** değiştiremez; değerler düz metin olarak görünür.
- Birden çok zaman noktası varsa her biri **ayrı ayrı** kilitlenir. Örneğin Başlangıç kilitliyken 3. ay açık kalabilir.
- Kaydedilmemiş değişiklik varken kilitlenemez; önce **Kaydet** deyin.
- Boş alan kaldıysa kilitlemeden önce kaç alanın boş olduğu sorulur; yine de kilitlenebilir.
- Yalnızca kilitli veriler dışa aktarılır.
- Kilidi yalnızca koordinatör **Kilidi aç** düğmesiyle kaldırır. Düzeltme gerekiyorsa koordinatörünüzden kilidi açmasını isteyin.

Araştırmacılar vakaları kilitleyemez; vakanız tamamsa koordinatörünüze bildirin.

## Kimin hangi vakayı gördüğü

- **Araştırmacı:** Kendi merkezinin vakalarını (ve kendisinin oluşturduklarını) görür ve düzenler.
- **Merkezler Arası Görünüm açıksa:** Diğer merkezlerin vakalarını da görür, ancak yalnızca okuyabilir.
- **Koordinatör:** Yetkili olduğu çalışmalardaki tüm vakaları görür ve yönetir.
