import io
import csv
import json
import math
import os
import re
import secrets
import shutil
import sys
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import List, Optional
from urllib.parse import quote, urlencode, urlparse

import pandas as pd
from fastapi import FastAPI, Request, Form, Depends, Query, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse, JSONResponse, Response
from fastapi.templating import Jinja2Templates
from fastapi import File, UploadFile
from sqlalchemy import and_, or_, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload, joinedload
from fastapi.staticfiles import StaticFiles

import audit
import auth
import database
import help_docs
import i18n
import models
import stats_engine

if getattr(sys, 'frozen', False):
    RESOURCE_DIR = sys._MEIPASS
else:
    RESOURCE_DIR = os.path.dirname(os.path.abspath(__file__))

# Veritabanı tablolarını oluştur ve varsayılan admin hesabını hazırla
models.Base.metadata.create_all(bind=database.engine)
database.run_migrations()
with database.SessionLocal() as db:
    auth.ensure_admin_exists(db)

app = FastAPI(title="BKLabs Clinical EDC")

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


app.mount("/static", SafeStaticFiles(directory=STATIC_DIR), name="static")

templates = Jinja2Templates(directory=os.path.join(RESOURCE_DIR, "templates"))
DOCS_DIR = os.path.join(RESOURCE_DIR, "docs")

DEMO_MODE = os.environ.get("DEMO_MODE", "").strip().lower() in ("1", "true", "yes")


