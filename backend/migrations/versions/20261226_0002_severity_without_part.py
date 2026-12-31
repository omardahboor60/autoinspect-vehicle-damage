"""Allow a severity category for a damage that is not linked to a part.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-26 22:50:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "severity_assessments"
OLD = "ck_severity_assessments_ratio_required_when_assessable"
NEW = "ck_severity_assessments_ratio_required_when_uncalibrated"


def upgrade() -> None:
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_constraint(op.f(OLD), type_="check")
        batch.create_check_constraint(
            op.f(NEW), "status <> 'uncalibrated' OR damage_ratio IS NOT NULL"
        )


def downgrade() -> None:
    # The old rule has no place for a category without a ratio.
    op.execute(
        "UPDATE severity_assessments SET status = 'not_assessable', severity = NULL, "
        "reason = 'no_part' WHERE status = 'assessed' AND damage_ratio IS NULL"
    )
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_constraint(op.f(NEW), type_="check")
        batch.create_check_constraint(
            op.f(OLD), "status = 'not_assessable' OR damage_ratio IS NOT NULL"
        )
