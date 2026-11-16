from sqlalchemy import Column, Date, Float, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship, synonym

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
    leave_balances = relationship("LeaveBalance", back_populates="employee")
    leave_requests = relationship(
        "LeaveRequest",
        foreign_keys="LeaveRequest.employee_id",
        back_populates="employee",
    )
    attendances = relationship("Attendance", back_populates="employee")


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


class Holiday(Base):
    __tablename__ = "holidays"

    holiday_date = Column(Date, primary_key=True, index=True)
    holiday_name = Column(String, nullable=False)
    holiday_type = Column(String, nullable=True)
    weekday = Column(String, nullable=True)
    falls_on_weekend = Column(String, nullable=True, default="N")
    calendar_note = Column(Text, nullable=True)

    date = synonym("holiday_date")


class LeaveType(Base):
    __tablename__ = "leave_types"

    leave_type_code = Column(String, primary_key=True, index=True)
    leave_type_name = Column(String, nullable=False)
    pay_type = Column(String, nullable=False, default="Paid")
    annual_quota_days = Column(Integer, nullable=True, default=0)
    prorated_for_joiners = Column(String, nullable=True, default="Y")
    carry_forward_allowed = Column(String, nullable=True, default="N")
    max_carry_forward_days = Column(Integer, nullable=True, default=0)
    policy_note = Column(Text, nullable=True)

    leave_type_id = synonym("leave_type_code")

    leave_requests = relationship("LeaveRequest", back_populates="leave_type")
    leave_balances = relationship("LeaveBalance", back_populates="leave_type")


class LeaveBalance(Base):
    __tablename__ = "leave_balances"

    id = Column(Integer, primary_key=True, autoincrement=True)
    employee_id = Column(
        String, ForeignKey("employees.employee_id"), nullable=False, index=True
    )
    leave_type_id = Column(
        String, ForeignKey("leave_types.leave_type_code"), nullable=True, index=True
    )
    as_of_date = Column(Date, nullable=True)
    financial_year = Column(String, nullable=True)
    allocated = Column(Float, nullable=True, default=0.0)
    used = Column(Float, nullable=True, default=0.0)
    remaining = Column(Float, nullable=True, default=0.0)

    cl_entitlement = Column(Float, nullable=True)
    cl_used = Column(Float, nullable=True)
    cl_balance = Column(Float, nullable=True)
    sl_entitlement = Column(Float, nullable=True)
    sl_used = Column(Float, nullable=True)
    sl_balance = Column(Float, nullable=True)
    el_used_fy = Column(Float, nullable=True)
    el_balance = Column(Float, nullable=True)
    pending_days = Column(Float, nullable=True)

    leave_type_code = synonym("leave_type_id")

    employee = relationship("Employee", back_populates="leave_balances")
    leave_type = relationship("LeaveType", back_populates="leave_balances")


class LeaveRequest(Base):
    __tablename__ = "leave_requests"

    leave_request_id = Column(String, primary_key=True, index=True)
    employee_id = Column(
        String, ForeignKey("employees.employee_id"), nullable=False, index=True
    )
    leave_type_code = Column(
        String, ForeignKey("leave_types.leave_type_code"), nullable=False, index=True
    )
    start_date = Column(Date, nullable=False, index=True)
    end_date = Column(Date, nullable=False, index=True)
    days = Column(Float, nullable=False)
    reason = Column(Text, nullable=True)
    status = Column(String, nullable=False, default="APPLIED", index=True)
    applied_on = Column(Date, nullable=True)
    approver_id = Column(
        String, ForeignKey("employees.employee_id"), nullable=True, index=True
    )
    decided_on = Column(Date, nullable=True)

    leave_type_id = synonym("leave_type_code")

    employee = relationship(
        "Employee", foreign_keys=[employee_id], back_populates="leave_requests"
    )
    approver = relationship("Employee", foreign_keys=[approver_id])
    leave_type = relationship("LeaveType", back_populates="leave_requests")


