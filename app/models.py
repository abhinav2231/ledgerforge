from sqlalchemy import Column, Date, Float, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class Department(Base):
    __tablename__ = "departments"

    department_id = Column(String, primary_key=True, index=True)
    department_name = Column(String, nullable=False, unique=True)
    cost_center = Column(String, nullable=True)
    description = Column(Text, nullable=True)

    employees = relationship("Employee", back_populates="department")
    roles = relationship("Role", back_populates="department")


class Role(Base):
    __tablename__ = "roles"

    role_id = Column(String, primary_key=True, index=True)
    department_id = Column(
        String, ForeignKey("departments.department_id"), nullable=False, index=True
    )
    role_title = Column(String, nullable=False)
    level = Column(Integer, nullable=True)
    grade = Column(String, nullable=True)
    band_min_annual = Column(Numeric(12, 2), nullable=True)
    band_mid_annual = Column(Numeric(12, 2), nullable=True)
    band_max_annual = Column(Numeric(12, 2), nullable=True)
    overtime_eligible = Column(String, nullable=True)
    band_year = Column(Integer, nullable=True)

    department = relationship("Department", back_populates="roles")
    employees = relationship("Employee", back_populates="role")


class Employee(Base):
    __tablename__ = "employees"

    employee_id = Column(String, primary_key=True, index=True)
    first_name = Column(String, nullable=False)
    last_name = Column(String, nullable=False)
    full_name = Column(String, nullable=False, index=True)
    work_email = Column(String, nullable=False, unique=True, index=True)
    gender = Column(String, nullable=True)
    date_of_birth = Column(Date, nullable=True)
    hire_date = Column(Date, nullable=False, index=True)
    exit_date = Column(Date, nullable=True, index=True)
    employment_status = Column(String, nullable=False, default="Active", index=True)
    employment_type = Column(String, nullable=False, default="Full-Time")

    department_id = Column(
        String, ForeignKey("departments.department_id"), nullable=False, index=True
    )
    role_id = Column(String, ForeignKey("roles.role_id"), nullable=False, index=True)
    manager_id = Column(
        String, ForeignKey("employees.employee_id"), nullable=True, index=True
    )

    work_location = Column(String, nullable=True)
    work_mode = Column(String, nullable=True)
    highest_education = Column(String, nullable=True)
    prior_experience_years = Column(Float, nullable=True)
    career_gap_months = Column(Integer, nullable=True, default=0)
    commute_distance_km = Column(Float, nullable=True)
    pf_applicable = Column(String, nullable=True, default="Y")
    esi_applicable = Column(String, nullable=True, default="N")
    notice_period_days = Column(Integer, nullable=True, default=30)
    resignation_date = Column(Date, nullable=True)
    exit_type = Column(String, nullable=True)
    exit_reason = Column(Text, nullable=True)
    created_at = Column(String, nullable=True)

    department = relationship("Department", back_populates="employees")
    role = relationship("Role", back_populates="employees")
    manager = relationship("Employee", remote_side=[employee_id], backref="direct_reports")
    assignments = relationship(
        "EmployeeAssignment",
        foreign_keys="EmployeeAssignment.employee_id",
        back_populates="employee",
    )
    salary_structures = relationship("SalaryStructure", back_populates="employee")


class EmployeeAssignment(Base):
    __tablename__ = "employee_assignments"

    assignment_id = Column(String, primary_key=True, index=True)
    employee_id = Column(
        String, ForeignKey("employees.employee_id"), nullable=False, index=True
    )
    department_id = Column(
        String, ForeignKey("departments.department_id"), nullable=False, index=True
    )
    role_id = Column(String, ForeignKey("roles.role_id"), nullable=False, index=True)
    manager_id = Column(
        String, ForeignKey("employees.employee_id"), nullable=True, index=True
    )
    effective_from = Column(Date, nullable=False, index=True)
    effective_to = Column(Date, nullable=True, index=True)
    job_level = Column(Integer, nullable=True)
    change_reason = Column(String, nullable=True)

    employee = relationship(
        "Employee", foreign_keys=[employee_id], back_populates="assignments"
    )
    department = relationship("Department")
    role = relationship("Role")
    manager = relationship("Employee", foreign_keys=[manager_id])


class SalaryStructure(Base):
    __tablename__ = "salary_structures"

    salary_id = Column(String, primary_key=True, index=True)
    employee_id = Column(
        String, ForeignKey("employees.employee_id"), nullable=False, index=True
    )
    effective_from = Column(Date, nullable=False, index=True)
    effective_to = Column(Date, nullable=True, index=True)
    annual_ctc = Column(Float, nullable=False)
    basic_monthly = Column(Float, nullable=True, default=0.0)
    hra_monthly = Column(Float, nullable=True, default=0.0)
    da_monthly = Column(Float, nullable=True, default=0.0)
    special_allowance_monthly = Column(Float, nullable=True, default=0.0)
    lta_monthly = Column(Float, nullable=True, default=0.0)
    pf_employer_monthly = Column(Float, nullable=True, default=0.0)
    esi_employer_monthly = Column(Float, nullable=True, default=0.0)
    gratuity_monthly = Column(Float, nullable=True, default=0.0)
    revision_reason = Column(String, nullable=True)

    employee = relationship("Employee", back_populates="salary_structures")
