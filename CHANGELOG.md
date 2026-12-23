# BKLabs - Revizyon ve Değişiklik Günlüğü
## [Unreleased] - 2026-12-23 (Kendi verim: kullanıcının kendi dosyasıyla analiz)

### Added
- **Kendi verim** (`/kendi-verim`): bütün üyeler Excel (.xlsx), CSV veya SPSS (.sav) dosyalarını sitedeki analizlerle inceleyebilir. En çok 5 MB ve 10.000 satır.
- Dosya tarayıcıda okunur ve saklanmaz. Sunucuya yalnızca o analizde kullanılan sütunlar gider; veritabanına ve denetim izine hiçbir şey yazılmaz. Sayfadan ayrılırken uyarı çıkar.
- Hazırlık: T.C. numarası, telefon ve e-posta içeren sütunlar kullanılamaz, kişi adına benzeyenler ayrılır; tür tahmini, kategori etiketleri; metin, 999 kodu, farklı yazım, iki bilgili hücre ve belirsiz tarih soruları satır numarasıyla.
- R kodu kullanıcının dosyasını okuyup hazırlıktaki seçimleri uygular.
- Örnek Excel (sentetik) ve dosya hazırlama kılavuzu. Demo ziyaretçisi dosya yükleyemez, örnek dosyayla dener. Araştırmacı turuna bir adım eklendi.
- Testler: `scenario_own.py`, `own_prep.test.js`.

### Changed
- Menüde **Analiz** herkese görünür. İzni olmayan araştırmacıda Kendi verim'i açar; izni olanlar başlığın yanından **Çalışma verisi / Kendi verim** arasında geçer. Çalışma verisinin izin kuralı değişmedi.
- İndirilen Word ve Excel dosyalarında hangi verinin analiz edildiği yazar.

## [Unreleased] - 2026-12-23 (Yeni tasarım, Paket 2: kurulum ekranları, denetim izi, protokol)

### Added
- **Protokol güncellemeleri** (`protocol_notes`): tarihli notlar, Özet sayfasında kişi "Okudum" diyene kadar duyuru. Okuyanlar kimseye gösterilmez.
- **Protokol dosyaları** (`protocol_files`): PDF, PNG, JPG, WEBP; dosya başına 10 MB, çalışma başına 10 dosya. Eski akış şeması görseli açılışta otomatik taşınır.
- **Üyeler ve merkezler** (`/project/{id}/members`): üyeler, davetler ve merkezler tek sayfada; davet iptali, çalışmadan çıkarma, kayıtlı kişi ekleme, bağlantıyı tek düğmeyle oluşturup kopyalama.
- **Denetim izi**: kişi listesi, "Değişiklikler / Tüm kayıtlar", "Kilit açıldıktan sonra değiştirildi" işareti, CSV indirme (`/audit/csv`). Üyelik ve protokol değişiklikleri de kaydedilir.
- **Form tasarımı**: bölüm adını değiştirme, soruyu birden çok zaman noktasına ekleme, düzenlerken zaman noktasını değiştirme, gerçek veri girişi ekranında önizleme (`/builder/preview`).
- `static/js/ui.js`, `form-builder.js`, `visits.js`; test senaryosu `scenario_manage.py`. Örnek çalışmaya düzeltme kayıtları ve iki protokol notu.

### Changed
- Bütün sayfalar yeni görünümde (Analiz, Profil, Yardım, Uygulamalı tur, Tüm çalışmalar dahil). Analizin işleyişi değişmedi.
- `/dashboard` yalnızca çalışma listesidir. Üyelik adresleri: `/projects/{id}/members/add`, `/members/{kişi}/remove`, `/members/{kişi}/analysis`.
- Zaman noktası kısa adı "3. ay" için `ay3` önerilir (eskiden `3_ay`).
- `audit_log.visit_id` sütunu eklendi.

### Fixed
- Bir bölüm veya soru silindikten sonra eklenen yenisi yukarı/aşağı taşınamayabiliyordu.

## [Unreleased] - 2026-12-23 (Yeni tasarım, Paket 1: menü, Özet, Vakalar, Veri girişi)

### Added
- **Özet** (`/project/{id}`, `routers/overview.py`): bekleyen vakalar, tek tıkla kilitleme, merkez ve zaman noktasına göre kilitli vaka sayıları.
- **Ortak sol menü** (`templates/_menu.html`, veri: `nav.py`): çalışmanın bölümleri, vaka sayısı, birden çok çalışmada geçiş. Tek çalışması olan kişi girişte doğrudan özete gider.
- **Ortak görünüm sınıfları** (`static/src/tw.css`, `ui-*`): renkler tek yerde, değişken olarak tanımlı.
- Vakalar: Eksik / Kilit bekleyen / Kilitli süzgeçleri (sayılarıyla), merkez seçince ekip bilgisi, sütun başlığından bölümlere geçiş.
- Veri girişi: önceki ve sonraki vaka, kaydedilmemiş değişiklik sayacı, Vazgeç, sekmede uyarı işareti.
- Test senaryosu `scenario_entry.py`.

