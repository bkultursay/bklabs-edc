"""Zaman noktaları (ziyaretler): hangi değişken ne zaman toplanır, ne kilitlidir, ne kadar doludur?

- Sıradaki ilk zaman noktası "başlangıç"tır; silinemez ve yeri değişmez. Yeni değişkenler ona eklenir.
- Tek zaman noktalı çalışma klasik (kesitsel) çalışmadır.
- En az bir değişkeni olan zaman noktaları (ve her durumda başlangıç) "etkin"dir; vaka formunda yalnızca bunlar görünür.
"""
import re
import unicodedata
from typing import Dict, List, Optional, Set

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

import models

CODE_RE = re.compile(r"^[a-z0-9][a-z0-9_]{0,19}$")
_TR = str.maketrans("ıİşŞğĞüÜöÖçÇ", "iIsSgGuUoOcC")


class VisitError(Exception):
    """Kullanıcıya gösterilecek açıklama taşır."""


def has_entry():
    """Bir hücrede bilgi var: ya değer girilmiş ya da "Veri yok" denmiş (SQL koşulu)."""
    CV = models.CaseValue
    return or_(CV.is_missing == True, and_(CV.value.isnot(None), func.trim(CV.value) != ""))  # noqa: E712


def is_filled(cv: Optional[models.CaseValue]) -> bool:
    return cv is not None and (bool(cv.is_missing) or (cv.value or "").strip() != "")


def baseline(project: models.Project) -> models.Visit:
    return project.visits[0]


def schedule(db: Session, project: models.Project) -> Dict[int, Set[int]]:
    """zaman noktası -> orada toplanan, arşivlenmemiş değişkenler."""
    active_vars = {v.id for sec in project.sections for v in sec.variables}
    result = {visit.id: set() for visit in project.visits}
    if result:
        rows = db.query(models.VisitVariable).filter(models.VisitVariable.visit_id.in_(result)).all()
        for row in rows:
            if row.variable_id in active_vars:
                result[row.visit_id].add(row.variable_id)
    return result


def active_visits(project: models.Project, plan: Dict[int, Set[int]]) -> List[models.Visit]:
    return [v for i, v in enumerate(project.visits) if i == 0 or plan[v.id]]


def suggest_code(name: str) -> str:
    text = unicodedata.normalize("NFKD", name.translate(_TR)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:20].strip("_")


def _clean(project: models.Project, name: str, code: str, current: Optional[models.Visit] = None):
    name = " ".join((name or "").split())
    if not name:
        raise VisitError("Zaman noktasının adı boş olamaz.")
    code = (code or "").strip().lower() or suggest_code(name)
    if not CODE_RE.match(code):
        raise VisitError("Kısa kod yalnızca küçük İngilizce harf, rakam ve alt çizgi içerebilir (en çok 20 karakter).")
    others = [v for v in project.visits if current is None or v.id != current.id]
    if any(v.name.casefold() == name.casefold() for v in others):
        raise VisitError(f"'{name}' adında bir zaman noktası zaten var.")
    if any(v.code == code for v in others):
        raise VisitError(f"'{code}' kısa kodu başka bir zaman noktasında kullanılıyor.")
    return name, code


def create(
    db: Session, project: models.Project, name: str, code: str = "", copy_from: Optional[int] = None
) -> models.Visit:
    """copy_from: değişken işaretleri bu zaman noktasından kopyalanır (yalnızca hangi alanların toplandığı, değerler değil)."""
    name, code = _clean(project, name, code)
    copied = schedule(db, project).get(copy_from, set())
    visit = models.Visit(
        project_id=project.id, name=name, code=code, order_index=max(v.order_index or 0 for v in project.visits) + 1
    )
    db.add(visit)
    db.flush()
    for var_id in copied:
        db.add(models.VisitVariable(visit_id=visit.id, variable_id=var_id))
    return visit


def rename(project: models.Project, visit: models.Visit, name: str, code: str):
    visit.name, visit.code = _clean(project, name, code, visit)


def move(project: models.Project, visit: models.Visit, direction: str):
    """Sırayı değiştirir; başlangıç hep ilk kalır."""
    order = list(project.visits)
    i = order.index(visit)
    j = i - 1 if direction == "up" else i + 1 if direction == "down" else i
    if i >= 1 and 1 <= j < len(order):
        order[i], order[j] = order[j], order[i]
        for n, v in enumerate(order, start=1):
            v.order_index = n


def delete(db: Session, project: models.Project, visit: models.Visit):
    if visit.id == baseline(project).id:
        raise VisitError("İlk zaman noktası (başlangıç) silinemez; adını değiştirebilirsiniz.")
    CV, VV = models.CaseValue, models.VisitVariable
    if db.query(CV.id).filter(CV.visit_id == visit.id, has_entry()).first():
        raise VisitError(f"'{visit.name}' silinemez: bu zaman noktasına veri girilmiş.")
    if db.query(models.VisitLock.id).filter(models.VisitLock.visit_id == visit.id).first():
        raise VisitError(f"'{visit.name}' silinemez: bu zaman noktası kilitlenmiş vakalar var.")
    only_here = {r.variable_id for r in db.query(VV).filter(VV.visit_id == visit.id)}
    kept_ids = [v.id for v in project.visits if v.id != visit.id]
    only_here -= {r.variable_id for r in db.query(VV).filter(VV.visit_id.in_(kept_ids))}
    for var_id in only_here:  # hiçbir yerde toplanmayan değişken kalmasın
        db.add(VV(visit_id=baseline(project).id, variable_id=var_id))
    db.query(VV).filter(VV.visit_id == visit.id).delete()
    db.query(CV).filter(CV.visit_id == visit.id).delete()
    db.delete(visit)


def cells_with_data(db: Session, project: models.Project) -> Set[tuple]:
    """Veri girilmiş (zaman noktası, değişken) çiftleri; bunların işareti kaldırılamaz."""
    CV = models.CaseValue
    ids = [v.id for v in project.visits]
    return {tuple(r) for r in db.query(CV.visit_id, CV.variable_id).filter(CV.visit_id.in_(ids), has_entry()).distinct()}


def update_schedule(db: Session, project: models.Project, shown: Set[tuple], wanted: Set[tuple]):
    """shown: ekranda gösterilen çiftler; dışındakilere dokunulmaz (o sırada eklenen değişken silinmesin)."""
    variables = {v.id: v for sec in project.sections for v in sec.variables}
    visit_ids = {v.id for v in project.visits}
    shown = {(a, b) for a, b in shown if a in visit_ids and b in variables}
    current = {(vid, var_id) for vid, ids in schedule(db, project).items() for var_id in ids}
    protected = cells_with_data(db, project) & current
    target = (current - shown) | (wanted & shown) | protected
    orphans = sorted(variables[i].label for i in set(variables) - {var_id for _, var_id in target})
    if orphans:
        raise VisitError("Her değişken en az bir zaman noktasında işaretli olmalı. İşaretsiz kalan: " + ", ".join(orphans))
    VV = models.VisitVariable
    for vid, var_id in current - target:
        db.query(VV).filter(VV.visit_id == vid, VV.variable_id == var_id).delete()
    for vid, var_id in target - current:
        db.add(VV(visit_id=vid, variable_id=var_id))


def fully_locked_case_ids(db: Session, visits: List[models.Visit]):
    """Verilen zaman noktalarının hepsi kilitli olan vakalar (SQL alt sorgusu)."""
    VL = models.VisitLock
    return (
        db.query(VL.case_id).filter(VL.visit_id.in_([v.id for v in visits]))
        .group_by(VL.case_id).having(func.count(VL.id) == len(visits))
    )
