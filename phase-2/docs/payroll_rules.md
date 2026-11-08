# LedgerForge Payroll Rules & Calculation Specification (LF-07)

This document formalizes the payroll calculation rules, formulas, statutory compliance logic, and rounding conventions for LedgerForge. These specifications govern `app/services/payroll_engine.py` and ensure 100% deterministic, paisa-exact accuracy across all payroll items.

---

## 1. Calendar Days, Days Employed & Loss of Pay (LOP)

### 1.1 Days Employed
For employees joining or exiting mid-month:
- Let the pay period span from `period_start` to `period_end` (inclusive).
- Active start: $\max(\text{period\_start}, \text{hire\_date})$.
- Active end: $\min(\text{period\_end}, \text{exit\_date})$ if `exit_date` is present, else `period_end`.
- If $\text{active\_start} \le \text{active\_end}$:
  $$\text{Days Employed} = (\text{active\_end} - \text{active\_start}).\text{days} + 1$$
- Otherwise, $\text{Days Employed} = 0$.

### 1.2 Payable Days
$$\text{Payable Days} = \text{Days Employed} - \text{LOP Days}$$
*(Loss-of-Pay days include full-day unpaid absences and half-day increments: 0.5).*

---

## 2. Fixed Component Pro-Ration & Earned Fixed Pay

Every fixed salary component defined in the employee's active salary structure (`BASIC`, `HRA`, `CONV`, `MED`, `SPECIAL`) is pro-rated on an exact calendar-day basis using `Decimal` and `ROUND_HALF_UP`:

$$\text{Component Earned} = \text{round}\left(\text{Monthly Component} \times \frac{\text{Payable Days}}{\text{Calendar Days}}, 2\right)$$

$$\text{Earned Fixed Pay} = \text{Basic} + \text{HRA} + \text{Conveyance} + \text{Medical} + \text{Special Allowance}$$

- **Note on Monthly Fixed Gross**: Sum of monthly un-prorated components ($\text{BASIC} + \text{HRA} + \text{CONV} + \text{MED} + \text{SPECIAL}$).

---

## 3. Overtime Pay (OT)

- **Eligibility**: Paid only if the employee's role has `overtime_eligible == 'Y'`. Non-eligible roles receive `0.00` overtime pay.
- **Monthly Hour Cap**: Capped at `50.0` hours per calendar month:
  $$\text{Hours Paid} = \min(\text{Overtime Hours}, 50.0)$$
- **Hourly Rate Divisor**: Monthly working hours base is `208.0` hours ($26 \text{ days} \times 8 \text{ hours}$).
- **Rate Multiplier**: `2.0x` (double the standard hourly rate).
- **Formula**:
  $$\text{Overtime Pay} = \text{round}\left(\text{Hours Paid} \times \frac{\text{Monthly Fixed Gross}}{208.0} \times 2.0, 2\right)$$

---

## 4. Gross Pay

$$\text{Gross Pay} = \text{Earned Fixed Pay} + \text{Overtime Pay} + \text{Variable Pay}$$

- **Variable Pay**: Performance Bonus, Sales Incentive, Festival Bonus, or Spot Award paid in the payroll run.

---

## 5. Employee Provident Fund (PF)

- **Eligibility**: Applies when `pf_applicable == 'Y'`.
- **Wage Ceiling**: $\text{PF\_WAGE\_CEILING} = \text{INR } 15,000.00$ per month.
- **Base**: $\min(\text{Earned Basic}, 15000.00)$.
- **Employee PF Contribution**:
  $$\text{PF Employee} = \text{round}(\text{PF Base} \times 0.12, 2)$$
- **Employer PF Contribution**:
  $$\text{PF Employer} = \text{round}(\text{PF Base} \times 0.12, 2)$$
- When `pf_applicable == 'N'`, both contributions are `0.00`.

---

## 6. Employee State Insurance (ESI)

- **Eligibility**: Applies to `Permanent` employees whose full-month `Monthly Fixed Gross` is at or below the ESI wage threshold of $\text{INR } 21,000.00$. Fixed-Term Contract employees are excluded.
- **Employee ESI Contribution** ($0.75\%$ of Gross Pay):
  $$\text{ESI Employee} = \text{round}(\text{Gross Pay} \times 0.0075, 2)$$
- **Employer ESI Contribution** ($3.25\%$ of Gross Pay):
  $$\text{ESI Employer} = \text{round}(\text{Gross Pay} \times 0.0325, 2)$$
