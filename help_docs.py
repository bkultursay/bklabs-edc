"""Kullanım kılavuzu (docs/*.md) yükleyici.

Her dosya `NN-adres.md` adını taşır (NN sıralama, adres URL parçası) ve şu başlık bloğuyla başlar:

    ---
    baslik: Başlarken
    kimler: Herkes            (Herkes / Yönetici / Araştırmacı)
    guncelleme: 2026-12-21    (elle yazılır; dosya tarihi dağıtımda değiştiği için kullanılmaz)
    ozet: Tek cümlelik açıklama
    ---

Sayfalar adres (slug) üzerinden, yalnızca bu klasörde bulunan dosyalar arasından seçilir; dosya yolu
kullanıcı girdisinden oluşturulmaz, dolayısıyla dizin kaçırma mümkün değildir.
"""
import html
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

try:  # Paket kurulu değilse site çökmesin; sayfalar düz metin olarak gösterilir.
    import markdown
except ImportError:  # pragma: no cover - ortamdan ortama değişir
    markdown = None

FILE_RE = re.compile(r"^(\d{2})-([a-z0-9-]+)\.md$")
ROLES = ("Herkes", "Yönetici", "Araştırmacı")


@dataclass
class Page:
    slug: str
    order: int
    title: str
    who: str
    updated: str
    summary: str
    body: str
    html: str = ""
    toc: List[dict] = field(default_factory=list)


_cache: Dict[str, tuple] = {}


def _parse(text: str) -> tuple:
    meta, body = {}, text
    m = re.match(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*\r?\n?(.*)$", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                meta[key.strip()] = value.strip()
        body = m.group(2)
    return meta, body


def _flatten(tokens) -> List[dict]:
    out = []
    for t in tokens:
        out.append({"id": t["id"], "name": t["name"], "level": t["level"]})
        out.extend(_flatten(t.get("children", [])))
    return out


def _render(body: str) -> tuple:
    if markdown is None:
        return "<pre>" + html.escape(body) + "</pre>", []
    md = markdown.Markdown(
        extensions=["toc", "tables", "admonition", "attr_list", "sane_lists"],
        extension_configs={"toc": {"toc_depth": "2-3", "anchorlink": False}},
    )
    rendered = md.convert(body)
    return rendered, _flatten(md.toc_tokens)


def list_pages(docs_dir: str) -> List[Page]:
    """Klasördeki tüm sayfalar, sıralı. Gövde işlenmeden (hafif) döner."""
    pages = []
    if not os.path.isdir(docs_dir):
        return pages
    for name in sorted(os.listdir(docs_dir)):
        m = FILE_RE.match(name)
        if not m:
            continue
        path = os.path.join(docs_dir, name)
        try:
            mtime = os.path.getmtime(path)
            cached = _cache.get(path)
            if cached and cached[0] == mtime:
                pages.append(cached[1])
                continue
            with open(path, encoding="utf-8") as fh:
                meta, body = _parse(fh.read())
        except OSError:
            continue
        who = meta.get("kimler", "Herkes")
        page = Page(
            slug=m.group(2),
            order=int(m.group(1)),
            title=meta.get("baslik", m.group(2).replace("-", " ").title()),
            who=who if who in ROLES else "Herkes",
            updated=meta.get("guncelleme", ""),
            summary=meta.get("ozet", ""),
            body=body,
        )
        page.html, page.toc = _render(body)
        _cache[path] = (mtime, page)
        pages.append(page)
    return pages


def get_page(docs_dir: str, slug: str) -> Optional[Page]:
    """Yalnızca klasörde bulunan sayfalar arasından adrese göre seçer."""
    for page in list_pages(docs_dir):
        if page.slug == slug:
            return page
    return None
