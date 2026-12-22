---
baslik: Veri girişi
kimler: Herkes
guncelleme: 2026-12-22
ozet: Vaka açma, bölümleri doldurma, kaydetme, uyarılar ve kilitleme.
---

## Yeni vaka açma

Proje sol menüsünde **Vaka Matrisi** sayfasını açın, **Yeni Vaka Ekle** düğmesine basın, vaka kodunu yazıp **Oluştur ve Forma Git** deyin. Vaka kodu, hastayı sizin dışınızda kimsenin tanıyamayacağı bir kod olmalıdır.

- Kod küçük harfe çevrilir, boşluklar `-` işaretine dönüşür.
- Aynı kod ikinci kez kullanılamaz. Başka bir merkezle çakışmaması için koda baş harflerinizi eklemeniz önerilir (örneğin `001-bk`).

!!! warning "Kimlik bilgisi girmeyin"
    Vaka kodu, ad, soyad, T.C. kimlik numarası, protokol numarası veya telefon gibi kişiyi belirleyen bilgi içermemelidir. Eşleştirme tablosunu sistemin dışında, kurumunuzun güvenli ortamında tutun.

## Formu doldurma

Vaka formunda sol tarafta bölümler listelenir; her bölümün yanında kaç değişkenin dolu olduğu (ör. 3/8) görünür. Bir bölümü seçip alanları doldurun.

| Değişken tipi | Nasıl girilir |
|---|---|
| Sayısal | Sayıyı yazın. Ondalık için nokta veya virgül kullanabilirsiniz. |
| Tek Seçim | Seçeneklerden birini işaretleyin ya da listeden seçin. |
| Tarih | Tarih seçiciyle seçin veya gün, ay, yıl olarak yazın. |
| Kısa Metin | Serbest metin. Kimlik bilgisi yazmayın. |

Zorunlu alan yoktur; boş bıraktığınız alan eksik görünmeye devam eder.

### Veri yok

Bir bilgi gerçekten yoksa (test yapılmamış, dosyada bulunamamış gibi) alanın altındaki **Veri yok** kutusunu işaretleyip kaydedin. Böylece alanın unutulmadığı anlaşılır ve alan tamamlanmış sayılır. Alanda değer varsa silinmeden önce onayınız istenir. İşareti kaldırınca alan yeniden açılır.

### Zaman noktaları

Çalışmada birden çok zaman noktası varsa formun üstünde "Başlangıç", "3. ay" gibi sekmeler görünür. Veri girmeden önce doğru sekmede olduğunuzu kontrol edin; her sekmede yalnızca o zaman noktasında toplanan alanlar vardır.

## Kaydetme

Bölümün altında iki düğme vardır:

- **Yalnızca Kaydet:** Bölümü kaydeder, aynı bölümde kalırsınız.
- **Kaydet ve Sonraki Bölüme Geç:** Kaydeder ve bir sonraki bölümü açar.

Her kayıt yalnızca o bölümü kapsar. Başka bir bölüme geçmeden önce kaydetmediyseniz, sistem kaydedilmemiş değişiklik olduğunu belirtip onay ister.

### Beklenen aralık dışındaki değerler

Çalışma yöneticisi bir sayısal değişken için alt veya üst sınır tanımlamışsa, bu sınırın dışında bir değer girdiğinizde sistem uyarı verir. Değerin doğru olduğundan eminseniz **Değeri kontrol ettim, doğru** kutusunu işaretleyip yeniden kaydedin. Sınır yalnızca uyarıdır, değeri engellemez.

!!! tip "Hatalı bir değer girdim"
    Alanı düzeltip tekrar kaydetmeniz yeterlidir. Kayıt sırasında yalnızca değiştirdiğiniz alanlar denetlenir.

## Vakayı kilitleme

Bir vakanın verisi tamamlandığında koordinatör, form sayfasındaki **Kaydı Kilitle (Tamamla)** düğmesiyle vakayı kilitler.

- Kilitli veriyi **kimse** değiştiremez.
- Birden çok zaman noktası varsa her biri **ayrı ayrı** kilitlenir. Örneğin Başlangıç kilitliyken 3. ay açık kalabilir.
- Boş alan kaldıysa kilitlemeden önce kaç alanın boş olduğu sorulur; yine de kilitlenebilir.
- Yalnızca kilitli veriler dışa aktarılır.
- Kilidi yalnızca koordinatör **Kilidi Aç (Düzenle)** düğmesiyle kaldırır. Düzeltme gerekiyorsa koordinatörünüzden kilidi açmasını isteyin.

Araştırmacılar vakaları kilitleyemez; vakanız tamamsa koordinatörünüze bildirin.

## Kimin hangi vakayı gördüğü

- **Araştırmacı:** Kendi merkezinin vakalarını (ve kendisinin oluşturduklarını) görür ve düzenler.
- **Merkezler Arası Görünüm açıksa:** Diğer merkezlerin vakalarını da görür, ancak yalnızca okuyabilir.
- **Koordinatör:** Yetkili olduğu çalışmalardaki tüm vakaları görür ve yönetir.
