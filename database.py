import os
import sys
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
        ("cases", "center", "VARCHAR"),
        ("sections", "is_archived", "BOOLEAN NOT NULL DEFAULT 0"),
        ("variables", "is_archived", "BOOLEAN NOT NULL DEFAULT 0"),
    ]
    with engine.begin() as conn:
        for table, column, ddl in new_columns:
            existing = [row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")]
            if column not in existing:
                conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

        # Eski sürümde silinmiş değişkenlerden kalan sahipsiz değerleri ayrı tabloya al,
        # yoksa aynı ID'yi alan yeni bir değişkene yapışabilirler.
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


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        