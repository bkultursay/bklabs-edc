"""Merkezler, kullanıcı hesapları, roller, davet ve şifre sıfırlama bağlantıları."""
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

import auth
import database
import models
from guards import admin_user, master_user
from permissions import admin_has_project, can_manage_account, is_master, managed_users_query
from web import members_url, public_base_url, wants_json

router = APIRouter()

# back: işlemin yapıldığı çalışma; sayfaya geri dönmek içindir, yetki kontrolünde kullanılmaz


def _back(project_id: Optional[int], **kwargs) -> RedirectResponse:
    return RedirectResponse(url=members_url(project_id, **kwargs), status_code=303)


@router.post("/sites/create")
def create_site(
    name: str = Form(...),
    back: Optional[int] = Form(None),
    user: models.User = Depends(admin_user),
    db: Session = Depends(database.get_db),
):
    clean_name = " ".join(name.split())
    if not clean_name:
        return _back(back, error='Merkez adı boş olamaz.')

    exists = db.query(models.Site).filter(models.Site.name == clean_name).first()
    if exists:
        return _back(back, error='Bu isimde bir merkez zaten kayıtlı.')

    db.add(models.Site(name=clean_name))
    db.commit()
    return _back(back, msg=f'{clean_name} merkezi eklendi.')


@router.post("/sites/{site_id}/rename")
def rename_site(
    site_id: int,
    name: str = Form(...),
    back: Optional[int] = Form(None),
    user: models.User = Depends(master_user),
    db: Session = Depends(database.get_db),
):
    # Merkezler tüm projelerde ortaktır; adını değiştirme ve silme yalnızca master admindedir
    site = db.query(models.Site).filter(models.Site.id == site_id).first()
    if not site:
        return _back(back, error='Merkez bulunamadı.')

    clean_name = " ".join(name.split())
    if not clean_name:
        return _back(back, error='Yeni merkez adı boş olamaz.')

    clash = db.query(models.Site).filter(models.Site.name == clean_name, models.Site.id != site_id).first()
    if clash:
        return _back(back, error='Bu isimde başka bir merkez zaten var.')

    site.name = clean_name
    # Eski center metin alanlarını da senkronize tut
    db.query(models.User).filter(models.User.site_id == site.id).update({"center": clean_name}, synchronize_session=False)
    db.query(models.Case).filter(models.Case.site_id == site.id).update({"center": clean_name}, synchronize_session=False)
    db.commit()
    return _back(back, msg='Merkez adı güncellendi.')


@router.post("/sites/{site_id}/delete")
def delete_site(
    site_id: int,
    back: Optional[int] = Form(None),
    user: models.User = Depends(master_user),
    db: Session = Depends(database.get_db),
):
    site = db.query(models.Site).filter(models.Site.id == site_id).first()
    if not site:
        return _back(back, error='Merkez bulunamadı.')

    user_count = db.query(models.User).filter(models.User.site_id == site.id).count()
    case_count = db.query(models.Case).filter(models.Case.site_id == site.id).count()

    if user_count > 0 or case_count > 0:
        msg = f"'{site.name}' silinemez: {user_count} üye ve {case_count} vaka bağlı. Önce üyeleri ve vakaları başka merkeze taşıyın."
        return _back(back, error=msg)

    # Bağlı üye/vaka yoksa bu merkeze ait davet linklerini temizleyip merkezi sil
    db.query(models.InviteToken).filter(models.InviteToken.site_id == site.id).delete(synchronize_session=False)
    site_name = site.name
    db.delete(site)
    db.commit()
    return _back(back, msg=f'{site_name} merkezi silindi.')


@router.post("/users/{user_id}/site")
def update_user_site(
    user_id: int,
    site_id: Optional[str] = Form(None),
    back: Optional[int] = Form(None),
    user: models.User = Depends(admin_user),
    db: Session = Depends(database.get_db),
):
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
    return _back(back)


def _set_account_active(user_id: int, active: bool, back: Optional[int], request: Request, db: Session):
    actor = auth.get_current_user(request, db)
    if not actor or actor.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    target = db.query(models.User).filter(models.User.id == user_id).first()
    if target and can_manage_account(actor, target, db) and target.is_active != active:
        target.is_active = active
        if not active:
            target.session_version = (target.session_version or 0) + 1  # açık oturumlar anında kapanır
        db.commit()
    return _back(back)


