"""add analytics events, llm usage, saved artifacts, and media assets tables

Revision ID: 20260908_0003
Revises: 20260715_0002
Create Date: 2026-09-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "20260908_0003"
down_revision = "20260715_0002"
branch_labels = None
depends_on = None


def _autoinc_pk_def() -> str:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        return "id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY"
    return "id INTEGER PRIMARY KEY AUTOINCREMENT"


def _blob_type_def() -> str:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        return "BYTEA"
    return "BLOB"


def _real_type_def() -> str:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        return "DOUBLE PRECISION"
    return "REAL"


def upgrade() -> None:
    pk_def = _autoinc_pk_def()
    blob_type = _blob_type_def()
    real_type = _real_type_def()

    # 1. analytics_events
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS analytics_events (
            {pk_def},
            anonymous_user_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            event_name TEXT NOT NULL,
            screen TEXT,
            feature TEXT,
            event_time TEXT NOT NULL,
            active_duration_ms INTEGER,
            app_version TEXT,
            research_cohort TEXT,
            metadata_json TEXT NOT NULL DEFAULT '{{}}'
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_analytics_events_user_time
        ON analytics_events (anonymous_user_id, event_time)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_analytics_events_name_time
        ON analytics_events (event_name, event_time)
        """
    )

    # 2. llm_usage
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS llm_usage (
            {pk_def},
            ts TEXT NOT NULL,
            request_id TEXT,
            conversation_id TEXT,
            anon_user_id TEXT,
            feature TEXT,
            provider TEXT,
            model TEXT,
            graph_used INTEGER DEFAULT 0,
            node TEXT,
            input_tokens INTEGER DEFAULT 0,
            output_tokens INTEGER DEFAULT 0,
            total_tokens INTEGER DEFAULT 0,
            cached_tokens INTEGER DEFAULT 0,
            image_input INTEGER DEFAULT 0,
            image_count INTEGER DEFAULT 0,
            call_count INTEGER DEFAULT 1,
            latency_ms INTEGER DEFAULT 0,
            success INTEGER DEFAULT 1,
            retry_count INTEGER DEFAULT 0,
            estimated_cost {real_type},
            currency TEXT
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_llm_usage_feature_ts
        ON llm_usage (feature, ts)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_llm_usage_user_ts
        ON llm_usage (anon_user_id, ts)
        """
    )

    # 3. saved_artifacts
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS saved_artifacts (
            {pk_def},
            telefon TEXT NOT NULL,
            target_key TEXT NOT NULL,
            artifact_type TEXT NOT NULL,
            ref_id TEXT,
            data_json TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE (telefon, target_key, artifact_type)
        )
        """
    )

    # 4. media_assets
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS media_assets (
            {pk_def},
            telefon TEXT NOT NULL,
            target_key TEXT NOT NULL,
            media_type TEXT NOT NULL,
            content_type TEXT,
            data {blob_type} NOT NULL,
            byte_size INTEGER DEFAULT 0,
            created_at TEXT NOT NULL,
            UNIQUE (telefon, target_key, media_type)
        )
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # 1. Drop media_assets
    if insp.has_table("media_assets"):
        op.drop_table("media_assets")

    # 2. Drop saved_artifacts
    if insp.has_table("saved_artifacts"):
        op.drop_table("saved_artifacts")

    # 3. Drop llm_usage and its indexes
    if insp.has_table("llm_usage"):
        indexes = [idx["name"] for idx in insp.get_indexes("llm_usage")]
        if "idx_llm_usage_user_ts" in indexes:
            op.drop_index("idx_llm_usage_user_ts", table_name="llm_usage")
        if "idx_llm_usage_feature_ts" in indexes:
            op.drop_index("idx_llm_usage_feature_ts", table_name="llm_usage")
        op.drop_table("llm_usage")

    # 4. Drop analytics_events and its indexes
    if insp.has_table("analytics_events"):
        indexes = [idx["name"] for idx in insp.get_indexes("analytics_events")]
        if "idx_analytics_events_name_time" in indexes:
            op.drop_index("idx_analytics_events_name_time", table_name="analytics_events")
        if "idx_analytics_events_user_time" in indexes:
            op.drop_index("idx_analytics_events_user_time", table_name="analytics_events")
        op.drop_table("analytics_events")
