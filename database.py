import os
import sys
from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_PATH = os.path.join(BASE_DIR, "edc.db")
SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def run_migrations():
    """Mevcut veritabanına yeni sütunları ekler. Tekrar tekrar çalıştırılabilir, veri silmez."""
    new_columns = [
        ("users", "center", "VARCHAR"),
        ("users", "phone", "VARCHAR"),
        ("users", "site_id", "INTEGER"),
        ("cases", "center", "VARCHAR"),
        ("cases", "site_id", "INTEGER"),
        ("sections", "is_archived", "BOOLEAN NOT NULL DEFAULT 0"),
        ("variables", "is_archived", "BOOLEAN NOT NULL DEFAULT 0"),
        ("projects", "protocol_summary", "TEXT"),
        ("projects", "protocol_inclusion", "TEXT"),
        ("projects", "protocol_exclusion", "TEXT"),
        ("users", "is_active", "BOOLEAN NOT NULL DEFAULT 1"),
        ("users", "is_master", "BOOLEAN NOT NULL DEFAULT 0"),
        ("users", "session_version", "INTEGER NOT NULL DEFAULT 0"),
        ("invite_tokens", "role", "VARCHAR NOT NULL DEFAULT 'researcher'"),
        ("case_values", "is_missing", "BOOLEAN NOT NULL DEFAULT 0"),
        ("audit_log", "visit_name", "VARCHAR"),
        ("audit_log", "visit_id", "INTEGER"),
        ("project_members", "can_analyze", "BOOLEAN NOT NULL DEFAULT 0"),
    ]
    with engine.begin() as conn:
        for table, column, ddl in new_columns:
            existing = [row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")]
            if column not in existing:
                conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

        _migrate_visits(conn)
        _migrate_protocol_image(conn)

        # Yerleşik "admin" hesabı master admindir
        conn.exec_driver_sql("UPDATE users SET is_master = 1 WHERE username = 'admin'")

        # Eski center metinlerini sites tablosuna taşı ve site_id ile eşleştir
        conn.exec_driver_sql(
            "CREATE TABLE IF NOT EXISTS sites "
            "(id INTEGER PRIMARY KEY AUTOINCREMENT, name VARCHAR UNIQUE NOT NULL, created_at DATETIME)"
        )
        old_centers = set()
        for tbl in ("users", "cases"):
            rows = conn.exec_driver_sql(
                f"SELECT DISTINCT center FROM {tbl} WHERE center IS NOT NULL AND TRIM(center) != ''"
            ).fetchall()
            for r in rows:
                old_centers.add(" ".join(r[0].split()))

        for cname in old_centers:
            conn.exec_driver_sql(
                "INSERT OR IGNORE INTO sites (name, created_at) VALUES (?, CURRENT_TIMESTAMP)", (cname,)
            )
            site_row = conn.exec_driver_sql("SELECT id FROM sites WHERE name = ?", (cname,)).fetchone()
            if site_row:
                sid = site_row[0]
                conn.exec_driver_sql(
                    "UPDATE users SET site_id = ? WHERE TRIM(center) = ? AND site_id IS NULL", (sid, cname)
                )
                conn.exec_driver_sql(
                    "UPDATE cases SET site_id = ? WHERE TRIM(center) = ? AND site_id IS NULL", (sid, cname)
                )

        # Eski sürümde silinmiş değişkenlerden kalan sahipsiz değerleri ayrı tabloya al
        orphan = "variable_id NOT IN (SELECT id FROM variables)"
        conn.exec_driver_sql(
            "CREATE TABLE IF NOT EXISTS orphan_case_values "
            "(case_id INTEGER, visit_id INTEGER, variable_id INTEGER, value TEXT)"
        )
        conn.exec_driver_sql(
            "INSERT INTO orphan_case_values SELECT case_id, visit_id, variable_id, value "
            f"FROM case_values WHERE {orphan}"
        )
        conn.exec_driver_sql(f"DELETE FROM case_values WHERE {orphan}")


def _migrate_protocol_image(conn):
    """Eskiden çalışma başına tek akış şeması vardı; artık protokol dosyalarından biridir."""
    if "protocol_image" not in [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(projects)")]:
        return
    conn.exec_driver_sql(
        "INSERT INTO protocol_files (project_id, name, content_type, data, created_at) "
        "SELECT id, 'akis-semasi.' || REPLACE(SUBSTR(protocol_image_type, 7), 'jpeg', 'jpg'), protocol_image_type, "
        "protocol_image, CURRENT_TIMESTAMP FROM projects WHERE protocol_image IS NOT NULL AND protocol_image_type IS NOT NULL"
    )
    conn.exec_driver_sql("UPDATE projects SET protocol_image = NULL, protocol_image_type = NULL")


def _migrate_visits(conn):
    """Tekrarlı ölçüm öncesi veritabanını taşır (bir kez): her çalışmanın tek formu "Başlangıç" olur,
    tüm değişkenler ona bağlanır ve vaka kilitleri başlangıç kilidine dönüşür."""
    if "code" in [r[1] for r in conn.exec_driver_sql("PRAGMA table_info(visits)")]:
        return
    conn.exec_driver_sql("ALTER TABLE visits ADD COLUMN code VARCHAR")
    conn.exec_driver_sql(
        "INSERT INTO visits (project_id, name, order_index) "
        "SELECT id, 'Başlangıç', 1 FROM projects WHERE id NOT IN (SELECT project_id FROM visits)"
    )
    # Eski arayüz ikinci bir ziyaret oluşturamıyordu; yine de varsa kodları birbirinden ayrı olsun
    conn.exec_driver_sql("UPDATE visits SET code = 'z' || id")
    first = "id IN (SELECT MIN(id) FROM visits GROUP BY project_id)"
    conn.exec_driver_sql(f"UPDATE visits SET code = 'baslangic' WHERE {first}")
    conn.exec_driver_sql(f"UPDATE visits SET name = 'Başlangıç' WHERE name = 'Ana Form' AND {first}")
    conn.exec_driver_sql(
        "INSERT INTO visit_variables (visit_id, variable_id) "
        "SELECT v.id, va.id FROM variables va JOIN sections s ON s.id = va.section_id "
        "JOIN visits v ON v.project_id = s.project_id WHERE v.code = 'baslangic'"
    )
    if "is_locked" in [r[1] for r in conn.exec_driver_sql("PRAGMA table_info(cases)")]:
        conn.exec_driver_sql(
            "INSERT INTO visit_locks (case_id, visit_id, locked_at) SELECT c.id, v.id, CURRENT_TIMESTAMP "
            "FROM cases c JOIN visits v ON v.project_id = c.project_id WHERE c.is_locked = 1 AND v.code = 'baslangic'"
        )


def get_db(request: Request):
    """İsteğin veritabanı oturumu: demo alanındaysa o alanın kopyası, değilse asıl veritabanı (bkz. demo_middleware)."""
    db = getattr(request.state, "demo_session_factory", SessionLocal)()
    try:
        yield db
    finally:
        db.close()
        