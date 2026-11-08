# Validation Vault (LF)

Answer keys and checkers. `verify_ledgerforge.py` tells you whether YOUR results match the official numbers (see its top comments for usage). payroll_items in 03_Data is also your answer key for the payroll engine: build first, compare second.

**Rule:** open a file only AFTER you complete the task in its name, and only to check your own work. Using it early removes your learning and will show in your demo.

Run it: `python verify_ledgerforge.py checks`, `... payroll your.csv`, `... trial-balance your_tb.csv`, `... summary`. Needs pandas.
