"""Merkezler, kullanıcı hesapları, roller, davet ve şifre sıfırlama bağlantıları."""
import secrets
from datetime import datetime, timedelta
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

import auth
import database
import models
from permissions import admin_has_project, can_manage_account, is_master, managed_users_query

router = APIRouter()


@router.post("/sites/create")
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


@router.post("/sites/{site_id}/rename")
def rename_site(
    site_id: int,
    request: Request,
    name: str = Form(...),
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user or not is_master(user):  # merkezler tüm projelerde ortaktır; adını/silmeyi yalnızca master yapar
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


@router.post("/sites/{site_id}/delete")
def delete_site(
    site_id: int,
    request: Request,
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user or not is_master(user):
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


@router.post("/users/{user_id}/site")
def update_user_site(
    user_id: int,
    request: Request,
    site_id: Optional[str] = Form(None),
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    target = managed_users_query(user, db).filter(models.User.id == user_id).first()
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


def _set_account_active(user_id: int, active: bool, request: Request, db: Session):
    actor = auth.get_current_user(request, db)
    if not actor or actor.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    target = db.query(models.User).filter(models.User.id == user_id).first()
    if target and can_manage_account(actor, target, db) and target.is_active != active:
        target.is_active = active
        if not active:
            target.session_version = (target.session_version or 0) + 1  # açık oturumlar anında kapanır
        db.commit()
    return RedirectResponse(url="/dashboard#users", status_code=303)


@router.post("/users/{user_id}/deactivate")
def deactivate_user(user_id: int, request: Request, db: Session = Depends(database.get_db)):
    return _set_account_active(user_id, False, request, db)


@router.post("/users/{user_id}/activate")
def activate_user(user_id: int, request: Request, db: Session = Depends(database.get_db)):
    return _set_account_active(user_id, True, request, db)


@router.post("/invites/create")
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
    if not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)
    # Koordinatör daveti yalnızca master admin tarafından verilebilir
    invite_role = "admin" if (role == "coordinator" and is_master(user)) else "researcher"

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


@router.post("/users/{user_id}/role")
def change_user_role(
    user_id: int,
    request: Request,
    role: str = Form(...),
    db: Session = Depends(database.get_db),
):
    """Araştırmacıyı koordinatör yapma / koordinatörü araştırmacıya çevirme (yalnızca master admin)."""
    actor = auth.get_current_user(request, db)
    if not actor or not is_master(actor):
        return RedirectResponse(url="/dashboard", status_code=303)
    target = db.query(models.User).filter(models.User.id == user_id).first()
    new_role = "admin" if role == "coordinator" else "researcher" if role == "researcher" else None
    if target and new_role and not target.is_master and target.id != actor.id and target.role != new_role:
        target.role = new_role
        # Yetki düzeyi değiştiği için açık oturumlar kapatılır; kullanıcı yeniden giriş yapar
        target.session_version = (target.session_version or 0) + 1
        db.commit()
    return RedirectResponse(url="/dashboard#users", status_code=303)


@router.post("/users/{user_id}/reset-link")
def create_reset_link(user_id: int, request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    target = db.query(models.User).filter(models.User.id == user_id).first()
    if target and can_manage_account(user, target, db):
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
