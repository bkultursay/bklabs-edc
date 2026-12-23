"""Üyeler sayfasının verisi: kimler hangi merkezde, kim düzenlenebilir, hangi bağlantılar bekliyor."""
from datetime import datetime
from typing import Dict, List

from sqlalchemy import func
from sqlalchemy.orm import joinedload, Session

import models
from permissions import is_master, managed_users_query


def pending_resets(db: Session, user_ids: List[int]) -> Dict[int, models.PasswordResetToken]:
    """kişi -> süresi dolmamış, kullanılmamış şifre sıfırlama bağlantısı."""
    T = models.PasswordResetToken
    return {
        r.user_id: r for r in
        db.query(T).filter(T.user_id.in_(user_ids), T.used_at.is_(None), T.expires_at > datetime.utcnow())
    }


def groups(db: Session, project: models.Project) -> list:
    """Koordinatörler, ardından merkezler. Bu çalışmada kişisi, vakası veya daveti olan merkezler önce gelir."""
    members = (
        db.query(models.ProjectMember).join(models.User)
        .options(joinedload(models.ProjectMember.user).joinedload(models.User.site))
        .filter(models.ProjectMember.project_id == project.id).order_by(models.User.full_name).all()
    )
    invites = (
        db.query(models.InviteToken)
        .filter(
            models.InviteToken.project_id == project.id, models.InviteToken.used_at.is_(None),
            models.InviteToken.expires_at > datetime.utcnow(),
        )
        .order_by(models.InviteToken.created_at).all()
    )
    cases = dict(
        db.query(models.Case.site_id, func.count(models.Case.id))
        .filter(models.Case.project_id == project.id).group_by(models.Case.site_id).all()
    )
    result = [{
        "site": None, "name": "Koordinatör", "cases": 0, "invites": [],
        "members": [m for m in members if m.user.role == "admin"],
    }]
    researchers = [m for m in members if m.user.role != "admin"]
    by_site = [
        {
            "site": s, "name": s.name, "cases": cases.get(s.id, 0), "invites": [i for i in invites if i.site_id == s.id],
            "members": [m for m in researchers if m.user.site_id == s.id],
        }
        for s in db.query(models.Site).order_by(models.Site.name)
    ]
    result += sorted(by_site, key=lambda g: not (g["members"] or g["invites"] or g["cases"]))
    no_site = [m for m in researchers if not m.user.site_id]
    if no_site:
        result.append({"site": None, "name": "Merkezi atanmamış", "cases": 0, "invites": [], "members": no_site})
    return result


def candidates(db: Session, actor: models.User, project: models.Project) -> list:
    """Çalışmaya eklenebilecek kayıtlı kişiler. Koordinatör yalnızca diğer çalışmalarındaki araştırmacıları ekleyebilir."""
    member_ids = db.query(models.ProjectMember.user_id).filter(models.ProjectMember.project_id == project.id)
    query = managed_users_query(actor, db).filter(
        models.User.is_master == False, models.User.is_active == True, models.User.id.notin_(member_ids)  # noqa: E712
    )
    if not is_master(actor):
        query = query.filter(models.User.role == "researcher")
    return query.order_by(models.User.full_name).all()
