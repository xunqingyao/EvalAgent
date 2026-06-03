"""初始数据库 Schema

Revision ID: 001
Revises: None
Create Date: 2026-06-02

创建所有 22 张核心表 + 索引 + 约束。
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# =============================================================================
# revision identifiers
# =============================================================================
revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# =============================================================================
# upgrade: 创建所有表
# =============================================================================


def upgrade() -> None:
    # ----- workspaces (工作区) -----
    op.create_table(
        "workspaces",
        sa.Column("workspace_id", sa.Text, primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("owner_user_id", sa.Text, nullable=False),
        sa.Column(
            "deployment_mode",
            sa.Text,
            nullable=False,
            comment="self_hosted | hosted_service",
        ),
        sa.Column(
            "plan",
            sa.Text,
            nullable=False,
            server_default="personal",
            comment="personal | team | enterprise",
        ),
        sa.Column(
            "public_base_url",
            sa.Text,
            nullable=False,
            server_default="http://127.0.0.1:8900",
            comment="候选人链接的域名前缀",
        ),
        sa.Column(
            "allow_user_model_config",
            sa.Boolean,
            nullable=False,
            server_default="true",
            comment="是否允许用户自带模型配置",
        ),
        sa.Column(
            "allow_platform_model_config",
            sa.Boolean,
            nullable=False,
            server_default="false",
            comment="是否允许平台模型配置",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # ----- llm_model_configs (模型配置) -----
    op.create_table(
        "llm_model_configs",
        sa.Column("model_config_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("owner_user_id", sa.Text, nullable=False),
        sa.Column("display_name", sa.Text, nullable=True),
        sa.Column(
            "provider_type",
            sa.Text,
            nullable=False,
            server_default="openai_compatible",
            comment="模型协议类型",
        ),
        sa.Column(
            "config_source",
            sa.Text,
            nullable=False,
            comment="user_provided | platform_provided",
        ),
        sa.Column(
            "base_url",
            sa.Text,
            nullable=False,
            comment="OpenAI-compatible API base URL",
        ),
        sa.Column(
            "model",
            sa.Text,
            nullable=False,
            comment="模型名称",
        ),
        sa.Column(
            "encrypted_api_key",
            sa.Text,
            nullable=False,
            comment="加密后的 API Key，不允许明文",
        ),
        sa.Column(
            "status",
            sa.Text,
            nullable=False,
            server_default="PENDING_VALIDATION",
            comment="PENDING_VALIDATION | VALID | INVALID | DISABLED",
        ),
        sa.Column(
            "last_validated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    # 索引：按 workspace + 状态查询
    op.create_index(
        "idx_model_configs_workspace",
        "llm_model_configs",
        ["workspace_id", "status"],
    )

    # ----- interview_sessions (面试会话) -----
    op.create_table(
        "interview_sessions",
        sa.Column("interview_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column(
            "status",
            sa.Text,
            nullable=False,
            server_default="CREATED",
            comment="SessionStatus 枚举值",
        ),
        sa.Column("position_title", sa.Text, nullable=False),
        sa.Column("candidate_name", sa.Text, nullable=True),
        sa.Column("duration_minutes", sa.Integer, nullable=False, server_default="45"),
        sa.Column("target_seniority", sa.Text, nullable=True),
        sa.Column("candidate_profile_id", sa.Text, nullable=True),
        sa.Column("jd_profile_id", sa.Text, nullable=False),
        sa.Column("resume_profile_id", sa.Text, nullable=False),
        sa.Column("model_config_id", sa.Text, nullable=False),
        sa.Column("plan_id", sa.Text, nullable=True),
        sa.Column("report_id", sa.Text, nullable=True),
        sa.Column("created_by", sa.Text, nullable=False, server_default=""),
        sa.Column(
            "candidate_token_hash",
            sa.Text,
            nullable=False,
            server_default="",
            comment="候选人访问 token 的 SHA-256 哈希，不存明文 token",
        ),
        sa.Column(
            "candidate_token_expires_at",
            sa.TIMESTAMP(timezone=True),
            nullable=True,
            comment="候选人 token 过期时间",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    # 索引：workspace 维度查询
    op.create_index(
        "idx_sessions_workspace_created",
        "interview_sessions",
        ["workspace_id", "created_at"],
    )
    op.create_index(
        "idx_sessions_workspace_status",
        "interview_sessions",
        ["workspace_id", "status"],
    )
    # 索引：候选人 token hash 查找（候选人入口）
    op.create_index(
        "idx_sessions_token_hash",
        "interview_sessions",
        ["candidate_token_hash"],
    )

    # ----- candidate_profiles (候选人长期画像) -----
    op.create_table(
        "candidate_profiles",
        sa.Column("candidate_profile_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("display_name", sa.Text, nullable=True),
        sa.Column("primary_email", sa.Text, nullable=True),
        sa.Column("primary_phone", sa.Text, nullable=True),
        sa.Column(
            "identity_hash",
            sa.Text,
            nullable=True,
            comment="邮箱/手机归一化哈希，用于去重候选人",
        ),
        sa.Column(
            "current_summary",
            sa.Text,
            nullable=False,
            server_default="",
            comment="供 PlannerCouncil 使用的短摘要",
        ),
        sa.Column(
            "ability_snapshot_json",
            sa.JSON,
            nullable=False,
            server_default="{}",
            comment="长期能力快照，如 {'system_design': 7.2}",
        ),
        sa.Column(
            "tags_json",
            sa.JSON,
            nullable=False,
            server_default="[]",
            comment="标签列表",
        ),
        sa.Column(
            "risk_flags_json",
            sa.JSON,
            nullable=False,
            server_default="[]",
            comment="长期风险标记列表",
        ),
        sa.Column(
            "interview_count",
            sa.Integer,
            nullable=False,
            server_default="0",
        ),
        sa.Column("last_interview_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    # 索引：身份去重
    op.create_index(
        "idx_profiles_identity",
        "candidate_profiles",
        ["workspace_id", "identity_hash"],
    )
    op.create_index(
        "idx_profiles_email",
        "candidate_profiles",
        ["workspace_id", "primary_email"],
    )
    op.create_index(
        "idx_profiles_phone",
        "candidate_profiles",
        ["workspace_id", "primary_phone"],
    )

    # ----- candidate_memory_items (候选人长期记忆条目) -----
    op.create_table(
        "candidate_memory_items",
        sa.Column("memory_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("candidate_profile_id", sa.Text, nullable=False),
        sa.Column(
            "memory_type",
            sa.Text,
            nullable=False,
            comment="strength | weakness | risk | project_experience | skill_signal | interview_note | admin_note",
        ),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column(
            "source",
            sa.Text,
            nullable=False,
            comment="system_generated | admin_edited | admin_created",
        ),
        sa.Column(
            "source_ref",
            sa.Text,
            nullable=True,
            comment="来源引用：report_id | evidence_id | admin_user_id",
        ),
        sa.Column(
            "confidence",
            sa.Float,
            nullable=False,
            server_default="0.5",
            comment="置信度 0.0-1.0",
        ),
        sa.Column(
            "status",
            sa.Text,
            nullable=False,
            server_default="active",
            comment="active | archived | disputed",
        ),
        sa.Column(
            "created_by",
            sa.Text,
            nullable=False,
            server_default="system",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "idx_memory_profile",
        "candidate_memory_items",
        ["candidate_profile_id", "status"],
    )

    # ----- candidate_profile_revisions (画像修订记录) -----
    op.create_table(
        "candidate_profile_revisions",
        sa.Column("revision_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("candidate_profile_id", sa.Text, nullable=False),
        sa.Column(
            "target_type",
            sa.Text,
            nullable=False,
            comment="修改目标类型：profile | memory_item | ability_snapshot",
        ),
        sa.Column("target_id", sa.Text, nullable=False, comment="修改目标 ID"),
        sa.Column(
            "before_json",
            sa.JSON,
            nullable=True,
            comment="修改前内容快照",
        ),
        sa.Column(
            "after_json",
            sa.JSON,
            nullable=False,
            comment="修改后内容",
        ),
        sa.Column(
            "edited_by",
            sa.Text,
            nullable=False,
            comment="system 或 user_id",
        ),
        sa.Column("edit_reason", sa.Text, nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "idx_revisions_profile",
        "candidate_profile_revisions",
        ["candidate_profile_id", "created_at"],
    )

    # ----- profile_update_suggestions (画像更新建议) -----
    op.create_table(
        "profile_update_suggestions",
        sa.Column("suggestion_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("candidate_profile_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column("attempt_id", sa.Text, nullable=False),
        sa.Column("report_id", sa.Text, nullable=False),
        sa.Column(
            "suggestion_json",
            sa.JSON,
            nullable=False,
            comment="建议详情 JSON",
        ),
        sa.Column(
            "status",
            sa.Text,
            nullable=False,
            server_default="PENDING",
            comment="PENDING | APPLIED | REJECTED | EXPIRED",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # ----- interview_attempts (候选人作答尝试) -----
    op.create_table(
        "interview_attempts",
        sa.Column("attempt_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column("attempt_no", sa.Integer, nullable=False, server_default="1"),
        sa.Column(
            "status",
            sa.Text,
            nullable=False,
            server_default="PREPARING",
            comment="AttemptStatus 枚举值",
        ),
        sa.Column("current_question_id", sa.Text, nullable=True),
        sa.Column("current_follow_up_id", sa.Text, nullable=True),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("paused_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("stopped_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("completed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "total_paused_seconds",
            sa.Integer,
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "pause_count",
            sa.Integer,
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "is_active",
            sa.Boolean,
            nullable=False,
            server_default="true",
            comment="同一 interview_id 最多一个 active=true",
        ),
        sa.Column(
            "ended_early",
            sa.Boolean,
            nullable=False,
            server_default="false",
        ),
        sa.Column("abandoned_reason", sa.Text, nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "idx_attempts_interview",
        "interview_attempts",
        ["workspace_id", "interview_id"],
    )
    op.create_index(
        "idx_attempts_interview_no",
        "interview_attempts",
        ["interview_id", "attempt_no"],
    )
    op.create_index(
        "idx_attempts_interview_status",
        "interview_attempts",
        ["interview_id", "status"],
    )
    op.create_index(
        "idx_attempts_interview_active",
        "interview_attempts",
        ["interview_id", "is_active"],
    )
    # 部分唯一索引：每个 interview_id 最多一个 active attempt
    # 注意：此约束需通过应用层或 PostgreSQL partial unique index 实现
    op.execute(
        """
        CREATE UNIQUE INDEX uq_one_active_attempt_per_interview
        ON interview_attempts (interview_id)
        WHERE is_active = true
        """
    )

    # ----- interview_tasks (执行任务) -----
    op.create_table(
        "interview_tasks",
        sa.Column("task_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column("attempt_id", sa.Text, nullable=False),
        sa.Column(
            "status",
            sa.Text,
            nullable=False,
            server_default="TASK_CREATED",
            comment="TaskStatus 枚举值",
        ),
        sa.Column(
            "current_step",
            sa.Text,
            nullable=False,
            server_default="",
            comment="当前正在执行的 step_type",
        ),
        sa.Column(
            "progress",
            sa.Float,
            nullable=False,
            server_default="0.0",
            comment="task 整体进度 0.0-1.0",
        ),
        sa.Column("failed_step_id", sa.Text, nullable=True),
        sa.Column("error_code", sa.Text, nullable=True),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column(
            "error_detail_json",
            sa.JSON,
            nullable=True,
            comment="面向管理员的错误详情（不含敏感信息）",
        ),
        sa.Column("retry_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer, nullable=False, server_default="2"),
        sa.Column("last_error_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "idx_tasks_workspace_status",
        "interview_tasks",
        ["workspace_id", "status", "updated_at"],
    )
    op.create_index(
        "idx_tasks_attempt",
        "interview_tasks",
        ["attempt_id"],
    )
    op.create_index(
        "idx_tasks_status_updated",
        "interview_tasks",
        ["status", "updated_at"],
    )
    op.create_index(
        "idx_tasks_failed_step",
        "interview_tasks",
        ["failed_step_id"],
    )

    # ----- interview_task_steps (任务步骤) -----
    op.create_table(
        "interview_task_steps",
        sa.Column("step_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("task_id", sa.Text, nullable=False),
        sa.Column(
            "step_type",
            sa.Text,
            nullable=False,
            comment="StepType 枚举值",
        ),
        sa.Column(
            "status",
            sa.Text,
            nullable=False,
            server_default="PENDING",
            comment="TaskStepStatus 枚举值",
        ),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("completed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("retry_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("error_code", sa.Text, nullable=True),
        sa.Column("error_category", sa.Text, nullable=True),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("error_detail_json", sa.JSON, nullable=True),
        sa.Column(
            "output_ref",
            sa.Text,
            nullable=True,
            comment="步骤产出的引用 key，如 plan_id",
        ),
    )
    op.create_index(
        "idx_steps_task_type",
        "interview_task_steps",
        ["task_id", "step_type"],
    )
    op.create_index(
        "idx_steps_task_status",
        "interview_task_steps",
        ["task_id", "status"],
    )
    op.create_index(
        "idx_steps_error_code",
        "interview_task_steps",
        ["error_code"],
    )

    # ----- task_failure_records (任务失败记录) -----
    op.create_table(
        "task_failure_records",
        sa.Column("failure_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("task_id", sa.Text, nullable=False),
        sa.Column("step_id", sa.Text, nullable=True),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column("attempt_id", sa.Text, nullable=False),
        sa.Column("step_type", sa.Text, nullable=True),
        sa.Column("error_code", sa.Text, nullable=False),
        sa.Column("error_category", sa.Text, nullable=False),
        sa.Column(
            "user_message",
            sa.Text,
            nullable=False,
            comment="面向用户的错误信息（不含密钥/堆栈）",
        ),
        sa.Column(
            "technical_message",
            sa.Text,
            nullable=True,
            comment="面向管理员的排查摘要",
        ),
        sa.Column("retryable", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("recover_action", sa.Text, nullable=True),
        sa.Column(
            "raw_error_ref",
            sa.Text,
            nullable=True,
            comment="受控存储中的详细错误引用",
        ),
        sa.Column("task_status_before", sa.Text, nullable=False),
        sa.Column("task_status_after", sa.Text, nullable=False),
        sa.Column(
            "retry_of_failure_id",
            sa.Text,
            nullable=True,
            comment="若为重试失败，指向被重试的 failure record",
        ),
        sa.Column("resolved_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("resolution", sa.Text, nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "idx_failures_workspace",
        "task_failure_records",
        ["workspace_id", "created_at"],
    )
    op.create_index(
        "idx_failures_task",
        "task_failure_records",
        ["task_id", "created_at"],
    )
    op.create_index(
        "idx_failures_interview_attempt",
        "task_failure_records",
        ["interview_id", "attempt_id"],
    )
    op.create_index(
        "idx_failures_error_code",
        "task_failure_records",
        ["error_code", "created_at"],
    )
    op.create_index(
        "idx_failures_resolved",
        "task_failure_records",
        ["resolved_at"],
    )

    # ----- answer_drafts (回答草稿) -----
    op.create_table(
        "answer_drafts",
        sa.Column("draft_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column("attempt_id", sa.Text, nullable=False),
        sa.Column("question_id", sa.Text, nullable=False),
        sa.Column("content", sa.Text, nullable=False, server_default=""),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    # 唯一约束：同一 attempt 同一题只有一份草稿
    op.create_unique_constraint(
        "uq_draft_attempt_question",
        "answer_drafts",
        ["attempt_id", "question_id"],
    )

    # ----- resume_documents (PDF 简历文档) -----
    op.create_table(
        "resume_documents",
        sa.Column("document_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column(
            "original_filename",
            sa.Text,
            nullable=False,
            comment="用户上传时的原始文件名",
        ),
        sa.Column(
            "storage_uri",
            sa.Text,
            nullable=False,
            comment="使用随机文件名的存储路径",
        ),
        sa.Column(
            "mime_type",
            sa.Text,
            nullable=False,
            server_default="application/pdf",
            comment="只允许 application/pdf",
        ),
        sa.Column("file_size_bytes", sa.Integer, nullable=False),
        sa.Column(
            "sha256",
            sa.Text,
            nullable=False,
            comment="文件 SHA-256 哈希",
        ),
        sa.Column(
            "extracted_text",
            sa.Text,
            nullable=False,
            server_default="",
        ),
        sa.Column(
            "text_extract_status",
            sa.Text,
            nullable=False,
            server_default="PENDING",
            comment="PENDING | SUCCEEDED | EMPTY | FAILED",
        ),
        sa.Column("page_count", sa.Integer, nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_unique_constraint(
        "uq_resume_sha256",
        "resume_documents",
        ["sha256"],
    )

    # ----- resume_profiles (简历画像) -----
    op.create_table(
        "resume_profiles",
        sa.Column("profile_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column("candidate_profile_id", sa.Text, nullable=True),
        sa.Column("candidate_name", sa.Text, nullable=True),
        sa.Column(
            "profile_json",
            sa.JSON,
            nullable=False,
            comment="完整 ResumeProfile JSON",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # ----- jd_profiles (JD 画像) -----
    op.create_table(
        "jd_profiles",
        sa.Column("jd_profile_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column(
            "raw_jd_text",
            sa.Text,
            nullable=False,
            server_default="",
            comment="JD 原始文本",
        ),
        sa.Column(
            "profile_json",
            sa.JSON,
            nullable=False,
            comment="完整 JDProfile JSON",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # ----- candidate_jd_matches (JD/简历匹配) -----
    op.create_table(
        "candidate_jd_matches",
        sa.Column("match_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column(
            "match_json",
            sa.JSON,
            nullable=False,
            comment="完整 CandidateJDMatch JSON",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # ----- interview_plans (面试计划) -----
    op.create_table(
        "interview_plans",
        sa.Column("plan_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column(
            "plan_json",
            sa.JSON,
            nullable=False,
            comment="完整 InterviewPlan JSON",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # ----- interview_questions (面试问题) -----
    op.create_table(
        "interview_questions",
        sa.Column("question_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column("track_id", sa.Text, nullable=False),
        sa.Column(
            "order_index",
            sa.Integer,
            nullable=False,
            server_default="0",
            comment="问题在面试中的顺序号",
        ),
        sa.Column(
            "question_json",
            sa.JSON,
            nullable=False,
            comment="完整 InterviewQuestion JSON",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # ----- answer_turns (问答记录) -----
    op.create_table(
        "answer_turns",
        sa.Column("turn_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column("attempt_id", sa.Text, nullable=False),
        sa.Column("question_id", sa.Text, nullable=False),
        sa.Column(
            "parent_turn_id",
            sa.Text,
            nullable=True,
            comment="上一轮追问的 turn_id，初始回答为 None",
        ),
        sa.Column(
            "speaker",
            sa.Text,
            nullable=False,
            server_default="candidate",
            comment="candidate | interviewer",
        ),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "idx_turns_attempt",
        "answer_turns",
        ["attempt_id", "created_at"],
    )
    op.create_index(
        "idx_turns_question",
        "answer_turns",
        ["question_id", "created_at"],
    )

    # ----- evidence (证据) -----
    op.create_table(
        "evidence",
        sa.Column("evidence_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column("attempt_id", sa.Text, nullable=False),
        sa.Column("question_id", sa.Text, nullable=True),
        sa.Column(
            "dimension",
            sa.Text,
            nullable=False,
            comment="评估维度",
        ),
        sa.Column(
            "polarity",
            sa.Text,
            nullable=False,
            comment="positive | negative | neutral | risk",
        ),
        sa.Column("summary", sa.Text, nullable=False),
        sa.Column(
            "quote",
            sa.Text,
            nullable=True,
            comment="候选人回答原文引用",
        ),
        sa.Column(
            "source_turn_id",
            sa.Text,
            nullable=True,
            comment="证据来源的 turn_id",
        ),
        sa.Column(
            "confidence",
            sa.Float,
            nullable=False,
            server_default="0.5",
            comment="证据置信度 0.0-1.0",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "idx_evidence_attempt",
        "evidence",
        ["attempt_id", "dimension"],
    )

    # ----- evaluation_reports (评估报告) -----
    op.create_table(
        "evaluation_reports",
        sa.Column("report_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column("attempt_id", sa.Text, nullable=False),
        sa.Column("candidate_profile_id", sa.Text, nullable=False),
        sa.Column(
            "overall_score",
            sa.Float,
            nullable=False,
            comment="总分 0.0-10.0",
        ),
        sa.Column(
            "recommendation",
            sa.Text,
            nullable=False,
            comment="strong_recommend | recommend | hold | not_recommend",
        ),
        sa.Column(
            "ended_early",
            sa.Boolean,
            nullable=False,
            server_default="false",
        ),
        sa.Column(
            "report_json",
            sa.JSON,
            nullable=False,
            comment="完整 EvaluationReport JSON",
        ),
        sa.Column(
            "generated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # ----- agent_events (审计事件) -----
    op.create_table(
        "agent_events",
        sa.Column("event_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column("attempt_id", sa.Text, nullable=True),
        sa.Column(
            "event_type",
            sa.Text,
            nullable=False,
            comment="EventType 枚举值",
        ),
        sa.Column(
            "actor",
            sa.Text,
            nullable=False,
            server_default="system",
            comment="事件触发者",
        ),
        sa.Column(
            "payload_json",
            sa.JSON,
            nullable=False,
            server_default="{}",
            comment="事件详情（不含敏感信息）",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "idx_events_interview",
        "agent_events",
        ["interview_id"],
    )
    op.create_index(
        "idx_events_attempt",
        "agent_events",
        ["attempt_id"],
    )
    op.create_index(
        "idx_events_type",
        "agent_events",
        ["event_type"],
    )

    # ----- knowledge_queries (知识查询记录) -----
    op.create_table(
        "knowledge_queries",
        sa.Column("query_id", sa.Text, primary_key=True),
        sa.Column("workspace_id", sa.Text, nullable=False),
        sa.Column("interview_id", sa.Text, nullable=False),
        sa.Column("attempt_id", sa.Text, nullable=True),
        sa.Column(
            "purpose",
            sa.Text,
            nullable=False,
            comment="KnowledgePurpose 枚举值",
        ),
        sa.Column(
            "request_json",
            sa.JSON,
            nullable=False,
            comment="KnowledgeRequest JSON",
        ),
        sa.Column(
            "response_json",
            sa.JSON,
            nullable=False,
            comment="KnowledgeContext JSON",
        ),
        sa.Column(
            "provider_name",
            sa.Text,
            nullable=False,
            server_default="noop",
            comment="KnowledgeProvider 名称",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )


# =============================================================================
# downgrade: 按创建顺序逆序删除所有表
# =============================================================================


def downgrade() -> None:
    """回滚所有创建的表——按创建顺序逆序删除，drop_table 会自动处理关联索引和约束。"""
    op.drop_table("knowledge_queries")
    op.drop_table("agent_events")
    op.drop_table("evaluation_reports")
    op.drop_table("evidence")
    op.drop_table("answer_turns")
    op.drop_table("interview_questions")
    op.drop_table("interview_plans")
    op.drop_table("candidate_jd_matches")
    op.drop_table("jd_profiles")
    op.drop_table("resume_profiles")
    op.drop_table("resume_documents")
    op.drop_table("answer_drafts")
    op.drop_table("task_failure_records")
    op.drop_table("interview_task_steps")
    op.drop_table("interview_tasks")
    op.drop_table("interview_attempts")
    op.drop_table("profile_update_suggestions")
    op.drop_table("candidate_profile_revisions")
    op.drop_table("candidate_memory_items")
    op.drop_table("candidate_profiles")
    op.drop_table("interview_sessions")
    op.drop_table("llm_model_configs")
    op.drop_table("workspaces")
