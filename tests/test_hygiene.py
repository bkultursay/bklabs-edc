"""Depo düzeni kontrolleri: dış betik yok, bağımlılıklar sabit, Python sürümü tutarlı."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_no_external_scripts_in_templates():
    """Tüm JS kütüphaneleri static/vendor altından sunulur (hastane ağında CDN engeli ve tedarik zinciri riski)."""
    bad = []
    for f in (ROOT / "templates").glob("*.html"):
        for m in re.finditer(r"<script[^>]+src=[\"'](https?:)?//[^\"']+", f.read_text(encoding="utf-8")):
            bad.append(f"{f.name}: {m.group(0)[:100]}")
    assert not bad, "Dış kaynaklı <script> bulundu:\n" + "\n".join(bad)


def test_vendored_files_referenced_by_templates_exist():
    missing = []
    for f in (ROOT / "templates").glob("*.html"):
        for ref in re.findall(r"/static/vendor/[A-Za-z0-9._/-]+\.[A-Za-z0-9]+", f.read_text(encoding="utf-8")):
            if not (ROOT / ref.lstrip("/")).is_file():
                missing.append(f"{f.name}: {ref}")
    assert not missing, "\n".join(missing)


def test_requirements_are_pinned():
    for name in ("requirements.txt", "requirements-dev.txt"):
        lines = [l.strip() for l in (ROOT / name).read_text().splitlines()]
        pkgs = [l for l in lines if l and not l.startswith(("#", "-"))]
        unpinned = [l for l in pkgs if "==" not in l]
        assert pkgs and not unpinned, f"{name}: sabitlenmemiş paketler: {unpinned}"


def test_python_version_consistent():
    want = (ROOT / ".python-version").read_text().strip()
    wf = (ROOT / ".github" / "workflows" / "tests.yml").read_text()
    assert f'python-version-file: ".python-version"' in wf or f'"{want}"' in wf
    assert re.fullmatch(r"3\.\d+(\.\d+)?", want)


def test_no_external_fonts_or_styles():
    """Yazı tipleri ve stiller kendi sunucumuzdan gelir (gizlilik: hasta verisi girilen sayfalar Google'a istek atmamalı)."""
    bad = []
    for f in (ROOT / "templates").glob("*.html"):
        txt = f.read_text(encoding="utf-8")
        for m in re.finditer(r"<link[^>]+href=[\"'](https?:)?//[^\"']+", txt):
            if "stylesheet" in m.group(0) or "font" in m.group(0):
                bad.append(f"{f.name}: {m.group(0)[:100]}")
    assert not bad, "Dış kaynaklı stil/yazı tipi bulundu:\n" + "\n".join(bad)


def test_font_css_files_exist():
    css = next((ROOT / "static" / "vendor" / "fonts").glob("fonts-*.css"))
    missing = [u for u in re.findall(r"url\(([^)]+)\)", css.read_text()) if not (css.parent / u).is_file()]
    assert not missing, missing


def test_main_only_wires_the_app():
    """Route'lar routers/ altında durur ve her router main.py'ye bağlıdır (dosya eklenip bağlanması unutulmasın)."""
    main = (ROOT / "main.py").read_text(encoding="utf-8")
    assert not re.search(r"@app\.(get|post|put|patch|delete)\(", main), "main.py içine route eklemeyin; routers/ kullanın"
    loop = main[main.index("for module in"):]
    unwired = [f.stem for f in (ROOT / "routers").glob("*.py") if f.stem != "__init__" and not re.search(rf"\b{f.stem}\b", loop)]
    assert not unwired, f"main.py'ye bağlanmamış router: {unwired}"


def test_routers_do_not_import_each_other():
    bad = [f.name for f in (ROOT / "routers").glob("*.py")
           if re.search(r"^(from|import) (routers|main)\b", f.read_text(encoding="utf-8"), re.M)]
    assert not bad, f"Router'lar birbirini içe aktarmamalı (ortak kodu web.py/permissions.py'ye alın): {bad}"


def test_no_text_interpolated_into_inline_javascript():
    """onclick/onsubmit içine {{ ad }} yazmak XSS açığıdır (tırnak kaçışı HTML çözülünce geri gelir). data-* kullanın."""
    allowed = re.compile(r"\{\{\s*([\w.]+\.id|0 if visit_locked else total_vars - total_filled|'[^{}]*' if u\.role == 'admin' else '[^{}]*')\s*\}\}")
    bad = []
    for f in (ROOT / "templates").glob("*.html"):
        for m in re.finditer(r"\son\w+=\"([^\"]*)\"", f.read_text(encoding="utf-8")):
            if "{{" in allowed.sub("", m.group(1)):
                bad.append(f"{f.name}: {m.group(1)[:90]}")
    assert not bad, "\n".join(bad)


def test_static_files_referenced_by_templates_exist():
    missing = []
    for f in (ROOT / "templates").glob("*.html"):
        for ref in re.findall(r"/static/[A-Za-z0-9._/-]+\.[A-Za-z0-9]+", f.read_text(encoding="utf-8")):
            if not (ROOT / ref.lstrip("/")).is_file():
                missing.append(f"{f.name}: {ref}")
    assert not missing, "\n".join(missing)


def test_auth_pages_connect_scene_to_form():
    """Giriş sahnesindeki hatlar data-lane işaretli öğelere bağlanır; işaret silinirse çizim boşa düşer."""
    macros = (ROOT / "templates" / "_auth_macros.html").read_text(encoding="utf-8")
    assert macros.count('data-lane="field"') >= 2
    for name in ("login.html", "reset_password.html"):
        assert 'data-lane="button"' in (ROOT / "templates" / name).read_text(encoding="utf-8")
