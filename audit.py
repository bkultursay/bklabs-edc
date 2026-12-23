"""Denetim izi (audit trail): kim, ne zaman, hangi vakada hangi alanı eski -> yeni değerle değiştirdi.

Kayıtlar çağıranın işlemiyle (aynı db.commit) yazılır; böylece veri değişikliği ile günlük satırı
ya birlikte kaydolur ya da birlikte kaybolur. Bu modülde güncelleme veya silme işlevi bilerek yoktur.
"""
import json
from datetime import timezone, timedelta
from typing import Optional

import models

TR_TZ = timezone(timedelta(hours=3))  # Türkiye 2016'dan beri yaz saati uygulamıyor (UTC+3)

EVENTS = {
    "case_created": "Vaka oluşturuldu",
    "value_set": "Değer girildi",
    "value_changed": "Değer değiştirildi",
    "value_cleared": "Değer silindi",
    "value_missing": "Veri yok işaretlendi",
    "case_locked": "Kilitlendi",
    "case_unlocked": "Kilit açıldı",
    "variable_archived": "Soru arşivlendi",
    "variable_deleted": "Soru silindi",
    "variable_restored": "Soru geri yüklendi",
    "section_archived": "Bölüm arşivlendi",
    "section_deleted": "Bölüm silindi",
    "analysis_granted": "Analiz izni verildi",
    "analysis_revoked": "Analiz izni kaldırıldı",
    "member_added": "Üye eklendi",
    "member_removed": "Üye çıkarıldı",
    "protocol_edited": "Protokol metni değiştirildi",
    "protocol_note_added": "Protokol güncellemesi eklendi",
    "protocol_note_deleted": "Protokol güncellemesi silindi",
    "protocol_file_added": "Protokol dosyası eklendi",
    "protocol_file_deleted": "Protokol dosyası kaldırıldı",
}

# Etik incelemede bakılanlar: var olan bilgiyi değiştiren işlemler (ilk veri girişi burada yoktur)
CHANGES = (
    "value_changed", "value_cleared", "value_missing", "case_unlocked",
    "variable_archived", "variable_deleted", "variable_restored", "section_archived", "section_deleted",
)
VALUE_EVENTS = ("value_set", "value_changed", "value_cleared", "value_missing")


def format_value(var: Optional[models.Variable], value) -> Optional[str]:
    """Günlükte okunabilir değer: Tek Seçim'de 'kod = etiket'. Boş değer None döner."""
    if value is None or value == "":
        return None
    value = str(value)
    if var is not None and var.var_type == "single_choice" and var.choices_json:
        try:
            for opt in json.loads(var.choices_json).get("options", []):
                if str(opt.get("code")) == value:
                    return f"{value} = {opt.get('label')}"
        except (ValueError, AttributeError):
            pass
    return value


def record(db, user, project_id, event, *, case=None, visit=None, var=None, old=None, new=None, detail=None):
    """Günlüğe bir satır ekler (commit etmez)."""
    site = getattr(user, "site", None)
    db.add(models.AuditLog(
        project_id=project_id,
        user_id=getattr(user, "id", None),
        user_name=getattr(user, "full_name", None),
        user_username=getattr(user, "username", None),
        site_name=site.name if site is not None else getattr(user, "center", None),
        case_id=case.id if case is not None else None,
        case_code=case.case_code if case is not None else None,
        visit_id=visit.id if visit is not None else None,
        visit_name=visit.name if visit is not None else None,
        variable_id=var.id if var is not None else None,
        variable_code=var.var_name if var is not None else None,
        variable_label=var.label if var is not None else None,
        event=event,
        old_value=format_value(var, old),
        new_value=format_value(var, new),
        detail=detail,
    ))


def to_local(dt):
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc).astimezone(TR_TZ)
