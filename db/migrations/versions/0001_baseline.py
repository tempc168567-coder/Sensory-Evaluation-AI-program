"""baseline schema

Revision ID: 0001_baseline
Revises:
Create Date: 2026-05-17 10:00:00.000000

Applies the hand-authored schema.sql wholesale.
Subsequent migrations build on this with normal Alembic operations.
"""
from pathlib import Path

import sqlalchemy as sa
from alembic import op


revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def _split_sql(sql: str) -> list[str]:
    """Split multi-statement SQL on semicolons, respecting $$ dollar-quote blocks.

    asyncpg cannot prepare a statement containing multiple SQL commands, so we
    execute each statement individually.  Dollar-quoting ($$...$$) is tracked
    line-by-line; the schema only uses plain $$ (not named $tag$ variants).
    """
    statements: list[str] = []
    buf: list[str] = []
    in_dollar_quote = False

    for line in sql.splitlines():
        # Each unpaired $$ on this line toggles the dollar-quote state
        if line.count("$$") % 2 == 1:
            in_dollar_quote = not in_dollar_quote

        buf.append(line)

        # A semicolon at the end of a line (outside dollar-quotes) ends a statement
        if not in_dollar_quote and line.rstrip().endswith(";"):
            stmt = "\n".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []

    # Flush any trailing content without a final semicolon
    tail = "\n".join(buf).strip()
    if tail:
        statements.append(tail)

    # Drop comment-only blocks
    return [s for s in statements if not all(l.startswith("--") or not l.strip() for l in s.splitlines())]


def upgrade() -> None:
    sql_path = Path(__file__).parent.parent.parent / "schema.sql"
    sql = sql_path.read_text(encoding="utf-8")
    for stmt in _split_sql(sql):
        op.execute(sa.text(stmt))


def downgrade() -> None:
    op.execute(sa.text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