### Changed
- Veri girişinde bütün bölümler tek sayfadadır (`static/js/case-form.js`). Yalnızca değiştirilen alanlar gönderilir (`fields`); aynı vakaya aynı anda giren iki kişi birbirinin değerini ezmez.
- Sayısal alanlar virgülü her tarayıcıda kabul eder; fare tekerleği değeri değiştirmez.
- Kilitli ve salt okunur kayıtlar kapalı kutular yerine düz metindir.
- `toggle-lock` düğmenin üzerindeki işlemi (`want`) gönderir; iki kişi aynı anda kilitlerse kilit geri açılmaz.
- Form açıkken kilitlenen kayıtta kişi uyarılır (önceden değişiklikler sessizce kayboluyordu).
- Tek seçim görünümü otomatik: 4 seçeneğe kadar düğme, 5 ve üstünde liste.
- Rehberli turlara Özet adımı eklendi (araştırmacı ve koordinatör).

### Removed
- "Görünüm Tipi" ayarı, Vakalar sayfasındaki özet kutuları ve renk açıklaması, `_project_sidebar.html`.

## [Unreleased] - 2026-12-22 (Aşama 7b-c-d: regresyon, Cox, Kaplan-Meier, ROC, R kodu)

### Added
- **Regresyon**: sonuca göre GLM gaussian, GLM binomial veya orantılı odds (ordinal). RCS (3-5 düğüm, rms yerleşimi), etki birimi, referans grup, tek ve çok değişkenli sonuçlar yan yana.
- **Kademeli modeller**: en çok 4 adım, hepsi aynı vakalarla; LRT (gaussian'da ayrıca kısmi F), AIC, BIC, R², C-istatistiği, Brier, Nagelkerke.
- **Etkileşim**: bir değişken çifti; test, alt gruplarda etki ve grafik (regresyon ve Cox).
- **Cox**: Efron, C-indeksi, cox.zph ve Schoenfeld grafiği. Süre iki tarihten veya hazır değişkenden.
- **Kaplan-Meier**: medyan, seçilen aylarda sağkalım, ters KM ile medyan takip, log-rank, eğilim, Bonferroni ikili log-rank; eksen aralığı ve sonu, GA, risk tablosu, sansür işareti, kümülatif oran seçenekleri.
- **ROC**: DeLong GA ve karşılaştırma, Youden ve kullanıcı eşiği, lojistik modelin eğrisi.
- **Grafikler**: forest, partial effect, variable importance, artık ve Q-Q, Schoenfeld, KM, ROC.
- **R kodu** ve **Yapay zekâ için kopyala** (`/analysis/code`): bütün sekmelerde; hasta düzeyinde veri içermez, sunucuda R veya dışarıdan kod çalıştırılmaz.
- **Rehberli tur**: koordinatör ve admin turuna hazır örneklerle altı analiz adımı (`demo_tour.EXAMPLES`). Araştırmacı turu değişmedi.
- Test senaryosu `scenario_models.py`: sonuçlar R 4.6.0 (survival, rms, MASS, brant, pROC) ile karşılaştırılır.

### Changed
- Analiz istekleri `analysis_request.py` içinde okunur. Wide sütun adları `export_service.wide_names` ile tek yerden üretilir.
- `tour.js`: analiz sayfasında da adresteki `#` sekmeyi belirler.

## [Unreleased] - 2026-12-22 (Aşama 7a: yeni analiz bölümü ve analiz izni)

### Added
- **Analiz izni** (`project_members.can_analyze`): analizi master admin, çalışmanın koordinatörü ve master admin'in izin verdiği araştırmacılar yapar. İzni yalnızca master admin verir (kontrol panelinde "Analiz izni"); verme ve kaldırma denetim izine yazılır.
- **Tablo 1**: gruplu veya grupsuz, p değerleriyle; "her değişken kendi dolu vakalarıyla" veya complete-case.
- **Eşleştirilmiş testler**: eşleştirilmiş t, Wilcoxon, McNemar, McNemar-Bowker.
- **Değişken türet**: medyan/tertil/quartil, bir veya birden çok sınır değeri, kategori birleştirme, iki ölçüm arasındaki fark veya yüzde değişim, iki tarih arasındaki süre. Bir kez tanımlanır, tüm sekmelerde kullanılır; yalnızca açık sayfada durur, kaydedilmez. Sınırlar o an kilitli olan tüm vakalardan hesaplanır, böylece hasta her analizde aynı gruptadır.
- **Post-hoc ve p (trend)**: ikiden çok grupta düzeltilmiş ikili karşılaştırmalar Tablo 1'de harfle gösterilir (Tukey; Bonferroni düzeltmeli Mann-Whitney, ki-kare veya Fisher). Sıralı gruplarda eğilim: lineer regresyon, Jonckheere-Terpstra, Cochran-Armitage, linear-by-linear. Hepsi dipnotta adıyla yazar.
- **Tablo 1 düzeni**: satır sırası, iki seçenekli değişkenler tek satırda, gruplamanın kaynağı olan değişkende p yerine "—".
- **Değişken dönüşümü**: log10, ln, log2 (hepsi x + 1), bölme değeri, medyan, tertil, quartil. Her değişken için zaman noktası seçilir.
- **İndirme**: tablolar Word ve Excel, grafikler PNG ve SVG; Türkçe veya İngilizce.
- **200 vakalık sentetik takip çalışması** (`demo_data/sagkalim.*`, `uret_sagkalim.py`); turda analiz adımı bu çalışmayı açar, admin turuna "Analiz izni" adımı eklendi.
- Test senaryosu `scenario_analysis.py`: hesaplar R 4.6.0 sonuçlarıyla karşılaştırılır. Yeni bağımlılıklar: `openpyxl`, `python-docx`.

### Changed
- Analiz artık **yalnızca kilitli** verileri ve **tüm merkezleri** kullanır. Tarayıcıya tek tek hasta değerleri değil özetler gider; istisna iki değişkenli saçılım grafiği ile kutu grafiğinin uç değerleridir (vaka kodu gösterilmez).
- `stats_engine.py` yerine `analysis_data.py` (veri), `analysis_engine.py` (testler), `analysis_text.py` (TR/EN), `analysis_export.py` (dosyalar); arayüz `static/js/analysis.js`.

### Removed
- Araştırmacıların izinsiz analiz erişimi ve "Sadece Kilitli Vakaları Dahil Et" kutusu.

### Migration
- `project_members.can_analyze` sütunu açılışta kendiliğinden eklenir; mevcut araştırmacılarda kapalıdır.

## [Unreleased] - 2026-12-22 (Yeni giriş sayfası tasarımı)

### Changed
- **Giriş, kayıt ve şifre sıfırlama sayfaları** yeniden tasarlandı: sayfa prizmanın kenarından ikiye ayrılır (solda dağınık veri, sağda lacivert zeminde form). Prizmadan çıkan hatlar form alanlarının alt çizgisi olur, biri düğmeye bağlanır. Telefon ve tablette prizma formun üstünde durur, hatlar sağ kenardan iner.
- **Animasyon**: soldaki veri tek resim olarak kaymaz; 610 nokta ve 7 çizgi ayrı ayrı soldan prizmaya akar. Oturum başına bir kez oynar (0,6 sn bekleme korunur), bitince durur; hareket azaltma tercihinde hiç oynamaz.
- Hatalı girişte kullanıcı adı yazılı kalır, imleç şifre alanına gelir.
- Giriş sayfasındaki yardım metinleri tek paragrafta birleştirildi (TR/EN).

### Added
- `static/js/auth-scene.js`: sahnenin verisi ve yerleşimi. Hatların ucu alanların gerçek yerine göre hesaplanır; yeni bir alanı bağlamak için `data-lane="field"` yeterlidir.
- Testler: şablonlardaki statik dosyaların varlığı, hatların forma bağlantısı, hatalı girişte kullanıcı adının güvenli gösterimi.

### Removed
- `static/images/login-chaos.webp` (yerini çizim verisi aldı).

## [Unreleased] - 2026-12-22 (Aşama 6: demo alanı ve Uygulamalı Tur)

### Security
- **Betik enjeksiyonu (XSS) kapatıldı**: "Pasife Al" onayında kullanıcı adı doğrudan sayfa koduna yazılıyordu; adına kod yazarak kayıt olan biri admin'in tarayıcısında kod çalıştırabilirdi (Aşama 2a'dan beri). Yeni depo testi aynı kalıbın tekrarını engeller.

