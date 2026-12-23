"""Giriş, davetle kayıt, şifre sıfırlama ve çıkış."""
import math
from datetime import datetime
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, Session

import auth
import database
import i18n
import models
from nav import home_url
from web import client_ip, DEMO_MODE, is_https, set_session_cookie, templates

router = APIRouter()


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
        response.set_cookie("lang", lang, max_age=365 * 24 * 3600, samesite="lax", secure=is_https(request))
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


@router.get("/", response_class=HTMLResponse)
def root(request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if user:
        return RedirectResponse(url=home_url(user, db), status_code=303)
    return _auth_page(request, "login.html")


@router.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(database.get_db)
):
    lang = _lang(request)
    clean_username = username.strip()
    ip = client_ip(request)

    wait = auth.login_limiter.blocked_seconds(ip, clean_username)
    if wait:
        return _auth_page(
            request, "login.html", status_code=429,
            error=i18n.msg(lang, "err_rate_limited", minutes=max(1, math.ceil(wait / 60))), username=clean_username,
        )

    user = db.query(models.User).filter(models.User.username == clean_username).first()
    # Kullanıcı yoksa da hash doğrulaması yapılır (süre farkından kullanıcı adı sızmasın)
    password_ok = auth.verify_password(password, user.password_hash if user else auth.DUMMY_HASH)
    if not user or not password_ok:
        auth.login_limiter.record_failure(ip, clean_username)
        return _auth_page(request, "login.html", status_code=401, error=i18n.msg(lang, "err_bad_login"), username=clean_username)

    auth.login_limiter.reset(ip, clean_username)
    if not user.is_active:
        # Şifre doğru ama hesap pasif: oturum açılmaz (şifreyi bilen kişiye durum söylenir, tahmin eden kişiye değil)
        return _auth_page(request, "login.html", status_code=403, error=i18n.msg(lang, "err_inactive"), username=clean_username)
    token = auth.create_session_token(user.id, session_version=user.session_version or 0)
    response = RedirectResponse(url=home_url(user, db), status_code=303)
    set_session_cookie(response, request, token)
    return response


@router.get("/register", response_class=HTMLResponse)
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


@router.post("/register", response_class=HTMLResponse)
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


@router.get("/reset", response_class=HTMLResponse)
def reset_page(request: Request, token: Optional[str] = Query(None), db: Session = Depends(database.get_db)):
    reset = _valid_reset(db, token)
    if not reset:
        return _auth_page(request, "login.html", error=i18n.msg(_lang(request), "err_reset_invalid"))
    return _auth_page(request, "reset_password.html", token=reset.token, account=reset.user.username)


@router.post("/reset", response_class=HTMLResponse)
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


@router.post("/logout")
def logout():
    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie("session_token")
    return response


@router.get("/logout")
def logout_get():
    # Çıkış artık yalnızca POST ile yapılır (başka bir sitenin GET isteğiyle çıkış yaptırılamasın)
    return RedirectResponse(url="/dashboard", status_code=303)
