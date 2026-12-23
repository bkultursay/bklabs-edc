"""Protokol güncellemeleri: hangi duyuru kime gösterilir?"""
from typing import Optional

from sqlalchemy.orm import Session

import models


def news(db: Session, user: models.User, project: models.Project) -> Optional[dict]:
    """Kişinin "Okudum" demediği güncellemeler: en yenisi ve kaç tane olduğu. Kendi yazdıkları duyurulmaz."""
    N, S = models.ProtocolNote, models.ProtocolNoteRead
    seen = db.query(S.note_id).filter(S.project_id == project.id, S.user_id == user.id).scalar() or 0
    unread = (
        db.query(N).filter(N.project_id == project.id, N.id > seen, N.author_id.isnot(user.id))
        .order_by(N.id.desc()).all()
    )
    return {"note": unread[0], "count": len(unread)} if unread else None


def mark_read(db: Session, user: models.User, project: models.Project, note_id: int):
    S = models.ProtocolNoteRead
    row = db.query(S).filter(S.project_id == project.id, S.user_id == user.id).first()
    if row:
        row.note_id = max(row.note_id, note_id)
    else:
        db.add(S(project_id=project.id, user_id=user.id, note_id=note_id))
