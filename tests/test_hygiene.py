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