### Added
- **Demo alanı**: giriş sayfasında "Demoyu dene" (`DEMO_MODE=1`), sol menüde "Uygulamalı Tur". Her ziyaretçiye örnek çalışmanın kendine ait geçici kopyası açılır; Araştırmacı, Koordinatör ve Admin rolleri arasında geçilebilir. Asıl veritabanı ve asıl oturum etkilenmez.
- **Örnek çalışma** (`demo_data/`): 15 değişken, Başlangıç ve 3. ay, 20 sentetik vaka; kaynak yayına atıf (doi:10.1093/eschf/xvag247).
- **Rehberli turlar** (`demo_tour.py`, `static/js/tour.js`): üç rol için 7, 8 ve 6 adım; İleri, Geri, Kapat.
- `FEEDBACK_URL` ile "Görüş bildir" bağlantısı.
- Aynı tarayıcıda başka sekmede demo açılır veya kapanırsa eski sayfadaki form gönderilmez (yanlış yere kayıt önlenir).
- Test senaryosu `scenario_demo.py`.

### Fixed
- Araştırmacılar tablosunda "Pasife Al" düğmesi dar ekranda kesiliyordu.

## [Unreleased] - 2026-12-22 (Aşama 5d: zaman noktasına doğrudan değişken ekleme)

### Added
- Form Tasarımı: birden çok zaman noktası varsa değişken ekleme formunda **Zaman Noktası** seçimi (varsayılan Başlangıç) ve listede her değişkenin toplandığı zaman noktaları.
- Zaman Noktaları: yeni zaman noktası eklerken işaretleri başka bir zaman noktasından alma.

## [Unreleased] - 2026-12-22 (Aşama 5a-c: tekrarlı ölçüm, "Veri yok", yeni dışa aktarma)

