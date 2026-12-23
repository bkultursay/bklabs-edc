"""Örnek çalışmaları demo_data/ klasöründeki dosyalardan kurar. İçeriği değiştirmek için o dosyaları düzenlemek yeterlidir.

- calisma.json + vakalar.csv: 20 vakalık örnek çalışma (turlar bunu kullanır), denetim iziyle birlikte kurulur.
- sagkalim.json + sagkalim.csv: 200 vakalık takip çalışması (analiz sayfası için), denetim izi olmadan toplu yazılır.
"""
import csv
import json
import os
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

import auth
import case_service
import models
from web import RESOURCE_DIR

SOURCE_DIR = os.path.join(RESOURCE_DIR, "demo_data")
MISSING = "YOK"

# Rol anahtarı -> demo veritabanındaki kullanıcı adı
ROLE_USERS = {"arastirmaci": "demo-arastirmaci", "koordinator": "demo-koordinator", "admin": "demo-admin"}


def load_definition(name: str = "calisma.json") -> dict:
    with open(os.path.join(SOURCE_DIR, name), encoding="utf-8") as fh:
        return json.load(fh)


def load_cases(name: str = "vakalar.csv") -> list:
    with open(os.path.join(SOURCE_DIR, name), encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def build(db: Session):
    spec, rows = load_definition(), load_cases()
    now = datetime.utcnow()

    sites = {name: models.Site(name=name) for name in spec["sites"]}
    db.add_all(sites.values())
    db.flush()
    first, second = list(sites.values())[:2]

    def user(username, full_name, role="researcher", master=False, site=None):
        u = models.User(
            username=username, email=f"{username}@ornek.invalid", full_name=full_name, role=role, is_master=master,
            password_hash=auth.DUMMY_HASH, site_id=site.id if site else None, center=site.name if site else None,
        )
        db.add(u)
        return u

    user(ROLE_USERS["admin"], "Demo Admin", "admin", master=True)
    coordinator = user(ROLE_USERS["koordinator"], "Demo Koordinatör", "admin")
    entry = {
        first.name: user(ROLE_USERS["arastirmaci"], "Demo Araştırmacı", site=first),
        second.name: user("demo-arastirmaci-b", f"{second.name} Araştırmacısı", site=second),
    }
    db.flush()

    team = (coordinator, *entry.values())
    citation = "\n\n" + spec["citation"]["text"]
    project, visits, variables = _add_study(db, spec, now - timedelta(days=60), team, extra_summary=citation)

    baseline = spec["visits"][0]["code"]
    for n, row in enumerate(rows):
        who = entry[row["merkez"]]
        when = now - timedelta(days=50 - 2 * n, hours=n % 7)
        first_log = _last_log_id(db)
        case = case_service.create_case(db, who, project.id, row["vaka"])
        case.created_at = when
        fixes = [c for c in spec["corrections"] if c["case"] == row["vaka"]]
        for code, visit in visits.items():
            prefix = "" if code == baseline else f"{code}_"
            raw = {var.id: row[prefix + name].strip() for name, (var, where) in variables.items() if code in where}
            missing = {i for i, value in raw.items() if value == MISSING}
            result = case_service.save_values(
                db, who, case, visit, [var for var, where in variables.values() if code in where],
                raw_values=raw, range_confirmed=set(raw), missing=missing,
            )
            if result.errors:
                raise ValueError(f"demo_data/vakalar.csv, {row['vaka']}, {visit.name}: {result.errors}")
            for fix in fixes:
                if fix["visit"] == code:
                    _add_correction(db, project, case, visit, variables[fix["variable"]][0], fix, who, coordinator)
            if code in row["durum"].split("+"):
                db.add(models.VisitLock(case_id=case.id, visit_id=visit.id, locked_by=coordinator.id, locked_at=when))
                case_service.audit.record(db, coordinator, project.id, "case_locked", case=case, visit=visit)
        db.flush()
        db.query(models.AuditLog).filter(models.AuditLog.id > first_log).update({"created_at": when})
        # Düzeltmeler ilk girişten bir gün sonra yapılmış görünsün
        db.query(models.AuditLog).filter(
            models.AuditLog.id > first_log, models.AuditLog.event.in_(("value_changed", "case_unlocked"))
        ).update({"created_at": when + timedelta(days=1)})

    for note in spec["updates"]:
        db.add(models.ProtocolNote(project_id=project.id, text=note["text"], author_id=coordinator.id,
                                   author_name=coordinator.full_name, created_at=now - timedelta(days=note["days_ago"])))

    # Admin ile koordinatörün gördüğü liste farklı olsun diye koordinatöre verilmemiş boş bir çalışma
    other = models.Project(title="Demo: Boş Çalışma", created_at=now - timedelta(days=90))
    db.add(other)
    db.flush()
    db.add(models.Visit(project_id=other.id, name="Başlangıç", code="baslangic", order_index=1))
    db.flush()
    _build_follow_up_study(db, now, team, entry, coordinator)
    db.commit()


def _add_correction(db: Session, project, case, visit, var, fix: dict, who, coordinator):
    """Denetim izinde görünsün diye bir değeri "önce yanlış girilmiş, sonra düzeltilmiş" yapar; son değer aynı kalır."""
    db.flush()
    log = db.query(models.AuditLog).filter_by(case_id=case.id, visit_id=visit.id, variable_id=var.id, event="value_set").one()
    final, log.new_value = log.new_value, fix["first"]
    if fix.get("after_unlock"):
        for event in ("case_locked", "case_unlocked"):
            case_service.audit.record(db, coordinator, project.id, event, case=case, visit=visit)
        db.flush()
    case_service.audit.record(db, who, project.id, "value_changed", case=case, visit=visit, var=var, old=fix["first"], new=final)


def _add_study(db: Session, spec: dict, created_at: datetime, team, extra_summary: str = ""):
    """Tanım dosyasındaki çalışmayı, zaman noktalarını, bölümleri ve değişkenleri ekler."""
    project = models.Project(
        title=spec["title"], created_at=created_at,
        protocol_summary=spec["protocol"]["summary"] + extra_summary,
        protocol_inclusion=spec["protocol"]["inclusion"], protocol_exclusion=spec["protocol"]["exclusion"],
    )
    db.add(project)
    db.flush()
    for u in team:
        db.add(models.ProjectMember(project_id=project.id, user_id=u.id))
    visits = {}
    for i, v in enumerate(spec["visits"], start=1):
        visits[v["code"]] = models.Visit(project_id=project.id, name=v["name"], code=v["code"], order_index=i)
        db.add(visits[v["code"]])
        db.flush()

    variables = {}
    for i, sec in enumerate(spec["sections"], start=1):
        section = models.Section(project_id=project.id, title=sec["title"], order_index=i)
        db.add(section)
        db.flush()
        for j, v in enumerate(sec["variables"], start=1):
            choices = None
            if v["type"] == "single_choice":
                codes = v.get("codes") or range(len(v["options"]))
                choices = json.dumps({
                    "options": [{"code": c, "label": label} for c, label in zip(codes, v["options"])],
                }, ensure_ascii=False)
            var = models.Variable(
                section_id=section.id, var_name=v["name"], label=v["label"], unit=v.get("unit"), var_type=v["type"],
                min_val=v.get("min"), max_val=v.get("max"), choices_json=choices, order_index=j,
            )
            db.add(var)
            db.flush()
            for code in v["visits"]:
                db.add(models.VisitVariable(visit_id=visits[code].id, variable_id=var.id))
            variables[v["name"]] = (var, v["visits"])
    return project, visits, variables


def _build_follow_up_study(db: Session, now: datetime, team, entry: dict, coordinator: models.User):
    spec = load_definition("sagkalim.json")
    project, visits, variables = _add_study(db, spec, now - timedelta(days=75), team)
    baseline = spec["visits"][0]["code"]
    cells = [(code, visit, name, var) for code, visit in visits.items()
             for name, (var, where) in variables.items() if code in where]
    rows = load_cases("sagkalim.csv")
    cases = []
    for row in rows:
        who = entry[row["merkez"]]
        cases.append(models.Case(project_id=project.id, case_code=row["vaka"], created_by=who.id, site_id=who.site_id,
                                 center=row["merkez"], created_at=now - timedelta(days=70)))
    db.add_all(cases)
    db.flush()
    values, locks = [], []
    for case, row in zip(cases, rows):
        for code, visit, name, var in cells:
            value = row[name if code == baseline else f"{code}_{name}"].strip()
            if value:
                missing = value == MISSING
                values.append({"case_id": case.id, "visit_id": visit.id, "variable_id": var.id,
                               "value": None if missing else value, "is_missing": missing})
        locks += [{"case_id": case.id, "visit_id": visits[code].id, "locked_by": coordinator.id}
                  for code in row["durum"].split("+") if code]
    db.bulk_insert_mappings(models.CaseValue, values)
    db.bulk_insert_mappings(models.VisitLock, locks)


def _last_log_id(db: Session) -> int:
    row = db.query(models.AuditLog.id).order_by(models.AuditLog.id.desc()).first()
    return row[0] if row else 0
