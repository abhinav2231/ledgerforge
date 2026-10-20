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
```

## Nullable Columns Explanation (3 Lines)
1. `exit_date`, `resignation_date`, `exit_type`, and `exit_reason` (`employees`): Nullable because active employees currently working at the company have not resigned or exited yet.
2. `manager_id` (`employees` & `employee_assignments`): Nullable because the top-level executive (such as the CEO) sits at the root of the reporting hierarchy and does not report to an internal manager.
3. `effective_to` (`employee_assignments`): Nullable because an employee's current, ongoing role and department assignment has no end date until a future transfer or promotion occurs.

### Think for Yourself: Historical Department Query
To answer "Who was in department D05 on 30 June 2025?", we query `employee_assignments` where `department_id = 'D05'`, `effective_from <= '2025-06-30'`, and (`effective_to IS NULL OR effective_to >= '2025-06-30'`).