class Attendance(Base):
    __tablename__ = "attendance"
    __table_args__ = (
        Index("ix_attendance_emp_date", "employee_id", "attendance_date"),
    )

    attendance_id = Column(String, primary_key=True, index=True)
    employee_id = Column(
        String, ForeignKey("employees.employee_id"), nullable=False, index=True
    )
    attendance_date = Column(Date, nullable=False, index=True)
    weekday = Column(String, nullable=True)
    status = Column(String, nullable=False, index=True)
    leave_type_code = Column(String, nullable=True)
    check_in = Column(String, nullable=True)
    check_out = Column(String, nullable=True)
    hours_worked = Column(Float, nullable=True)
    overtime_hours = Column(Float, nullable=False, default=0.0)
    late_flag = Column(String, nullable=True, default="N")
    source = Column(String, nullable=True)
    data_quality_flag = Column(String, nullable=True)
    department_id = Column(
        String, ForeignKey("departments.department_id"), nullable=True, index=True
    )

    date = synonym("attendance_date")

    employee = relationship("Employee", back_populates="attendances")
    department = relationship("Department")


class ChartOfAccount(Base):
    __tablename__ = "chart_of_accounts"

    account_code = Column(Integer, primary_key=True, index=True)
    account_name = Column(String, nullable=False)
    account_type = Column(String, nullable=False)  # ASSET, LIABILITY, EQUITY, INCOME, EXPENSE
    normal_balance = Column(String, nullable=False)  # DEBIT, CREDIT
    parent_code = Column(Integer, nullable=True)
    is_group = Column(String, default="N")
    statement = Column(String, nullable=True)
    is_active = Column(String, default="Y")