- If $\text{Monthly Fixed Gross} > 21,000.00$ or employee is non-permanent, ESI contributions are `0.00`.

---

## 7. Professional Tax (PT)

- **Threshold**: $\text{INR } 25,000.00$ gross pay in the pay period.
- **Formula**:
  $$\text{Professional Tax} = \begin{cases} 200.00 & \text{if } \text{Gross Pay} \ge 25000.00 \\ 0.00 & \text{otherwise} \end{cases}$$

---

## 8. Income Tax Deducted at Source (TDS)

TDS follows the New Tax Regime (FY2025-26 / FY2026-27) with Standard Deduction, Section 87A rebate & marginal relief, Health & Education Cess, calendar-day base pro-ration, and marginal tax on variable/overtime earnings:

### 8.1 Slabs (New Regime)
- $\text{Standard Deduction} = \text{INR } 75,000.00$.
- Slab brackets on Annual Taxable Income:
  - Up to $\text{INR } 4,00,000$: $0\%$
  - $\text{INR } 4,00,001 - 8,00,000$: $5\%$
  - $\text{INR } 8,00,001 - 12,00,000$: $10\%$
  - $\text{INR } 12,00,001 - 16,00,000$: $15\%$
  - $\text{INR } 16,00,001 - 20,00,000$: $20\%$
  - $\text{INR } 20,00,001 - 24,00,000$: $25\%$
  - Above $\text{INR } 24,00,000$: $30\%$

### 8.2 Section 87A Rebate & Marginal Relief
- If $\text{Taxable Income} \le \text{INR } 12,00,000$: $\text{Tax} = 0.00$.
- If $\text{Taxable Income} > \text{INR } 12,00,000$: Marginal relief ensures total tax cannot exceed the income earned above the 12 Lakh threshold:
  $$\text{Tax} = \min(\text{Computed Slab Tax}, \text{Taxable Income} - 1200000)$$

### 8.3 Health & Education Cess
$$\text{Annual Tax with Cess} = \text{Tax} \times 1.04$$

### 8.4 Monthly Base TDS & Pro-ration
- $\text{Annual Gross Base} = \text{Monthly Fixed Gross} \times 12$.
- $\text{Taxable Base} = \max(0, \text{Annual Gross Base} - 75000)$.
- $\text{Annual Tax Base} = \text{compute\_annual\_tax}(\text{Taxable Base})$.
- The regular monthly tax is pro-rated for mid-month joiners/leavers and LOP days:
  $$\text{Monthly Base TDS} = \left(\frac{\text{Annual Tax Base}}{12}\right) \times \left(\frac{\text{Payable Days}}{\text{Calendar Days}}\right)$$

### 8.5 Marginal Tax on Variable Pay & Overtime
Any lump-sum bonus, sales incentive, or overtime pay in the current run is taxed at marginal rates for the month:
- $\text{Taxable Total} = \text{Taxable Base} + \text{Variable Pay} + \text{Overtime Pay}$.
- $\text{Annual Tax Total} = \text{compute\_annual\_tax}(\text{Taxable Total})$.
- $\text{Marginal Extra Tax} = \text{Annual Tax Total} - \text{Annual Tax Base}$.
- Final TDS for the month:
  $$\text{TDS} = \text{round}(\text{Monthly Base TDS} + \text{Marginal Extra Tax}, 2)$$

---

## 9. Other Deductions (Loan Recovery)

Deductions for staff loans, salary advances, or travel expense recoveries:
$$\text{Other Deductions} = \text{Loan Recovery Amount}$$

---

## 10. Summary Deductions, Net Pay & CTC

### 10.1 Total Deductions
$$\text{Total Deductions} = \text{round}(\text{PF Employee} + \text{ESI Employee} + \text{Professional Tax} + \text{TDS} + \text{Other Deductions}, 2)$$

### 10.2 Net Pay (Take-Home)
$$\text{Net Pay} = \text{round}(\text{Gross Pay} - \text{Total Deductions}, 2)$$

### 10.3 Employer Cost (Total CTC)
$$\text{Employer Cost} = \text{round}(\text{Gross Pay} + \text{PF Employer} + \text{ESI Employer}, 2)$$

---

## 11. Precision & Arithmetic Standards
- Floating point data types are strictly prohibited in calculation pipelines.
- All currency operations utilize Python `decimal.Decimal` with `ROUND_HALF_UP` (`0.01` paisa precision).
- Calculation notes format: `"LOP on calendar-day basis; OT 2x hourly (cap 50h)"`.
