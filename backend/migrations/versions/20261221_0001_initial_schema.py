"""Initial schema: 14 tables from docs/DATABASE_DESIGN.md (SQLite-compatible).

Revision ID: 0001
Revises:
Create Date: 2026-12-21 11:41:36.835305
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

import app.db.types

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "model_versions",
        sa.Column(
            "task",
            sa.Enum(
                "part_segmentation",
                "damage_segmentation",
                "association_config",
                "severity_config",
                "cost_regression",
                name="model_task",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("version", sa.String(length=60), nullable=False),
        sa.Column("framework", sa.String(length=120), nullable=True),
        sa.Column("artifact_uri", sa.Text(), nullable=True),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=True),
        sa.Column(
            "class_map",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column(
            "preprocessing",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column(
            "config",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column(
            "training_data_ref",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("training_run_ref", sa.String(length=200), nullable=True),
        sa.Column("eval_report_uri", sa.Text(), nullable=True),
        sa.Column(
            "metrics",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "registered",
                "active",
                "retired",
                name="model_version_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("activated_at", app.db.types.UTCDateTime(timezone=True), nullable=True),
        sa.Column("retired_at", app.db.types.UTCDateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status <> 'active' OR (activated_at IS NOT NULL AND retired_at IS NULL)",
            name=op.f("ck_model_versions_active_has_activation_time"),
        ),
        sa.CheckConstraint(
            "artifact_sha256 IS NULL OR length(artifact_sha256) = 64",
            name=op.f("ck_model_versions_artifact_sha256_length"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_model_versions")),
        sa.UniqueConstraint(
            "task", "name", "version", name=op.f("uq_model_versions_task_name_version")
        ),
    )
    with op.batch_alter_table("model_versions", schema=None) as batch_op:
        batch_op.create_index(
            "uq_model_versions_one_active_per_task",
            ["task"],
            unique=True,
            sqlite_where=sa.text("status = 'active'"),
            postgresql_where=sa.text("status = 'active'"),
        )

    op.create_table(
        "users",
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=True),
        sa.Column(
            "role",
            sa.Enum("user", "admin", name="user_role", native_enum=False, create_constraint=True),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_login_at", app.db.types.UTCDateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("updated_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.Column("created_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lowercase")),
        sa.CheckConstraint("length(email) >= 3", name=op.f("ck_users_email_min_length")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "auth_sessions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", app.db.types.UTCDateTime(timezone=True), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_auth_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_sessions")),
        sa.UniqueConstraint("refresh_token_hash", name=op.f("uq_auth_sessions_refresh_token_hash")),
    )
    with op.batch_alter_table("auth_sessions", schema=None) as batch_op:
        batch_op.create_index(
            "ix_auth_sessions_user_id_expires_at", ["user_id", "expires_at"], unique=False
        )

    op.create_table(
        "vehicles",
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("make", sa.String(length=80), nullable=True),
        sa.Column("model", sa.String(length=80), nullable=True),
        sa.Column("year", sa.SmallInteger(), nullable=True),
        sa.Column("body_type", sa.String(length=40), nullable=True),
        sa.Column("nickname", sa.String(length=120), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("updated_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.Column("created_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.CheckConstraint("year IS NULL OR year >= 1886", name=op.f("ck_vehicles_year_plausible")),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name=op.f("fk_vehicles_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vehicles")),
    )
    with op.batch_alter_table("vehicles", schema=None) as batch_op:
        batch_op.create_index("ix_vehicles_owner_user_id", ["owner_user_id"], unique=False)

    op.create_table(
        "inspections",
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "draft",
                "ready",
                "archived",
                name="inspection_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("submitted_at", app.db.types.UTCDateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("updated_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.Column("created_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name=op.f("fk_inspections_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_id"],
            ["vehicles.id"],
            name=op.f("fk_inspections_vehicle_id_vehicles"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inspections")),
    )
    with op.batch_alter_table("inspections", schema=None) as batch_op:
        batch_op.create_index(
            "ix_inspections_owner_user_id_created_at", ["owner_user_id", "created_at"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_inspections_vehicle_id"), ["vehicle_id"], unique=False)

    op.create_table(
        "inference_runs",
        sa.Column("inspection_id", sa.Uuid(), nullable=False),
        sa.Column("triggered_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "queued",
                "processing",
                "completed",
                "partially_completed",
                "failed",
                name="inference_run_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("part_model_version_id", sa.Uuid(), nullable=True),
        sa.Column("damage_model_version_id", sa.Uuid(), nullable=True),
        sa.Column("association_config_version_id", sa.Uuid(), nullable=True),
        sa.Column("severity_config_version_id", sa.Uuid(), nullable=True),
        sa.Column("cost_model_version_id", sa.Uuid(), nullable=True),
        sa.Column("pipeline_code_version", sa.String(length=80), nullable=True),
        sa.Column(
            "runtime_env",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column(
            "run_config",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("attempt", sa.SmallInteger(), nullable=False),
        sa.Column("claimed_at", app.db.types.UTCDateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", app.db.types.UTCDateTime(timezone=True), nullable=True),
        sa.Column("started_at", app.db.types.UTCDateTime(timezone=True), nullable=True),
        sa.Column("finished_at", app.db.types.UTCDateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.CheckConstraint("attempt >= 0", name=op.f("ck_inference_runs_attempt_non_negative")),
        sa.ForeignKeyConstraint(
            ["association_config_version_id"],
            ["model_versions.id"],
            name=op.f("fk_inference_runs_association_config_version_id_model_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["cost_model_version_id"],
            ["model_versions.id"],
            name=op.f("fk_inference_runs_cost_model_version_id_model_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["damage_model_version_id"],
            ["model_versions.id"],
            name=op.f("fk_inference_runs_damage_model_version_id_model_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["inspection_id"],
            ["inspections.id"],
            name=op.f("fk_inference_runs_inspection_id_inspections"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["part_model_version_id"],
            ["model_versions.id"],
            name=op.f("fk_inference_runs_part_model_version_id_model_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["severity_config_version_id"],
            ["model_versions.id"],
            name=op.f("fk_inference_runs_severity_config_version_id_model_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["triggered_by_user_id"],
            ["users.id"],
            name=op.f("fk_inference_runs_triggered_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inference_runs")),
    )
    with op.batch_alter_table("inference_runs", schema=None) as batch_op:
        batch_op.create_index(
            "ix_inference_runs_inspection_id_created_at",
            ["inspection_id", "created_at"],
            unique=False,
        )
        batch_op.create_index(
            "ix_inference_runs_status_created_at", ["status", "created_at"], unique=False
        )

    op.create_table(
        "inspection_images",
        sa.Column("inspection_id", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("thumbnail_key", sa.String(length=255), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=50), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "declared_view",
            sa.Enum(
                "front",
                "front_left",
                "front_right",
                "left",
                "right",
                "rear",
                "rear_left",
                "rear_right",
                "close_up",
                name="view_angle",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "uploaded",
                "validated",
                "rejected",
                name="image_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("rejection_reason", sa.String(length=200), nullable=True),
        sa.Column("uploaded_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "(status = 'rejected') = (rejection_reason IS NOT NULL)",
            name=op.f("ck_inspection_images_rejection_reason_iff_rejected"),
        ),
        sa.CheckConstraint("length(sha256) = 64", name=op.f("ck_inspection_images_sha256_length")),
        sa.CheckConstraint("size_bytes > 0", name=op.f("ck_inspection_images_positive_size")),
        sa.CheckConstraint(
            "width > 0 AND height > 0", name=op.f("ck_inspection_images_positive_dimensions")
        ),
        sa.ForeignKeyConstraint(
            ["inspection_id"],
            ["inspections.id"],
            name=op.f("fk_inspection_images_inspection_id_inspections"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inspection_images")),
        sa.UniqueConstraint(
            "inspection_id", "sha256", name=op.f("uq_inspection_images_inspection_id_sha256")
        ),
        sa.UniqueConstraint("storage_key", name=op.f("uq_inspection_images_storage_key")),
        sa.UniqueConstraint("thumbnail_key", name=op.f("uq_inspection_images_thumbnail_key")),
    )
    with op.batch_alter_table("inspection_images", schema=None) as batch_op:
        batch_op.create_index(
            "ix_inspection_images_inspection_id_uploaded_at",
            ["inspection_id", "uploaded_at"],
            unique=False,
        )

    op.create_table(
        "image_analyses",
        sa.Column("inference_run_id", sa.Uuid(), nullable=False),
        sa.Column("image_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "processed",
                "failed",
                name="image_analysis_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column(
            "timings_ms",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("image_sha256", sa.String(length=64), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status <> 'failed' OR error_code IS NOT NULL",
            name=op.f("ck_image_analyses_failed_has_error_code"),
        ),
        sa.CheckConstraint(
            "length(image_sha256) = 64", name=op.f("ck_image_analyses_image_sha256_length")
        ),
        sa.ForeignKeyConstraint(
            ["image_id"],
            ["inspection_images.id"],
            name=op.f("fk_image_analyses_image_id_inspection_images"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["inference_run_id"],
            ["inference_runs.id"],
            name=op.f("fk_image_analyses_inference_run_id_inference_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_image_analyses")),
        sa.UniqueConstraint(
            "inference_run_id", "image_id", name=op.f("uq_image_analyses_inference_run_id_image_id")
        ),
    )
    with op.batch_alter_table("image_analyses", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_image_analyses_image_id"), ["image_id"], unique=False)

    op.create_table(
        "inspection_reports",
        sa.Column("inspection_id", sa.Uuid(), nullable=False),
        sa.Column("inference_run_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("template_version", sa.String(length=40), nullable=False),
        sa.Column(
            "snapshot",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("pdf_storage_key", sa.String(length=255), nullable=True),
        sa.Column("generated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("generated_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_inspection_reports_version_positive")),
        sa.ForeignKeyConstraint(
            ["generated_by_user_id"],
            ["users.id"],
            name=op.f("fk_inspection_reports_generated_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["inference_run_id"],
            ["inference_runs.id"],
            name=op.f("fk_inspection_reports_inference_run_id_inference_runs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["inspection_id"],
            ["inspections.id"],
            name=op.f("fk_inspection_reports_inspection_id_inspections"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inspection_reports")),
        sa.UniqueConstraint(
            "inspection_id", "version", name=op.f("uq_inspection_reports_inspection_id_version")
        ),
    )
    with op.batch_alter_table("inspection_reports", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_inspection_reports_inference_run_id"), ["inference_run_id"], unique=False
        )

    op.create_table(
        "damage_detections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("image_analysis_id", sa.Uuid(), nullable=False),
        sa.Column("class_index", sa.Integer(), nullable=False),
        sa.Column("class_label", sa.String(length=80), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column(
            "mask_rle",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "bbox",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("area_px", sa.Integer(), nullable=False),
        sa.CheckConstraint("area_px >= 0", name=op.f("ck_damage_detections_area_non_negative")),
        sa.CheckConstraint(
            "class_index >= 0", name=op.f("ck_damage_detections_class_index_non_negative")
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name=op.f("ck_damage_detections_confidence_range"),
        ),
        sa.ForeignKeyConstraint(
            ["image_analysis_id"],
            ["image_analyses.id"],
            name=op.f("fk_damage_detections_image_analysis_id_image_analyses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_damage_detections")),
    )
    with op.batch_alter_table("damage_detections", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_damage_detections_image_analysis_id"),
            ["image_analysis_id"],
            unique=False,
        )

    op.create_table(
        "part_segments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("image_analysis_id", sa.Uuid(), nullable=False),
        sa.Column("class_index", sa.Integer(), nullable=False),
        sa.Column("class_label", sa.String(length=80), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column(
            "mask_rle",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "bbox",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("area_px", sa.Integer(), nullable=False),
        sa.CheckConstraint("area_px >= 0", name=op.f("ck_part_segments_area_non_negative")),
        sa.CheckConstraint(
            "class_index >= 0", name=op.f("ck_part_segments_class_index_non_negative")
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1", name=op.f("ck_part_segments_confidence_range")
        ),
        sa.ForeignKeyConstraint(
            ["image_analysis_id"],
            ["image_analyses.id"],
            name=op.f("fk_part_segments_image_analysis_id_image_analyses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_part_segments")),
    )
    with op.batch_alter_table("part_segments", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_part_segments_image_analysis_id"), ["image_analysis_id"], unique=False
        )

    op.create_table(
        "damage_part_associations",
        sa.Column("damage_detection_id", sa.Uuid(), nullable=False),
        sa.Column("part_segment_id", sa.Uuid(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "assigned",
                "ambiguous",
                "unassigned",
                name="association_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("intersection_px", sa.Integer(), nullable=True),
        sa.Column("damage_coverage", sa.Float(), nullable=True),
        sa.Column(
            "candidates",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=80), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "(status = 'assigned') = (part_segment_id IS NOT NULL)",
            name=op.f("ck_damage_part_associations_part_iff_assigned"),
        ),
        sa.CheckConstraint(
            "damage_coverage IS NULL OR (damage_coverage >= 0 AND damage_coverage <= 1)",
            name=op.f("ck_damage_part_associations_coverage_range"),
        ),
        sa.CheckConstraint(
            "intersection_px IS NULL OR intersection_px >= 0",
            name=op.f("ck_damage_part_associations_intersection_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["damage_detection_id"],
            ["damage_detections.id"],
            name=op.f("fk_damage_part_associations_damage_detection_id_damage_detections"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["part_segment_id"],
            ["part_segments.id"],
            name=op.f("fk_damage_part_associations_part_segment_id_part_segments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_damage_part_associations")),
        sa.UniqueConstraint(
            "damage_detection_id", name=op.f("uq_damage_part_associations_damage_detection_id")
        ),
    )
    with op.batch_alter_table("damage_part_associations", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_damage_part_associations_part_segment_id"),
            ["part_segment_id"],
            unique=False,
        )

    op.create_table(
        "severity_assessments",
        sa.Column("association_id", sa.Uuid(), nullable=False),
        sa.Column("damage_ratio", sa.Float(), nullable=True),
        sa.Column(
            "severity",
            sa.Enum(
                "minor",
                "moderate",
                "severe",
                name="severity_category",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "assessed",
                "uncalibrated",
                "not_assessable",
                name="severity_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=80), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "(status = 'assessed') = (severity IS NOT NULL)",
            name=op.f("ck_severity_assessments_severity_iff_assessed"),
        ),
        sa.CheckConstraint(
            "status = 'not_assessable' OR damage_ratio IS NOT NULL",
            name=op.f("ck_severity_assessments_ratio_required_when_assessable"),
        ),
        sa.CheckConstraint(
            "damage_ratio IS NULL OR (damage_ratio >= 0 AND damage_ratio <= 1)",
            name=op.f("ck_severity_assessments_damage_ratio_range"),
        ),
        sa.ForeignKeyConstraint(
            ["association_id"],
            ["damage_part_associations.id"],
            name=op.f("fk_severity_assessments_association_id_damage_part_associations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_severity_assessments")),
        sa.UniqueConstraint("association_id", name=op.f("uq_severity_assessments_association_id")),
    )
    op.create_table(
        "repair_cost_estimates",
        sa.Column("severity_assessment_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "estimated",
                "model_unavailable",
                "not_estimable",
                name="cost_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "features",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column(
            "point_estimate", app.db.types.MoneyDecimal(precision=12, scale=2), nullable=True
        ),
        sa.Column("interval_low", app.db.types.MoneyDecimal(precision=12, scale=2), nullable=True),
        sa.Column("interval_high", app.db.types.MoneyDecimal(precision=12, scale=2), nullable=True),
        sa.Column("reason", sa.String(length=80), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "(status = 'estimated') = (point_estimate IS NOT NULL)",
            name=op.f("ck_repair_cost_estimates_estimate_iff_estimated"),
        ),
        sa.CheckConstraint(
            "interval_low IS NULL OR status = 'estimated'",
            name=op.f("ck_repair_cost_estimates_interval_only_when_estimated"),
        ),
        sa.CheckConstraint(
            "(interval_low IS NULL) = (interval_high IS NULL)",
            name=op.f("ck_repair_cost_estimates_interval_both_or_neither"),
        ),
        sa.CheckConstraint(
            "currency IS NULL OR length(currency) = 3",
            name=op.f("ck_repair_cost_estimates_currency_iso4217"),
        ),
        sa.CheckConstraint(
            "point_estimate IS NULL OR currency IS NOT NULL",
            name=op.f("ck_repair_cost_estimates_currency_with_estimate"),
        ),
        sa.ForeignKeyConstraint(
            ["severity_assessment_id"],
            ["severity_assessments.id"],
            name=op.f("fk_repair_cost_estimates_severity_assessment_id_severity_assessments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_repair_cost_estimates")),
        sa.UniqueConstraint(
            "severity_assessment_id", name=op.f("uq_repair_cost_estimates_severity_assessment_id")
        ),
    )
    # ### end Alembic commands ###


def downgrade() -> None:
    op.drop_table("repair_cost_estimates")
    op.drop_table("severity_assessments")
    with op.batch_alter_table("damage_part_associations", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_damage_part_associations_part_segment_id"))

    op.drop_table("damage_part_associations")
    with op.batch_alter_table("part_segments", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_part_segments_image_analysis_id"))

    op.drop_table("part_segments")
    with op.batch_alter_table("damage_detections", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_damage_detections_image_analysis_id"))

    op.drop_table("damage_detections")
    with op.batch_alter_table("inspection_reports", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_inspection_reports_inference_run_id"))

    op.drop_table("inspection_reports")
    with op.batch_alter_table("image_analyses", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_image_analyses_image_id"))

    op.drop_table("image_analyses")
    with op.batch_alter_table("inspection_images", schema=None) as batch_op:
        batch_op.drop_index("ix_inspection_images_inspection_id_uploaded_at")

    op.drop_table("inspection_images")
    with op.batch_alter_table("inference_runs", schema=None) as batch_op:
        batch_op.drop_index("ix_inference_runs_status_created_at")
        batch_op.drop_index("ix_inference_runs_inspection_id_created_at")

    op.drop_table("inference_runs")
    with op.batch_alter_table("inspections", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_inspections_vehicle_id"))
        batch_op.drop_index("ix_inspections_owner_user_id_created_at")

    op.drop_table("inspections")
    with op.batch_alter_table("vehicles", schema=None) as batch_op:
        batch_op.drop_index("ix_vehicles_owner_user_id")

    op.drop_table("vehicles")
    with op.batch_alter_table("auth_sessions", schema=None) as batch_op:
        batch_op.drop_index("ix_auth_sessions_user_id_expires_at")

    op.drop_table("auth_sessions")
    op.drop_table("users")
    with op.batch_alter_table("model_versions", schema=None) as batch_op:
        batch_op.drop_index(
            "uq_model_versions_one_active_per_task",
            sqlite_where=sa.text("status = 'active'"),
            postgresql_where=sa.text("status = 'active'"),
        )

    op.drop_table("model_versions")
    # ### end Alembic commands ###
