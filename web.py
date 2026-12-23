"""Router'ların ortak web katmanı: yollar, şablonlar, statik dosyalar, çerez ve adres yardımcıları."""
import os
import sys
from typing import Optional
from urllib.parse import urlencode

from fastapi import HTTPException, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import audit
from nav import nav

if getattr(sys, 'frozen', False):
    RESOURCE_DIR = sys._MEIPASS
else:
    RESOURCE_DIR = os.path.dirname(os.path.abspath(__file__))

# Statik dosyalar, çalışma klasöründen bağımsız olarak uygulama klasöründen sunulur.
STATIC_DIR = os.path.join(RESOURCE_DIR, "static")
os.makedirs(STATIC_DIR, exist_ok=True)


class SafeStaticFiles(StaticFiles):
    """Eski sürümlerde protokol dosyaları static/protocols altındaydı; artık hiçbir koşulda sunulmaz."""

    async def get_response(self, path, scope):
        if path.replace("\\", "/").lstrip("/").split("/")[0] == "protocols":
            raise HTTPException(status_code=404)
        response = await super().get_response(path, scope)
        # Her istekte sunucuya sor (ETag ile 304 döner); dağıtımdan sonra eski CSS/JS'in önbellekte kalmasını engeller.
        if path.replace("\\", "/").lstrip("/").startswith("vendor/"):
            # Sürüm dosya adında olduğu için (htmx-2.0.4.min.js) bu dosyalar değişmez; uzun süre önbelleğe alınabilir.
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response


templates = Jinja2Templates(directory=os.path.join(RESOURCE_DIR, "templates"))
templates.env.globals["nav"] = nav

MONTHS = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()


def tr_date(value) -> str:
    """UTC zamanı Türkiye saatine çevirip "23 Aralık 2026" yazar."""
    local = audit.to_local(value)
    return f"{local.day} {MONTHS[local.month - 1]} {local.year}"


templates.env.filters["tr_date"] = tr_date
templates.env.filters["tr_time"] = lambda value: audit.to_local(value).strftime("%H:%M")


def members_url(project_id: Optional[int], error: str = "", msg: str = "") -> str:
    """Hesap ve merkez işlemlerinden sonra dönülecek sayfa: çalışmanın üyeleri; çalışma yoksa çalışma listesi."""
    query = urlencode({k: v for k, v in (("error", error), ("msg", msg)) if v})
    return (f"/project/{project_id}/members" if project_id else "/dashboard") + (f"?{query}" if query else "")


def wants_json(request: Request) -> bool:
    return "application/json" in request.headers.get("accept", "")
DOCS_DIR = os.path.join(RESOURCE_DIR, "docs")
DEMO_MODE = os.environ.get("DEMO_MODE", "").strip().lower() in ("1", "true", "yes")


FEEDBACK_URL = os.environ.get("FEEDBACK_URL", "").strip()
if not FEEDBACK_URL.startswith("https://"):
    FEEDBACK_URL = ""
templates.env.globals["feedback_url"] = FEEDBACK_URL


def is_https(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return (
        request.url.scheme == "https"
        or forwarded == "https"
        or os.environ.get("COOKIE_SECURE", "").strip().lower() in ("1", "true", "yes")
    )


def set_session_cookie(response: Response, request: Request, token: str):
    response.set_cookie(
        key="session_token", value=token, httponly=True, samesite="lax", secure=is_https(request)
    )


def public_base_url(request: Request) -> str:
    """Davet / sıfırlama bağlantıları için dışarıdan görünen adres (proxy arkasında da doğru)."""
    configured = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if configured:
        return configured
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip() or request.url.scheme
    return f"{proto}://{request.url.netloc}"


def client_ip(request: Request) -> str:
    """İstemci adresi. Proxy arkasında TRUSTED_PROXY_COUNT (güvenilen proxy sayısı) ayarlanırsa
    X-Forwarded-For listesinin sondan N'inci elemanı alınır; sahte başlıkla adres değiştirilemez.
    Varsayılan 0: doğrudan bağlantı adresi (mevcut davranış)."""
    direct = request.client.host if request.client else "unknown"
    try:
        trusted = int(os.environ.get("TRUSTED_PROXY_COUNT", "0") or 0)
    except ValueError:
        trusted = 0
    if trusted <= 0:
        return direct
    parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    return parts[-trusted] if len(parts) >= trusted else direct


def get_user_initials(full_name: str) -> str:
    parts = [p.strip() for p in full_name.split() if p.strip()]
    if not parts:
        return "xx"
    tr_map = str.maketrans("ÇĞİÖŞÜçğıöşü", "cgiosucgiosu")
    initials = "".join([p[0] for p in parts]).translate(tr_map).lower()
    return initials
