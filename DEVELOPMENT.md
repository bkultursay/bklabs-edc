# Geliştirme notları

## Gereksinimler
- **Python 3.12** (`.python-version` dosyasında yazılıdır; yerel, GitHub Actions ve Render aynı sürümü kullanır).

## Yerel kurulum (macOS)
```bash
# Python 3.12 yoksa (biri yeterli):
brew install python@3.12        # veya: pyenv install 3.12 && pyenv local 3.12

cd klinik_edc
rm -rf venv                     # eski venv (Python 3.8) silinir
python3.12 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements-dev.txt   # üretim + test bağımlılıkları, hepsi sabit sürüm

export ADMIN_PASSWORD=...  SECRET_KEY=...   # veya .env ile. SECRET_KEY olmadan uygulama BAŞLAMAZ
# SECRET_KEY üretmek için: python -c "import secrets; print(secrets.token_hex(32))"
uvicorn main:app --reload
```

## Kod haritası
| Dosya | İçerik |
|---|---|
| `main.py` | Uygulamayı kurar, ara katmanları ve router'ları bağlar. **Buraya route eklenmez.** |
| `permissions.py` | Yetki kuralları (master / koordinatör / araştırmacı) — tek yer |
| `guards.py` | Sayfa girişindeki ortak kontroller (giriş, yetki, proje) |
| `case_service.py` | Vaka oluşturma, değer doğrulama ve kaydetme kuralları |
| `visit_service.py` | Zaman noktaları, işaretleme tablosu, ziyaret kilidi ve doluluk kuralları |
| `export_service.py` | Dışa aktarma dosyaları (CSV, .sav, sözlük, eksik veri listesi, R betiği) |
| `demo.py`, `routers/demo_area.py` | Demo alanları: kişiye özel geçici veritabanı, giriş, rol değiştirme, çıkış |
| `demo_seed.py`, `demo_data/` | Örnek çalışmanın içeriği (`calisma.json`, `vakalar.csv`; 200 vakalık analiz örneği `sagkalim.json`, `sagkalim.csv`) ve kurulumu |
| `demo_tour.py`, `static/js/tour.js` | Rehberli turun metinleri/adımları ve ekrandaki kutucuklar |
| `web.py` | Şablonlar, statik dosyalar, çerez ve adres yardımcıları |
| `middleware.py` | CSRF denetimi, güvenlik başlıkları, oturum yenileme |
| `routers/login.py` | Giriş, davetle kayıt, şifre sıfırlama, çıkış |
| `nav.py`, `templates/_menu.html` | Sol menü ve giriş sonrası açılacak sayfa |
| `routers/dashboard.py` | Çalışma listesi, yeni çalışma, çalışması olmayan hesaplar |
| `routers/members.py`, `member_service.py`, `templates/_person.html` | Üyeler ve merkezler sayfası, analiz izni, merkezler arası görünüm |
| `routers/overview.py` | Çalışmanın Özet sayfası |
| `routers/accounts.py` | Merkezler, hesaplar, roller, davetler |
| `routers/profile.py` | Profilim |
| `routers/protocol.py`, `protocol_service.py` | Protokol metni, güncellemeler (Özet duyurusu), dosyalar |
| `routers/builder.py`, `static/js/form-builder.js` | Form tasarımı |
| `routers/visits.py`, `static/js/visits.js` | Zaman noktaları sayfası |
| `routers/cases.py`, `static/js/case-form.js` | Vaka listesi, veri girişi, kilit |
| `routers/export.py` | Dışa aktarma (.zip) |
| `routers/analysis.py` | Analiz & İstatistik (izin: `permissions.can_analyze`) |
| `analysis_data.py`, `analysis_engine.py` | Kilitli verinin okunması ve dönüşümler; istatistik testleri |
| `stats_models.py` | Modellerin saf hesabı (numpy/scipy): GLM, ordinal, Cox, RCS, KM, log-rank, DeLong |
| `analysis_models.py`, `analysis_curves.py` | Regresyon ve Cox raporu; Kaplan-Meier ve ROC raporu |
| `analysis_request.py`, `analysis_rcode.py` | İsteğin okunup rapora yönlendirilmesi; aynı isteğin R kodu ve yapay zekâ metni |
| `analysis_text.py`, `analysis_export.py` | TR/EN çıktı metinleri; Word ve Excel dosyaları |
| `routers/own_data.py`, `own_data.py` | Kendi verim: istekle gelen sütunların denetimi, `Study` yerine geçen `OwnStudy`, kullanıcının dosyasını okuyan R kodu. Veritabanına dokunmaz |
| `static/js/own-read.js`, `own-prep.js`, `own-data.js` | Tarayıcıda dosya okuma (xlsx, csv, sav); kimlik denetimi, tür tahmini, sorunlar; ekranlar |
| `demo_data/uret_ornek_excel.py` | Örnek Excel (`static/ornek/`); satır sayısı değişirse `own_data.SAMPLE_ROWS` da değişir |
| `routers/audit_log.py` | Denetim izi ekranı (kaydı yazan: `audit.py`) |
| `routers/help.py` | Yardım sayfaları |

Yeni sayfa: ilgili router'a ekleyin; proje yetkisi için `Depends(member_project)` (görüntüleme) veya
`Depends(managed_project)` (yönetim) kullanın (`guards.py`).
Router'lar birbirini içe aktarmaz. Yeni router dosyasını `main.py`'deki listeye bağlayın.

