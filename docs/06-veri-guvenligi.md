---
baslik: Veri güvenliği
kimler: Herkes
guncelleme: 2026-12-23
ozet: Kimlik bilgisi girmeme kuralı ve hesap güvenliği için temel alışkanlıklar.
---

## Kimlik belirleyici bilgi girmeyin

Sistemde hastayı doğrudan tanımlayan hiçbir bilgi bulunmamalıdır:

- Ad, soyad, T.C. kimlik numarası, protokol veya dosya numarası
- Telefon, adres, e-posta
- Kısa metin alanlarına serbestçe yazılan, kişiyi ele verebilecek ayrıntılar

Girilen her değer [Denetim İzi](/yardim/denetim-izi)'nde de saklanır ve silinemez; bu yüzden yanlışlıkla girilmiş bir kimlik bilgisi sistemden tamamen kaldırılamaz.

Vakayı yalnızca çalışmaya özgü bir kodla tanımlayın. Kodu gerçek kişiyle eşleştiren listeyi sistemin dışında, kurumunuzun güvenli ortamında tutun. Kayıt olurken bu konuda bir onay vermeniz bu nedenle istenir.

!!! warning "Test ortamı"
    Sayfanın üstünde "Test ortamı" bandı varsa bu sürüm yalnızca deneme içindir. Bu sürüme gerçek hasta verisi girmeyin; veriler silinebilir. Gerçek çalışma, ayrı ve kalıcı bir kurulumda yürütülecektir.

## Kendi dosyanızı analiz ederken

[Kendi verim](/yardim/analiz-ve-disa-aktarma) sayfasında seçtiğiniz dosya sitede saklanmaz. Yalnızca o analizde kullandığınız sütunlar şifreli bağlantıyla sunucuya gider, hesap bitince silinir ve denetim izine yazılmaz. Dosyada yine de kimlik bilgisi bulunmamalıdır ve veriyi kullanma yetkisi sizde olmalıdır.

## Hesabınızı koruyun

- Şifrenizi kimseyle paylaşmayın. Koordinatör şifrenizi öğrenmek zorunda değildir; unuttuysanız sıfırlama bağlantısı üretebilir.
- Başka bir yerde kullandığınız şifreyi tekrar kullanmayın. En az 10 karakter şart; uzun ve tahmin edilmesi zor bir cümle kullanın.
- Ortak bir bilgisayarda işiniz bitince sol menünün altında adınıza basıp **Çıkış yap** deyin. Oturum 30 dakika işlemsiz kalınca kapanır, ancak bu süre boyunca ekran açık kalır.
- Başka bir cihazda oturum açık kaldıysa Profilim sayfasındaki **Tüm cihazlardan çıkış yap** düğmesini kullanın. Şifre değişikliği de diğer cihazlardaki oturumları kapatır.
- Davet ve şifre sıfırlama bağlantıları tek kullanımlıktır ve kimliğinizi taşır. Koordinatörler bu bağlantıları yalnızca ilgili kişiye iletmelidir.

## Veri sorumluluğu

Çok merkezli bir çalışmada kişisel verilerin korunması mevzuatı (KVKK), etik kurul onayı ve aydınlatılmış onam gereklilikleri çalışmanızın kendi sorumluluğundadır. Bu platform bu yükümlülüklerin yerini tutmaz. Kendi kurumunuzun veri koruma sorumlusuna veya etik kurulunuza danışın.
