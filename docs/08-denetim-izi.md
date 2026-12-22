---
baslik: Denetim izi
kimler: Yönetici
guncelleme: 2026-12-22
ozet: Verilerde kimin, ne zaman, neyi değiştirdiğini izleme.
---

**Denetim İzi**, çalışma verisinde yapılan her değişikliğin otomatik tutulan kaydıdır. Proje sol menüsünde, koordinatör hesabında **Denetim İzi** bağlantısı olarak görünür. Araştırmacılar bu sayfayı göremez.

## Nelerin kaydı tutulur

| Olay | Ne zaman oluşur |
|---|---|
| Vaka oluşturuldu | Yeni bir vaka açıldığında. |
| Değer girildi | Boş bir alana ilk kez değer yazıldığında. |
| Değer değiştirildi | Dolu bir alanın değeri değiştirildiğinde. Eski ve yeni değer birlikte görünür. |
| Değer silindi | Dolu bir alan boşaltıldığında. |
| Veri yok işaretlendi | Bir alan "Veri yok" olarak kaydedildiğinde. Önceden değer varsa eski değer görünür. |
| Kilitlendi / Kilit açıldı | Koordinatör kilidi değiştirdiğinde. |
| Değişken veya bölüm arşivlendi, silindi, geri yüklendi | Form tasarımında bu işlemler yapıldığında. |

Her satırda zaman (Türkiye saati), işlemi yapan kişinin adı, kullanıcı adı ve merkezi, vaka kodu, zaman noktası, değişken, **eski değer** ve **yeni değer** yer alır. Tek seçimli alanlarda değer "kod = etiket" olarak yazılır (örneğin `1 = Var`). Beklenen aralığın dışında bir değer onaylanarak kaydedilmişse satırın altında bunu belirten bir not görünür.

Kullanıcı hesabı sonradan değişse de günlük, işlemin yapıldığı andaki adı gösterir.

## Kayıt tutulmayanlar

- Giriş, çıkış, davet ve şifre sıfırlama gibi hesap olayları.
- Form tasarımında değişkenin etiketini, sınırlarını veya seçeneklerini düzenlemek.
- Zaman noktaları ve işaretleme tablosunda yapılan değişiklikler.
- Protokol sayfasında yapılan değişiklikler.
- Denetim İzi'nin açıldığı tarihten önce girilmiş veriler.

## Filtreleme

Sayfanın üstündeki alanlarla vaka koduna, olay türüne, kullanıcıya ve tarih aralığına göre filtreleyebilirsiniz. Liste en yeni kayıt başta olacak şekilde sayfa başına 50 satır gösterir.

## Değiştirilemez

Kayıtlar yalnızca eklenir. Arayüzde bir kaydı düzenlemek veya silmek için yol yoktur ve kayıtlar süresiz saklanır.

!!! warning "Günlük de veridir"
    Denetim İzi, girilen değerleri olduğu gibi içerir. Kısa metin alanlarına kimlik bilgisi yazılırsa günlükte de kalır ve silinemez. Bu yüzden [Veri güvenliği](/yardim/veri-guvenligi) kuralına uyun.

!!! note "Test ortamında"
    Test sürümünde veritabanı sıfırlanabilir; bu durumda günlük de sıfırlanır.
