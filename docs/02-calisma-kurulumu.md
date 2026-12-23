---
baslik: Çalışma kurulumu
kimler: Yönetici
guncelleme: 2026-12-23
ozet: Çalışma, merkez, davet, form, zaman noktaları ve protokol.
---

Bu sayfadaki adımlar master admin veya koordinatör hesabıyla yapılır. Hepsi sol menüde **Kurulum** başlığının altındadır.

**Kim neyi yapar?** Çalışmayı yalnızca master admin oluşturur. Koordinatör, kendisine yetki verilen çalışmalarda form, davet, kilit, dışa aktarma ve denetim izi işlemlerini yapar; başka çalışmaları görmez. Merkezler tüm çalışmalarda ortaktır: koordinatör merkez ekleyebilir, merkezin adını değiştirme ve silme yalnızca master admindedir.

## 1. Çalışmayı oluşturun (master admin)

**Tüm çalışmalar** sayfasında **Yeni çalışma** deyip adını yazın. Çalışma açılır ve sol menü o çalışmanın bölümlerini gösterir.

## 2. Merkezleri ve üyeleri ekleyin

**Üyeler ve merkezler** sayfasında kişiler merkezlerine göre sıralanır.

- **Merkez ekle:** Aynı isimde iki merkez olamaz. Kişisi veya vakası olan merkez silinemez.
- **Davet et:** Merkezin adının yanındadır. İsterseniz kimin için olduğunu yazın, **Bağlantı oluştur ve kopyala** deyin ve bağlantıyı kişiye siz gönderin. Bağlantı **7 gün** geçerli ve tek kullanımlıktır; ona sahip olan herkes kayıt olabilir. Kaydolan kişi bu çalışmaya ve merkeze eklenir.
- **Bekleyen davetler** merkezin altında durur: bağlantıyı yeniden kopyalayabilir veya **İptal et** ile geçersiz kılabilirsiniz.
- **Kayıtlı kişi ekle:** Başka bir çalışmada hesabı olan kişiyi davetsiz ekler. Eklenebilecek kimse yoksa bu düğme görünmez.

### Bir kişiyi düzenleme

Kişinin satırındaki **Düzenle** ile:

- **Merkezi** değiştirilir.
- **Şifre sıfırlama bağlantısı** oluşturulup kopyalanır: 24 saat geçerli, tek kullanımlıktır. Yenisi oluşturulursa eskisi geçersiz olur.
- **Çalışmadan çıkar:** Kişi bu çalışmayı artık göremez; hesabı ve girdiği veriler durur.
- **Pasife al:** Hesap hiçbir çalışmaya giremez, açık oturumları **hemen** kapanır. Girdiği veriler ve [denetim izi](/yardim/denetim-izi) korunur. **Yeniden etkinleştir** ile geri açılır.

Koordinatör yalnızca kendi çalışmalarındaki araştırmacıları düzenleyebilir. Koordinatör hesaplarını master admin yönetir.

### Yalnızca master adminin yaptıkları

- **Koordinatör davet etme:** Davet ederken **Rolü** alanından *Koordinatör* seçilir.
- **Koordinatör yap / Araştırmacı yap:** Rol değişince kişinin açık oturumu kapanır, yeniden giriş yapar.
- **Analiz izni ver:** Araştırmacı bu çalışmanın analiz sayfasını açabilir.
- Hiçbir çalışmada olmayan hesaplar **Tüm çalışmalar** sayfasının altında listelenir.

### Merkezler arası görünüm

Sayfanın sonundadır ve varsayılan olarak kapalıdır: araştırmacılar yalnızca kendi merkezlerinin vakalarını görür. Açılırsa diğer merkezlerin vakalarını da **salt okunur** görürler.

## 3. Formu tasarlayın

**Form tasarımı** sayfasında üstteki sekmeler formun bölümleridir. **Bölüm ekle** ile yenisini açın; seçili bölümün adını değiştirebilir, yerini kaydırabilir veya bölümü silebilirsiniz.

### Soru ekleme

**Soru ekle** listenin sonunda bir kutu açar:

