"""add_salary_structures_table

Revision ID: a9ec5f3c8220
Revises: 19947c8cb016
Create Date: 2026-10-22 10:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a9ec5f3c8220"
down_revision: Union[str, Sequence[str], None] = "19947c8cb016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "salary_structures",
        sa.Column("salary_id", sa.String(), nullable=False),
        sa.Column("employee_id", sa.String(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("annual_ctc", sa.Float(), nullable=False),
        sa.Column("basic_monthly", sa.Float(), nullable=True),
        sa.Column("hra_monthly", sa.Float(), nullable=True),
        sa.Column("da_monthly", sa.Float(), nullable=True),
        sa.Column("special_allowance_monthly", sa.Float(), nullable=True),
        sa.Column("lta_monthly", sa.Float(), nullable=True),
        sa.Column("pf_employer_monthly", sa.Float(), nullable=True),
        sa.Column("esi_employer_monthly", sa.Float(), nullable=True),
        sa.Column("gratuity_monthly", sa.Float(), nullable=True),
        sa.Column("revision_reason", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.employee_id"]),
        sa.PrimaryKeyConstraint("salary_id"),
    )
    op.create_index(
        op.f("ix_salary_structures_effective_from"),
        "salary_structures",
        ["effective_from"],
        unique=False,
    )
    op.create_index(
        op.f("ix_salary_structures_effective_to"),
        "salary_structures",
        ["effective_to"],
        unique=False,
    )
    op.create_index(
        op.f("ix_salary_structures_employee_id"),
        "salary_structures",
        ["employee_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_salary_structures_salary_id"),
        "salary_structures",
        ["salary_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_salary_structures_salary_id"), table_name="salary_structures")
    op.drop_index(op.f("ix_salary_structures_employee_id"), table_name="salary_structures")
    op.drop_index(op.f("ix_salary_structures_effective_to"), table_name="salary_structures")
    op.drop_index(op.f("ix_salary_structures_effective_from"), table_name="salary_structures")
    op.drop_table("salary_structures")
