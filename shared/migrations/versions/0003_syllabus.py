"""Syllabus: units, topics, the topic-to-notes map, and a syllabus status per course.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _owner_columns() -> list[sa.Column]:
    return [
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "course_id", sa.Uuid(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
        ),
    ]


def upgrade() -> None:
    # server_default fills the new column for courses that already exist.
    op.add_column(
        "courses",
        sa.Column("syllabus_status", sa.String(20), nullable=False, server_default="none"),
    )
    op.add_column("courses", sa.Column("syllabus_error", sa.Text(), nullable=True))
    op.create_check_constraint(
        "courses_syllabus_status",
        "courses",
        "syllabus_status IN "
        "('none', 'extracting', 'needs_review', 'mapping', 'confirmed', 'failed')",
    )

    op.create_table(
        "units",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        *_owner_columns(),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("hours", sa.Integer(), nullable=True),
        sa.Column("marks", sa.Integer(), nullable=True),
    )
    op.create_index("ix_units_course", "units", ["course_id", "position"])

    op.create_table(
        "topics",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        *_owner_columns(),
        sa.Column(
            "unit_id", sa.Uuid(), sa.ForeignKey("units.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
    )
    op.create_index("ix_topics_course_id", "topics", ["course_id"])
    op.create_index("ix_topics_unit", "topics", ["unit_id", "position"])

    op.create_table(
        "topic_chunks",
        sa.Column(
            "topic_id",
            sa.Uuid(),
            sa.ForeignKey("topics.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "chunk_id",
            sa.BigInteger(),
            sa.ForeignKey("chunks.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("score", sa.Float(), nullable=False),
    )
    # "Which topics does this chunk cover?" and fast cascade deletes when a document goes.
    op.create_index("ix_topic_chunks_chunk_id", "topic_chunks", ["chunk_id"])


def downgrade() -> None:
    op.drop_table("topic_chunks")
    op.drop_table("topics")
    op.drop_table("units")
    op.drop_constraint("courses_syllabus_status", "courses", type_="check")
    op.drop_column("courses", "syllabus_error")
    op.drop_column("courses", "syllabus_status")
