"""Sol menünün verisi. Şablonlar `nav(user, project)` olarak çağırır (web.py kaydeder)."""
from types import SimpleNamespace

from sqlalchemy.orm import Session, object_session

import models
from permissions import can_analyze, is_master, my_project_ids, visible_cases


def my_projects(user: models.User, db: Session) -> list:
    query = db.query(models.Project)
    if not is_master(user):
        query = query.filter(models.Project.id.in_(my_project_ids(user, db) or [-1]))
    return query.order_by(models.Project.created_at.desc()).all()


def home_url(user: models.User, db: Session) -> str:
    """Tek çalışması olan kişi doğrudan o çalışmanın özetine gider."""
    projects = my_projects(user, db)
    return f"/project/{projects[0].id}" if len(projects) == 1 else "/dashboard"


def nav(user: models.User, project=None):
    db = object_session(user)
    projects = my_projects(user, db)
    if not project and len(projects) == 1:  # Profil, Yardım gibi sayfalarda da çalışmanın menüsü kalsın
        project = projects[0]
    return SimpleNamespace(
        project=project,
        projects=projects,
        home=f"/project/{projects[0].id}" if len(projects) == 1 else "/dashboard",
        cases=visible_cases(user, project, db).count() if project else 0,
        analysis=bool(project) and can_analyze(user, project, db),
        role="Master admin" if user.is_master else "Koordinatör" if user.role == "admin"
        else user.site.name if user.site else "Araştırmacı",
    )
