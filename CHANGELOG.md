# BKLabs - Revizyon ve Değişiklik Günlüğü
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
