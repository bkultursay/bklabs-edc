"""Vaka oluşturma ve değer kaydetme kuralları (web'den bağımsız).

Form ekranı bu işlevleri kullanır; ileride eklenecek CSV içe aktarma ve tekrarlı ölçüm de buradan geçmelidir ki
doğrulama ve denetim izi her yerde aynı olsun. Buradaki işlevler commit etmez; işlemi çağıran tamamlar.
"""
import json
import math
from dataclasses import dataclass, field
from datetime import date
from typing import Collection, Dict, Iterable, List, Mapping, Optional

from sqlalchemy.orm import Session

import audit
import models


MISSING_LABEL = "Veri yok"


class CaseCodeTaken(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass
class SaveResult:
    submitted: Dict[int, str] = field(default_factory=dict)  # kullanıcının gönderdiği ham değerler (hata ekranı için)
    errors: List[str] = field(default_factory=list)          # doluysa hiçbir değer kaydedilmemiştir


def create_case(db: Session, user: models.User, project_id: int, raw_code: str) -> models.Case:
    code = raw_code.strip().lower().replace(" ", "-")
    if db.query(models.Case).filter(models.Case.project_id == project_id, models.Case.case_code == code).first():
        raise CaseCodeTaken(code)
    case = models.Case(
        project_id=project_id,
        case_code=code,
        created_by=user.id,
        center=user.center,
        site_id=user.site_id,
    )
    db.add(case)
    db.flush()
    audit.record(db, user, project_id, "case_created", case=case)
    return case


def is_out_of_range(var: models.Variable, number: float) -> bool:
    return (var.min_val is not None and number < var.min_val) or (var.max_val is not None and number > var.max_val)


def validate_value(var: models.Variable, value: str, range_confirmed: bool):
    """(kaydedilecek değer, hata) döner; hata yoksa ikinci eleman None'dır."""
    if value == "":
        return "", None

    if var.var_type == "numeric":
        normalized = value.replace(",", ".")
        try:
            number = float(normalized)
        except ValueError:
            return value, f"{var.label}: sayısal bir değer girin."
        if not math.isfinite(number):
            return value, f"{var.label}: sayısal bir değer girin."
        if is_out_of_range(var, number) and not range_confirmed:
            return value, f"{var.label}: değer beklenen aralığın dışında. Kontrol edip onay kutusunu işaretleyin."
        return normalized, None

    if var.var_type == "single_choice":
        options = json.loads(var.choices_json).get("options", []) if var.choices_json else []
        if value not in {str(o["code"]) for o in options}:
            return value, f"{var.label}: geçersiz seçenek."
        return value, None

    if var.var_type == "date":
        try:
            if len(value) != 10:
                raise ValueError
            date.fromisoformat(value)
        except ValueError:
            return value, f"{var.label}: geçerli bir tarih girin."
        return value, None

    return value, None


def save_values(
    db: Session,
    user: models.User,
    case: models.Case,
    visit: models.Visit,
    variables: Iterable[models.Variable],
    raw_values: Mapping[int, Optional[str]],
    range_confirmed: Collection[int] = (),
    missing: Collection[int] = (),
) -> SaveResult:
    """Değişen değerleri doğrular, kaydeder ve denetim izine yazar. Tek bir hata bile varsa hiçbirini kaydetmez.

    raw_values: değişken kimliği -> ham değer (eksik değişken boş sayılır).
    range_confirmed: beklenen aralık dışındaki değeri kullanıcının onayladığı değişkenler.
    missing: "Veri yok" işaretlenen değişkenler (varsa gönderilen değer yok sayılır).
    """
    existing = {cv.variable_id: cv for cv in case.values if cv.visit_id == visit.id}
    result = SaveResult()
    to_save = []

    for var in variables:
        raw = raw_values.get(var.id)
        is_missing = var.id in missing
        value = str(raw).strip() if raw is not None and not is_missing else ""
        result.submitted[var.id] = value

        row = existing.get(var.id)
        old = (row.value or "") if row else ""
        was_missing = bool(row and row.is_missing)
        if value == old and is_missing == was_missing:
            continue
        value, error = validate_value(var, value, var.id in range_confirmed)
        if error:
            result.errors.append(error)
        elif value != old or is_missing != was_missing:
            to_save.append((var, old, was_missing, value, is_missing))

    if result.errors:
        return result

    for var, old, was_missing, value, is_missing in to_save:
        row = existing.get(var.id)
        if row is None:
            row = models.CaseValue(case_id=case.id, visit_id=visit.id, variable_id=var.id)
            db.add(row)
        row.value = value or None
        row.is_missing = is_missing

        if is_missing:
            event = "value_missing"
        elif value == "":
            event = "value_cleared"
        else:
            event = "value_changed" if old or was_missing else "value_set"
        detail = None
        if var.var_type == "numeric" and value != "" and is_out_of_range(var, float(value)):
            detail = "Beklenen aralığın dışında; kullanıcı değeri doğruladı"
        audit.record(
            db, user, case.project_id, event, case=case, visit=visit, var=var,
            old=MISSING_LABEL if was_missing else old, new=MISSING_LABEL if is_missing else value, detail=detail,
        )
    return result