### Added
- **Zaman noktaları** (`/project/{id}/visits`): ekleme, sıralama, kısa kod ve "hangi değişken ne zaman toplanır" tablosu (`visit_variables`). Yeni değişkenler yalnızca Başlangıç'a eklenir. Veri veya kilit bulunan zaman noktası silinemez, verisi olan işaret kaldırılamaz.
- **Ziyaret bazında veri girişi ve kilit** (`visit_locks`): vaka formunda zaman noktası sekmeleri; vaka matrisinde zaman noktası sütunları, seçimi ve "1/3 kilitli" durumu.
- **"Veri yok" işareti** (`case_values.is_missing`): değerden ayrı saklanır, dolu sayılır, analizde eksiktir, denetim izine yazılır. Boş alan varken kilitleme onay ister.
- **Dışa aktarma**: `dataset.sav` (etiketli SPSS), `missing_data.csv`; çok zaman noktalı çalışmada `dataset_long*`. `load_data.R` wide ve long tabloları hazırlar.
- Denetim izinde zaman noktası (`audit_log.visit_name`) ve "Veri yok işaretlendi" olayı.
- Test senaryosu `scenario_visits.py`. Yeni bağımlılık: `pyreadstat`.

### Changed
- Kilit artık vakada değil (`cases.is_locked`), zaman noktasında tutulur. Analiz sayfası yalnızca Başlangıç verisini kullanır.
- Dışa aktarma yalnızca kilitli zaman noktalarını içerir. Tek zaman noktalı çalışmada CSV sütunları öncekiyle aynıdır.
- Vaka formunda bölüm bağlantıları sayfayı tam yükler (sol menüdeki sayaç ve seçili bölüm güncel kalsın diye).
- `visit_order`, `visit_code`, `visit_name` ayrılmış değişken adlarına eklendi.

### Migration
- İlk açılışta otomatik ve bir kez: "Ana Form" → "Başlangıç", tüm değişkenler ona bağlanır, kilitli vakalar Başlangıç kilidine dönüşür. Veri silinmez.

## [Unreleased] - 2026-12-22 (Aşama 3c: ortak kontroller ve vaka servisi)

### Changed
- **`guards.py`**: "giriş yapılmış mı, yetkili mi, proje var mı" kontrolleri tek yerde. Sayfalar bunları `Depends(current_user / admin_user / master_user / member_project / managed_project)` ile ister; kontrol geçmezse sayfa kodu hiç çalışmaz.
- **`case_service.py`**: vaka oluşturma, değer doğrulama, kaydetme ve denetim izi yazma web katmanından ayrıldı. Tekrarlı ölçüm ve CSV içe aktarma aynı kuralları kullanacak.
- Giriş yapmamış kullanıcı yönetim adreslerinde doğrudan giriş sayfasına yönlenir (önceden kontrol paneli üzerinden dolaylı).

### Fixed
- Var olmayan bir proje numarasına bölüm eklenmesi artık mümkün değil (önceden master hesabıyla sahipsiz bölüm kaydı oluşuyordu).

### Removed
- Henüz çalışmayan **Longitudinal** seçeneği yeni proje formundan ve proje listesinden kaldırıldı; veritabanı alanı korunur. Kılavuzdaki ilgili notlar çıkarıldı.

### Added
- Test senaryosu `scenario_case_service.py`.

## [Unreleased] - 2026-12-22 (Aşama 3b: main.py'nin bölünmesi)

### Changed
- **`main.py` 2.642 satırdan yaklaşık 50 satıra indi.** Sayfalar konuya göre `routers/` altında 11 dosyaya, yetki kuralları `permissions.py`'ye, ortak web yardımcıları `web.py`'ye, ara katmanlar `middleware.py`'ye taşındı. Adresler, ekranlar ve davranış değişmedi; başlatma komutu aynıdır (`main:app`).
- Modüller arası kullanılan yardımcıların başındaki alt çizgi kaldırıldı (`_is_master` → `is_master` gibi).

### Added
- `scenario_access.py`: uygulamadaki tüm adresleri, giriş yapmamış ve projeye yetkisi olmayan kullanıcılarla otomatik tarar; veri sızmadığını ve değişmediğini denetler.
- Depo testleri: `main.py`'ye route eklenmemesi, her router'ın bağlı olması, router'ların birbirini içe aktarmaması.
- `DEVELOPMENT.md`: kod haritası.

## [Unreleased] - 2026-12-22 (Aşama 3a: yazı tipi ve ortak şablon)

### Changed
- **Yazı tipi Inter oldu** (önceden Source Sans 3). Tüm yazı tipleri (Inter 400/500/600/700, Fira Code 400/500/600; Latin + Latin Extended, yani Türkçe karakterler tam) `static/vendor/fonts/` altından sunulur (SIL OFL lisansları yanında). **Google Fonts'a artık hiç istek gitmez** (gizlilik, hastane ağında engel riski, yükleme hızı). Rakamlar tablolarda hizalı (`tnum`). Analiz grafikleri de Inter kullanır.
- **Ortak şablon `templates/base.html`**: 9 sayfanın tekrarlanan `<head>` bölümü (kütüphaneler, CSS, yazı tipi, ortak stiller) tek dosyada toplandı; sayfalar yalnızca başlık ve içeriklerini tanımlar. Görünüm değişikliği artık tek yerden yapılır.
- Giriş/kayıt/sıfırlama sayfaları da yerel yazı tipini kullanır.
- Kenar çubuğundaki "Araştırmacılar & Merkezler" etiketi sarılınca sola hizalı.

