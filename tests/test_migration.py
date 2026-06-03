"""
数据库 Migration 测试。

验证：
- 所有必需的表存在
- 关键约束生效（active attempt 唯一、草稿唯一、SHA-256 唯一）
- workspace 隔离查询可行性
- upgrade / downgrade 循环完整性（已在 CLI 中验证）

所有测试需要 PostgreSQL，标记为 integration。
"""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# =============================================================================
# 需要 PostgreSQL 才能运行，标记为 integration
# =============================================================================
pytestmark = pytest.mark.integration


# 所有必须创建的表名
EXPECTED_TABLES = {
    "workspaces",
    "llm_model_configs",
    "interview_sessions",
    "candidate_profiles",
    "candidate_memory_items",
    "candidate_profile_revisions",
    "profile_update_suggestions",
    "interview_attempts",
    "interview_tasks",
    "interview_task_steps",
    "task_failure_records",
    "answer_drafts",
    "resume_documents",
    "resume_profiles",
    "jd_profiles",
    "candidate_jd_matches",
    "interview_plans",
    "interview_questions",
    "answer_turns",
    "evidence",
    "evaluation_reports",
    "agent_events",
    "knowledge_queries",
}


# =============================================================================
# 辅助：从 PostgreSQL 查询所有表名
# =============================================================================


async def _get_all_tables(session: AsyncSession) -> set[str]:
    """
    查询当前 schema 下所有用户表名。

    Args:
        session: 数据库会话。

    Returns:
        表名集合（不包含 alembic_version）。
    """
    result = await session.execute(
        text("""
            SELECT tablename
            FROM pg_tables
            WHERE schemaname = 'public'
              AND tablename != 'alembic_version'
        """)
    )
    return {row[0] for row in result}


# =============================================================================
# Session Fixture（函数级，每个测试独立 session）
# =============================================================================


@pytest.fixture
async def db_session():
    """
    每个测试函数获取独立的数据库连接。

    使用函数级 scope 避免 async session 跨测试冲突。
    """
    from eval_agent.config import init_config
    from eval_agent.persistence.postgres import init_db, close_db

    # 确保全局配置已初始化
    init_config(env_file=".env")

    # 每个测试函数创建独立的 engine 和 session factory
    session_factory = init_db()

    async with session_factory() as session:
        yield session

    await close_db()


# =============================================================================
# 测试
# =============================================================================


class TestTableExistence:
    """测试所有必需的表已创建。"""

    @pytest.mark.asyncio
    async def test_all_expected_tables_exist(self, db_session):
        """23 张业务表全部存在。"""
        actual = await _get_all_tables(db_session)
        missing = EXPECTED_TABLES - actual
        assert not missing, f"缺失表: {missing}"

    @pytest.mark.asyncio
    async def test_no_sqlite_in_schema(self, db_session):
        """数据库中不存在 SQLite 表。"""
        actual = await _get_all_tables(db_session)
        for table in actual:
            assert "sqlite" not in table.lower(), (
                f"表名包含 sqlite: {table}"
            )


class TestUniqueConstraints:
    """测试关键唯一约束。"""

    @pytest.mark.asyncio
    async def test_resume_sha256_unique_constraint(self, db_session):
        """简历文档 SHA-256 有唯一约束。"""
        result = await db_session.execute(
            text("""
                SELECT conname FROM pg_constraint
                WHERE conrelid = 'resume_documents'::regclass
                  AND contype = 'u'
            """)
        )
        rows = result.fetchall()
        assert len(rows) >= 1, "resume_documents 缺少唯一约束"

    @pytest.mark.asyncio
    async def test_draft_unique_constraint(self, db_session):
        """同一 attempt 同一题只有一份草稿。"""
        result = await db_session.execute(
            text("""
                SELECT conname FROM pg_constraint
                WHERE conrelid = 'answer_drafts'::regclass
                  AND contype = 'u'
            """)
        )
        rows = result.fetchall()
        assert len(rows) >= 1, "answer_drafts 缺少唯一约束"

    @pytest.mark.asyncio
    async def test_one_active_attempt_per_interview(self, db_session):
        """每个 interview_id 最多一个 active attempt（部分唯一索引）。"""
        result = await db_session.execute(
            text("""
                SELECT indexdef FROM pg_indexes
                WHERE indexname = 'uq_one_active_attempt_per_interview'
            """)
        )
        row = result.fetchone()
        assert row is not None, "缺少部分唯一索引"
        index_def = row[0]
        # PG 会将 IS TRUE 标准化，检查关键子句
        assert "is_active" in index_def and "true" in index_def.lower(), (
            f"索引不包含 is_active 条件: {index_def}"
        )


