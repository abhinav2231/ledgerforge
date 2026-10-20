from sqlalchemy import Column, Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship
from app.database import Base


class Department(Base):
    __tablename__ = "departments"

    department_id = Column(String(50), primary_key=True, index=True)
    department_name = Column(String(100), nullable=False)
    cost_center = Column(String(50), nullable=True)
    description = Column(Text, nullable=True)

    roles = relationship("Role", back_populates="department")
    employees = relationship("Employee", back_populates="department")
    assignments = relationship("EmployeeAssignment", back_populates="department")


class Role(Base):
    __tablename__ = "roles"

    role_id = Column(String(50), primary_key=True, index=True)
    department_id = Column(
        String(50), ForeignKey("departments.department_id"), nullable=False, index=True
    )
    role_title = Column(String(150), nullable=False)
    level = Column(Integer, nullable=True)
    grade = Column(String(50), nullable=True)
    band_min_annual = Column(Numeric(12, 2), nullable=True)
    band_mid_annual = Column(Numeric(12, 2), nullable=True)
    band_max_annual = Column(Numeric(12, 2), nullable=True)
    overtime_eligible = Column(String(3), nullable=True)
    band_year = Column(Integer, nullable=True)

    department = relationship("Department", back_populates="roles")
    employees = relationship("Employee", back_populates="role")
    assignments = relationship("EmployeeAssignment", back_populates="role")


class Employee(Base):
    __tablename__ = "employees"

    employee_id = Column(String(50), primary_key=True, index=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    full_name = Column(String(200), nullable=False)
    work_email = Column(String(150), unique=True, index=True, nullable=False)
    gender = Column(String(30), nullable=True)
    date_of_birth = Column(Date, nullable=True)
    hire_date = Column(Date, nullable=False)
    exit_date = Column(Date, nullable=True)
    employment_status = Column(String(50), nullable=False)
    employment_type = Column(String(50), nullable=False)
    department_id = Column(
        String(50), ForeignKey("departments.department_id"), nullable=False, index=True
    )
    role_id = Column(
        String(50), ForeignKey("roles.role_id"), nullable=False, index=True
    )
    manager_id = Column(
        String(50), ForeignKey("employees.employee_id"), nullable=True, index=True
    )
    work_location = Column(String(100), nullable=True)
    work_mode = Column(String(50), nullable=True)
    highest_education = Column(String(150), nullable=True)
    prior_experience_years = Column(Numeric(4, 2), nullable=True)
    career_gap_months = Column(Integer, nullable=True)
    commute_distance_km = Column(Numeric(5, 2), nullable=True)
    pf_applicable = Column(String(3), nullable=True)
    esi_applicable = Column(String(3), nullable=True)
    notice_period_days = Column(Integer, nullable=True)
    resignation_date = Column(Date, nullable=True)
    exit_type = Column(String(50), nullable=True)
    exit_reason = Column(Text, nullable=True)
    created_at = Column(String(50), nullable=True)

    department = relationship("Department", back_populates="employees")
    role = relationship("Role", back_populates="employees")
    manager = relationship(
        "Employee", remote_side=[employee_id], back_populates="subordinates"
    )
    subordinates = relationship("Employee", back_populates="manager")
    assignments = relationship(
        "EmployeeAssignment",
        foreign_keys="EmployeeAssignment.employee_id",
        back_populates="employee",
    )


class EmployeeAssignment(Base):
    __tablename__ = "employee_assignments"

    assignment_id = Column(String(50), primary_key=True, index=True)
    employee_id = Column(
        String(50), ForeignKey("employees.employee_id"), nullable=False, index=True
    )
    effective_from = Column(Date, nullable=False)
    effective_to = Column(Date, nullable=True)
    department_id = Column(
        String(50), ForeignKey("departments.department_id"), nullable=False, index=True
    )
    role_id = Column(
        String(50), ForeignKey("roles.role_id"), nullable=False, index=True
    )
    job_level = Column(Integer, nullable=True)
    manager_id = Column(
        String(50), ForeignKey("employees.employee_id"), nullable=True, index=True
    )
    change_reason = Column(String(100), nullable=True)

    employee = relationship(
        "Employee", foreign_keys=[employee_id], back_populates="assignments"
    )
    department = relationship("Department", back_populates="assignments")
    role = relationship("Role", back_populates="assignments")
