---
baslik: Denetim izi
kimler: Yönetici
guncelleme: 2026-12-23
ozet: Verilerde kimin, ne zaman, neyi değiştirdiğini izleme.
---

**Denetim izi**, çalışma verisinde yapılan her değişikliğin otomatik tutulan kaydıdır. Koordinatör hesabında sol menüde **Denetim izi** olarak görünür. Araştırmacılar bu sayfayı göremez.

## Nelerin kaydı tutulur

| Olay | Ne zaman oluşur |
|---|---|
| Vaka oluşturuldu | Yeni bir vaka açıldığında. |
| Değer girildi | Boş bir alana ilk kez değer yazıldığında. |
| Değer değiştirildi | Dolu bir alanın değeri değiştirildiğinde. Eski ve yeni değer birlikte görünür. |
| Değer silindi | Dolu bir alan boşaltıldığında. |
| Veri yok işaretlendi | Bir alan "Veri yok" olarak kaydedildiğinde. Önceden değer varsa eski değer görünür. |
| Kilitlendi / Kilit açıldı | Koordinatör kilidi değiştirdiğinde. |
| Soru veya bölüm arşivlendi, silindi, geri yüklendi | Form tasarımında bu işlemler yapıldığında. |
| Üye eklendi / çıkarıldı, analiz izni | Kişinin çalışmaya erişimi değiştiğinde. |
| Protokol metni, güncellemesi veya dosyası | Protokol sayfasında bir şey değiştiğinde. |

Her satırda zaman (Türkiye saati), vaka kodu, zaman noktası, soru, **eski değer** ve **yeni değer** yer alır. Tek seçimli alanlarda değer "kod = etiket" olarak yazılır (örneğin `1 = Var`). Beklenen aralığın dışında bir değer onaylanarak kaydedilmişse satırın altında bunu belirten bir not görünür.

Kullanıcı hesabı sonradan değişse de günlük, işlemin yapıldığı andaki adı gösterir.

## Kayıt tutulmayanlar

- Giriş, çıkış, davet, rol değişikliği ve şifre sıfırlama gibi hesap olayları.
- Form tasarımında sorunun adını, sınırlarını veya seçeneklerini düzenlemek.
- Zaman noktaları ve işaretleme tablosunda yapılan değişiklikler.
- Denetim İzi'nin açıldığı tarihten önce girilmiş veriler.

## Bir kişinin yaptıklarına bakma

Soldaki listeden kişiyi seçin; sağda yaptıkları gün gün görünür. İsminin altındaki sayı, seçili süzgeçlerdeki kayıt sayısıdır.

- **Değişiklikler:** Değiştirilen ve silinen değerler, "veri yok" işaretleri, açılan kilitler, silinen sorular. İlk veri girişleri burada yoktur; etik bir incelemede önce buraya bakın.
- **Tüm kayıtlar:** İlk girişler ve kilitlemeler dahil her şey. Aynı dakikada girilen değerler "13 değer girildi" gibi tek satırda toplanır; basınca açılır.
- **Kilit açıldıktan sonra değiştirildi:** Bir kez kilitlenip açılmış kayıtta sonradan yapılan her değişiklik ve giriş bu notla işaretlenir ve **Değişiklikler** içinde görünür.
- Vaka kodu ve tarih aralığıyla daraltabilirsiniz. Sayfada en fazla 100 kayıt gösterilir.

**Bu listeyi indir (CSV)**, ekranda seçili kişi ve süzgeçlere uyan kayıtların hepsini Excel'de açılan bir dosyaya yazar. Dosyada kullanıcı adı, merkez ve kilit bilgisi ayrı sütunlardadır.

## Değiştirilemez

Kayıtlar yalnızca eklenir. Arayüzde bir kaydı düzenlemek veya silmek için yol yoktur ve kayıtlar süresiz saklanır.

!!! warning "Günlük de veridir"
    Denetim İzi, girilen değerleri olduğu gibi içerir. Kısa metin alanlarına kimlik bilgisi yazılırsa günlükte de kalır ve silinemez. Bu yüzden [Veri güvenliği](/yardim/veri-guvenligi) kuralına uyun.

!!! note "Test ortamında"
    Test sürümünde veritabanı sıfırlanabilir; bu durumda günlük de sıfırlanır.
