"""Denetim izi ekranı ve CSV'si (yalnızca yetkili yöneticiler; salt okunur). Kayıt yazan kod: audit.py"""
import csv
import io
from datetime import datetime, timedelta
from itertools import groupby
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import aliased, Session

import audit
import database
import models
from export_service import csv_safe
from guards import current_user, managed_project
from web import templates, tr_date

router = APIRouter()

PER_PAGE = 100
PERIODS = {"7": "Son 7 gün", "30": "Son 30 gün", "ozel": "Tarih seç"}
A = models.AuditLog
_U = aliased(A)


def _after_unlock(db: Session):
    """Bu satırdan önce aynı vakanın aynı zaman noktasında kilit açılmış mı? (eski kayıtlarda visit_id yok, ada bakılır)"""
    same_visit = or_(
        and_(_U.visit_id.isnot(None), A.visit_id.isnot(None), _U.visit_id == A.visit_id),
        and_(or_(_U.visit_id.is_(None), A.visit_id.is_(None)), _U.visit_name.is_not_distinct_from(A.visit_name)),
    )
    unlocked = (
        db.query(_U.id)
        .filter(_U.event == "case_unlocked", _U.project_id == A.project_id, _U.case_id == A.case_id, _U.id < A.id, same_visit)
        .exists()
    )
    return and_(A.event.in_(audit.VALUE_EVENTS), unlocked)


class Filters:
    """Adresteki süzgeçler; sayfa ve CSV aynı listeyi verir."""

    def __init__(
        self,
        project_id: int,
        user_id: str = Query(""),
        kind: str = Query(""),
        q: str = Query(""),
        period: str = Query(""),
        date_from: str = Query(""),
        date_to: str = Query(""),
    ):
        self.project_id = project_id
        self.user_id = int(user_id) if user_id.isdigit() else None
        self.kind = "all" if kind == "all" else ""
        self.q = q.strip().lower()
        self.period = period if period in PERIODS else ""
        self.date_from, self.date_to = (self._day(d) if self.period == "ozel" else "" for d in (date_from, date_to))

    @staticmethod
    def _day(text: str) -> str:
        try:
            return datetime.strptime(text, "%Y-%m-%d").strftime("%Y-%m-%d")
        except ValueError:
            return ""

    def query(self, db: Session, *columns, person: bool = True):
        """person=False: kişi süzgeci dışındakiler (kişi listesindeki sayılar için)."""
        query = db.query(*columns).filter(A.project_id == self.project_id)
        if not self.kind:
            query = query.filter(or_(A.event.in_(audit.CHANGES), _after_unlock(db)))
        if self.q:
            query = query.filter(A.case_code.contains(self.q, autoescape=True))
        if person and self.user_id is not None:
            query = query.filter(A.user_id == self.user_id)
        to_utc = timedelta(hours=3)
        if self.period in ("7", "30"):
            query = query.filter(A.created_at >= datetime.utcnow() - timedelta(days=int(self.period)))
        if self.date_from:
            query = query.filter(A.created_at >= datetime.strptime(self.date_from, "%Y-%m-%d") - to_utc)
        if self.date_to:
            query = query.filter(A.created_at < datetime.strptime(self.date_to, "%Y-%m-%d") + timedelta(days=1) - to_utc)
        return query

    def url(self, path: str = "", **changes) -> str:
        now = {
            "user_id": self.user_id, "kind": self.kind, "q": self.q, "period": self.period,
            "date_from": self.date_from, "date_to": self.date_to, **changes,
        }
        params = {k: v for k, v in now.items() if v}
        return f"/project/{self.project_id}/audit{path}" + (f"?{urlencode(params)}" if params else "")


def _entry_group(row) -> tuple:
    """Aynı dakikada aynı vakaya yapılan ilk girişler tek satırda toplanır ("13 değer girildi")."""
    r, flagged = row
    if r.event != "value_set" or flagged or r.detail:
        return (r.id,)
    return ("set", r.user_id, r.case_id, r.visit_name, r.created_at.replace(second=0, microsecond=0))


@router.get("/project/{project_id}/audit", response_class=HTMLResponse)
def view_audit(
    project_id: int,
    request: Request,
    page: int = 1,
    filters: Filters = Depends(),
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    query = filters.query(db, A, _after_unlock(db))
    total = query.count()
    pages = max(1, -(-total // PER_PAGE))
    page = min(max(page, 1), pages)
    rows = query.order_by(A.created_at.desc(), A.id.desc()).offset((page - 1) * PER_PAGE).limit(PER_PAGE).all()

    days = []
    for day, day_rows in groupby(rows, key=lambda row: tr_date(row[0].created_at)):
        items = [[r for r, _ in group] for _, group in groupby(day_rows, key=_entry_group)]
        days.append({"name": day, "items": items})

    counts = dict(filters.query(db, A.user_id, func.count(A.id), person=False).group_by(A.user_id).all())
    # Kişinin bugünkü adı değil, son kaydındaki ad (hesap silinse de okunur)
    last = db.query(func.max(A.id)).filter(A.project_id == project_id).group_by(A.user_id)
    people = [
        {"id": r.user_id, "name": r.user_name or r.user_username or "?", "site": r.site_name, "count": counts.get(r.user_id, 0)}
        for r in db.query(A).filter(A.id.in_(last), A.user_id.isnot(None)).all()
    ]
    people.sort(key=lambda p: (-p["count"], p["name"].lower()))
    return templates.TemplateResponse(
        "audit.html",
        {
            "request": request, "user": user, "project": project, "f": filters, "days": days, "people": people,
            "flagged": {r.id for r, flag in rows if flag}, "all_count": sum(counts.values()), "total": total,
            "page": page, "pages": pages, "periods": PERIODS, "events": audit.EVENTS,
        },
    )


@router.get("/project/{project_id}/audit/csv")
def download_audit(
    project_id: int,
    filters: Filters = Depends(),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    """Ekrandaki süzgeçlerle aynı liste. Ayraç noktalı virgüldür; Türkçe Excel'de doğrudan açılır."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow([
        "tarih", "saat", "kisi", "kullanici_adi", "merkez", "vaka", "zaman_noktasi", "olay", "soru", "degisken",
        "eski_deger", "yeni_deger", "kilit_acildiktan_sonra", "not",
    ])
    for r, flag in filters.query(db, A, _after_unlock(db)).order_by(A.created_at, A.id):
        when = audit.to_local(r.created_at)
        writer.writerow([when.strftime("%d.%m.%Y"), when.strftime("%H:%M:%S")] + [csv_safe(v or "", numeric=True) for v in (
            r.user_name, r.user_username, r.site_name, r.case_code, r.visit_name, audit.EVENTS.get(r.event, r.event),
            r.variable_label, r.variable_code, r.old_value, r.new_value, "evet" if flag else "", r.detail,
        )])
    name = quote(f"denetim-izi-{project_id}-{audit.to_local(datetime.utcnow()):%Y%m%d}.csv")
    return Response(
        content=out.getvalue().encode("utf-8-sig"), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={name}", "Cache-Control": "no-store"},
    )
