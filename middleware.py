"""Her istekte çalışan ara katmanlar: CSRF (Origin/Referer) denetimi, güvenlik başlıkları, oturum yenileme."""
import os
from urllib.parse import urlparse

from fastapi import Request
from fastapi.responses import HTMLResponse

import auth
from web import is_https, set_session_cookie

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _allowed_origin_hosts(request: Request) -> set:
    hosts = {request.headers.get("host", ""), request.url.netloc}
    configured = os.environ.get("PUBLIC_BASE_URL", "").strip()
    if configured:
        hosts.add(urlparse(configured).netloc)
    hosts.discard("")
    return hosts


async def csrf_origin_middleware(request: Request, call_next):
    """CSRF savunması: durum değiştiren isteklerde Origin (yoksa Referer) başlığı bu siteyle eşleşmelidir.
    Başka bir sitenin tarayıcıda sizin adınıza form göndermesi bu başlıklar nedeniyle reddedilir."""
    if request.method in UNSAFE_METHODS:
        fetch_site = request.headers.get("sec-fetch-site", "").lower()
        origin = request.headers.get("origin", "")
        candidate = origin if origin and origin != "null" else request.headers.get("referer", "")
        allowed = bool(candidate) and urlparse(candidate).netloc in _allowed_origin_hosts(request)
        if fetch_site == "cross-site" or not allowed:
            return HTMLResponse(
                "<!DOCTYPE html><meta charset='utf-8'><title>İstek reddedildi</title>"
                "<body style='font-family:sans-serif;max-width:32rem;margin:4rem auto;line-height:1.5'>"
                "<h1 style='font-size:1.2rem'>İstek reddedildi</h1>"
                "<p>Bu isteğin kaynağı doğrulanamadı. Sayfayı yenileyip işlemi tekrar deneyin. "
                "Sorun sürerse tarayıcınızın gizlilik eklentilerini kontrol edin veya koordinatörünüze bildirin.</p>"
                "<p><a href='/'>Ana sayfaya dön</a></p></body>",
                status_code=403,
            )
    return await call_next(request)


async def refresh_session_middleware(request: Request, call_next):
    """Geçerli isteklerde last_active süresini yeniler (30 dk hareketsizlik / 12 saat mutlak).

    Yanıt zaten session_token set ediyorsa (giriş / çıkış) yenileme yapılmaz; aksi halde eski
    oturumun cookie'si yeni girişin cookie'sinin üstüne yazılırdı.
    """
    response = await call_next(request)

    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if is_https(request):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")

    sets_session_cookie = any(
        name.lower() == b"set-cookie" and value.startswith(b"session_token=")
        for name, value in response.raw_headers
    )
    token = request.cookies.get("session_token")
    if token and not sets_session_cookie and not request.url.path.startswith("/static"):
        data = auth.decode_session_token(token)
        if data:
            new_token = auth.create_session_token(
                data["user_id"], login_at=data["login_at"], session_version=int(data.get("sv", 0))
            )
            set_session_cookie(response, request, new_token)
    return response