def _is_https(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return (
        request.url.scheme == "https"
        or forwarded == "https"
        or os.environ.get("COOKIE_SECURE", "").strip().lower() in ("1", "true", "yes")
    )


def _set_session_cookie(response: Response, request: Request, token: str):
    response.set_cookie(
        key="session_token", value=token, httponly=True, samesite="lax", secure=_is_https(request)
    )


def _public_base_url(request: Request) -> str:
    """Davet / sıfırlama bağlantıları için dışarıdan görünen adres (proxy arkasında da doğru)."""
    configured = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if configured:
        return configured
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip() or request.url.scheme
    return f"{proto}://{request.url.netloc}"


def _client_ip(request: Request) -> str:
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


# ------------------------------------------------------------------------------
# PROTOKOL & KRİTERLER (veritabanında saklanır; görsel yetkili bir route'tan sunulur)
# ------------------------------------------------------------------------------
PROTOCOL_IMAGE_MAX_BYTES = 5 * 1024 * 1024
PROTOCOL_TEXT_MAX = 10000


def _sniff_image_type(data: bytes) -> Optional[str]:
    """Dosya adına değil içeriğe bakar. SVG bilerek desteklenmez (içinde script çalışabilir)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _load_protocol(project: models.Project) -> dict:
    return {
        "summary": project.protocol_summary or "",
        "inclusion": project.protocol_inclusion or "",
        "exclusion": project.protocol_exclusion or "",
        "image_url": (
            f"/project/{project.id}/protocol/image?v={project.protocol_image_version or 0}"
            if project.protocol_image_type else ""
        ),
    }


def _import_legacy_protocols():
    """Eski static/protocols dosyalarını bir kez veritabanına aktarır, dosyaları yedek klasöre taşır."""
    folders = {os.path.abspath(os.path.join("static", "protocols")), os.path.join(STATIC_DIR, "protocols")}
    backup_dir = os.path.join(database.BASE_DIR, "legacy_protocols_backup")
    for folder in folders:
        if not os.path.isdir(folder):
            continue
        try:
            names = sorted(os.listdir(folder))
            handled = []
            with database.SessionLocal() as db:
                for name in names:
                    match = re.fullmatch(r"project_(\d+)\.json", name)
                    if not match:
                        continue
                    project = db.query(models.Project).filter(models.Project.id == int(match.group(1))).first()
                    if not project:
                        continue  # projesi olmayan dosyaya dokunma
                    handled.append(name)
                    handled += [n for n in names if re.fullmatch(rf"project_{project.id}_flow\.\w+", n)]
                    with open(os.path.join(folder, name), "r", encoding="utf-8") as f:
                        legacy = json.load(f)
                    if not (project.protocol_summary or project.protocol_inclusion or project.protocol_exclusion):
                        project.protocol_summary = (legacy.get("summary") or "")[:PROTOCOL_TEXT_MAX]
                        project.protocol_inclusion = (legacy.get("inclusion") or "")[:PROTOCOL_TEXT_MAX]
                        project.protocol_exclusion = (legacy.get("exclusion") or "")[:PROTOCOL_TEXT_MAX]
                    if not project.protocol_image_type:
                        for other in names:
                            if re.fullmatch(rf"project_{project.id}_flow\.(png|jpg|jpeg|webp)", other):
                                with open(os.path.join(folder, other), "rb") as f:
                                    data = f.read(PROTOCOL_IMAGE_MAX_BYTES + 1)
                                ctype = _sniff_image_type(data)
                                if ctype and len(data) <= PROTOCOL_IMAGE_MAX_BYTES:
                                    project.protocol_image = data
                                    project.protocol_image_type = ctype
                                    project.protocol_image_version = 1
                                break
                db.commit()
            if not handled:
                continue
            os.makedirs(backup_dir, exist_ok=True)
            for name in handled:
                target = os.path.join(backup_dir, name)
                if os.path.exists(target):
                    target = os.path.join(backup_dir, f"{datetime.now():%Y%m%d%H%M%S}_{name}")
                shutil.move(os.path.join(folder, name), target)
            print(f"[BKLabs] Eski protokol dosyaları veritabanına aktarıldı; yedek: {backup_dir}")
        except Exception as exc:  # başlatmayı asla engelleme
            print(f"[BKLabs] Eski protokol aktarımı atlandı: {exc}")


_import_legacy_protocols()


@app.get("/project/{project_id}/protocol", response_class=HTMLResponse)
def view_protocol(
    project_id: int,
    request: Request,
    saved: Optional[str] = None,
    error: Optional[str] = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    protocol = _load_protocol(project)
    inclusion_items = [line.strip() for line in protocol["inclusion"].splitlines() if line.strip()]
    exclusion_items = [line.strip() for line in protocol["exclusion"].splitlines() if line.strip()]

    return templates.TemplateResponse(
        "protocol.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "protocol": protocol,
            "inclusion_items": inclusion_items,
            "exclusion_items": exclusion_items,
            "saved": saved == "1",
            "error": error,
        }
    )


@app.get("/project/{project_id}/protocol/image")
def protocol_image(project_id: int, request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user:
        return Response(status_code=401)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db) or not project.protocol_image_type:
        return Response(status_code=404)

    return Response(
        content=project.protocol_image,
        media_type=project.protocol_image_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "private, max-age=3600",
        },
    )


@app.post("/project/{project_id}/protocol/save")
async def save_protocol(
    project_id: int,
    request: Request,
    summary: str = Form(""),
    inclusion: str = Form(""),
    exclusion: str = Form(""),
    flowchart: Optional[UploadFile] = File(None),
    remove_image: Optional[str] = Form(None),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project:
        return RedirectResponse(url="/dashboard", status_code=303)

    def back(error: Optional[str] = None):
        suffix = f"?error={quote(error)}" if error else "?saved=1"
        return RedirectResponse(url=f"/project/{project.id}/protocol{suffix}", status_code=303)

    if max(len(summary), len(inclusion), len(exclusion)) > PROTOCOL_TEXT_MAX:
        return back(f"Metin alanları en çok {PROTOCOL_TEXT_MAX} karakter olabilir.")

    new_image = None
    if flowchart and flowchart.filename:
        data = await flowchart.read(PROTOCOL_IMAGE_MAX_BYTES + 1)
        if len(data) > PROTOCOL_IMAGE_MAX_BYTES:
            return back(f"Görsel en çok {PROTOCOL_IMAGE_MAX_BYTES // (1024 * 1024)} MB olabilir.")
        ctype = _sniff_image_type(data)
        if not ctype:
            return back("Yalnızca PNG, JPG veya WEBP görsel yükleyebilirsiniz (SVG desteklenmez).")
        new_image = (data, ctype)

    project.protocol_summary = summary.strip()
    project.protocol_inclusion = inclusion.strip()
    project.protocol_exclusion = exclusion.strip()

    if new_image:
        project.protocol_image, project.protocol_image_type = new_image
        project.protocol_image_version = (project.protocol_image_version or 0) + 1
    elif remove_image == "1":
        project.protocol_image = None
        project.protocol_image_type = None
        project.protocol_image_version = (project.protocol_image_version or 0) + 1

    db.commit()
    return back()


UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _allowed_origin_hosts(request: Request) -> set:
    hosts = {request.headers.get("host", ""), request.url.netloc}
    configured = os.environ.get("PUBLIC_BASE_URL", "").strip()
    if configured:
        hosts.add(urlparse(configured).netloc)
    hosts.discard("")
    return hosts


@app.middleware("http")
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


@app.middleware("http")
async def refresh_session_middleware(request: Request, call_next):
    """Geçerli isteklerde last_active süresini yeniler (30 dk hareketsizlik / 12 saat mutlak).

    Yanıt zaten session_token set ediyorsa (giriş / çıkış) yenileme yapılmaz; aksi halde eski
    oturumun cookie'si yeni girişin cookie'sinin üstüne yazılırdı.
    """
    response = await call_next(request)

    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if _is_https(request):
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
            _set_session_cookie(response, request, new_token)
    return response


def _get_user_initials(full_name: str) -> str:
    parts = [p.strip() for p in full_name.split() if p.strip()]
    if not parts:
        return "xx"
    tr_map = str.maketrans("ÇĞİÖŞÜçğıöşü", "cgiosucgiosu")
    initials = "".join([p[0] for p in parts]).translate(tr_map).lower()
    return initials


def _is_master(user: models.User) -> bool:
    return user.role == "admin" and bool(user.is_master)


def _is_member(user: models.User, project_id: int, db: Session) -> bool:
    return (
        db.query(models.ProjectMember)
        .filter(models.ProjectMember.project_id == project_id, models.ProjectMember.user_id == user.id)
        .first()
        is not None
    )


def _admin_has_project(user: models.User, project_id: int, db: Session) -> bool:
    """Yönetici (master veya koordinatör) işlemleri için proje yetkisi.
    Master tüm projeleri yönetir; koordinatör yalnızca üyesi olduğu (yetki verilen) projeleri."""
    if user.role != "admin":
        return False
    return bool(user.is_master) or _is_member(user, project_id, db)


def _my_project_ids(user: models.User, db: Session) -> List[int]:
    return [pid for (pid,) in db.query(models.ProjectMember.project_id).filter(models.ProjectMember.user_id == user.id).all()]


def _managed_users_query(actor: models.User, db: Session):
    """Aktörün listede görebileceği ve yönetebileceği kullanıcılar.
    Master: herkes. Koordinatör: yalnızca yetkili olduğu projelerdeki araştırmacılar."""
    query = db.query(models.User)
    if _is_master(actor):
        return query
    shared = db.query(models.ProjectMember.user_id).filter(
        models.ProjectMember.project_id.in_(_my_project_ids(actor, db) or [-1])
    )
    return query.filter(models.User.role == "researcher", models.User.id.in_(shared))


def _has_project_access(user: models.User, project: models.Project, db: Session) -> bool:
    if _is_master(user):
        return True
    member = (
        db.query(models.ProjectMember)
        .filter(models.ProjectMember.project_id == project.id, models.ProjectMember.user_id == user.id)
        .first()
    )
    return member is not None


def _visible_cases(user: models.User, project: models.Project, db: Session):
    """Kullanıcının bu projede görebileceği vakalar."""
    query = db.query(models.Case).filter(models.Case.project_id == project.id)
    if user.role == "admin" or project.allow_peer_view:
        return query
    own_unassigned = and_(models.Case.created_by == user.id, models.Case.site_id.is_(None))
    if user.site_id:
        return query.filter(or_(models.Case.site_id == user.site_id, own_unassigned))
    return query.filter(own_unassigned)


def _can_edit_case(user: models.User, case: models.Case) -> bool:
    """Admin her vakayı; veri girişçisi ise kendi merkezindeki (veya kendi oluşturduğu) vakayı düzenleyebilir."""
    if user.role == "admin":
        return True
    if user.site_id and case.site_id == user.site_id:
        return True
    return case.created_by == user.id


# 1. ANA SAYFA VE GİRİŞ / DAVETLE KAYIT / ŞİFRE SIFIRLAMA
def _lang(request: Request) -> str:
    return (
        i18n.normalize(request.query_params.get("lang"))
        or i18n.normalize(request.cookies.get("lang"))
        or i18n.DEFAULT_LANG
    )


def _auth_page(request: Request, template: str, status_code: int = 200, **context):
    lang = _lang(request)
    token = context.get("token")
    if template == "register_invite.html" and token:
        link_base = f"/register?token={quote(token)}&"
    elif template == "reset_password.html" and token:
        link_base = f"/reset?token={quote(token)}&"
    else:
        link_base = "/?"
    context.update(
        request=request, lang=lang, t=i18n.texts(lang), demo_mode=DEMO_MODE,
        min_password=auth.MIN_PASSWORD_LENGTH,
        lang_links={code: f"{link_base}lang={code}" for code in i18n.SUPPORTED},
    )
    response = templates.TemplateResponse(template, context, status_code=status_code)
    if i18n.normalize(request.query_params.get("lang")):
        response.set_cookie("lang", lang, max_age=365 * 24 * 3600, samesite="lax", secure=_is_https(request))
    return response


def _valid_invite(db: Session, token: Optional[str]):
    if not token:
        return None
    invite = (
        db.query(models.InviteToken)
        .options(joinedload(models.InviteToken.project), joinedload(models.InviteToken.site))
        .filter(models.InviteToken.token == token.strip())
        .first()
    )
    if not invite or invite.used_at is not None or invite.expires_at < datetime.utcnow():
        return None
    return invite


def _valid_reset(db: Session, token: Optional[str]):
    if not token:
        return None
    reset = (
        db.query(models.PasswordResetToken)
        .options(joinedload(models.PasswordResetToken.user))
        .filter(models.PasswordResetToken.token == token.strip())
        .first()
    )
    if not reset or reset.used_at is not None or reset.expires_at < datetime.utcnow():
        return None
    return reset


@app.get("/", response_class=HTMLResponse)
def root(request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if user:
        return RedirectResponse(url="/dashboard", status_code=303)
    return _auth_page(request, "login.html")


@app.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(database.get_db)
):
    lang = _lang(request)
    clean_username = username.strip()
    ip = _client_ip(request)

    wait = auth.login_limiter.blocked_seconds(ip, clean_username)
    if wait:
        return _auth_page(
            request, "login.html", status_code=429,
            error=i18n.msg(lang, "err_rate_limited", minutes=max(1, math.ceil(wait / 60))),
        )

    user = db.query(models.User).filter(models.User.username == clean_username).first()
    # Kullanıcı yoksa da hash doğrulaması yapılır (süre farkından kullanıcı adı sızmasın)
    password_ok = auth.verify_password(password, user.password_hash if user else auth.DUMMY_HASH)
    if not user or not password_ok:
        auth.login_limiter.record_failure(ip, clean_username)
        return _auth_page(request, "login.html", status_code=401, error=i18n.msg(lang, "err_bad_login"))

    auth.login_limiter.reset(ip, clean_username)
    if not user.is_active:
        # Şifre doğru ama hesap pasif: oturum açılmaz (şifreyi bilen kişiye durum söylenir, tahmin eden kişiye değil)
        return _auth_page(request, "login.html", status_code=403, error=i18n.msg(lang, "err_inactive"))
    token = auth.create_session_token(user.id, session_version=user.session_version or 0)
    response = RedirectResponse(url="/dashboard", status_code=303)
    _set_session_cookie(response, request, token)
    return response


@app.get("/register", response_class=HTMLResponse)
def register_page(
    request: Request,
    token: Optional[str] = Query(None),
    db: Session = Depends(database.get_db),
):
    lang = _lang(request)
    if not token:
        return _auth_page(request, "login.html", error=i18n.msg(lang, "err_invite_required"))

    invite = _valid_invite(db, token)
    if not invite:
        return _auth_page(request, "login.html", error=i18n.msg(lang, "err_invite_invalid"))

    return _auth_page(request, "register_invite.html", invite=invite, token=invite.token, form={})


@app.post("/register", response_class=HTMLResponse)
def register_with_invite(
    request: Request,
    token: str = Form(...),
    full_name: str = Form(""),
    email: str = Form(""),
    phone: str = Form(""),
    username: str = Form(""),
    password: str = Form(""),
    password2: str = Form(""),
    ack_no_identifiers: Optional[str] = Form(None),
    db: Session = Depends(database.get_db),
):
    lang = _lang(request)
    invite = _valid_invite(db, token)
    if not invite:
        return _auth_page(request, "login.html", status_code=400, error=i18n.msg(lang, "err_invite_invalid"))

    clean_name = " ".join(full_name.split())
    clean_username = username.strip()
    clean_email = email.strip().lower()
    form = {"full_name": clean_name, "email": clean_email, "phone": phone.strip(), "username": clean_username}

    def fail(key: str, **kwargs):
        return _auth_page(
            request, "register_invite.html", status_code=400, invite=invite, token=invite.token,
            form=form, error=i18n.msg(lang, key, **kwargs),
        )

    if not clean_name:
        return fail("err_name_required")
    if not auth.EMAIL_RE.match(clean_email):
        return fail("err_email_invalid")
    if not auth.USERNAME_RE.match(clean_username):
        return fail("err_username_invalid")
    if auth.password_problem(password):
        return fail("err_pw_short", n=auth.MIN_PASSWORD_LENGTH)
    if password != password2:
        return fail("err_pw_mismatch")
    if ack_no_identifiers != "1":
        return fail("err_ack_required")

    existing_user = db.query(models.User).filter(
        (func.lower(models.User.username) == clean_username.lower()) | (models.User.email == clean_email)
    ).first()
    if existing_user:
        return fail("err_user_exists")

    site = invite.site
    new_user = models.User(
        full_name=clean_name,
        email=clean_email,
        phone=phone.strip() or None,
        username=clean_username,
        password_hash=auth.hash_password(password),
        role=("admin" if invite.role == "admin" else "researcher"),
        site_id=invite.site_id,
        center=site.name if site else None,
    )
    try:
        db.add(new_user)
        db.flush()
        # Davet tek kullanımlıktır: aynı anda iki kayıt denemesinde yalnızca biri kazanır
        claimed = (
            db.query(models.InviteToken)
            .filter(models.InviteToken.id == invite.id, models.InviteToken.used_at.is_(None))
            .update({"used_at": datetime.utcnow(), "used_by": new_user.id}, synchronize_session=False)
        )
        if not claimed:
            db.rollback()
            return _auth_page(request, "login.html", status_code=400, error=i18n.msg(lang, "err_invite_invalid"))
        db.add(models.ProjectMember(project_id=invite.project_id, user_id=new_user.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        return fail("err_user_exists")

    return _auth_page(request, "login.html", success=i18n.msg(lang, "success_registered"))


@app.get("/reset", response_class=HTMLResponse)
def reset_page(request: Request, token: Optional[str] = Query(None), db: Session = Depends(database.get_db)):
    reset = _valid_reset(db, token)
    if not reset:
        return _auth_page(request, "login.html", error=i18n.msg(_lang(request), "err_reset_invalid"))
    return _auth_page(request, "reset_password.html", token=reset.token, account=reset.user.username)


@app.post("/reset", response_class=HTMLResponse)
def reset_submit(
    request: Request,
    token: str = Form(...),
    password: str = Form(""),
    password2: str = Form(""),
    db: Session = Depends(database.get_db),
):
    lang = _lang(request)
    reset = _valid_reset(db, token)
    if not reset:
        return _auth_page(request, "login.html", status_code=400, error=i18n.msg(lang, "err_reset_invalid"))

    def fail(key: str, **kwargs):
        return _auth_page(
            request, "reset_password.html", status_code=400, token=reset.token,
            account=reset.user.username, error=i18n.msg(lang, key, **kwargs),
        )

    if auth.password_problem(password):
        return fail("err_pw_short", n=auth.MIN_PASSWORD_LENGTH)
    if password != password2:
        return fail("err_pw_mismatch")

    claimed = (
        db.query(models.PasswordResetToken)
        .filter(models.PasswordResetToken.id == reset.id, models.PasswordResetToken.used_at.is_(None))
        .update({"used_at": datetime.utcnow()}, synchronize_session=False)
    )
    if not claimed:
        db.rollback()
        return _auth_page(request, "login.html", status_code=400, error=i18n.msg(lang, "err_reset_invalid"))

    reset.user.password_hash = auth.hash_password(password)
    reset.user.session_version = (reset.user.session_version or 0) + 1  # açık eski oturumlar kapanır
    # Aynı kullanıcı için bekleyen diğer sıfırlama bağlantılarını da geçersiz kıl
    db.query(models.PasswordResetToken).filter(
        models.PasswordResetToken.user_id == reset.user_id, models.PasswordResetToken.used_at.is_(None)
    ).update({"used_at": datetime.utcnow()}, synchronize_session=False)
    db.commit()
    return _auth_page(request, "login.html", success=i18n.msg(lang, "success_reset"))


@app.post("/logout")
def logout():
    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie("session_token")
    return response


@app.get("/logout")
def logout_get():
    # Çıkış artık yalnızca POST ile yapılır (başka bir sitenin GET isteğiyle çıkış yaptırılamasın)
    return RedirectResponse(url="/dashboard", status_code=303)


# 2. KONTROL PANELİ (DASHBOARD)
@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(
    request: Request,
    site_error: Optional[str] = None,
    site_msg: Optional[str] = None,
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project_loaders = (
        selectinload(models.Project.sections).selectinload(models.Section.variables),
        selectinload(models.Project.members),
    )
    resets = []
    site_user_counts = {}
    site_case_counts = {}

    if user.role == "admin":
        project_query = db.query(models.Project).options(*project_loaders)
        if not user.is_master:
            project_query = project_query.filter(models.Project.id.in_(_my_project_ids(user, db) or [-1]))
        projects = project_query.order_by(models.Project.created_at.desc()).all()
        project_ids = [p.id for p in projects]
        all_users = (
            _managed_users_query(user, db).options(joinedload(models.User.site))
            .order_by(models.User.created_at.desc()).all()
        )
        managed_ids = [u.id for u in all_users]
        sites = db.query(models.Site).order_by(models.Site.name.asc()).all()
        invites = (
            db.query(models.InviteToken)
            .options(joinedload(models.InviteToken.project), joinedload(models.InviteToken.site))
            .filter(models.InviteToken.project_id.in_(project_ids or [-1]))
            .order_by(models.InviteToken.created_at.desc()).limit(30).all()
        )
        resets = (
            db.query(models.PasswordResetToken)
            .options(joinedload(models.PasswordResetToken.user))
            .filter(
                models.PasswordResetToken.used_at.is_(None),
                models.PasswordResetToken.expires_at > datetime.utcnow(),
                models.PasswordResetToken.user_id.in_(managed_ids or [-1]),
            )
            .order_by(models.PasswordResetToken.created_at.desc()).all()
        )
        site_user_counts = {}
        for u in all_users:
            site_user_counts[u.site_id] = site_user_counts.get(u.site_id, 0) + 1
        site_case_query = db.query(models.Case.site_id, func.count(models.Case.id))
        if not user.is_master:
            site_case_query = site_case_query.filter(models.Case.project_id.in_(project_ids or [-1]))
        site_case_counts = dict(site_case_query.group_by(models.Case.site_id).all())
    else:
        projects = (
            db.query(models.Project).options(*project_loaders)
            .join(models.ProjectMember)
            .filter(models.ProjectMember.user_id == user.id)
            .order_by(models.Project.created_at.desc())
            .all()
        )
        all_users = []
        sites = []
        invites = []

    # Vaka sayıları SQL ile hesaplanır; araştırmacı yalnızca görebildiği vakaları sayar
    total_counts = dict(
        db.query(models.Case.project_id, func.count(models.Case.id)).group_by(models.Case.project_id).all()
    )
    if user.role == "admin":
        case_counts = total_counts  # projeler zaten yetkiye göre süzüldü
    else:
        case_counts = {p.id: _visible_cases(user, p, db).count() for p in projects}
    project_has_cases = {p.id: total_counts.get(p.id, 0) > 0 for p in projects}

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "user": user,
            "projects": projects,
            "all_users": all_users,
            "sites": sites,
            "invites": invites,
            "resets": resets,
            "case_counts": case_counts,
            "project_has_cases": project_has_cases,
            "site_user_counts": site_user_counts,
            "site_case_counts": site_case_counts,
            "site_error": site_error,
            "site_msg": site_msg,
            "base_url": _public_base_url(request),
            "now": datetime.utcnow(),
        }
    )


# 3. YENİ PROJE OLUŞTURMA (SADECE ADMIN)
@app.post("/projects/create")
def create_project(
    request: Request,
    title: str = Form(...),
    allow_peer_view: Optional[str] = Form(None),
    is_longitudinal: Optional[str] = Form(None),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or not _is_master(user):
        return RedirectResponse(url="/dashboard", status_code=303)

    new_project = models.Project(
        title=title.strip(),
        allow_peer_view=(allow_peer_view == "true"),
        is_longitudinal=(is_longitudinal == "true")
    )
    db.add(new_project)
    db.commit()
    db.refresh(new_project)

    default_visit = models.Visit(project_id=new_project.id, name="Ana Form", order_index=1)
    db.add(default_visit)
    db.commit()

    return RedirectResponse(url="/dashboard", status_code=303)


# 4. PROJE ÜYELERİNİ, MERKEZLERİ VE DAVETLERİ GÜNCELLEME (SADECE ADMIN)
@app.post("/projects/{project_id}/members")
def update_project_members(
    project_id: int,
    request: Request,
    user_ids: List[int] = Form(default=[]),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    # Aktörün yönetebildiği kullanıcılar dışındaki üyelikler korunur (ör. koordinatör, master'ın verdiği
    # koordinatör yetkilerini veya başka projelerin kişilerini silemez).
    candidates = {u.id: u for u in _managed_users_query(user, db).filter(models.User.is_master == False).all()}  # noqa: E712
    if not _is_master(user):
        candidates = {i: u for i, u in candidates.items() if u.role == "researcher"}
    current = {m.user_id for m in db.query(models.ProjectMember).filter(models.ProjectMember.project_id == project_id).all()}
    wanted = {uid for uid in user_ids if uid in candidates}
    to_remove = (current & set(candidates)) - wanted
    to_add = wanted - current
    if to_remove:
        db.query(models.ProjectMember).filter(
            models.ProjectMember.project_id == project_id, models.ProjectMember.user_id.in_(to_remove)
        ).delete(synchronize_session=False)
    for uid in to_add:
        db.add(models.ProjectMember(project_id=project_id, user_id=uid))
    db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)


@app.post("/projects/{project_id}/cross-center")
def toggle_cross_center(project_id: int, request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if project:
        project.allow_peer_view = not project.allow_peer_view
        db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)


@app.post("/sites/create")
def create_site(
    request: Request,
    name: str = Form(...),
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    clean_name = " ".join(name.split())
    if not clean_name:
        return RedirectResponse(url=f"/dashboard?site_error={quote('Merkez adı boş olamaz.')}#users", status_code=303)

    exists = db.query(models.Site).filter(models.Site.name == clean_name).first()
    if exists:
        return RedirectResponse(url=f"/dashboard?site_error={quote('Bu isimde bir merkez zaten kayıtlı.')}#users", status_code=303)

    db.add(models.Site(name=clean_name))
    db.commit()
    return RedirectResponse(url=f"/dashboard?site_msg={quote(f'{clean_name} merkezi eklendi.')}#users", status_code=303)


@app.post("/sites/{site_id}/rename")
def rename_site(
    site_id: int,
    request: Request,
    name: str = Form(...),
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user or not _is_master(user):  # merkezler tüm projelerde ortaktır; adını/silmeyi yalnızca master yapar
        return RedirectResponse(url="/dashboard", status_code=303)

    site = db.query(models.Site).filter(models.Site.id == site_id).first()
    if not site:
        return RedirectResponse(url=f"/dashboard?site_error={quote('Merkez bulunamadı.')}#users", status_code=303)

    clean_name = " ".join(name.split())
    if not clean_name:
        return RedirectResponse(url=f"/dashboard?site_error={quote('Yeni merkez adı boş olamaz.')}#users", status_code=303)

    clash = db.query(models.Site).filter(models.Site.name == clean_name, models.Site.id != site_id).first()
    if clash:
        return RedirectResponse(url=f"/dashboard?site_error={quote('Bu isimde başka bir merkez zaten var.')}#users", status_code=303)

    site.name = clean_name
    # Eski center metin alanlarını da senkronize tut
    db.query(models.User).filter(models.User.site_id == site.id).update({"center": clean_name}, synchronize_session=False)
    db.query(models.Case).filter(models.Case.site_id == site.id).update({"center": clean_name}, synchronize_session=False)
    db.commit()
    return RedirectResponse(url=f"/dashboard?site_msg={quote('Merkez adı güncellendi.')}#users", status_code=303)


@app.post("/sites/{site_id}/delete")
def delete_site(
    site_id: int,
    request: Request,
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user or not _is_master(user):
        return RedirectResponse(url="/dashboard", status_code=303)

    site = db.query(models.Site).filter(models.Site.id == site_id).first()
    if not site:
        return RedirectResponse(url=f"/dashboard?site_error={quote('Merkez bulunamadı.')}#users", status_code=303)

    user_count = db.query(models.User).filter(models.User.site_id == site.id).count()
    case_count = db.query(models.Case).filter(models.Case.site_id == site.id).count()

    if user_count > 0 or case_count > 0:
        msg = f"'{site.name}' silinemez: {user_count} üye ve {case_count} vaka bağlı. Önce üyeleri ve vakaları başka merkeze taşıyın."
        return RedirectResponse(url=f"/dashboard?site_error={quote(msg)}#users", status_code=303)

    # Bağlı üye/vaka yoksa bu merkeze ait davet linklerini temizleyip merkezi sil
    db.query(models.InviteToken).filter(models.InviteToken.site_id == site.id).delete(synchronize_session=False)
    site_name = site.name
    db.delete(site)
    db.commit()
    return RedirectResponse(url=f"/dashboard?site_msg={quote(f'{site_name} merkezi silindi.')}#users", status_code=303)


@app.post("/users/{user_id}/site")
def update_user_site(
    user_id: int,
    request: Request,
    site_id: Optional[str] = Form(None),
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    target = _managed_users_query(user, db).filter(models.User.id == user_id).first()
    if target and target.role == "researcher":
        sid = int(site_id) if site_id and site_id.isdigit() else None
        site = db.query(models.Site).filter(models.Site.id == sid).first() if sid else None
        target.site_id = site.id if site else None
        target.center = site.name if site else None
        if site:
            db.query(models.Case).filter(
                models.Case.created_by == target.id, models.Case.site_id.is_(None)
            ).update({"site_id": site.id, "center": site.name}, synchronize_session=False)
        db.commit()
    return RedirectResponse(url="/dashboard#users", status_code=303)


def _can_manage_account(actor: models.User, target: models.User, db: Session) -> bool:
    """Pasife alma, etkinleştirme, şifre sıfırlama bağlantısı ve rol değişikliği için yetki.
    Master: master dışındaki herkes. Koordinatör: yalnızca yetkili olduğu projelerdeki araştırmacılar.
    Kimse kendi hesabını ve master hesabını değiştiremez."""
    if actor.role != "admin" or target.id == actor.id or target.is_master:
        return False
    if _is_master(actor):
        return True
    return target.role == "researcher" and _managed_users_query(actor, db).filter(models.User.id == target.id).first() is not None


def _set_account_active(user_id: int, active: bool, request: Request, db: Session):
    actor = auth.get_current_user(request, db)
    if not actor or actor.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    target = db.query(models.User).filter(models.User.id == user_id).first()
    if target and _can_manage_account(actor, target, db) and target.is_active != active:
        target.is_active = active
        if not active:
            target.session_version = (target.session_version or 0) + 1  # açık oturumlar anında kapanır
        db.commit()
    return RedirectResponse(url="/dashboard#users", status_code=303)


@app.post("/users/{user_id}/deactivate")
def deactivate_user(user_id: int, request: Request, db: Session = Depends(database.get_db)):
    return _set_account_active(user_id, False, request, db)


@app.post("/users/{user_id}/activate")
def activate_user(user_id: int, request: Request, db: Session = Depends(database.get_db)):
    return _set_account_active(user_id, True, request, db)


@app.post("/invites/create")
def create_invite(
    request: Request,
    project_id: int = Form(...),
    site_id: int = Form(...),
    email: str = Form(""),
    role: str = Form("researcher"),
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)
    # Koordinatör daveti yalnızca master admin tarafından verilebilir
    invite_role = "admin" if (role == "coordinator" and _is_master(user)) else "researcher"

    if not db.query(models.Project).filter(models.Project.id == project_id).first() or \
            not db.query(models.Site).filter(models.Site.id == site_id).first():
        return RedirectResponse(url="/dashboard#invites", status_code=303)

    invite = models.InviteToken(
        token=secrets.token_urlsafe(24),
        project_id=project_id,
        site_id=site_id,
        email=email.strip().lower() or None,
        created_by=user.id,
        role=invite_role,
        expires_at=datetime.utcnow() + timedelta(days=7),
    )
    db.add(invite)
    db.commit()
    return RedirectResponse(url="/dashboard#invites", status_code=303)


@app.post("/users/{user_id}/role")
def change_user_role(
    user_id: int,
    request: Request,
    role: str = Form(...),
    db: Session = Depends(database.get_db),
):
    """Araştırmacıyı koordinatör yapma / koordinatörü araştırmacıya çevirme (yalnızca master admin)."""
    actor = auth.get_current_user(request, db)
    if not actor or not _is_master(actor):
        return RedirectResponse(url="/dashboard", status_code=303)
    target = db.query(models.User).filter(models.User.id == user_id).first()
    new_role = "admin" if role == "coordinator" else "researcher" if role == "researcher" else None
    if target and new_role and not target.is_master and target.id != actor.id and target.role != new_role:
        target.role = new_role
        # Yetki düzeyi değiştiği için açık oturumlar kapatılır; kullanıcı yeniden giriş yapar
        target.session_version = (target.session_version or 0) + 1
        db.commit()
    return RedirectResponse(url="/dashboard#users", status_code=303)


@app.post("/users/{user_id}/reset-link")
def create_reset_link(user_id: int, request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    target = db.query(models.User).filter(models.User.id == user_id).first()
    if target and _can_manage_account(user, target, db):
        # Bekleyen eski bağlantıların yerine yenisi geçer
        db.query(models.PasswordResetToken).filter(
            models.PasswordResetToken.user_id == target.id, models.PasswordResetToken.used_at.is_(None)
        ).delete(synchronize_session=False)
        db.add(models.PasswordResetToken(
            token=secrets.token_urlsafe(24),
            user_id=target.id,
            created_by=user.id,
            expires_at=datetime.utcnow() + timedelta(hours=24),
        ))
        db.commit()
    return RedirectResponse(url="/dashboard#users", status_code=303)


# 4.5. PROFİL VE ŞİFRE YÖNETİMİ
@app.get("/profile", response_class=HTMLResponse)
def profile_page(
    request: Request,
    saved: Optional[int] = None,
    error: Optional[str] = None,
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)
    return templates.TemplateResponse(
        "profile.html",
        {"request": request, "user": user, "saved": (saved == 1), "error": error},
    )


# 4.5. DENETİM İZİ (yalnızca admin; salt okunur)
AUDIT_PER_PAGE = 50


@app.get("/project/{project_id}/audit", response_class=HTMLResponse)
def view_audit(
    project_id: int,
    request: Request,
    q: str = "",
    event: str = "",
    user_id: str = "",
    date_from: str = "",
    date_to: str = "",
    page: int = 1,
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)
    if user.role != "admin" or not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)
    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project:
        return RedirectResponse(url="/dashboard", status_code=303)

    A = models.AuditLog
    query = db.query(A).filter(A.project_id == project_id)
    q = q.strip().lower()
    if q:
        query = query.filter(A.case_code.contains(q, autoescape=True))
    if event in audit.EVENTS:
        query = query.filter(A.event == event)
    if user_id.isdigit():
        query = query.filter(A.user_id == int(user_id))
    try:
        if date_from:
            d0 = datetime.strptime(date_from, "%Y-%m-%d")
            query = query.filter(A.created_at >= d0 - timedelta(hours=3))
        if date_to:
            d1 = datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1)
            query = query.filter(A.created_at < d1 - timedelta(hours=3))
    except ValueError:
        date_from = date_to = ""

    total = query.count()
    pages = max(1, -(-total // AUDIT_PER_PAGE))
    page = min(max(page, 1), pages)
    rows = (
        query.order_by(A.created_at.desc(), A.id.desc())
        .offset((page - 1) * AUDIT_PER_PAGE).limit(AUDIT_PER_PAGE).all()
    )
    actors = (
        db.query(A.user_id, A.user_name, A.user_username)
        .filter(A.project_id == project_id, A.user_id.isnot(None))
        .distinct().all()
    )
    seen, actor_opts = set(), []
    for uid, name, uname in sorted(actors, key=lambda a: (a[1] or "").lower()):
        if uid not in seen:
            seen.add(uid)
            actor_opts.append({"id": uid, "label": f"{name or '?'} ({uname or '?'})"})
    qs = urlencode({k: v for k, v in {"q": q, "event": event, "user_id": user_id,
                                      "date_from": date_from, "date_to": date_to}.items() if v})
    return templates.TemplateResponse(
        "audit.html",
        {
            "request": request, "user": user, "project": project,
            "rows": [{"r": r, "time": audit.to_local(r.created_at), "event_label": audit.EVENTS.get(r.event, r.event)} for r in rows],
            "total": total, "page": page, "pages": pages, "per_page": AUDIT_PER_PAGE,
            "q": q, "event": event, "user_id": user_id, "date_from": date_from, "date_to": date_to,
            "events": audit.EVENTS, "actors": actor_opts, "qs": ("&" + qs) if qs else "",
            "active_nav": "audit",
        },
    )


# 4.6. YARDIM / KULLANIM KILAVUZU (yalnızca giriş yapmış kullanıcılar; içerik docs/*.md)
def _help_response(request: Request, user: models.User, slug: Optional[str] = None):
    pages = help_docs.list_pages(DOCS_DIR)
    page = help_docs.get_page(DOCS_DIR, slug) if slug else None
    if slug and not page:
        return templates.TemplateResponse(
            "yardim.html",
            {"request": request, "user": user, "pages": pages, "page": None, "not_found": True,
             "prev_page": None, "next_page": None},
            status_code=404,
        )
    idx = next((i for i, p in enumerate(pages) if page and p.slug == page.slug), None)
    return templates.TemplateResponse(
        "yardim.html",
        {
            "request": request, "user": user, "pages": pages, "page": page, "not_found": False,
            "prev_page": pages[idx - 1] if idx else None,
            "next_page": pages[idx + 1] if idx is not None and idx + 1 < len(pages) else None,
        },
    )


@app.get("/yardim", response_class=HTMLResponse)
def help_index(request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)
    return _help_response(request, user)


@app.get("/yardim/{slug}", response_class=HTMLResponse)
def help_page(slug: str, request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)
    return _help_response(request, user, slug)


@app.post("/profile/update")
def update_profile(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(""),
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    clean_email = email.strip().lower()
    clash = db.query(models.User).filter(models.User.email == clean_email, models.User.id != user.id).first()
    if clash:
        return RedirectResponse(url=f"/profile?error={quote('Bu e-posta adresi başka bir kullanıcıda kayıtlı.')}", status_code=303)

    user.full_name = full_name.strip()
    user.email = clean_email
    user.phone = phone.strip() or None
    db.commit()
    return RedirectResponse(url="/profile?saved=1", status_code=303)


@app.post("/profile/password")
def change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    if not auth.verify_password(current_password, user.password_hash):
        return RedirectResponse(url=f"/profile?error={quote('Mevcut şifreniz hatalı.')}", status_code=303)
    if auth.password_problem(new_password):
        return RedirectResponse(
            url=f"/profile?error={quote(f'Yeni şifre en az {auth.MIN_PASSWORD_LENGTH} karakter olmalıdır.')}",
            status_code=303,
        )
    if new_password != confirm_password:
        return RedirectResponse(url=f"/profile?error={quote('Yeni şifreler birbiriyle uyuşmuyor.')}", status_code=303)

    user.password_hash = auth.hash_password(new_password)
    user.session_version = (user.session_version or 0) + 1  # diğer cihazlardaki oturumlar kapanır
    db.commit()
    # Bu cihazdaki oturum açık kalsın: yeni sürümle çerez yeniden verilir
    old = auth.decode_session_token(request.cookies.get("session_token", "")) or {}
    response = RedirectResponse(url="/profile?saved=1", status_code=303)
    _set_session_cookie(response, request, auth.create_session_token(
        user.id, login_at=old.get("login_at"), session_version=user.session_version))
    return response


@app.post("/profile/logout-all")
def logout_all_devices(request: Request, db: Session = Depends(database.get_db)):
    """Tüm cihazlardaki oturumları kapatır (bu cihaz dahil)."""
    user = auth.get_current_user(request, db)
    if user:
        user.session_version = (user.session_version or 0) + 1
        db.commit()
    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie("session_token")
    return response


# ==============================================================================
# 5. DİNAMİK FORM OLUŞTURUCU (FORM BUILDER) - SADECE ADMIN
# ==============================================================================

VAR_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
RESERVED_VAR_NAMES = {"record_id", "case_code", "entered_by", "created_at"}  # export meta sütunları
VAR_TYPES = {"numeric", "single_choice", "date", "text"}


class FormError(Exception):
    """Kullanıcıya gösterilecek form doğrulama hatası."""


def _parse_number(raw: Optional[str], label: str) -> Optional[float]:
    text = (raw or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        raise FormError(f"{label} sayısal olmalıdır.")
    if not math.isfinite(number):
        raise FormError(f"{label} sayısal olmalıdır.")
    return number


def _parse_variable_form(label, var_name, var_type, unit, min_val, max_val, display_style, codes, labels) -> dict:
    """Değişken formunu doğrular; hata varsa FormError fırlatır."""
    clean_label = " ".join((label or "").split())
    if not clean_label:
        raise FormError("Form etiketi boş olamaz.")

    name = (var_name or "").strip().lower()
    if not VAR_NAME_RE.match(name):
        raise FormError(
            "Değişken kodu küçük harfle başlamalı ve yalnızca İngilizce harf, rakam ve alt çizgi içermelidir (en çok 64 karakter)."
        )
    if name in RESERVED_VAR_NAMES:
        raise FormError(f"'{name}' kodu dışa aktarımda kullanılan ayrılmış bir addır; başka bir kod seçin.")
    if var_type not in VAR_TYPES:
        raise FormError("Geçersiz değişken tipi.")

    parsed_min = parsed_max = None
    clean_unit = None
    if var_type == "numeric":
        parsed_min = _parse_number(min_val, "Min uyarı sınırı")
        parsed_max = _parse_number(max_val, "Max uyarı sınırı")
        if parsed_min is not None and parsed_max is not None and parsed_min > parsed_max:
            raise FormError("Min uyarı sınırı, max sınırından büyük olamaz.")
        clean_unit = (unit or "").strip() or None

    choices_json = None
    if var_type == "single_choice":
        style = display_style if display_style in ("radio", "dropdown") else "radio"
        options, seen = [], set()
        for code, option_label in zip(codes, labels):
            code = str(code).strip()
            option_label = " ".join(option_label.split())
            if option_label == "":
                continue  # etiketi boş satırlar yok sayılır
            if code == "":
                raise FormError("Her seçenek için bir kod girin.")
            try:
                code_int = int(code)
            except ValueError:
                raise FormError(f"Seçenek kodu tam sayı olmalıdır: '{code}'.")
            if code_int in seen:
                raise FormError(f"Seçenek kodu birden fazla kullanılmış: {code_int}.")
            seen.add(code_int)
            options.append({"code": code_int, "label": option_label})
        if len(options) < 2:
            raise FormError("Tek seçimli değişken için en az 2 seçenek (kod ve etiket) tanımlayın.")
        choices_json = json.dumps({"style": style, "options": options}, ensure_ascii=False)

    return {
        "label": clean_label, "var_name": name, "var_type": var_type, "unit": clean_unit,
        "min_val": parsed_min, "max_val": parsed_max, "choices_json": choices_json,
    }


def _used_values(var_id: int, db: Session) -> set:
    rows = (
        db.query(models.CaseValue.value)
        .filter(models.CaseValue.variable_id == var_id, models.CaseValue.value.isnot(None), models.CaseValue.value != "")
        .distinct().all()
    )
    return {r[0] for r in rows}


@app.get("/project/{project_id}/builder", response_class=HTMLResponse)
def form_builder(
    project_id: int,
    request: Request,
    section_id: Optional[int] = None,
    error: Optional[str] = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project:
        return RedirectResponse(url="/dashboard", status_code=303)

    for sec in project.sections:
        for v in sec.variables:
            if v.choices_json:
                parsed = json.loads(v.choices_json)
                v.parsed_choices = parsed
                v.choices_summary = ", ".join([f"{o['code']}={o['label']}" for o in parsed.get("options", [])])
            else:
                v.parsed_choices = None
                v.choices_summary = ""

    active_section = None
    if project.sections:
        if section_id:
            active_section = next((s for s in project.sections if s.id == section_id), project.sections[0])
        else:
            active_section = project.sections[0]

    archived_vars = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(
            models.Section.project_id == project_id,
            or_(models.Variable.is_archived == True, models.Section.is_archived == True),
        )
        .order_by(models.Variable.id)
        .all()
    )

    vars_dict = {}
    if active_section:
        for v in active_section.variables:
            vars_dict[v.id] = {
                "id": v.id,
                "label": v.label,
                "var_name": v.var_name,
                "var_type": v.var_type,
                "unit": v.unit,
                "min_val": v.min_val,
                "max_val": v.max_val,
                "parsed_choices": v.parsed_choices
            }

    return templates.TemplateResponse(
        "form_builder.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "active_section": active_section,
            "variables_json": json.dumps(vars_dict, ensure_ascii=False),
            "archived_vars": archived_vars,
            "error": error
        }
    )


@app.post("/project/{project_id}/sections/create")
def create_section(
    project_id: int,
    request: Request,
    title: str = Form(...),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    max_order = db.query(models.Section).filter(models.Section.project_id == project_id).count()
    new_sec = models.Section(project_id=project_id, title=title.strip(), order_index=max_order + 1)
    db.add(new_sec)
    db.commit()
    db.refresh(new_sec)

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={new_sec.id}", status_code=303)


@app.post("/project/{project_id}/sections/{section_id}/move")
def move_section(
    project_id: int,
    section_id: int,
    direction: str = Form(...),
    request: Request = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    sections = db.query(models.Section).filter(models.Section.project_id == project_id).order_by(models.Section.order_index).all()
    idx = next((i for i, s in enumerate(sections) if s.id == section_id), None)

    if idx is not None:
        if direction == "left" and idx > 0:
            sections[idx].order_index, sections[idx - 1].order_index = sections[idx - 1].order_index, sections[idx].order_index
        elif direction == "right" and idx < len(sections) - 1:
            sections[idx].order_index, sections[idx + 1].order_index = sections[idx + 1].order_index, sections[idx].order_index
        db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={section_id}", status_code=303)


def _variable_has_data(var_id: int, db: Session) -> bool:
    return (
        db.query(models.CaseValue)
        .filter(
            models.CaseValue.variable_id == var_id,
            models.CaseValue.value.isnot(None),
            models.CaseValue.value != "",
        )
        .first()
        is not None
    )


def _remove_variable(var: models.Variable, db: Session, user=None, project_id: Optional[int] = None):
    if _variable_has_data(var.id, db):
        var.is_archived = True
        if user is not None:
            audit.record(db, user, project_id, "variable_archived", var=var, detail="Verisi olduğu için arşivlendi")
    else:
        if user is not None:
            audit.record(db, user, project_id, "variable_deleted", var=var)
        db.query(models.CaseValue).filter(models.CaseValue.variable_id == var.id).delete()
        db.delete(var)


@app.post("/project/{project_id}/sections/{section_id}/delete")
def delete_section(
    project_id: int,
    section_id: int,
    request: Request,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    sec = db.query(models.Section).filter(models.Section.id == section_id, models.Section.project_id == project_id).first()
    if sec:
        sec_title = sec.title
        for var in db.query(models.Variable).filter(models.Variable.section_id == sec.id).all():
            _remove_variable(var, db, user, project_id)
        db.flush()
        remaining = db.query(models.Variable).filter(models.Variable.section_id == sec.id).count()
        if remaining:
            sec.is_archived = True
            audit.record(db, user, project_id, "section_archived", detail=f"Bölüm: {sec_title}")
        else:
            audit.record(db, user, project_id, "section_deleted", detail=f"Bölüm: {sec_title}")
            db.expire(sec, ["variables"])
            db.delete(sec)
        db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)


@app.post("/project/{project_id}/sections/{section_id}/variables/create")
def create_variable(
    project_id: int,
    section_id: int,
    request: Request,
    label: str = Form(...),
    var_name: str = Form(...),
    var_type: str = Form(...),
    unit: Optional[str] = Form(None),
    min_val: Optional[str] = Form(None),
    max_val: Optional[str] = Form(None),
    display_style: str = Form("radio"),
    choice_codes: List[str] = Form(default=[]),
    choice_labels: List[str] = Form(default=[]),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    section = (
        db.query(models.Section)
        .filter(models.Section.id == section_id, models.Section.project_id == project_id, models.Section.is_archived == False)
        .first()
    )
    if not section:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    def back(error: str):
        return RedirectResponse(
            url=f"/project/{project_id}/builder?section_id={section_id}&error={quote(error)}", status_code=303
        )

    try:
        data = _parse_variable_form(label, var_name, var_type, unit, min_val, max_val, display_style, choice_codes, choice_labels)
    except FormError as exc:
        return back(str(exc))

    existing = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(
            models.Section.project_id == project_id,
            models.Section.is_archived == False,
            models.Variable.is_archived == False,
            models.Variable.var_name == data["var_name"],
        )
        .first()
    )
    if existing:
        return back(f"Bu değişken kodu ({data['var_name']}) projede zaten mevcut.")

    max_order = db.query(models.Variable).filter(models.Variable.section_id == section_id).count()
    db.add(models.Variable(section_id=section_id, order_index=max_order + 1, **data))
    db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={section_id}", status_code=303)


@app.post("/project/{project_id}/variables/{var_id}/edit")
def edit_variable(
    project_id: int,
    var_id: int,
    request: Request,
    label: str = Form(...),
    var_name: str = Form(...),
    var_type: str = Form(...),
    unit: Optional[str] = Form(None),
    min_val: Optional[str] = Form(None),
    max_val: Optional[str] = Form(None),
    display_style: str = Form("radio"),
    choice_codes: List[str] = Form(default=[]),
    choice_labels: List[str] = Form(default=[]),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    var = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(models.Variable.id == var_id, models.Section.project_id == project_id)
        .first()
    )
    if not var:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    def back(error: str):
        return RedirectResponse(
            url=f"/project/{project_id}/builder?section_id={var.section_id}&error={quote(error)}", status_code=303
        )

    try:
        data = _parse_variable_form(label, var_name, var_type, unit, min_val, max_val, display_style, choice_codes, choice_labels)
    except FormError as exc:
        return back(str(exc))

    duplicate = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(
            models.Section.project_id == project_id,
            models.Section.is_archived == False,
            models.Variable.is_archived == False,
            models.Variable.var_name == data["var_name"],
            models.Variable.id != var_id
        )
        .first()
    )
    if duplicate:
        return back(f"Bu değişken kodu ({data['var_name']}) başka bir değişkende kullanılıyor.")

    # Veri girilmiş değişkende tip değişikliği ve kullanılan seçenek kodlarının silinmesi engellenir
    used = _used_values(var.id, db)
    if used:
        if data["var_type"] != var.var_type:
            return back("Bu değişkende veri var; tipi değiştirilemez. Yeni bir değişken oluşturup eskisini arşivleyin.")
        if data["var_type"] == "single_choice":
            new_codes = {str(o["code"]) for o in json.loads(data["choices_json"])["options"]}
            missing = sorted(used - new_codes)
            if missing:
                return back(
                    "Bu seçenek kodlarıyla kayıtlı veri var, kaldırılamaz veya değiştirilemez: " + ", ".join(missing)
                )

    var.label = data["label"]
    var.var_name = data["var_name"]
    var.var_type = data["var_type"]
    var.unit = data["unit"]
    var.min_val = data["min_val"]
    var.max_val = data["max_val"]
    var.choices_json = data["choices_json"]

    db.commit()
    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={var.section_id}", status_code=303)


@app.post("/project/{project_id}/variables/{var_id}/move")
def move_variable(
    project_id: int,
    var_id: int,
    direction: str = Form(...),
    request: Request = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    var = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(models.Variable.id == var_id, models.Section.project_id == project_id)
        .first()
    )
    if not var:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    variables = db.query(models.Variable).filter(models.Variable.section_id == var.section_id, models.Variable.is_archived == False).order_by(models.Variable.order_index).all()
    idx = next((i for i, item in enumerate(variables) if item.id == var_id), None)

    if idx is not None:
        if direction == "up" and idx > 0:
            variables[idx].order_index, variables[idx - 1].order_index = variables[idx - 1].order_index, variables[idx].order_index
        elif direction == "down" and idx < len(variables) - 1:
            variables[idx].order_index, variables[idx + 1].order_index = variables[idx + 1].order_index, variables[idx].order_index
        db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={var.section_id}", status_code=303)


@app.post("/project/{project_id}/variables/{var_id}/delete")
def delete_variable(
    project_id: int,
    var_id: int,
    request: Request,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    var = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(models.Variable.id == var_id, models.Section.project_id == project_id)
        .first()
    )
    if not var:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    sec_id = var.section_id
    _remove_variable(var, db, user, project_id)
    db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={sec_id}", status_code=303)


@app.post("/project/{project_id}/variables/{var_id}/restore")
def restore_variable(
    project_id: int,
    var_id: int,
    request: Request,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    var = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(models.Variable.id == var_id, models.Section.project_id == project_id)
        .first()
    )
    if not var:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    clash = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(
            models.Section.project_id == project_id,
            models.Section.is_archived == False,
            models.Variable.is_archived == False,
            models.Variable.var_name == var.var_name,
            models.Variable.id != var.id,
        )
        .first()
    )
    if clash:
        msg = f"Aynı kodla ({var.var_name}) aktif bir değişken var. Geri yüklemeden önce onun kodunu değiştirin."
        return RedirectResponse(url=f"/project/{project_id}/builder?error={quote(msg)}", status_code=303)

    var.is_archived = False
    var.section.is_archived = False
    audit.record(db, user, project_id, "variable_restored", var=var)
    db.commit()
    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={var.section_id}", status_code=303)


# ==============================================================================
# 6. VAKA LİSTESİ, VERİ GİRİŞİ VE KİLİTLEME (ADMIN + ARAŞTIRMACILAR)
# ==============================================================================

CASES_PER_PAGE = 50


@app.get("/project/{project_id}/cases", response_class=HTMLResponse)
def list_cases(
    project_id: int,
    request: Request,
    site_id: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1),
    error: Optional[str] = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    base_query = _visible_cases(user, project, db)

    # Merkez filtresi (Admin veya cross-center açıkken kullanılabilir)
    sites = db.query(models.Site).order_by(models.Site.name.asc()).all()
    selected_site_id = int(site_id) if site_id and site_id.isdigit() else None
    selected_site = None
    site_contacts = []

    if selected_site_id:
        selected_site = next((s for s in sites if s.id == selected_site_id), None)
        if selected_site:
            base_query = base_query.filter(models.Case.site_id == selected_site.id)
            site_contacts = db.query(models.User).filter(models.User.site_id == selected_site.id).all()
    elif user.role != "admin" and user.site_id:
        selected_site = next((s for s in sites if s.id == user.site_id), None)
        if selected_site:
            site_contacts = db.query(models.User).filter(models.User.site_id == selected_site.id).all()

    # --- Özet istatistikler: tüm (merkez filtreli) vakalar üzerinde, SQL ile ---
    ids_stmt = base_query.with_entities(models.Case.id).statement
    total_cases = base_query.count()
    locked_count = base_query.filter(models.Case.is_locked == True).count()

    sections = list(project.sections)
    total_vars = sum(len(sec.variables) for sec in sections)
    sec_filled_totals = {sec.id: 0 for sec in sections}
    filled = defaultdict(dict)  # case_id -> {section_id: dolu değişken sayısı}

    filled_rows = (
        db.query(models.CaseValue.case_id, models.Variable.section_id, func.count(models.CaseValue.id))
        .join(models.Variable, models.Variable.id == models.CaseValue.variable_id)
        .join(models.Section, models.Section.id == models.Variable.section_id)
        .filter(
            models.CaseValue.case_id.in_(ids_stmt),
            models.Section.project_id == project.id,
            models.Section.is_archived == False,
            models.Variable.is_archived == False,
            models.CaseValue.value.isnot(None),
            func.trim(models.CaseValue.value) != "",
        )
        .group_by(models.CaseValue.case_id, models.Variable.section_id)
        .all()
    )
    for case_id, sec_id, n in filled_rows:
        filled[case_id][sec_id] = n
        if sec_id in sec_filled_totals:
            sec_filled_totals[sec_id] += n
    total_filled_all_cases = sum(sec_filled_totals.values())

    max_possible_cells = total_cases * total_vars
    overall_percent = int(round((total_filled_all_cases / max_possible_cells) * 100)) if max_possible_cells > 0 else 0

    lowest_section_name = "-"
    lowest_section_pct = None
    if total_cases > 0 and sections:
        active_secs = [s for s in sections if len(s.variables) > 0]
        if active_secs:
            lowest_sec = min(
                active_secs,
                key=lambda s: sec_filled_totals[s.id] / (total_cases * len(s.variables))
            )
            lowest_section_name = lowest_sec.title
            lowest_section_pct = int(round((sec_filled_totals[lowest_sec.id] / (total_cases * len(lowest_sec.variables))) * 100))

    stats = {
        "total_cases": total_cases,
        "locked_cases": locked_count,
        "overall_percent": overall_percent,
        "lowest_section_name": lowest_section_name,
        "lowest_section_pct": lowest_section_pct
    }

    # --- Liste: arama + durum filtresi + sayfalama ---
    list_query = base_query
    search = (q or "").strip()
    if search:
        list_query = list_query.filter(func.lower(models.Case.case_code).contains(search.lower(), autoescape=True))
    if status == "locked":
        list_query = list_query.filter(models.Case.is_locked == True)
    elif status == "open":
        list_query = list_query.filter(models.Case.is_locked == False)
    else:
        status = None

    filtered_total = list_query.count()
    pages = max(1, math.ceil(filtered_total / CASES_PER_PAGE))
    page = min(max(page, 1), pages)
    cases = (
        list_query.options(joinedload(models.Case.site))
        .order_by(models.Case.id.asc())
        .offset((page - 1) * CASES_PER_PAGE).limit(CASES_PER_PAGE)
        .all()
    )

    creator_ids = {c.created_by for c in cases}
    users_map = (
        {u.id: u.full_name for u in db.query(models.User).filter(models.User.id.in_(creator_ids)).all()}
        if creator_ids else {}
    )

    cases_data = []
    for c in cases:
        section_cells = []
        for sec in sections:
            sec_total = len(sec.variables)
            sec_filled = filled[c.id].get(sec.id, 0)
            if sec_total > 0 and sec_filled == sec_total:
                cell_status = "complete"
            elif sec_filled > 0:
                cell_status = "partial"
            else:
                cell_status = "empty"
            section_cells.append({
                "section_id": sec.id,
                "section_title": sec.title,
                "filled": sec_filled,
                "total": sec_total,
                "status": cell_status
            })
        cases_data.append({
            "case": c,
            "creator_name": users_map.get(c.created_by, "Bilinmiyor"),
            "section_cells": section_cells,
            "can_edit": _can_edit_case(user, c)
        })

    return templates.TemplateResponse(
        "cases_list.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "cases_data": cases_data,
            "stats": stats,
            "sites": sites,
            "selected_site_id": selected_site_id,
            "selected_site": selected_site,
            "site_contacts": site_contacts,
            "user_initials": _get_user_initials(user.full_name),
            "error": error,
            "q": search,
            "status": status,
            "page": page,
            "pages": pages,
            "filtered_total": filtered_total,
            "per_page": CASES_PER_PAGE,
        }
    )


@app.post("/project/{project_id}/cases/create")
def create_case(
    project_id: int,
    request: Request,
    case_code: str = Form(...),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    clean_code = case_code.strip().lower().replace(" ", "-")

    existing = (
        db.query(models.Case)
        .filter(models.Case.project_id == project_id, models.Case.case_code == clean_code)
        .first()
    )
    if existing:
        msg = f"Bu vaka kodu ({clean_code}) zaten kullanılıyor. Lütfen sonuna baş harflerinizi ekleyin."
        return RedirectResponse(
            url=f"/project/{project_id}/cases?error={quote(msg)}",
            status_code=303
        )

    new_case = models.Case(
        project_id=project_id,
        case_code=clean_code,
        created_by=user.id,
        center=user.center,
        site_id=user.site_id,
        is_locked=False
    )
    db.add(new_case)
    db.flush()
    audit.record(db, user, project_id, "case_created", case=new_case)
    db.commit()
    db.refresh(new_case)

    return RedirectResponse(url=f"/project/{project_id}/cases/{new_case.id}", status_code=303)


def _render_case_form(
    request: Request,
    db: Session,
    user: models.User,
    project: models.Project,
    case: models.Case,
    section_id: Optional[int],
    saved: bool = False,
    submitted: Optional[dict] = None,
    errors: Optional[List[str]] = None,
):
    can_edit = _can_edit_case(user, case)

    values_map = {cv.variable_id: (cv.value or "") for cv in case.values}

    sections_nav = []
    total_vars = 0
    total_filled = 0

    for sec in project.sections:
        sec_total = len(sec.variables)
        sec_filled = sum(1 for v in sec.variables if values_map.get(v.id, "").strip() != "")
        total_vars += sec_total
        total_filled += sec_filled
        sections_nav.append({
            "section": sec,
            "filled": sec_filled,
            "total": sec_total
        })
        for v in sec.variables:
            v.parsed_choices = json.loads(v.choices_json) if v.choices_json else None

    if submitted:
        values_map.update(submitted)

    active_section = None
    next_section_id = None
    if project.sections:
        if section_id:
            active_section = next((s for s in project.sections if s.id == section_id), project.sections[0])
        else:
            active_section = project.sections[0]

        idx = next((i for i, s in enumerate(project.sections) if s.id == active_section.id), 0)
        if idx + 1 < len(project.sections):
            next_section_id = project.sections[idx + 1].id

    creator = db.query(models.User).filter(models.User.id == case.created_by).first()
    creator_name = creator.full_name if creator else "Bilinmiyor"

    return templates.TemplateResponse(
        "case_form.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "case": case,
            "creator_name": creator_name,
            "can_edit": can_edit,
            "sections_nav": sections_nav,
            "active_section": active_section,
            "next_section_id": next_section_id,
            "values_map": values_map,
            "total_vars": total_vars,
            "total_filled": total_filled,
            "saved": saved,
            "errors": errors or [],
        },
        status_code=422 if errors else 200,
    )


def _validate_value(var: models.Variable, value: str, range_confirmed: bool):
    if value == "":
        return "", None

    if var.var_type == "numeric":
        normalized = value.replace(",", ".")
        try:
            number = float(normalized)
        except ValueError:
            return value, f"{var.label}: sayısal bir değer girin."
        if not math.isfinite(number):
            return value, f"{var.label}: sayısal bir değer girin."
        out_of_range = (var.min_val is not None and number < var.min_val) or \
                       (var.max_val is not None and number > var.max_val)
        if out_of_range and not range_confirmed:
            return value, f"{var.label}: değer beklenen aralığın dışında. Kontrol edip onay kutusunu işaretleyin."
        return normalized, None

    if var.var_type == "single_choice":
        options = json.loads(var.choices_json).get("options", []) if var.choices_json else []
        if value not in {str(o["code"]) for o in options}:
            return value, f"{var.label}: geçersiz seçenek."
        return value, None

    if var.var_type == "date":
        try:
            if len(value) != 10:
                raise ValueError
            date.fromisoformat(value)
        except ValueError:
            return value, f"{var.label}: geçerli bir tarih girin."
        return value, None

    return value, None


@app.get("/project/{project_id}/cases/{case_id}", response_class=HTMLResponse)
def view_case_form(
    project_id: int,
    case_id: int,
    request: Request,
    section_id: Optional[int] = None,
    saved: Optional[int] = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    case = _visible_cases(user, project, db).filter(models.Case.id == case_id).first()
    if not case:
        return RedirectResponse(url=f"/project/{project_id}/cases", status_code=303)

    return _render_case_form(request, db, user, project, case, section_id, saved=(saved == 1))


@app.post("/project/{project_id}/cases/{case_id}/save")
async def save_case_section(
    project_id: int,
    case_id: int,
    request: Request,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    case = _visible_cases(user, project, db).filter(models.Case.id == case_id).first()
    if not case:
        return RedirectResponse(url=f"/project/{project_id}/cases", status_code=303)

    can_edit = _can_edit_case(user, case)
    if not can_edit or case.is_locked:
        return RedirectResponse(url=f"/project/{project_id}/cases/{case_id}", status_code=303)

    form_data = await request.form()
    next_action = form_data.get("next_action", "stay")
    try:
        section_id = int(form_data.get("section_id"))
    except (TypeError, ValueError):
        return RedirectResponse(url=f"/project/{project_id}/cases/{case_id}", status_code=303)

    section = next((s for s in project.sections if s.id == section_id), None)
    if not section:
        return RedirectResponse(url=f"/project/{project_id}/cases/{case_id}", status_code=303)

    visit = db.query(models.Visit).filter(models.Visit.project_id == project_id).order_by(models.Visit.order_index).first()
    visit_id = visit.id if visit else None

    existing = {cv.variable_id: cv for cv in case.values}
    submitted = {}
    to_save = {}
    errors = []

    for v in section.variables:
        raw_val = form_data.get(f"var_{v.id}")
        clean_val = str(raw_val).strip() if raw_val is not None else ""
        submitted[v.id] = clean_val

        stored = (existing[v.id].value or "") if v.id in existing else ""
        if clean_val == stored:
            continue

        value, error = _validate_value(v, clean_val, range_confirmed=form_data.get(f"ack_{v.id}") == "1")
        if error:
            errors.append(error)
        else:
            to_save[v.id] = value

    if errors:
        return _render_case_form(request, db, user, project, case, section_id, submitted=submitted, errors=errors)

    vars_by_id = {v.id: v for v in section.variables}
    for var_id, value in to_save.items():
        var = vars_by_id[var_id]
        old_value = (existing[var_id].value or "") if var_id in existing else ""
        if var_id in existing:
            existing[var_id].value = value or None
        elif value != "":
            db.add(models.CaseValue(case_id=case.id, visit_id=visit_id, variable_id=var_id, value=value))
        if old_value == value:
            continue
        event = "value_cleared" if value == "" else ("value_set" if old_value == "" else "value_changed")
        detail = None
        if var.var_type == "numeric" and value != "":
            try:
                num = float(value)
                if (var.min_val is not None and num < var.min_val) or (var.max_val is not None and num > var.max_val):
                    detail = "Beklenen aralığın dışında; kullanıcı değeri doğruladı"
            except ValueError:
                pass
        audit.record(db, user, project_id, event, case=case, var=var, old=old_value, new=value, detail=detail)
    db.commit()

    target_section_id = section_id
    if next_action == "next":
        idx = next((i for i, s in enumerate(project.sections) if s.id == section_id), None)
        if idx is not None and idx + 1 < len(project.sections):
            target_section_id = project.sections[idx + 1].id

    return RedirectResponse(
        url=f"/project/{project_id}/cases/{case_id}?section_id={target_section_id}&saved=1",
        status_code=303
    )


@app.post("/project/{project_id}/cases/{case_id}/toggle-lock")
def toggle_case_lock(
    project_id: int,
    case_id: int,
    request: Request,
    current_section_id: Optional[str] = Form(None),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    if user.role != "admin" or not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    case = db.query(models.Case).filter(models.Case.id == case_id, models.Case.project_id == project_id).first()
    if case:
        case.is_locked = not case.is_locked
        audit.record(db, user, project_id, "case_locked" if case.is_locked else "case_unlocked", case=case)
        db.commit()

    sec_param = f"?section_id={int(current_section_id)}" if current_section_id and current_section_id.isdigit() else ""
    return RedirectResponse(url=f"/project/{project_id}/cases/{case_id}{sec_param}", status_code=303)


# ==============================================================================
# 7. R / CSV / DATA DICTIONARY (.ZIP) DIŞA AKTARMA (SADECE ADMIN + KİLİTLİ KAYITLAR)
# ==============================================================================

def _csv_safe(value, numeric: bool = False) -> str:
    """Excel'de formül olarak çalışabilecek hücreleri (=, +, -, @ ile başlayanlar) etkisiz hale getirir."""
    text = "" if value is None else str(value)
    if text and text[0] in "=+-@\t\r":
        if numeric:
            try:
                float(text)
                return text  # gerçek negatif sayılar bozulmasın
            except ValueError:
                pass
        return "'" + text
    return text


def _escape_r_string(text: str) -> str:
    return str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\r", " ")


@app.post("/project/{project_id}/export")
def export_project_zip(
    project_id: int,
    request: Request,
    export_mode: str = Form("selected"),
    case_ids: List[int] = Form(default=[]),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not _admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project:
        return RedirectResponse(url="/dashboard", status_code=303)

    query = db.query(models.Case).filter(
        models.Case.project_id == project_id,
        models.Case.is_locked == True
    )
    if export_mode == "selected":
        if not case_ids:
            return RedirectResponse(
                url=f"/project/{project_id}/cases?error=Indirmek+icin+en+az+bir+kilitli+vaka+secmelisiniz.",
                status_code=303
            )
        query = query.filter(models.Case.id.in_(case_ids))

    cases = query.options(selectinload(models.Case.values)).order_by(models.Case.id.asc()).all()
    if not cases:
        return RedirectResponse(
            url=f"/project/{project_id}/cases?error=Disa+aktarilacak+kilitli+vaka+bulunamadi.",
            status_code=303
        )

    users_map = {u.id: u.full_name for u in db.query(models.User).all()}

    ordered_vars = []
    choices_lookup = {}

    for sec in project.sections:
        for v in sec.variables:
            parsed_choices = json.loads(v.choices_json) if v.choices_json else None
            ordered_vars.append((sec.title, v, parsed_choices))
            if parsed_choices and "options" in parsed_choices:
                choices_lookup[v.id] = {str(opt["code"]): opt["label"] for opt in parsed_choices["options"]}

    meta_headers = ["record_id", "case_code", "entered_by", "created_at"]
    var_headers = [v.var_name for _, v, _ in ordered_vars]
    all_headers = meta_headers + var_headers

    raw_buf = io.StringIO()
    raw_writer = csv.writer(raw_buf)
    raw_writer.writerow(all_headers)

    lbl_buf = io.StringIO()
    lbl_writer = csv.writer(lbl_buf)
    lbl_writer.writerow(all_headers)

    for c in cases:
        val_map = {cv.variable_id: (cv.value or "") for cv in c.values}
        created_str = c.created_at.strftime("%Y-%m-%d %H:%M") if c.created_at else ""
        base_row = [c.id, _csv_safe(c.case_code), _csv_safe(users_map.get(c.created_by, "")), created_str]

        raw_row = list(base_row)
        lbl_row = list(base_row)

        for _, v, _ in ordered_vars:
            val = val_map.get(v.id, "").strip()
            if val == "":
                raw_row.append("NA")
                lbl_row.append("NA")
            else:
                safe_val = _csv_safe(val, numeric=(v.var_type == "numeric"))
                raw_row.append(safe_val)
                if v.var_type == "single_choice" and v.id in choices_lookup:
                    lbl_row.append(_csv_safe(choices_lookup[v.id].get(val, val)))
                else:
                    lbl_row.append(safe_val)

        raw_writer.writerow(raw_row)
        lbl_writer.writerow(lbl_row)

    dict_buf = io.StringIO()
    dict_writer = csv.writer(dict_buf)
    dict_writer.writerow(["var_name", "section", "label", "var_type", "unit", "min_val", "max_val", "choices"])

    for sec_title, v, parsed_choices in ordered_vars:
        choices_str = ""
        if parsed_choices and "options" in parsed_choices:
            choices_str = " | ".join([f"{opt['code']}={opt['label']}" for opt in parsed_choices["options"]])
        dict_writer.writerow([
            v.var_name,
            _csv_safe(sec_title),
            _csv_safe(v.label),
            v.var_type,
            _csv_safe(v.unit or ""),
            v.min_val if v.min_val is not None else "",
            v.max_val if v.max_val is not None else "",
            _csv_safe(choices_str)
        ])

    r_lines = [
        "# ============================================================================",
        "# BKLabs Clinical EDC - Otomatik R Veri Hazirlama Betigi",
        f"# Proje: {_escape_r_string(project.title)}",
        f"# Olusturulma Tarihi: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"# Disa Aktarilan Kilitli Vaka Sayisi: {len(cases)}",
        "# ============================================================================",
        "",
        '# Calisma dizinini bu dosyanin bulundugu klasore ayarlayin (RStudio):',
        '# setwd(dirname(rstudioapi::getActiveDocumentContext()$path))',
        "",
        'df <- read.csv("dataset_raw.csv", stringsAsFactors = FALSE, na.strings = c("", "NA"))',
        "",
        "# 1. Tek Secimli (Kategorik) Degiskenlerin Factor Donusumu",
    ]

    for _, v, parsed_choices in ordered_vars:
        if v.var_type == "single_choice" and parsed_choices and parsed_choices.get("options"):
            opts = parsed_choices["options"]
            levels_str = ", ".join([str(opt["code"]) for opt in opts])
            labels_str = ", ".join([f'"{_escape_r_string(opt["label"])}"' for opt in opts])
            r_lines.append(
                f"df${v.var_name} <- factor(df${v.var_name}, levels = c({levels_str}), labels = c({labels_str}))"
            )

    r_lines.append("")
    r_lines.append("# 2. Tarih Degiskenlerinin Date Donusumu")
    for _, v, _ in ordered_vars:
        if v.var_type == "date":
            r_lines.append(f'df${v.var_name} <- as.Date(df${v.var_name}, format = "%Y-%m-%d")')

    r_lines.append("")
    r_lines.append("# 3. Degisken Etiketlerinin Atanmasi (rms, Hmisc ve gtsummary uyumlu)")
    for _, v, _ in ordered_vars:
        full_label = f"{v.label} ({v.unit})" if v.unit else v.label
        r_lines.append(f'attr(df${v.var_name}, "label") <- "{_escape_r_string(full_label)}"')

    r_lines.extend([
        "",
        "# Kontrol Ozeti",
        "str(df)",
        'message("BKLabs veri seti basariyla yuklendi: ", nrow(df), " vaka, ", ncol(df), " sutun.")',
        ""
    ])

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("dataset_raw.csv", raw_buf.getvalue().encode("utf-8-sig"))
        zf.writestr("dataset_labeled.csv", lbl_buf.getvalue().encode("utf-8-sig"))
        zf.writestr("data_dictionary.csv", dict_buf.getvalue().encode("utf-8-sig"))
        zf.writestr("load_data.R", "\n".join(r_lines).encode("utf-8"))

    zip_buffer.seek(0)
    safe_proj_name = "".join([ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in project.title.lower()]).strip("_")
    filename = f"bklabs_{safe_proj_name or 'export'}_{datetime.now().strftime('%Y%m%d_%H%M')}.zip"

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


# ==============================================================================
# 8. KEŞİFÇİ VERİ ANALİZİ VE İSTATİSTİK MOTORU (ADMIN + ARAŞTIRMACILAR)
# ==============================================================================

def _parse_choice_map(var):
    mapping = {}
    if getattr(var, "choices_json", None):
        try:
            parsed = json.loads(var.choices_json)
            for opt in parsed.get("options", []):
                mapping[str(opt.get("code"))] = opt.get("label", str(opt.get("code")))
        except (ValueError, TypeError):
            pass
    return mapping


@app.get("/project/{project_id}/analysis", response_class=HTMLResponse)
def project_analysis_page(project_id: int, request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    numeric_vars = []
    choice_vars = []
    all_vars_list = []

    for sec in project.sections:
        for v in sec.variables:
            item = {
                "id": v.id,
                "label": v.label,
                "var_name": v.var_name,
                "section": sec.title,
                "unit": v.unit or "",
                "var_type": v.var_type,
            }
            if v.var_type == "numeric":
                numeric_vars.append(item)
                all_vars_list.append(item)
            elif v.var_type == "single_choice":
                choice_vars.append(item)
                all_vars_list.append(item)

    return templates.TemplateResponse(
        "analysis.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "numeric_vars": numeric_vars,
            "choice_vars": choice_vars,
            "all_vars": all_vars_list,
            "total_cases": _visible_cases(user, project, db).count(),
        },
    )


@app.get("/project/{project_id}/analysis/data")
def project_analysis_data(
    project_id: int,
    request: Request,
    mode: str = Query("univariate"),
    locked_only: bool = Query(False),
    exclude_missing: bool = Query(False),
    var_id: Optional[int] = Query(None),
    group_var_id: Optional[int] = Query(None),
    target_var_id: Optional[int] = Query(None),
    corr_var_ids: str = Query(""),
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Oturum gerekli"}, status_code=401)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return JSONResponse({"error": "Proje bulunamadı veya erişim izniniz yok"}, status_code=404)

    case_query = _visible_cases(user, project, db).options(selectinload(models.Case.values))
    if locked_only:
        case_query = case_query.filter(models.Case.is_locked == True)
    cases = case_query.order_by(models.Case.id.asc()).all()
    all_vars = {v.id: v for sec in project.sections for v in sec.variables}

    records = []
    for c in cases:
        row = {"_case_id": c.id, "_case_code": c.case_code}
        cv_map = {cv.variable_id: cv.value for cv in c.values}
        for vid, v in all_vars.items():
            raw = cv_map.get(vid, None)
            if v.var_type == "single_choice" and raw is not None and str(raw).strip() != "":
                cmap = _parse_choice_map(v)
                row[f"v_{vid}"] = cmap.get(str(raw), str(raw))
            else:
                row[f"v_{vid}"] = raw
        records.append(row)

    df = pd.DataFrame(records) if records else pd.DataFrame(columns=[f"v_{vid}" for vid in all_vars])

    if mode == "univariate":
        v = all_vars.get(var_id)
        if not v:
            return JSONResponse({"error": "Lütfen analiz edilecek bir değişken seçin."}, status_code=400)
        col = f"v_{v.id}"
        if col not in df.columns:
            df[col] = pd.Series(dtype="object")

        if v.var_type == "numeric":
            res = stats_engine.analyze_univariate_numeric(df[col], v.label, v.unit or "")
        else:
            res = stats_engine.analyze_univariate_categorical(df[col], v.label, exclude_missing=exclude_missing)
        res["total_cases"] = len(cases)
        return JSONResponse(res)

    elif mode == "group":
        gv = all_vars.get(group_var_id)
        tv = all_vars.get(target_var_id)
        if not gv or not tv:
            return JSONResponse({"error": "Grup ve hedef değişken seçilmelidir."}, status_code=400)
        g_col, t_col = f"v_{gv.id}", f"v_{tv.id}"
        if g_col not in df.columns or t_col not in df.columns:
            return JSONResponse({"error": "Seçilen değişkenlerde veri bulunamadı."}, status_code=400)

        t_type = "numeric" if tv.var_type == "numeric" else "categorical"
        res = stats_engine.analyze_group_comparison(
            df=df,
            group_col=g_col,
            target_col=t_col,
            target_type=t_type,
            group_label=gv.label,
            target_label=tv.label,
            target_unit=tv.unit or "",
        )
        return JSONResponse(res)

    elif mode == "correlation":
        ids = [int(x.strip()) for x in corr_var_ids.split(",") if x.strip().isdigit()]
        col_meta = []
        for vid in ids:
            v = all_vars.get(vid)
            if v and v.var_type == "numeric" and f"v_{vid}" in df.columns:
                col_meta.append({"col": f"v_{vid}", "label": v.label})
        if len(col_meta) < 2:
            return JSONResponse({"error": "Korelasyon matrisi için en az 2 sayısal değişken seçin."}, status_code=400)

        res = stats_engine.analyze_correlation_matrix(df, col_meta)
        return JSONResponse(res)

    return JSONResponse({"error": "Geçersiz analiz modu."}, status_code=400)
