"""Application mail evidence. Never store mail bodies or OAuth secrets."""
from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"


def upgrade():
    op.create_table("application_mail",
        sa.Column("message_id", sa.String(32), primary_key=True),
        sa.Column("thread_id", sa.String(32), nullable=False),
        sa.Column("job_id", sa.String(200), sa.ForeignKey("jobs.job_id"), nullable=True),
        sa.Column("candidates", sa.JSON, nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("domain", sa.String(253), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decision", sa.String(24), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("previous_status", sa.String(32)))
    op.create_index("ix_application_mail_job_id", "application_mail", ["job_id"])
    op.create_table("gmail_sync",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("imported", sa.Integer, nullable=False))


def downgrade():
    op.drop_table("gmail_sync")
    op.drop_table("application_mail")
