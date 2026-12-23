from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, UniqueConstraint, LargeBinary
from sqlalchemy.orm import relationship, deferred
from database import Base


# 0. MERKEZLER (SITES) TABLOSU
class Site(Base):
    __tablename__ = "sites"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    users = relationship("User", back_populates="site")
    cases = relationship("Case", back_populates="site")


# 1. KULLANICILAR TABLOSU
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    full_name = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    role = Column(String, default="researcher")  # 'admin' (super_admin) veya 'researcher' (data_entry)
    center = Column(String, nullable=True)       # Eski metin alanı (geçiş uyumluluğu için)
    site_id = Column(Integer, ForeignKey("sites.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    # Hesap durumu: pasif kullanıcı giriş yapamaz ve açık oturumları kapanır.
    is_active = Column(Boolean, default=True, nullable=False, server_default="1")
    # Master admin: pasife alınamaz; ileride koordinatör hesaplarını yalnızca o yönetir.
    is_master = Column(Boolean, default=False, nullable=False, server_default="0")
    # Oturum çerezine yazılır; şifre değişince / pasife alınınca / "tüm cihazlardan çıkış"ta artar,
    # böylece eski çerezler sunucu tarafında geçersiz olur.
    session_version = Column(Integer, default=0, nullable=False, server_default="0")

    site = relationship("Site", back_populates="users")
    memberships = relationship("ProjectMember", back_populates="user")


# 1.5. TEK KULLANIMLIK DAVET BAĞLANTILARI
class InviteToken(Base):
    __tablename__ = "invite_tokens"

    id = Column(Integer, primary_key=True, index=True)
    token = Column(String, unique=True, index=True, nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    site_id = Column(Integer, ForeignKey("sites.id"), nullable=False)
    email = Column(String, nullable=True)  # Opsiyonel bilgi notu
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    # Davetle kayıt olacak kişinin rolü: "researcher" (varsayılan) veya "admin" (koordinatör)
    role = Column(String, default="researcher", nullable=False, server_default="researcher")
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    used_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project")
    site = relationship("Site")


# 1.6. TEK KULLANIMLIK ŞİFRE SIFIRLAMA BAĞLANTILARI (admin üretir)
class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    token = Column(String, unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id])


# 2. PROJELER (ÇALIŞMALAR) TABLOSU
class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    is_longitudinal = Column(Boolean, default=False)  # artık kullanılmıyor: birden çok zaman noktası varsa çalışma zaten tekrarlı ölçümdür
    allow_peer_view = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Protokol & kriterler (eskiden static/protocols altındaki JSON/görsel dosyalarıydı)
    protocol_summary = Column(Text, nullable=True)
    protocol_inclusion = Column(Text, nullable=True)
    protocol_exclusion = Column(Text, nullable=True)

    members = relationship("ProjectMember", back_populates="project", cascade="all, delete-orphan")
    visits = relationship(
        "Visit", back_populates="project", cascade="all, delete-orphan", order_by="(Visit.order_index, Visit.id)"
    )
    sections = relationship(
        "Section", back_populates="project", cascade="all, delete-orphan", order_by="Section.order_index",
        primaryjoin="and_(Project.id == Section.project_id, Section.is_archived == False)",
    )
    cases = relationship("Case", back_populates="project", cascade="all, delete-orphan")


# 3. PROJE ÜYELERİ (YETKİLENDİRME) TABLOSU
class ProjectMember(Base):
    __tablename__ = "project_members"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    # Araştırmacıya analiz izni (yalnızca master admin verir); koordinatörün izni rolünden gelir
    can_analyze = Column(Boolean, default=False, nullable=False, server_default="0")

    project = relationship("Project", back_populates="members")
    user = relationship("User", back_populates="memberships")

    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_user"),)


# 4. ZAMAN NOKTALARI (ZİYARETLER). Sıradaki ilk zaman noktası "başlangıç"tır (kurallar: visit_service.py)
class Visit(Base):
    __tablename__ = "visits"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    name = Column(String, nullable=False)
    code = Column(String, nullable=True)  # dışa aktarmada sütun eki: crea_ay3
    order_index = Column(Integer, default=1)

    project = relationship("Project", back_populates="visits")


# 4.1 Hangi değişken hangi zaman noktasında toplanıyor (işaretleme tablosu)
class VisitVariable(Base):
    __tablename__ = "visit_variables"

    id = Column(Integer, primary_key=True, index=True)
    visit_id = Column(Integer, ForeignKey("visits.id"), nullable=False)
    variable_id = Column(Integer, ForeignKey("variables.id"), nullable=False, index=True)

    __table_args__ = (UniqueConstraint("visit_id", "variable_id", name="uq_visit_variable"),)


# 4.2 Ziyaret bazında kilit: satır varsa o vakanın o zaman noktası kilitlidir
class VisitLock(Base):
    __tablename__ = "visit_locks"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    visit_id = Column(Integer, ForeignKey("visits.id"), nullable=False, index=True)
    locked_by = Column(Integer, nullable=True)
    locked_at = Column(DateTime, default=datetime.utcnow)

    case = relationship("Case", back_populates="locks")

    __table_args__ = (UniqueConstraint("case_id", "visit_id", name="uq_case_visit_lock"),)


# 5. BÖLÜMLER / SEKMELER
class Section(Base):
    __tablename__ = "sections"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    title = Column(String, nullable=False)
    order_index = Column(Integer, default=1)
    is_archived = Column(Boolean, default=False, nullable=False, server_default="0")

    project = relationship("Project", back_populates="sections")
    variables = relationship(
        "Variable", back_populates="section", cascade="all, delete-orphan", order_by="Variable.order_index",
        primaryjoin="and_(Section.id == Variable.section_id, Variable.is_archived == False)",
    )


# 6. DEĞİŞKENLER (FORM ALANLARI) TABLOSU
class Variable(Base):
    __tablename__ = "variables"

    id = Column(Integer, primary_key=True, index=True)
    section_id = Column(Integer, ForeignKey("sections.id"), nullable=False)
    var_name = Column(String, nullable=False)
    label = Column(String, nullable=False)
    unit = Column(String, nullable=True)
    var_type = Column(String, nullable=False)
    choices_json = Column(Text, nullable=True)
    min_val = Column(Float, nullable=True)
    max_val = Column(Float, nullable=True)
    formula = Column(Text, nullable=True)
    branching_logic = Column(Text, nullable=True)
    order_index = Column(Integer, default=1)
    is_archived = Column(Boolean, default=False, nullable=False, server_default="0")

    section = relationship("Section", back_populates="variables")


# 7. VAKALAR (HASTALAR) TABLOSU
class Case(Base):
    __tablename__ = "cases"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    case_code = Column(String, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    center = Column(String, nullable=True)  # Eski metin alanı (geçiş uyumluluğu için)
    site_id = Column(Integer, ForeignKey("sites.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project", back_populates="cases")
    creator = relationship("User")
    site = relationship("Site", back_populates="cases")
    values = relationship("CaseValue", back_populates="case", cascade="all, delete-orphan")
    locks = relationship("VisitLock", back_populates="case", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("project_id", "case_code", name="uq_project_case_code"),)


# 8. VAKA DEĞERLERİ (GİRİLEN VERİLER) TABLOSU
class CaseValue(Base):
    __tablename__ = "case_values"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    visit_id = Column(Integer, ForeignKey("visits.id"), nullable=False)
    variable_id = Column(Integer, ForeignKey("variables.id"), nullable=False)
    value = Column(Text, nullable=True)
    is_missing = Column(Boolean, default=False, nullable=False, server_default="0")  # "Veri yok" denildi (value boştur)
    is_outlier_confirmed = Column(Boolean, default=False)

    case = relationship("Case", back_populates="values")
    variable = relationship("Variable")

    __table_args__ = (UniqueConstraint("case_id", "visit_id", "variable_id", name="uq_case_visit_var"),)
    

# 9. DENETİM İZİ (AUDIT TRAIL) - yalnızca eklenir, arayüzde değiştirme/silme yolu yoktur.
# Bilerek yabancı anahtar (ForeignKey) kullanılmaz: kullanıcı, vaka veya değişken sonradan silinse bile
# kayıt okunabilir kalsın diye ad/kod kopyaları da satırın içinde saklanır.
class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)  # UTC
    project_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=True)
    user_name = Column(String, nullable=True)       # o andaki ad soyad
    user_username = Column(String, nullable=True)   # o andaki kullanıcı adı
    site_name = Column(String, nullable=True)       # kullanıcının o andaki merkezi
    case_id = Column(Integer, nullable=True)
    case_code = Column(String, nullable=True, index=True)
    variable_id = Column(Integer, nullable=True)
    variable_code = Column(String, nullable=True)
    variable_label = Column(String, nullable=True)
    visit_id = Column(Integer, nullable=True)       # eski kayıtlarda boştur; o zaman ada bakılır
    visit_name = Column(String, nullable=True)      # o andaki zaman noktası adı
    event = Column(String, nullable=False, index=True)
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    detail = Column(String, nullable=True)


# 10. PROTOKOL GÜNCELLEMELERİ VE DOSYALARI
class ProtocolNote(Base):
    """Tarihli protokol güncellemesi ("Peak VO2 3. ayda da istenecek"). Özet sayfasında duyurulur."""
    __tablename__ = "protocol_notes"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    text = Column(Text, nullable=False)
    author_id = Column(Integer, nullable=True)
    author_name = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ProtocolNoteRead(Base):
    """Kişinin "Okudum" dediği son güncelleme; yalnızca duyuruyu o kişiden kaldırmak içindir, kimseye gösterilmez."""
    __tablename__ = "protocol_note_reads"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_note_read"),)

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    note_id = Column(Integer, nullable=False)


class ProtocolFile(Base):
    __tablename__ = "protocol_files"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    content_type = Column(String, nullable=False)
    data = deferred(Column(LargeBinary, nullable=False))  # yalnızca dosya açılırken yüklenir
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
