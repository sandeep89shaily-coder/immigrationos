"""Immutable internal package review checkpoint.

Revision ID: 0024_package_checkpoints
Revises: 0023_supplemental_histories
"""
from alembic import op
import sqlalchemy as sa

revision = "0024_package_checkpoints"
down_revision = "0023_supplemental_histories"
branch_labels = None
depends_on = None


def upgrade():
    t = "package_review_checkpoints"
    op.create_table(t,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("org_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("package_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_sha256", sa.String(64), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("created_by_sub", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["org_id", "case_id", "package_id"],
            ["case_application_packages.org_id", "case_application_packages.case_id",
             "case_application_packages.id"], name="fk_package_checkpoint_case"),
        sa.UniqueConstraint("org_id", "case_id", "package_id", "snapshot_sha256",
                            name="uq_package_checkpoint_snapshot"))
    op.create_index("ix_package_checkpoint_case", t, ["org_id", "case_id", "created_at"])
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY")
    scope = f"""({t}.org_id::text=current_setting('app.tenant_id',true)
        AND EXISTS (SELECT 1 FROM memberships m WHERE m.org_id={t}.org_id
          AND m.subject=current_setting('app.principal_sub',true) AND m.is_active
          AND (m.role IN ('owner','admin') OR
            (m.role='consultant' AND EXISTS (SELECT 1 FROM matter_assignments a
              WHERE a.org_id={t}.org_id AND a.case_id={t}.case_id
              AND a.professional_sub=m.subject)))))"""
    op.execute(f"CREATE POLICY {t}_read ON {t} FOR SELECT USING ({scope})")
    op.execute(f"""CREATE POLICY {t}_insert ON {t} FOR INSERT WITH CHECK
        ({scope} AND created_by_sub=current_setting('app.principal_sub',true))""")
    op.execute(f"""DO $role$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='immigrationos_app') THEN
        GRANT SELECT,INSERT ON {t} TO immigrationos_app;
        REVOKE UPDATE,DELETE ON {t} FROM immigrationos_app;
    END IF; END $role$""")


def downgrade():
    op.drop_index("ix_package_checkpoint_case", table_name="package_review_checkpoints")
    op.drop_table("package_review_checkpoints")