| Alan | Açıklama |
|---|---|
| Soru | Veri giriş ekranında görünen ad. |
| Yanıt türü | Sayı, Tek seçim, Tarih veya Kısa metin. |
| Değişken adı | Dışa aktarılan dosyadaki sütun adı; sorudan otomatik önerilir. Küçük harfle başlar; yalnızca İngilizce küçük harf, rakam ve alt çizgi (`_`) içerir; en fazla 64 karakterdir. Çalışmada bir kez kullanılır. `record_id`, `case_code`, `entered_by`, `created_at`, `visit_order`, `visit_code` ve `visit_name` ayrılmıştır. |
| Birim | Sayılar için, isteğe bağlı (mmHg, mg/dL gibi). |
| En az / En çok | İsteğe bağlı. Sınır dışı değer girilince form uyarır; araştırmacı değeri onaylayarak yine de kaydedebilir. |
| Seçenekler | En az iki seçenek. Soldaki kod dosyaya yazılan sayıdır (örneğin 0 = Yok, 1 = Var). Dört seçeneğe kadar yan yana düğmeler, beş ve üstünde açılır liste görünür. |
| Ne zaman sorulsun? | Birden çok zaman noktası varsa görünür; birkaçını birden işaretleyebilirsiniz. |

Sorunun sırasını satırdaki oklar değiştirir. **Düzenle** aynı kutuyu satırın yerinde açar. **Formu önizle** veri girişi ekranının aynısını açar; deneyebilirsiniz, hiçbir şey kaydedilmez.

!!! note "Veri girildikten sonra"
    Veri girilmiş bir sorunun **yanıt türü değiştirilemez** ve kullanılmış bir seçenek kaldırılamaz. Bu, kayıtlı verinin bozulmasını önler. Sorunun adını, birimini ve sınırlarını her zaman değiştirebilirsiniz.

### Soru veya bölüm silme

- Veri girilmemiş soru tamamen silinir.
- Veri girilmiş soru **arşive alınır**: verisi durur, ancak formda, analizde ve dışa aktarmada görünmez. Sayfanın altındaki **Arşivdeki sorular** listesinden geri yüklenir.
- Bölüm silinince içindeki sorulara aynı kural uygulanır.

## 4. Zaman noktaları (tekrarlı ölçüm)

Aynı hastadan belirli zamanlarda tekrar veri topluyorsanız **Zaman noktaları** sayfasını kullanın. Tek seferlik veri toplayan çalışmalarda bu sayfaya hiç dokunmanız gerekmez.

1. Her çalışma **Başlangıç** ile gelir. **Zaman noktası ekle** ile "3. ay", "6. ay", "Final" gibi noktaları ekleyin. Tarih girilmez, gecikme hesaplanmaz.
2. **Kısa ad** otomatik önerilir ve dışa aktarılan sütun adlarının sonuna eklenir: "3. ay" için `ay3`, sütunda `kreatinin_ay3`.
3. **Hangi sorularla başlasın?** alanında başka bir zaman noktasının sorularını kopyalayabilirsiniz. Yalnızca sorular kopyalanır, hastaların değerleri kopyalanmaz.
4. Tabloda hangi sorunun ne zaman sorulacağını işaretleyip **Kaydet** deyin. **Tümü** bölümün tamamını seçer.

- Hiç sorusu olmayan zaman noktası vaka formunda görünmez.
- Başlangıçta da sorulan bir ölçüm (örneğin kreatinin) için yeni soru açmayın, tabloda işaretleyin. Ayrı soru açarsanız ölçümler zaman içinde karşılaştırılamaz.
- Veri girilmiş işaret kaldırılamaz (soluk görünür); verisi veya kilidi olan zaman noktası silinemez. Başlangıç silinemez ama adı değiştirilebilir.

## 5. Protokol ve kriterler

Bu sayfayı bütün üyeler görür, yalnızca koordinatör ve master admin değiştirir.

- **Metin:** Çalışma özeti, dahil etme ve dışlama kriterleri. Kriterlerde her satıra bir madde yazın.
- **Güncellemeler:** Protokolde bir şey değiştiğinde **Güncelleme ekle** ile kısa bir not yazın. Not tarihiyle birlikte burada kalır ve üyelerin **Özet** sayfasında duyurulur. Kişi **Okudum** deyince duyuru onun ekranından kalkar; kimin okuduğu gösterilmez.
- **Dosyalar:** PDF, PNG, JPG veya WEBP; dosya başına en fazla 10 MB, çalışma başına en fazla 10 dosya. Hasta bilgisi içeren dosya yüklemeyin.
