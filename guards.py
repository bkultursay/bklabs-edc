"""Sayfa girişindeki ortak kontroller: giriş yapılmış mı, yetki var mı, proje var mı?

Route'larda Depends ile kullanılır; kontrol geçmezse route gövdesi hiç çalışmaz:

    user: models.User = Depends(current_user)                  # giriş zorunlu
    project: models.Project = Depends(member_project)          # + bu projeye erişimi olmalı
    project: models.Project = Depends(analysis_project)        # + bu projede analiz izni olmalı
    project: models.Project = Depends(managed_project)         # + bu projeyi yönetebilmeli (master / yetkili koordinatör)

Kuralların kendisi permissions.py içindedir.
"""
from fastapi import Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

import auth
import database
import models
from permissions import admin_has_project, can_analyze, has_project_access, is_master


class AccessDenied(Exception):
    """Kontrol geçmedi; kullanıcı `url` adresine yönlendirilir (main.py bu hatayı yönlendirmeye çevirir)."""

    def __init__(self, url: str):
        super().__init__(url)
        self.url = url


def redirect_denied(request: Request, exc: AccessDenied) -> RedirectResponse:
    return RedirectResponse(url=exc.url, status_code=303)


def current_user(request: Request, db: Session = Depends(database.get_db)) -> models.User:
    user = auth.get_current_user(request, db)
    if not user:
        raise AccessDenied("/")
    return user


def admin_user(user: models.User = Depends(current_user)) -> models.User:
    """Master admin veya koordinatör."""
    if user.role != "admin":
        raise AccessDenied("/dashboard")
    return user


def master_user(user: models.User = Depends(current_user)) -> models.User:
    if not is_master(user):
        raise AccessDenied("/dashboard")
    return user


def member_project(
    project_id: int, user: models.User = Depends(current_user), db: Session = Depends(database.get_db)
) -> models.Project:
    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not has_project_access(user, project, db):
        raise AccessDenied("/dashboard")
    return project


def analysis_project(
    user: models.User = Depends(current_user), project: models.Project = Depends(member_project),
    db: Session = Depends(database.get_db),
) -> models.Project:
    if not can_analyze(user, project, db):
        raise AccessDenied("/dashboard")
    return project


def managed_project(
    project_id: int, user: models.User = Depends(admin_user), db: Session = Depends(database.get_db)
) -> models.Project:
    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not admin_has_project(user, project_id, db):
        raise AccessDenied("/dashboard")
    return project