class JournalEntry(Base):
    __tablename__ = "journal_entries"

    entry_id = Column(String, primary_key=True, index=True)
    entry_date = Column(Date, nullable=False, index=True)
    posting_period = Column(String, nullable=False, index=True)
    financial_year = Column(String, nullable=False)
    description = Column(String, nullable=False)
    source_type = Column(String, nullable=False, index=True)  # OPENING, EXPENSE, PAYROLL_RUN, INVOICE, PAYMENT, REVERSAL
    source_id = Column(String, nullable=True, index=True)
    status = Column(String, nullable=False, default="POSTED")  # POSTED, REVERSED
    total_debit = Column(Float, nullable=False)
    total_credit = Column(Float, nullable=False)
    reversal_of_source_id = Column(String, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(String, nullable=True)


class JournalLine(Base):
    __tablename__ = "journal_lines"

    line_id = Column(String, primary_key=True, index=True)
    entry_id = Column(String, ForeignKey("journal_entries.entry_id"), nullable=False, index=True)
    line_no = Column(Integer, nullable=False)
    account_code = Column(Integer, ForeignKey("chart_of_accounts.account_code"), nullable=False, index=True)
    debit = Column(Float, nullable=False, default=0.0)
    credit = Column(Float, nullable=False, default=0.0)
    cost_center_department_id = Column(String, nullable=True, index=True)
    line_description = Column(String, nullable=True)


class Client(Base):
    __tablename__ = "clients"

    client_id = Column(String, primary_key=True, index=True)
    client_name = Column(String, nullable=False)
    industry = Column(String, nullable=True)
    city = Column(String, nullable=True)
    state_or_region = Column(String, nullable=True)
    country = Column(String, nullable=True, default="India")
    client_type = Column(String, nullable=True)
    gst_registration = Column(String, nullable=True)
    payment_terms_days = Column(Integer, default=30)
    payment_behaviour = Column(String, nullable=True)
    primary_service_line = Column(Integer, nullable=True)
    contact_email = Column(String, nullable=True)
    onboarded_on = Column(Date, nullable=True)
    is_active = Column(String, default="Y")


class Invoice(Base):
    __tablename__ = "invoices"

    invoice_id = Column(String, primary_key=True, index=True)
    invoice_number = Column(String, unique=True, nullable=False, index=True)
    client_id = Column(String, ForeignKey("clients.client_id"), nullable=False, index=True)
    invoice_date = Column(Date, nullable=False, index=True)
    due_date = Column(Date, nullable=False)
    service_line_account = Column(Integer, nullable=False, default=4001)
    currency = Column(String, default="INR")
    subtotal = Column(Float, nullable=False)
    gst_rate_percent = Column(Float, nullable=False, default=18.0)
    gst_amount = Column(Float, nullable=False)
    total_amount = Column(Float, nullable=False)
    amount_paid = Column(Float, nullable=False, default=0.0)
    balance_due = Column(Float, nullable=False)
    status = Column(String, nullable=False, default="DRAFT", index=True)  # DRAFT, SENT, PARTIALLY_PAID, PAID, OVERDUE, CANCELLED
    last_payment_date = Column(Date, nullable=True)
    po_number = Column(String, nullable=True)
    carried_in_from_prior_period = Column(String, default="N")
    created_by = Column(String, nullable=True)
    created_at = Column(String, nullable=True)
    ledger_entry_id = Column(String, nullable=True)


class InvoiceItem(Base):
    __tablename__ = "invoice_items"

    invoice_item_id = Column(String, primary_key=True, index=True)
    invoice_id = Column(String, ForeignKey("invoices.invoice_id"), nullable=False, index=True)
    line_no = Column(Integer, nullable=False)
    description = Column(String, nullable=False)
    quantity = Column(Float, nullable=False, default=1.0)
    unit_price = Column(Float, nullable=False)
    amount = Column(Float, nullable=False)
    revenue_account = Column(Integer, nullable=False, default=4001)


class InvoicePayment(Base):
    __tablename__ = "invoice_payments"

    payment_id = Column(String, primary_key=True, index=True)
    invoice_id = Column(String, ForeignKey("invoices.invoice_id"), nullable=False, index=True)
    payment_date = Column(Date, nullable=False, index=True)
    amount = Column(Float, nullable=False)
    payment_mode = Column(String, nullable=True, default="NEFT")
    reference_no = Column(String, nullable=True)
    received_by = Column(String, nullable=True)
    ledger_entry_id = Column(String, nullable=True)


class Vendor(Base):
    __tablename__ = "vendors"

    vendor_id = Column(String, primary_key=True, index=True)
    vendor_name = Column(String, nullable=False)
    primary_expense_account = Column(Integer, nullable=False, default=5101)
    payment_terms_days = Column(Integer, default=30)
    city = Column(String, nullable=True)
    gst_registration = Column(String, nullable=True)
    is_active = Column(String, default="Y")


class Expense(Base):
    __tablename__ = "expenses"

    expense_id = Column(String, primary_key=True, index=True)
    expense_date = Column(Date, nullable=False, index=True)
    category_account = Column(Integer, nullable=False, index=True)
    vendor_id = Column(String, ForeignKey("vendors.vendor_id"), nullable=False, index=True)
    bill_reference = Column(String, nullable=False, index=True)
    description = Column(String, nullable=True)
    department_id = Column(String, ForeignKey("departments.department_id"), nullable=True, index=True)
    amount_excl_gst = Column(Float, nullable=False)
    gst_rate_percent = Column(Float, nullable=False, default=18.0)
    gst_amount = Column(Float, nullable=False, default=0.0)
    total_amount = Column(Float, nullable=False)
    due_date = Column(Date, nullable=True)
    paid_date = Column(Date, nullable=True)
    status = Column(String, nullable=False, default="SUBMITTED", index=True)  # SUBMITTED, APPROVED, PAID, REJECTED
    payment_mode = Column(String, nullable=True)
    submitted_by = Column(String, nullable=False)
    approved_by = Column(String, nullable=True)
    ledger_entry_id = Column(String, nullable=True)
    payment_ledger_entry_id = Column(String, nullable=True)


class PayrollRun(Base):
    __tablename__ = "payroll_runs"

    run_id = Column(String, primary_key=True, index=True)
    period_start = Column(Date, nullable=False, index=True)
    period_end = Column(Date, nullable=False, index=True)
    pay_date = Column(Date, nullable=True)
    employees_paid = Column(Integer, default=0)
    total_gross = Column(Float, default=0.0)
    total_deductions = Column(Float, default=0.0)
    total_net = Column(Float, default=0.0)
    total_employer_contributions = Column(Float, default=0.0)
    total_employer_cost = Column(Float, default=0.0)
    status = Column(String, nullable=False, default="DRAFT", index=True)  # DRAFT, PROCESSED, APPROVED, PAID, REVERSED
    run_by = Column(String, nullable=True)
    approved_by = Column(String, nullable=True)
    created_at = Column(String, nullable=True)
    approved_at = Column(String, nullable=True)
    idempotency_key = Column(String, unique=True, nullable=True, index=True)
    journal_entry_id = Column(String, nullable=True, index=True)
    calculation_version = Column(String, default="payroll-engine-1.0")


class PayrollItem(Base):
    __tablename__ = "payroll_items"

    payroll_item_id = Column(String, primary_key=True, index=True)
    run_id = Column(String, ForeignKey("payroll_runs.run_id"), nullable=False, index=True)
    employee_id = Column(String, ForeignKey("employees.employee_id"), nullable=False, index=True)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    department_id = Column(String, ForeignKey("departments.department_id"), nullable=True, index=True)
    role_id = Column(String, ForeignKey("roles.role_id"), nullable=True, index=True)
    calendar_days = Column(Integer, nullable=False)
    days_employed = Column(Integer, nullable=False)
    lop_days = Column(Float, default=0.0)
    payable_days = Column(Float, nullable=False)
    monthly_fixed_gross = Column(Float, nullable=False)
    basic = Column(Float, nullable=False)
    hra = Column(Float, nullable=False)
    conveyance = Column(Float, default=0.0)
    medical = Column(Float, default=0.0)
    special_allowance = Column(Float, default=0.0)
    earned_fixed_pay = Column(Float, nullable=False)
    overtime_hours_paid = Column(Float, default=0.0)
    overtime_pay = Column(Float, default=0.0)
    variable_pay = Column(Float, default=0.0)
    variable_pay_type = Column(String, nullable=True)
    gross_pay = Column(Float, nullable=False)
    pf_employee = Column(Float, default=0.0)
    esi_employee = Column(Float, default=0.0)
    professional_tax = Column(Float, default=0.0)
    tds = Column(Float, default=0.0)
    other_deductions = Column(Float, default=0.0)
    total_deductions = Column(Float, nullable=False)
    net_pay = Column(Float, nullable=False)
    pf_employer = Column(Float, default=0.0)
    esi_employer = Column(Float, default=0.0)
    employer_cost = Column(Float, nullable=False)
    calculation_note = Column(String, nullable=True)


class User(Base):
    __tablename__ = "users"

    user_id = Column(String, primary_key=True, index=True)
    employee_id = Column(String, ForeignKey("employees.employee_id"), nullable=True, index=True)
    username = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False, default="EMPLOYEE", index=True)  # ADMIN, HR, EMPLOYEE
    is_active = Column(String, nullable=False, default="Y", index=True)  # Y, N
    mfa_enabled = Column(String, default="N")
    last_login_at = Column(String, nullable=True)
    created_at = Column(String, nullable=True)
    password_policy_note = Column(String, nullable=True)


