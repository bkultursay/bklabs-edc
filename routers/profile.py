"""Kullanıcının kendi profili, şifresi ve oturumları."""
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

import auth
import database
import models
from web import set_session_cookie, templates

router = APIRouter()


@router.get("/profile", response_class=HTMLResponse)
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


@router.post("/profile/update")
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


@router.post("/profile/password")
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
    set_session_cookie(response, request, auth.create_session_token(
        user.id, login_at=old.get("login_at"), session_version=user.session_version))
    return response


@router.post("/profile/logout-all")
def logout_all_devices(request: Request, db: Session = Depends(database.get_db)):
    """Tüm cihazlardaki oturumları kapatır (bu cihaz dahil)."""
    user = auth.get_current_user(request, db)
    if user:
        user.session_version = (user.session_version or 0) + 1
        db.commit()
    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie("session_token")
    return response
