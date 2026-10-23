# Company Organization ER Diagram

```mermaid
erDiagram
    DEPARTMENTS ||--o{ ROLES : defines
    DEPARTMENTS ||--o{ EMPLOYEES : employs
    ROLES ||--o{ EMPLOYEES : assigned_to
    EMPLOYEES ||--o{ EMPLOYEES : "manages (manager_id)"
    EMPLOYEES ||--o{ EMPLOYEE_ASSIGNMENTS : has_history
    DEPARTMENTS ||--o{ EMPLOYEE_ASSIGNMENTS : in_department
    ROLES ||--o{ EMPLOYEE_ASSIGNMENTS : in_role
    EMPLOYEES ||--o{ SALARY_STRUCTURES : has_pay_history

    DEPARTMENTS {
        string department_id PK
        string department_name
        string cost_center
        text description
    }
    ROLES {
        string role_id PK
        string department_id FK
        string role_title
        int level
        string grade
        numeric band_min_annual
        numeric band_mid_annual
        numeric band_max_annual
        string overtime_eligible
        int band_year
    }
    EMPLOYEES {
        string employee_id PK
        string first_name
        string last_name
        string full_name
        string work_email UK
        date hire_date
        date exit_date "Nullable"
        string employment_status
        string employment_type
        string department_id FK
        string role_id FK
        string manager_id FK "Nullable (Self-FK)"
    }
    EMPLOYEE_ASSIGNMENTS {
        string assignment_id PK
        string employee_id FK
        date effective_from
        date effective_to "Nullable"
        string department_id FK
        string role_id FK
        int job_level
        string manager_id FK "Nullable"
        string change_reason
    }
    SALARY_STRUCTURES {
        string salary_id PK
        string employee_id FK
        date effective_from
        date effective_to "Nullable"
        float annual_ctc
        float basic_monthly
        float hra_monthly
        float da_monthly
        float special_allowance_monthly
        float lta_monthly
        float pf_employer_monthly
        float esi_employer_monthly
        float gratuity_monthly
        string revision_reason
    }
```

## Nullable Columns Explanation (3 Lines)
1. `exit_date`, `resignation_date`, `exit_type`, and `exit_reason` (`employees`): Nullable because active employees currently working at the company have not resigned or exited yet.
2. `manager_id` (`employees` & `employee_assignments`): Nullable because the top-level executive (such as the CEO) sits at the root of the reporting hierarchy and does not report to an internal manager.
3. `effective_to` (`employee_assignments` & `salary_structures`): Nullable because an employee's current, ongoing assignment or salary structure has no end date until a future transfer, promotion, or raise occurs.

## Why `manager_id` Points to `employees`
Managers are themselves employees of the company. Making `manager_id` a self-referential foreign key (`employees.manager_id -> employees.employee_id`) creates an organizational tree without needing a separate redundant "managers" table. Every manager has their own employee record, department, compensation band, personal details, and can in turn have their own manager (up to the CEO whose `manager_id` is `NULL`).

## Think for Yourself: Historical Department Query
To answer *"Who was in department D05 on 30 June 2025?"*:
```sql
SELECT employee_id, role_id, effective_from, effective_to
FROM employee_assignments
WHERE department_id = 'D05'
  AND effective_from <= '2025-06-30'
  AND (effective_to IS NULL OR effective_to >= '2025-06-30');
```
This query inspects the effective-dated history in `employee_assignments` to find all employees whose assignment to `D05` started on or before 30 June 2025 and either had not ended yet (`effective_to IS NULL`) or ended on or after that date.

## Day 2 Completion Checklist & Verification
- [x] **Migration builds all tables on an empty database**: Alembic revision `19947c8cb016_create_company_org_tables.py` builds `departments`, `roles`, `employees`, and `employee_assignments`.
- [x] **Foreign keys connect the tables correctly**: `roles.department_id -> departments`, `employees.department_id -> departments`, `employees.role_id -> roles`, `employees.manager_id -> employees`, and `employee_assignments` to all related entities.
- [x] **ER diagram is committed**: Fully documented in Mermaid format in this repository.
- [x] **Why manager_id points to employees**: Explained above (self-referential hierarchy).

