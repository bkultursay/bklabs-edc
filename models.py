from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from database import Base

# 1. KULLANICILAR TABLOSU (email alanı eklendi)
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    full_name = Column(String, nullable=False)
    role = Column(String, default="researcher")  # 'admin' veya 'researcher'
    center = Column(String, nullable=True)  # Kullanıcının bağlı olduğu merkez (admin atar)
    created_at = Column(DateTime, default=datetime.utcnow)

    memberships = relationship("ProjectMember", back_populates="user")


# 2. PROJELER (ÇALIŞMALAR) TABLOSU
class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    is_longitudinal = Column(Boolean, default=False)
    # True ise admin onayıyla farklı merkezler de birbirinin vakalarını görebilir
    allow_peer_view = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    members = relationship("ProjectMember", back_populates="project", cascade="all, delete-orphan")
    visits = relationship("Visit", back_populates="project", cascade="all, delete-orphan")
    # Yalnızca arşivlenmemiş bölümler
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

    project = relationship("Project", back_populates="members")
    user = relationship("User", back_populates="memberships")

    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_user"),)


# 4. ZİYARETLER / ZAMAN NOKTALARI (LONGITUDINAL ALTYAPI)
class Visit(Base):
    __tablename__ = "visits"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    name = Column(String, nullable=False)
    order_index = Column(Integer, default=1)

    project = relationship("Project", back_populates="visits")


# 5. BÖLÜMLER / SEKMELER
class Section(Base):
    __tablename__ = "sections"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    title = Column(String, nullable=False)
    order_index = Column(Integer, default=1)
    is_archived = Column(Boolean, default=False, nullable=False, server_default="0")

    project = relationship("Project", back_populates="sections")
    # Yalnızca arşivlenmemiş değişkenler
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
    var_type = Column(String, nullable=False)       # numeric, single_choice, multi_choice, date, calculated, text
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
    center = Column(String, nullable=True)  # Vakanın ait olduğu merkez
    is_locked = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project", back_populates="cases")
    creator = relationship("User")
    values = relationship("CaseValue", back_populates="case", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("project_id", "case_code", name="uq_project_case_code"),)


# 8. VAKA DEĞERLERİ (GİRİLEN VERİLER) TABLOSU
class CaseValue(Base):
    __tablename__ = "case_values"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    visit_id = Column(Integer, ForeignKey("visits.id"), nullable=False)
    variable_id = Column(Integer, ForeignKey("variables.id"), nullable=False)
    value = Column(Text, nullable=True)
    is_outlier_confirmed = Column(Boolean, default=False)

    case = relationship("Case", back_populates="values")
    variable = relationship("Variable")

    __table_args__ = (UniqueConstraint("case_id", "visit_id", "variable_id", name="uq_case_visit_var"),)
    