@router.post("/users/{user_id}/deactivate")
def deactivate_user(
    user_id: int, request: Request, back: Optional[int] = Form(None), db: Session = Depends(database.get_db)
):
    return _set_account_active(user_id, False, back, request, db)


@router.post("/users/{user_id}/activate")
def activate_user(
    user_id: int, request: Request, back: Optional[int] = Form(None), db: Session = Depends(database.get_db)
):
    return _set_account_active(user_id, True, back, request, db)


@router.post("/invites/create")
def create_invite(
    request: Request,
    project_id: int = Form(...),
    site_id: int = Form(...),
    email: str = Form(""),
    role: str = Form("researcher"),
    user: models.User = Depends(admin_user),
    db: Session = Depends(database.get_db),
):
    if not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)
    # Koordinatör daveti yalnızca master admin tarafından verilebilir
    invite_role = "admin" if (role == "coordinator" and is_master(user)) else "researcher"

    if not db.query(models.Project).filter(models.Project.id == project_id).first() or \
            not db.query(models.Site).filter(models.Site.id == site_id).first():
        return _back(project_id)

    invite = models.InviteToken(
        token=secrets.token_urlsafe(24),
        project_id=project_id,
        site_id=site_id,
        email=" ".join(email.split())[:120] or None,
        created_by=user.id,
        role=invite_role,
        expires_at=datetime.utcnow() + timedelta(days=7),
    )
    db.add(invite)
    db.commit()
    if wants_json(request):  # sayfadaki düğme bağlantıyı aynı anda panoya kopyalar
        return JSONResponse({"url": f"{public_base_url(request)}/register?token={invite.token}"})
    return _back(project_id)


@router.post("/invites/{invite_id}/cancel")
def cancel_invite(invite_id: int, user: models.User = Depends(admin_user), db: Session = Depends(database.get_db)):
    """Kullanılmamış daveti geçersiz kılar."""
    invite = db.query(models.InviteToken).filter(models.InviteToken.id == invite_id).first()
    if not invite or not admin_has_project(user, invite.project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)
    project_id = invite.project_id
    if invite.used_at is None:
        db.delete(invite)
        db.commit()
    return _back(project_id)


@router.post("/users/{user_id}/role")
def change_user_role(
    user_id: int,
    role: str = Form(...),
    back: Optional[int] = Form(None),
    actor: models.User = Depends(master_user),
    db: Session = Depends(database.get_db),
):
    """Araştırmacıyı koordinatör yapma / koordinatörü araştırmacıya çevirme (yalnızca master admin)."""
    target = db.query(models.User).filter(models.User.id == user_id).first()
    new_role = "admin" if role == "coordinator" else "researcher" if role == "researcher" else None
    if target and new_role and not target.is_master and target.id != actor.id and target.role != new_role:
        target.role = new_role
        # Yetki düzeyi değiştiği için açık oturumlar kapatılır; kullanıcı yeniden giriş yapar
        target.session_version = (target.session_version or 0) + 1
        db.commit()
    return _back(back)


@router.post("/users/{user_id}/reset-link")
def create_reset_link(
    user_id: int,
    request: Request,
    back: Optional[int] = Form(None),
    user: models.User = Depends(admin_user),
    db: Session = Depends(database.get_db),
):
    target = db.query(models.User).filter(models.User.id == user_id).first()
    if target and can_manage_account(user, target, db):
        # Bekleyen eski bağlantıların yerine yenisi geçer
        db.query(models.PasswordResetToken).filter(
            models.PasswordResetToken.user_id == target.id, models.PasswordResetToken.used_at.is_(None)
        ).delete(synchronize_session=False)
        reset = models.PasswordResetToken(
            token=secrets.token_urlsafe(24),
            user_id=target.id,
            created_by=user.id,
            expires_at=datetime.utcnow() + timedelta(hours=24),
        )
        db.add(reset)
        db.commit()
        if wants_json(request):
            return JSONResponse({"url": f"{public_base_url(request)}/reset?token={reset.token}"})
    return _back(back)