## Testler
```bash
python -m pytest -q            # ~20 sn
python -m pytest -q -k audit   # yalnızca denetim izi senaryosu
```
- `tests/scripts/scenario_*.py`: uygulamayı gerçek kullanıcı gibi kullanan senaryolar (giriş, yetkiler, merkez izolasyonu,
  kilitleme, form tasarımı, analiz, dışa aktarma, yardım sayfaları, denetim izi). Her biri uygulamanın temiz bir kopyasında
  ve geçici veritabanıyla çalışır; gerçek `edc.db` dosyasına dokunulmaz.
- `scenario_access.py`: tüm adresleri otomatik tarar; yetki kontrolü unutulan yeni bir proje sayfasını yakalar.
- `scenario_models.py`: regresyon, Cox, KM ve ROC sonuçlarını R değerleriyle karşılaştırır. `analysis_rcode.py` değişirse üretilen betikler R'da yeniden çalıştırılmalıdır.
- `scenario_analysis.py`: istatistik sonuçlarını R 4.6.0 değerleriyle karşılaştırır; `demo_data/sagkalim.csv` değişirse referanslar R'da yeniden hesaplanmalıdır.
- `scenario_own.py`: aynı veriyi hem çalışma hem yüklenmiş dosya olarak analiz edip sonuçları karşılaştırır. `own_prep.test.js` (Node 20+): dosya okuma ve hazırlık; Node yoksa atlanır.
- `tests/test_hygiene.py`: dış kaynaklı betik/yazı tipi yok, `main.py`'de route yok, router'lar bağlı, bağımlılıklar sabit, Python sürümü tutarlı.
- GitHub'a her push'ta `.github/workflows/tests.yml` aynı testleri çalıştırır.

## Bağımlılıkları güncelleme
`requirements.in` doğrudan bağımlılıkları, `requirements.txt` bunlardan üretilen **sabit** sürümleri tutar.
Sürüm güncellemek için (örnek: `uv` kurulu olmalı: `pip install uv`):
```bash
uv pip compile requirements.in --python 3.12 -o requirements.txt --no-header
uv pip compile requirements-dev.in --python 3.12 -o requirements-dev.txt --no-header
python -m pytest -q            # güncellemeden sonra testler geçmeli
```

## Dış JavaScript kütüphaneleri
`static/vendor/` altındadır (htmx, lucide, plotly); sürüm dosya adındadır ve internetten yüklenmez. Güncellemek için yeni sürümü
indirip dosya adını ve şablonlardaki bağlantıyı değiştirin. (`tests/test_hygiene.py` dış `<script>` kaynağına izin vermez.)

## Tailwind CSS

Ekranlar `static/src/tw.css` içindeki elle yazılmış `ui-*` sınıflarını kullanır (renkler dosyanın başındaki değişkenlerde). Açılır kutu, onay sorusu, kopyalama gibi ortak davranışlar `static/js/ui.js` içindedir ve HTML'de `data-*` ile çağrılır.
Şablonlarda yeni sınıf kullanınca derleyin:
```bash
npx tailwindcss@3 -c tailwind.config.js -i static/src/tw.css -o static/css/app.css --minify
```

## Demo alanı
- Her ziyaretçi, imzalı `demo_token` çerezine bağlı ayrı bir SQLite dosyası kullanır (sunucunun geçici klasöründe). `middleware.demo_middleware`
  isteği oraya yönlendirir; asıl veritabanı ve `session_token` demoda hiç kullanılmaz. Bu kural `scenario_demo.py` ile korunur.
- Örnek çalışmayı değiştirmek için `demo_data/` dosyalarını düzenleyin. Değişken/vaka sırası değişirse `demo_tour.IDS` de güncellenmelidir
  (test uyarır). Tur metinleri `demo_tour.py` içindedir.
- `demo_data/`ya **gerçek hasta kaydı koymayın**; depo herkese açıktır.
- `DEMO_MODE=1`: hesabı olmayanlar da giriş sayfasındaki "Demoyu dene" ile girebilir. Kapalıyken yalnızca hesabı olanlar sol menüden girer.
- `FEEDBACK_URL` (isteğe bağlı, `https://...`): "Görüş bildir" bağlantısı; tanımlı değilse görünmez.

## Render
- Build: `pip install -r requirements.txt` — Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Ortam değişkenleri: `PYTHON_VERSION=3.12`, `SECRET_KEY` (zorunlu), `ADMIN_PASSWORD`, `DEMO_MODE` (demo için `1`).
- İsteğe bağlı: `PUBLIC_BASE_URL` (özel alan adı, ör. `https://edc.ornek.org`; davet bağlantıları ve CSRF denetimi bunu kullanır),
  `COOKIE_SECURE=1`, `TRUSTED_PROXY_COUNT` (uygulamanın önündeki güvenilir proxy sayısı; giriş denemesi sınırlayıcının
  gerçek istemci adresini görmesi için. Varsayılan `0`: `X-Forwarded-For` yok sayılır. Hop sayısını doğrulamadan açmayın.)

## Güvenlik notları
- CSRF: durum değiştiren istekler (POST vb.) `Origin`/`Referer` başlığı bu siteyle eşleşmezse `403` ile reddedilir.
  Testlerde istemciye `origin` başlığı eklenir. Özel alan adına geçince `PUBLIC_BASE_URL` tanımlayın.
- Oturumlar imzalı çerezdir; kullanıcının `session_version` değeri şifre değişimi, pasife alma ve "tüm cihazlardan çıkış"ta
  artar ve eski çerezleri geçersiz kılar.
