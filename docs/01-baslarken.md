---
baslik: Başlarken
kimler: Herkes
guncelleme: 2026-12-23
ozet: Davetle hesap oluşturma, giriş, oturum süresi ve şifre sıfırlama.
---

BKLabs, çok merkezli klinik araştırmalarda form tabanlı veri girişi ve temel istatistiksel analiz için hazırlanmış bir platformdur. Sisteme yalnızca davetle girilir.

!!! warning "Test ortamı"
    Sayfanın üstünde sarı bir "Test ortamı" bandı görüyorsanız bu bir deneme sürümüdür. **Gerçek hasta verisi girmeyin**; girilen veriler silinebilir.

## Roller

| Rol | Neler yapabilir |
|---|---|
| Master Admin | Tüm çalışmaları görür; çalışma oluşturur; koordinatörleri atar ve yetkilendirir; merkezleri yeniden adlandırır veya siler; her hesabı yönetir. Sistemde tek master hesabı vardır (`admin`). |
| Koordinatör | Yalnızca **master tarafından yetki verilen çalışmalarda**: formları kurar, araştırmacı davet eder, vakaları kilitler/açar, verileri dışa aktarır, Denetim İzi'ni görür. Merkez ekleyebilir. Yalnızca kendi çalışmalarındaki araştırmacıları görür ve yönetir. |
| Araştırmacı | Bağlı olduğu merkezin vakalarını girer ve düzenler, vaka listesini görür. Kendi dosyasını analiz edebilir; çalışma verisinin analizi için master admin'in izni gerekir. |

## Uygulamalı Tur

Uygulamayı en hızlı öğrenme yolu **Uygulamalı tur**dur; sol menünün altında adınıza basınca açılan listededir. Araştırmacı, Koordinatör veya Admin rolünü seçersiniz; örnek bir çalışmanın **size ait geçici kopyası** açılır ve kısa bir tur sizi önemli ekranlarda gezdirir.

- Demo alanında istediğinizi değiştirebilirsiniz; kendi hesabınız ve gerçek veriler etkilenmez.
- Üst şeritten rolü değiştirebilir, **Baştan başlat** ile örneği temizleyebilir, **Çık** ile kendi hesabınıza dönebilirsiniz.
- Demo alanı geçicidir: en geç 24 saat sonra veya sunucu yeniden başlayınca silinir. Gerçek hasta verisi girmeyin.
- Örnekteki sentetik veriler yayımlanmış bir çalışmanın özet istatistiklerinden türetilmiştir; gerçek hasta kaydı içermez.

## Davetle hesap oluşturma

1. Koordinatörden bir davet bağlantısı isteyin. Bağlantı **7 gün** geçerlidir ve yalnızca bir kez kullanılabilir.
2. Bağlantıyı açın. Sayfanın üstünde hangi çalışmaya ve hangi merkeze davet edildiğiniz yazar.
3. Ad soyad, e-posta, kullanıcı adı ve şifrenizi girin. Cep telefonu isteğe bağlıdır. Şifre en az **10 karakter** olmalıdır.
4. Sisteme hasta adı veya T.C. kimlik numarası gibi kimlik bilgileri girmeyeceğinizi onaylayan kutuyu işaretleyin.
5. **Hesap oluştur** düğmesine basın. Hesabınız davet edildiğiniz çalışmaya otomatik olarak eklenir.

## Giriş yapma

Giriş sayfasında kullanıcı adınızı ve şifrenizi yazıp **Giriş yap** düğmesine basın. Giriş sayfası Türkçe ve İngilizce gösterilebilir; sağ üstteki **TR / EN** bağlantısı dili değiştirir. Uygulamanın geri kalanı şimdilik yalnızca Türkçedir.

Bir kullanıcı adıyla art arda 8 kez yanlış şifre girilirse giriş 15 dakika süreyle engellenir. Bu süre dolunca yeniden deneyebilirsiniz.

Tek bir çalışmanız varsa girişten sonra doğrudan o çalışmanın **Özet** sayfası açılır. Birden çok çalışmanız varsa önce çalışma listesi gelir; sonradan geçiş yapmak için sol menüde çalışmanın adına basın.

### Oturum süresi

- 30 dakika boyunca hiçbir işlem yapmazsanız oturumunuz kapanır.
- Oturum, etkin olsanız bile en fazla 12 saat sürer.

- Şifrenizi değiştirirseniz diğer cihazlardaki oturumlarınız kapanır; şifreyi değiştirdiğiniz cihaz açık kalır.
- Hesabınız koordinatör tarafından **pasife alınırsa** açık oturumunuz hemen kapanır ve giriş yapamazsınız.

!!! tip "Verinizi sık kaydedin"
    Oturum kapanırsa kaydedilmemiş değişiklikler kaybolur. Uzun süre ara verecekseniz önce **Kaydet** deyin.

## Şifremi unuttum

Şifre sıfırlama koordinatör aracılığıyla yapılır:

1. Koordinatörden şifre sıfırlama bağlantısı isteyin.
2. Koordinatör size **24 saat** geçerli, tek kullanımlık bir bağlantı gönderir.
3. Bağlantıyı açıp en az 10 karakterli yeni şifrenizi iki kez yazın.

## Profilim

Sol menünün altında adınıza basıp açtığınız **Profilim** sayfasından ad soyad, e-posta ve telefonunuzu güncelleyebilir, şifrenizi değiştirebilirsiniz. Bağlı olduğunuz merkezi yalnızca koordinatör değiştirebilir.

Profilim sayfasındaki **Tüm cihazlardan çıkış yap** düğmesi, başka bir cihazda açık bıraktığınız oturumlar dahil tüm oturumlarınızı kapatır. Bir cihazı kaybettiyseniz veya hesabınızdan şüphelendiyseniz kullanın.