class TaxSlab(Base):
    __tablename__ = "tax_slabs"

    slab_id = Column(String, primary_key=True, index=True)
    financial_year = Column(String, nullable=False, index=True)
    regime = Column(String, nullable=False, default="NEW")
    slab_order = Column(Integer, nullable=False)
    income_from = Column(Float, nullable=False, default=0.0)
    income_to = Column(Float, nullable=True)
    rate_percent = Column(Float, nullable=False, default=0.0)
    effective_from = Column(String, nullable=True)
    effective_to = Column(String, nullable=True)
    notes = Column(String, nullable=True)


class TaxParameter(Base):
    __tablename__ = "tax_parameters"

    param_id = Column(String, primary_key=True, index=True)
    financial_year = Column(String, nullable=False, index=True)
    regime = Column(String, nullable=False, default="NEW")
    parameter_name = Column(String, nullable=False, index=True)
    parameter_value = Column(Float, nullable=False, default=0.0)
    unit = Column(String, nullable=True)
    notes = Column(String, nullable=True)


class StatutoryRate(Base):
    __tablename__ = "statutory_rates"

    rate_id = Column(String, primary_key=True, index=True)
    component_code = Column(String, nullable=False, index=True)
    description = Column(String, nullable=True)
    employee_rate_percent = Column(Float, nullable=False, default=0.0)
    employer_rate_percent = Column(Float, nullable=False, default=0.0)
    wage_ceiling_monthly = Column(Float, nullable=True)
    fixed_monthly_amount = Column(Float, nullable=True)
    effective_from = Column(String, nullable=True)
    effective_to = Column(String, nullable=True)
    notes = Column(String, nullable=True)


class BackgroundJob(Base):
    __tablename__ = "background_jobs"

    job_id = Column(String, primary_key=True, index=True)
    job_type = Column(String, nullable=False, index=True, default="PAYROLL_BULK_18M")
    status = Column(String, nullable=False, index=True, default="QUEUED")  # QUEUED, RUNNING, COMPLETED, FAILED
    total_steps = Column(Integer, nullable=False, default=18)
    completed_steps = Column(Integer, nullable=False, default=0)
    progress_percent = Column(Float, nullable=False, default=0.0)
    current_step = Column(String, nullable=True)
    result_summary = Column(String, nullable=True)  # JSON string of run summary
    error_message = Column(String, nullable=True)
    created_at = Column(String, nullable=True)
    completed_at = Column(String, nullable=True)


