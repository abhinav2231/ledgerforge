from datetime import date
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class DepartmentBase(BaseModel):
    department_id: str
    department_name: str
    cost_center: Optional[str] = None
    description: Optional[str] = None


class DepartmentResponse(DepartmentBase):
    model_config = ConfigDict(from_attributes=True)


class EmployeeBase(BaseModel):
    employee_id: str = Field(..., min_length=1, max_length=50)
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    full_name: str = Field(..., min_length=1, max_length=200)
    work_email: EmailStr
    gender: Optional[str] = None
    date_of_birth: Optional[date] = None
    hire_date: date
    exit_date: Optional[date] = None
    employment_status: str = "Active"
    employment_type: str = "Full-Time"
    department_id: str
    role_id: str
    manager_id: Optional[str] = None
    work_location: Optional[str] = None
    work_mode: Optional[str] = None
    highest_education: Optional[str] = None
    prior_experience_years: Optional[float] = None
    career_gap_months: Optional[int] = 0
    commute_distance_km: Optional[float] = None
    pf_applicable: Optional[str] = "Y"
    esi_applicable: Optional[str] = "N"
    notice_period_days: Optional[int] = 30
    resignation_date: Optional[date] = None
    exit_type: Optional[str] = None
    exit_reason: Optional[str] = None


class EmployeeCreate(EmployeeBase):
    pass


class EmployeeUpdate(BaseModel):
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    full_name: Optional[str] = Field(None, min_length=1, max_length=200)
    work_email: Optional[EmailStr] = None
    gender: Optional[str] = None
    date_of_birth: Optional[date] = None
    exit_date: Optional[date] = None
    employment_status: Optional[str] = None
    employment_type: Optional[str] = None
    department_id: Optional[str] = None
    role_id: Optional[str] = None
    manager_id: Optional[str] = None
    work_location: Optional[str] = None
    work_mode: Optional[str] = None
    notice_period_days: Optional[int] = None
    resignation_date: Optional[date] = None
    exit_type: Optional[str] = None
    exit_reason: Optional[str] = None


class EmployeeResponse(EmployeeBase):
    model_config = ConfigDict(from_attributes=True)


class PaginatedEmployeeResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[EmployeeResponse]
    has_more: bool = False


class TeamResponse(BaseModel):
    manager: EmployeeResponse
    direct_reports_count: int
    direct_reports: List[EmployeeResponse]


class SalaryStructureBase(BaseModel):
    salary_id: str = Field(..., min_length=1, max_length=50)
    employee_id: str = Field(..., min_length=1, max_length=50)
    effective_from: date
    effective_to: Optional[date] = None
    annual_ctc: float = Field(..., ge=0)
    basic_monthly: Optional[float] = 0.0
    hra_monthly: Optional[float] = 0.0
    da_monthly: Optional[float] = 0.0
    special_allowance_monthly: Optional[float] = 0.0
    lta_monthly: Optional[float] = 0.0
    pf_employer_monthly: Optional[float] = 0.0
    esi_employer_monthly: Optional[float] = 0.0
    gratuity_monthly: Optional[float] = 0.0
    revision_reason: Optional[str] = None


class SalaryStructureCreate(SalaryStructureBase):
    annual_ctc: float = Field(..., gt=0)


class SalaryStructureResponse(SalaryStructureBase):
    model_config = ConfigDict(from_attributes=True)



class MonthlySummaryResponse(BaseModel):
    employee_id: str
    month: str
    days_present: int
    days_wfh: int
    days_absent: int
    days_late: int
    missing_checkout_count: int
    approved_paid_leave_days: float
    lop_days: float
    overtime_hours: float


class LeaveApplyRequest(BaseModel):
    employee_id: str
    leave_type_code: Optional[str] = None
    leave_type_id: Optional[str] = None
    start_date: date
    end_date: date
    reason: Optional[str] = None
    leave_request_id: Optional[str] = None

    model_config = ConfigDict(extra="ignore")


class LeaveResponse(BaseModel):
    leave_request_id: str
    employee_id: str
    leave_type_code: str
    start_date: date
    end_date: date
    days: float
    reason: Optional[str] = None
    status: str
    applied_on: Optional[date] = None
    approver_id: Optional[str] = None
    decided_on: Optional[date] = None

    model_config = ConfigDict(from_attributes=True)


class LeaveBalanceResponse(BaseModel):
    employee_id: str
    leave_type_id: Optional[str] = None
    allocated: float = 0.0
    used: float = 0.0
    remaining: float = 0.0

    model_config = ConfigDict(from_attributes=True)



