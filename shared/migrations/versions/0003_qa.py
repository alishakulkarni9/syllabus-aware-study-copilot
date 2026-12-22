"""Q&A sets: exam-style questions and answers built from a course's notes.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "qa_sets",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "course_id", sa.Uuid(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column("marks", sa.Integer(), nullable=True),
        sa.Column("requested_count", sa.Integer(), nullable=True),
        sa.Column("document_ids", JSONB(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("mode IN ('questions', 'generate')", name="qa_sets_mode"),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed')", name="qa_sets_status"
        ),
    )
    op.create_index("ix_qa_sets_course_id", "qa_sets", ["course_id"])

    op.create_table(
        "qa_items",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "set_id", sa.Uuid(), sa.ForeignKey("qa_sets.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("marks", sa.Integer(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("from_notes", sa.Boolean(), nullable=True),
        sa.Column("sources", JSONB(), nullable=True),
    )
    op.create_index("ix_qa_items_set_position", "qa_items", ["set_id", "position"])


def downgrade() -> None:
    op.drop_table("qa_items")
    op.drop_table("qa_sets")