### Added
- Depo testleri: şablonlarda dış stil/yazı tipi bağlantısı olmaması ve yazı tipi dosyalarının varlığı.

## [Unreleased] - 2026-12-22 (Aşama 2b: rol hiyerarşisi)

### Added
- **Üç düzey yetki**: Master Admin (`is_master`, yerleşik `admin`), Koordinatör (`role='admin'`, master değil) ve Araştırmacı. Koordinatörün yönetim yetkisi **yalnızca üyesi olduğu (master'ın yetki verdiği) projelerle** sınırlıdır: form tasarımı, protokol, davet, vaka kilidi, dışa aktarma, denetim izi, merkez görünümü anahtarı ve üye yönetimi.
- **Davette rol seçimi** (`invite_tokens.role`, otomatik geçiş): yalnızca master "Koordinatör" daveti verebilir; koordinatörün oluşturduğu davetler her zaman araştırmacıdır.
- **Rol değiştirme** (`POST /users/{id}/role`, yalnızca master): araştırmacıyı koordinatör yapma / geri çevirme; oturum sürümü artırılır (yeniden giriş).
- Test senaryosu `scenario_roles.py` (47 kontrol); `scenario_security.py` yeni kurala uyarlandı.

### Changed
- **Yeni proje oluşturma yalnızca master admin'de** (`/projects/create`).
- **Merkezler**: koordinatör merkez ekleyebilir; yeniden adlandırma ve silme yalnızca master.
- **Kullanıcı listesi kapsamı**: koordinatör yalnızca kendi projelerindeki araştırmacıları görür; atama, şifre sıfırlama bağlantısı ve pasife alma yalnızca bu kişiler için geçerlidir. Master herkesi yönetir (koordinatör hesapları dahil, şifre sıfırlama bağlantısı üretebilir).
- Proje üyeleri ekranı: koordinatör yalnızca yönetebildiği araştırmacıların üyeliğini değiştirir; koordinatör yetkilerini yalnızca master verir/alır. Davet listesi, bekleyen sıfırlamalar ve merkez sayıları da yetkili projelerle sınırlandı.
- Ekranlarda rol etiketleri: "Master Admin" / "Koordinatör" / "Araştırmacı".
- Kılavuz: roller, koordinatör ekleme ve yetki kapsamı.

### Notes
- Mevcut hesaplar etkilenmez: `admin` master olarak kalır; daha önce oluşturulmuş başka `admin` rollü hesaplar artık yalnızca üye oldukları projeleri yönetir (gerekirse master **Üyeler** ekranından yetki vermeli).

## [Unreleased] - 2026-12-22 (Aşama 2a: oturum ve hesap güvenliği)

### Added
- **Kullanıcıyı pasife alma / etkinleştirme** (`POST /users/{id}/deactivate|activate`, dashboard "Hesap" sütunu). Pasif kullanıcı giriş yapamaz (şifre doğruysa açıklayıcı mesaj; yanlışsa genel hata, hesap durumu sızdırılmaz) ve açık oturumları anında geçersiz olur. Kendi hesabı ve master admin pasife alınamaz; admin hesaplarını yalnızca master admin yönetir. Veriler ve denetim izi korunur.
- **Sunucu tarafında oturum iptali**: `users.session_version` çereze yazılır; şifre değişimi, şifre sıfırlama, pasife alma ve yeni **"Tüm cihazlardan çıkış yap"** (`POST /profile/logout-all`, Profilim sayfası) sürümü artırır. Şifreyi değiştiren cihaz açık kalır.
- `users.is_active`, `users.is_master`, `users.session_version` sütunları (otomatik geçiş; mevcut `admin` hesabı master olur).
- **CSRF savunması**: POST/PUT/PATCH/DELETE isteklerinde `Origin` (yoksa `Referer`) bu siteyle (veya `PUBLIC_BASE_URL`) eşleşmezse veya `Sec-Fetch-Site: cross-site` ise `403`. Giriş formu dahil tüm POST'lar kapsanır.
- `TRUSTED_PROXY_COUNT` ortam değişkeni: proxy arkasında giriş sınırlayıcı için doğru istemci adresi (varsayılan `0` = eski davranış).
- Test senaryosu `scenario_security.py` (43 kontrol).

### Changed
- **`SECRET_KEY` zorunlu**: tanımlı değilse uygulama açıklayıcı hatayla başlamaz (önceden rastgele anahtarla sessizce açılıp her yeniden başlatmada herkesi çıkışa zorluyordu). Kısa anahtar için yalnızca uyarı verilir.
- Şifre sıfırlandığında kullanıcının eski açık oturumları artık kapanır.
- Kılavuz: pasife alma, tüm cihazlardan çıkış, "İstek reddedildi" ve "Hesabınız pasif" yönergeleri.

### Notes
- Render'da `SECRET_KEY` zaten tanımlı olmalıdır; değilse deploy açılmaz.
- `TRUSTED_PROXY_COUNT` bu sürümde bilerek kapalıdır; Render'ın proxy zincirini doğrulamadan açmayın.

## [Unreleased] - 2026-12-22 (Aşama 1: güvence ve tekrarlanabilir kurulum)

### Changed
- **Python 3.12'ye sabitlendi** (`.python-version`). Yerel, GitHub Actions ve Render aynı sürümde çalışır; önceden yerelde 3.8 (destek dışı), Render'da farklı bir sürüm kullanılıyordu.
- **Bağımlılıklar sabitlendi**: `requirements.in` (doğrudan) → `requirements.txt` (tüm paketler `==` sürümlü, Linux/macOS Intel/Apple Silicon için hazır paket doğrulandı). `requirements-dev.txt` test bağımlılıklarını ekler.
- **Dış JavaScript kütüphaneleri yerelleştirildi** (`static/vendor/`: htmx 2.0.4, lucide 1.95.0, plotly 2.35.2). Artık `unpkg.com` / `cdn.plot.ly` adreslerine bağımlılık, `lucide@latest` belirsizliği ve CDN kaynaklı tedarik zinciri riski yok. Sürümlü dosya adları için `Cache-Control: public, max-age=31536000, immutable`; CSS ve diğer statik dosyalar `no-cache` kalır.

### Added
- **Testler depoya alındı** (`tests/`): 3 senaryo betiği (çekirdek/güvenlik, yardım, denetim izi) + depo düzeni testleri, `pytest` ile ~20 sn. GitHub Actions (`.github/workflows/tests.yml`) her push ve pull request'te çalıştırır.
- `DEVELOPMENT.md`: yerel kurulum, test, bağımlılık güncelleme ve Render notları.

### Notes
- Yazı tipleri hâlâ Google Fonts'tan yüklenir (yedek yazı tipleri tanımlı); yerelleştirilmesi sonraki adım olabilir.
- Render'da `PYTHON_VERSION=3.12` ortam değişkeni tanımlanmalıdır.

## [Unreleased] - 2026-12-21 (Denetim izi)

### Added
- **Denetim İzi (`audit.py`, `models.AuditLog`, `templates/audit.html`, `GET /project/{id}/audit`)**: Yalnızca koordinatör görür. Kayıtlar: vaka oluşturma, alan değerinin girilmesi / değiştirilmesi / silinmesi (eski ve yeni değerle; Tek Seçimde `kod = etiket`), aralık dışı değer onayı notu, vaka kilitleme / kilit açma, değişken ve bölüm arşivleme / silme / geri yükleme. Her satırda zaman (UTC saklanır, Türkiye saatiyle gösterilir), kullanıcı numarası, ad, kullanıcı adı ve merkez, vaka kodu, değişken kodu ve etiketi bulunur.
- Kayıt, veri değişikliğiyle aynı `commit` içinde yazılır; değişmeyen alanlar için satır üretilmez. Tabloda yabancı anahtar yoktur ve ad/kod kopyaları satırda saklanır; kullanıcı veya değişken sonradan değişse ya da silinse bile kayıt okunabilir kalır. Arayüzde düzenleme/silme yolu yoktur.
- Sayfada vaka kodu, olay türü, kullanıcı ve tarih aralığı filtreleri; sayfa başına 50 kayıt. Proje menüsüne (yalnızca admin) "Denetim İzi" bağlantısı.
- Kılavuz: `docs/08-denetim-izi.md` eklendi, `08-yenilikler.md` dosyası `09-yenilikler.md` olarak yeniden adlandırıldı.

### Notes
- Yeni `audit_log` tablosu `create_all` ile kendiliğinden oluşur; mevcut veritabanında elle işlem gerekmez.
- Günlük bugünden itibaren tutulur; geçmiş veriler için kayıt yoktur. Giriş/çıkış, davet ve protokol değişiklikleri kaydedilmez.

## [Unreleased] - 2026-12-21 (Giriş animasyonu başlangıcı)

### Changed
- **Giriş animasyonu (`_auth_base.html`)**: Animasyon artık sayfa, yazı tipi ve kaos görseli hazır olduktan, sekme görünür olduktan ve 0,6 sn beklendikten sonra başlar; ilk kareler kaçmaz. Beklerken sahne gizlidir. "Oynandı" işareti (`sessionStorage`) başlangıçta değil, animasyon başladığında atılır. Ağ takılırsa en geç 3 sn sonra başlar; hareket azaltma tercihinde sahne bekleme olmadan statik görünür.

## [Unreleased] - 2026-12-21 (Yardım / kullanım kılavuzu)

### Added
- **Yardım Merkezi (`/yardim`, `/yardim/{slug}`)**: Yalnızca giriş yapmış kullanıcılar görür; girişsiz istek `/` adresine yönlenir. Sayfalar `docs/NN-adres.md` dosyalarından okunur (ön bilgi bloğu: `baslik`, `kimler`, `guncelleme`, `ozet`). Her sayfada "Kimler için" etiketi, son güncelleme tarihi, sayfa içi başlık listesi ve önceki/sonraki bağlantıları bulunur.
- `help_docs.py` (Markdown yükleyici, dosya değişim zamanına göre önbellek; yol gezintisine kapalı, adres yalnızca mevcut dosya adlarından eşleşir), `templates/yardim.html`.
- Tüm kenar çubuklarına (Çalışmalar, Profilim, proje menüsü, vaka formu) **Yardım** bağlantısı.
- `docs/` altında 8 sayfa: Başlarken, Çalışma kurulumu, Veri girişi, Vaka matrisi, Analiz ve dışa aktarma, Veri güvenliği, Sorun giderme, Yenilikler.

### Notes
- `requirements.txt` dosyasına `markdown` eklenmelidir. Paket yoksa uygulama çalışır, sayfalar düz metin olarak gösterilir.
- Ham değişiklik günlüğü sitede yayınlanmaz; yalnızca GitHub'da kalır.
- Kılavuz her revizyonda güncellenmez; yalnızca kullanıcı deneyimi değiştiğinde güncellenir.

## [Unreleased] - 2026-12-21 (Tam ekran giriş sayfası)

### Changed
- **Giriş / kayıt / şifre sıfırlama düzeni (`_auth_base.html`)**: Bölünmüş panel yerine tam ekran sahne: solda eskiz kaos, ortada düz renkli prizma, sağda DAG akışı; form kartı yarı saydam (backdrop-blur) olarak akışın son sütununu örter. Tablet ve telefonda kart üstte, sahne altta.
- **Metin**: Logonun altında yalnızca ürün tanımı kaldı; slogan, manifesto ve uzun alt bilgi kaldırıldı. Alt bilgi: "© 2026 BKLabs". Kart altındaki davet / şifre notu iki kısa satıra indi.
- **Düğme rengi**: Giriş sayfalarında beyaz yazı kontrastı için `#2f6fa8`.

### Added
- **Tek seferlik akış animasyonu**: Kaos belirir, prizma ve ışınlar gelir, çizgiler soldan sağa akar, düğümler ve çıkış noktaları sırayla görünür (~3,5 sn). Oturum başına bir kez oynar (`sessionStorage`); yenileme, yanlış şifre ve sayfa geçişlerinde tekrar etmez; `prefers-reduced-motion` açıkken hiç oynamaz.
- `templates/_login_scene.html` (satır içi SVG sahne), `static/images/login-chaos.webp` (eskiz kaos katmanı, ~95 KB).

### Removed
- `static/images/login-prism.png` ve `login-prism.webp` (artık kullanılmıyor, silinebilir).

## [Unreleased] - 2026-12-18 (Güvenlik, performans ve giriş sayfaları)

### Fixed
- **Oturum (`main.py`)**: Başka bir kullanıcıyla giriş yapınca eski oturumun cookie'sinin yeni girişin üstüne yazılması düzeltildi.
- **Davetle kayıt (`register_invite.html`)**: Dosya eski giriş formuydu; gerçek kayıt formu (ad, e-posta, telefon, kullanıcı adı, şifre + tekrar, kimlik bilgisi girmeme onayı) yazıldı.
- **Apostrof hatası (`dashboard.html`)**: Merkez silme onayı ve davet kopyalama düğmeleri `data-*` özniteliklerine taşındı.
- **Protokol dosyaları**: Metin ve görsel artık veritabanında; görsel yalnızca proje üyelerine yetkili route'tan sunulur (`nosniff`). SVG yükleme kaldırıldı, içerik (magic byte) ve 5 MB sınırı kontrol edilir. Eski `static/protocols` dosyaları açılışta DB'ye aktarılır ve `legacy_protocols_backup/` klasörüne taşınır; `/static/protocols` artık sunulmaz.
- **Statik yol**: `static` ve `templates` çalışma klasöründen bağımsız, uygulama klasöründen okunur (PyInstaller dahil).
- **İstatistik (`stats_engine.py`)**: Tüm değerleri aynı olan gruplarda testler artık hata vermez; "hesaplanamadı" uyarısı gösterilir.
- **Sunucu tarafı doğrulama**: Değişken kodu (`^[a-z][a-z0-9_]*$`, ayrılmış adlar), tip, min/max, seçenek kodları (tam sayı, benzersiz, en az 2). Veri girilmiş değişkende tip değişikliği ve kullanılan seçenek kodlarının silinmesi engellenir. Değişken bölüm/proje eşleşmesi kontrol edilir.

### Security
- Oturum cookie'si HTTPS arkasında `Secure`; güvenlik başlıkları (`nosniff`, `X-Frame-Options`, `Referrer-Policy`, HSTS).
- Giriş denemesi sınırı (kullanıcı adı başına 8, istemci başına 40 hata / 15 dk), kullanıcı bulunamasa da hash doğrulaması.
- Şifre en az 10 karakter (kayıt, sıfırlama, profil); kullanıcı adı ve e-posta doğrulaması; kullanıcı adı büyük/küçük harf duyarsız benzersiz; davet tek kullanımlık ve atomik.
- Çıkış artık `POST /logout`.
- CSV/Excel formül enjeksiyonuna karşı hücreler (`=`, `+`, `-`, `@`) etkisizleştirilir.
- Araştırmacı dashboard'unda yalnızca görebildiği vakaların sayısı gösterilir.

### Performance
- Dashboard ve vaka listesinde N+1 sorgular kaldırıldı (eager loading, SQL `count`/`group by`).
- Vaka matrisine sayfalama (50/sayfa), vaka kodu arama ve açık/kilitli filtresi eklendi.

### Added
- **Giriş / kayıt / şifre sıfırlama**: ortak `_auth_base.html` düzeni; TR/EN dil anahtarı (`i18n.py`); telefonda form ilk sırada; erişilebilirlik (`role="alert"`, `aria-pressed`); `DEMO_MODE=1` ile "test ortamı" bandı; ürün tanımı satırı; şeffaf WebP illüstrasyon (3,3 MB → 257 KB).
- **Şifre sıfırlama**: Admin, kullanıcı için 24 saat geçerli tek kullanımlık bağlantı üretir (`/users/{id}/reset-link`, `/reset`).
- **Marka**: DAG "BK" işareti sidebar'da ve favicon'da; slogan tüm sayfalarda "research without boundaries".
- **Derlenmiş Tailwind**: CDN yerine `static/css/app.css` (şablon değişince `tailwind.config.js` ile yeniden derleyin).
- **Form tasarımcı**: değişken kodu elle düzenlenince otomatik öneri ezmiyor.

## [Unreleased] - 2026-12-17

### Changed
- **Login page (`login.html`)**: Replaced the prism illustration with a clean ink/technical drawing style (`static/images/login-prism.png`) without grid lines, labels, or yellow paper tint.
- **Background & blending**: Updated the left editorial panel background from `#f7f5f0` to `#f4f3ee` to match the illustration seamlessly and removed `mix-blend-mode: multiply` to prevent darkening artifacts.
- **Layout & sizing**: Kept the manifesto grouped closely below the BKLabs logo, scaled the prism illustration up by 25% (`max-w-[42.5rem]`, `max-h-[22rem]` / `sm:max-h-[24rem]`), and balanced the right login form panel typography (approx. +8% from original baseline).

### Fixed
- **Static assets (`main.py`)**: Verified FastAPI `StaticFiles` mounting so `/static/images/login-prism.png` serves correctly without 404 errors.

## [Güncel] - 2026-12-17 (REDCap Esintili UI/UX ve Navigasyon Güncellemeleri)

### 1. Merkez & Kullanıcı Yönetimi (`main.py`, `dashboard.html`)
- Merkez ekleme, adını güncelleme (`/sites/{site_id}/rename`) ve güvenli silme kuralları eklendi (bağlı aktif kullanıcı veya vaka varsa silme işlemi engelleniyor).
- Merkez adı güncellendiğinde ilişkili kullanıcı ve vaka kayıtları otomatik olarak senkronize ediliyor.

### 2. Dashboard / Çalışmalar Listesi (`dashboard.html`)
- Proje tablosuna **Form/Bölüm sayısı**, **Değişken sayısı** ve **Durum rozeti** (*Tasarım / Aktif*) eklendi.
- Üst kısma proje adına göre anlık filtreleme yapan **canlı arama kutusu** (`#project-search`) eklendi.

### 3. Vaka Matrisi (`main.py`, `cases_list.html`)
- `list_cases` endpoint'ine `site_id` filtresi ve merkez sorumlusu iletişim bilgileri (e-posta/telefon) desteği eklendi.
- Tablo üstüne **Merkez Filtresi** (`<select>`), **Merkez Sorumluları iletişim şeridi** ve renkli **Durum/Kilit Göstergesi (Legend)** eklendi.

### 4. Veri Giriş Formu ve Kilit Şeridi (`case_form.html`)
- Kilitli vakaların en üstüne saat/tarih içermeyen, sade ve belirgin **"Kilitli Kayıt"** uyarı bandı eklendi.
- `hx-boost` ile dinamik bölüm geçişlerinde ikonların kaybolmaması için `htmx:afterSwap` sonrası `lucide.createIcons()` tetiklemesi eklendi.

### 5. Protokol & Kriterler Sayfası (`main.py`, `protocol.html`)
- Veritabanı şemasına dokunmadan `static/protocols/` altında JSON ve görsel tabanlı protokol yönetimi eklendi (`/project/{project_id}/protocol` ve `/save`).
- Dahil edilme/dışlama kriterleri listesi, çalışma özeti ve akış şeması görseli yükleme/görüntüleme özelliği oluşturuldu.

### 6. Hibrit Sol Menü Mimarisi (`_project_sidebar.html` ve proje sayfaları)
- Tekrar eden sol menü kodu `templates/_project_sidebar.html` ortak parçasına taşındı.
- Genel kontrol paneli bağlantıları sabit tutulurken, aktif projenin altında alt kırılım (*Vaka Matrisi, Protokol & Kriterler, Form Tasarımı, Analiz & İstatistik*) açılacak şekilde `cases_list.html`, `protocol.html`, `builder.html` ve `analysis.html` sayfalarına uygulandı.
