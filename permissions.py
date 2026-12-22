"""Yetki kuralları (tek yer): kim hangi projeyi, vakayı ve kullanıcıyı görebilir/yönetebilir.

Roller: master admin (role="admin" ve is_master), koordinatör (role="admin"), araştırmacı (role="researcher").
Yeni bir sayfa eklerken kuralı route içine yazmak yerine buradaki yardımcıları kullanın."""
from typing import List

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

import models


def is_master(user: models.User) -> bool:
    return user.role == "admin" and bool(user.is_master)


def is_member(user: models.User, project_id: int, db: Session) -> bool:
    return (
        db.query(models.ProjectMember)
        .filter(models.ProjectMember.project_id == project_id, models.ProjectMember.user_id == user.id)
        .first()
        is not None
    )


def admin_has_project(user: models.User, project_id: int, db: Session) -> bool:
    """Yönetici (master veya koordinatör) işlemleri için proje yetkisi.
    Master tüm projeleri yönetir; koordinatör yalnızca üyesi olduğu (yetki verilen) projeleri."""
    if user.role != "admin":
        return False
    return bool(user.is_master) or is_member(user, project_id, db)


def my_project_ids(user: models.User, db: Session) -> List[int]:
    return [pid for (pid,) in db.query(models.ProjectMember.project_id).filter(models.ProjectMember.user_id == user.id).all()]


def managed_users_query(actor: models.User, db: Session):
    """Aktörün listede görebileceği ve yönetebileceği kullanıcılar.
    Master: herkes. Koordinatör: yalnızca yetkili olduğu projelerdeki araştırmacılar."""
    query = db.query(models.User)
    if is_master(actor):
        return query
    shared = db.query(models.ProjectMember.user_id).filter(
        models.ProjectMember.project_id.in_(my_project_ids(actor, db) or [-1])
    )
    return query.filter(models.User.role == "researcher", models.User.id.in_(shared))


def has_project_access(user: models.User, project: models.Project, db: Session) -> bool:
    if is_master(user):
        return True
    member = (
        db.query(models.ProjectMember)
        .filter(models.ProjectMember.project_id == project.id, models.ProjectMember.user_id == user.id)
        .first()
    )
    return member is not None


def can_analyze(user: models.User, project: models.Project, db: Session) -> bool:
    """Analiz sayfası çalışmanın TÜM merkezlerini kapsar. Master admin, çalışmanın koordinatörü ve master admin'in
    o çalışma için tek tek izin verdiği araştırmacılar açabilir."""
    if is_master(user):
        return True
    member = (
        db.query(models.ProjectMember)
        .filter(models.ProjectMember.project_id == project.id, models.ProjectMember.user_id == user.id)
        .first()
    )
    return member is not None and (user.role == "admin" or bool(member.can_analyze))


def visible_cases(user: models.User, project: models.Project, db: Session):
    """Kullanıcının bu projede görebileceği vakalar."""
    query = db.query(models.Case).filter(models.Case.project_id == project.id)
    if user.role == "admin" or project.allow_peer_view:
        return query
    own_unassigned = and_(models.Case.created_by == user.id, models.Case.site_id.is_(None))
    if user.site_id:
        return query.filter(or_(models.Case.site_id == user.site_id, own_unassigned))
    return query.filter(own_unassigned)


def can_edit_case(user: models.User, case: models.Case) -> bool:
    """Admin her vakayı; veri girişçisi ise kendi merkezindeki (veya kendi oluşturduğu) vakayı düzenleyebilir."""
    if user.role == "admin":
        return True
    if user.site_id and case.site_id == user.site_id:
        return True
    return case.created_by == user.id


def can_manage_account(actor: models.User, target: models.User, db: Session) -> bool:
    """Pasife alma, etkinleştirme, şifre sıfırlama bağlantısı ve rol değişikliği için yetki.
    Master: master dışındaki herkes. Koordinatör: yalnızca yetkili olduğu projelerdeki araştırmacılar.
    Kimse kendi hesabını ve master hesabını değiştiremez."""
    if actor.role != "admin" or target.id == actor.id or target.is_master:
        return False
    if is_master(actor):
        return True
    return target.role == "researcher" and managed_users_query(actor, db).filter(models.User.id == target.id).first() is not None