class TestActiveAttemptConstraint:
    """测试 active attempt 唯一约束生效。"""

    @pytest.mark.asyncio
    async def test_cannot_insert_two_active_attempts(self, db_session):
        """同一 interview_id 插入两个 is_active=true 的 attempt 应失败。"""
        # 插入共享 interview_id
        await db_session.execute(
            text("""
                INSERT INTO interview_sessions
                (interview_id, workspace_id, status, position_title, jd_profile_id, resume_profile_id, model_config_id)
                VALUES ('iv_mig_test', 'ws_test', 'CREATED', 'Test', 'jd_1', 'rp_1', 'mc_1')
            """)
        )
        # 插入第一个 active attempt
        await db_session.execute(
            text("""
                INSERT INTO interview_attempts
                (attempt_id, workspace_id, interview_id, attempt_no, status, is_active)
                VALUES ('att_mig_1', 'ws_test', 'iv_mig_test', 1, 'READY', true)
            """)
        )
        await db_session.commit()

        # 插入第二个 active attempt 应失败（违反部分唯一索引）
        with pytest.raises(Exception):
            await db_session.execute(
                text("""
                    INSERT INTO interview_attempts
                    (attempt_id, workspace_id, interview_id, attempt_no, status, is_active)
                    VALUES ('att_mig_2', 'ws_test', 'iv_mig_test', 2, 'READY', true)
                """)
            )
            await db_session.commit()

        # 清理（回退未提交的事务，然后删除数据）
        await db_session.rollback()
        await db_session.execute(
            text("DELETE FROM interview_attempts WHERE interview_id = 'iv_mig_test'")
        )
        await db_session.execute(
            text("DELETE FROM interview_sessions WHERE interview_id = 'iv_mig_test'")
        )
        await db_session.commit()


class TestIndexes:
    """测试关键查询索引存在。"""

    @pytest.mark.asyncio
    async def test_candidate_token_hash_index(self, db_session):
        """候选人 token hash 有索引（用于入口查找）。"""
        result = await db_session.execute(
            text("""
                SELECT indexname FROM pg_indexes
                WHERE tablename = 'interview_sessions'
                  AND indexname LIKE '%token%'
            """)
        )
        assert result.fetchone() is not None, "缺少 candidate_token_hash 索引"

    @pytest.mark.asyncio
    async def test_workspace_indexes_exist(self, db_session):
        """核心表都有 workspace 维度索引。"""
        tables_needing_workspace_index = [
            "interview_sessions",
            "interview_attempts",
            "interview_tasks",
            "task_failure_records",
        ]
        for table in tables_needing_workspace_index:
            result = await db_session.execute(
                text(f"""
                    SELECT indexname FROM pg_indexes
                    WHERE tablename = '{table}'
                      AND indexdef LIKE '%workspace_id%'
                """)
            )
            indexes = result.fetchall()
            assert len(indexes) >= 1, (
                f"{table} 缺少 workspace_id 索引"
            )


class TestNoSqliteTables:
    """确保数据库中没有 SQLite 残留。"""

    @pytest.mark.asyncio
    async def test_postgresql_backend_only(self, db_session):
        """存储后端确认是 PostgreSQL。"""
        result = await db_session.execute(text("SELECT version()"))
        version = result.fetchone()[0]
        assert "PostgreSQL" in version, (
            f"期望 PostgreSQL，实际 {version}"
        )
