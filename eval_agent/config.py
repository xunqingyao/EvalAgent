"""
EvalAgent 统一配置模块。

所有配置项通过环境变量或 .env 文件注入，不硬编码默认连接信息和密钥。
使用 pydantic-settings 实现类型安全、校验和自动环境变量映射。
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class EvalAgentConfig(BaseSettings):
    """
    EvalAgent 全局配置。

    所有配置项都可通过环境变量或 .env 文件设置。
    配置项命名规则：环境变量名 = 大写蛇形命名，例如 APP_ENV → app_env。

    部署模式影响：
    - self_hosted: 使用 default workspace，用户自己配置模型
    - hosted_service: 多 workspace 隔离，平台可提供模型配置
    """

    # =========================================================================
    # 配置加载方式：优先读取 .env 文件，其次读取环境变量
    # env_file 指向项目根目录的 .env 文件
    # =========================================================================
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # 忽略未知环境变量，避免启动失败
    )

    # =========================================================================
    # 运行环境
    # =========================================================================

    app_env: Literal["development", "staging", "production"] = "development"
    """应用运行环境。development 时启用详细日志和热重载。"""

    deployment_mode: Literal["self_hosted", "hosted_service"] = "self_hosted"
    """
    部署形态。
    - self_hosted: 自部署，使用 default workspace
    - hosted_service: 托管服务，多 workspace 隔离
    """

    # =========================================================================
    # 服务绑定
    # =========================================================================

    host: str = "127.0.0.1"
    """服务监听地址。"""

    port: int = 8900
    """服务监听端口。"""

    public_base_url: str = "http://127.0.0.1:8900"
    """
    候选人链接的域名前缀。
    自部署时设置为部署服务器的对外域名或 IP。
    托管服务时由平台统一配置。
    """

    # =========================================================================
    # Workspace
    # =========================================================================

    default_workspace_id: str = "default"
    """自部署模式下的默认 workspace ID。"""

    # =========================================================================
    # 数据库与缓存
    # 只支持 PostgreSQL + Redis，不提供 SQLite 降级
    # =========================================================================

    storage_backend: Literal["postgresql"] = "postgresql"
    """存储后端，固定为 postgresql。"""

    database_url: str = (
        "postgresql://eval_agent:eval_agent@127.0.0.1:5432/eval_agent"
    )
    """
    PostgreSQL 连接串。
    格式: postgresql://user:password@host:port/database
    asyncpg 驱动会自动适配为 postgresql+asyncpg:// 格式。
    """

    redis_url: str = "redis://127.0.0.1:6379/0"
    """Redis 连接串。"""

    # =========================================================================
    # 文件上传
    # =========================================================================

    upload_dir: str = "workspace/uploads"
    """
    PDF 简历上传目录。
    相对于项目根目录，或使用绝对路径。
    不在静态文件服务路径下，避免直接 URL 访问。
    """

    max_pdf_size_mb: int = 10
    """PDF 上传文件大小上限（MB）。"""

    # =========================================================================
    # 模型配置
    # =========================================================================

    llm_provider_type: Literal["openai_compatible"] = "openai_compatible"
    """模型协议类型，当前仅支持 openai_compatible。"""

    allow_user_model_config: bool = True
    """是否允许用户自带 OpenAI-compatible 模型配置。"""

    allow_platform_model_config: bool = False
    """是否允许使用平台提供的模型配置。托管服务模式下一般为 true。"""

    default_platform_model_config_id: str | None = None
    """托管服务下的默认平台模型配置 ID，自部署模式下不使用。"""

    model_validation_timeout_seconds: int = 15
    """模型配置验证的超时时间（秒）。验证时发一次轻量请求。"""

    api_key_encryption_key_env: str = "EVAL_AGENT_KEY_ENCRYPTION_SECRET"
    """
    用于 API Key 加密的环境变量名。
    系统启动时从该环境变量读取加密密钥，不作为实际密钥存储。
    """

    # =========================================================================
    # Knowledge Provider
    # =========================================================================

    knowledge_provider: Literal["noop"] = "noop"
    """知识库 provider 类型。默认 noop，永远返回空。"""

    # =========================================================================
    # 面试控制
    # =========================================================================

    default_duration_minutes: int = 45
    """默认面试时长（分钟），创建面试时可覆盖。"""

    default_task_max_retries: int = 2
    """task step 默认最大重试次数。"""

    retryable_task_error_codes: list[str] = [
        "MODEL_RATE_LIMITED",
        "MODEL_TIMEOUT",
        "MODEL_SCHEMA_INVALID",
        "RESUME_EXTRACT_FAILED",
        "JD_EXTRACT_FAILED",
        "CANDIDATE_MATCH_FAILED",
        "PLAN_GENERATION_FAILED",
        "ANSWER_ANALYSIS_FAILED",
        "FOLLOWUP_GENERATION_FAILED",
        "EVIDENCE_COLLECT_FAILED",
        "EVALUATION_FAILED",
        "REPORT_RENDER_FAILED",
        "PROFILE_UPDATE_FAILED",
        "STORAGE_WRITE_FAILED",
    ]
    """可重试的 task error code 列表。不在列表内的错误默认不可重试。"""

    max_follow_ups_per_question: int = 2
    """每道题最多追问轮数。"""

    # =========================================================================
    # 暂停策略
    # =========================================================================

    allow_pause: bool = True
    """是否允许候选人暂停面试。"""

    max_pause_count: int = 2
    """单次面试最多暂停次数。"""

    max_pause_minutes: int = 10
    """单次暂停最长分钟数，超过后自动恢复计时或过期。"""

    # =========================================================================
    # 重开策略
    # =========================================================================

    allow_restart: bool = True
    """是否允许候选人重开新的 attempt。"""

    max_attempts: int = 2
    """单个面试链接最大 attempt 次数。"""

    restart_reuses_plan: bool = True
    """重开时是否复用原面试计划。true=复用计划，false=重新生成计划。"""

    # =========================================================================
    # 断线处理
    # =========================================================================

    browser_close_pauses_timer: bool = False
    """关闭浏览器是否自动暂停计时。默认不暂停，以服务端计时为准。"""

    disconnected_grace_seconds: int = 0
    """
    断线宽限时间（秒）。
    0 表示不启用宽限，断线后计时继续。
    >0 表示断线后宽限 N 秒，超时未重连则按过期策略处理。
    """

    # =========================================================================
    # 候选人画像
    # =========================================================================

    candidate_profile_enabled: bool = True
    """是否启用候选人长期画像功能。"""

    profile_memory_auto_apply: bool = True
    """面试完成后是否自动将系统生成的 memory 写入候选人画像。"""

    profile_summary_max_items: int = 12
    """候选人画像摘要最多包含的 memory item 数量，用于 Planner 上下文裁剪。"""

    # =========================================================================
    # 可观测性
    # =========================================================================

    otel_enabled: bool = True
    """是否启用 OpenTelemetry。"""

    otel_exporter: Literal["console", "otlp"] = "console"
    """OpenTelemetry 导出方式。console 输出到标准输出，otlp 发送到 collector。"""

    # =========================================================================
    # 数据保留
    # =========================================================================

    retention_days: int = 180
    """数据保留天数。超过此天数的面试记录、报告和上传文件可被清理。"""

    # =========================================================================
    # 辅助方法
    # =========================================================================

    @property
    def effective_database_url(self) -> str:
        """
        返回适配 asyncpg 驱动的数据库连接串。

        SQLAlchemy async 模式下需要使用 asyncpg 驱动。
        将 postgresql:// 替换为 postgresql+asyncpg://。
        """
        if "asyncpg" in self.database_url:
            return self.database_url
        return self.database_url.replace(
            "postgresql://", "postgresql+asyncpg://", 1
        )

    @property
    def is_self_hosted(self) -> bool:
        """是否为自部署模式。"""
        return self.deployment_mode == "self_hosted"

    @property
    def is_hosted_service(self) -> bool:
        """是否为托管服务模式。"""
        return self.deployment_mode == "hosted_service"

    @property
    def upload_path(self) -> Path:
        """上传目录的 Path 对象，创建面试时会按需创建目录。"""
        return Path(self.upload_dir)

    def validate_deployment_mode(self) -> None:
        """
        校验部署模式与 workspace 配置的一致性。

        自部署模式必须有 default_workspace_id。
        托管服务模式不应依赖固定默认 workspace。

        Raises:
            ValueError: 配置不合法时抛出。
        """
        if self.deployment_mode == "self_hosted" and not self.default_workspace_id:
            raise ValueError(
                "self_hosted 模式下 default_workspace_id 不能为空"
            )


# =============================================================================
# 配置实例工厂函数
# =============================================================================


def load_config(
    *,
    env_file: str | None = ".env",
    **overrides,
) -> EvalAgentConfig:
    """
    加载应用配置。

    加载优先级（由低到高）：
    1. 代码中的默认值
    2. .env 文件
    3. 系统环境变量
    4. overrides 参数（用于测试或编程式覆盖）

    Args:
        env_file: .env 文件路径，None 表示不加载 .env 文件。
        **overrides: 需要覆盖的配置项，传入后优先级最高。

    Returns:
        经过校验的 EvalAgentConfig 实例。

    Raises:
        ValueError: 配置校验失败时抛出。
    """
    # 构建 SettingsConfigDict，控制是否加载 .env 文件
    if env_file is not None:
        config_dict = {"env_file": env_file, "env_file_encoding": "utf-8", "extra": "ignore"}
    else:
        config_dict = {"env_file": None, "extra": "ignore"}

    model_config = SettingsConfigDict(**config_dict)

    try:
        # 使用临时子类注入 config_dict，避免修改全局 SettingsConfigDict
        config_class = type(
            "_Config",
            (EvalAgentConfig,),
            {"model_config": model_config},
        )
        config = config_class(**overrides)  # type: ignore[call-arg]
    except ValidationError as exc:
        raise ValueError(f"配置校验失败: {exc}") from exc

    # 校验部署模式与 workspace 一致性
    config.validate_deployment_mode()

    return config


# =============================================================================
# 全局配置实例
# 应用启动时调用 load_config() 创建，不应直接使用此模块级变量
# =============================================================================

_config: EvalAgentConfig | None = None


def get_config() -> EvalAgentConfig:
    """
    获取全局配置实例。

    首次调用时必须先通过 init_config() 初始化。
    后续调用返回同一实例。

    Returns:
        全局唯一 EvalAgentConfig 实例。

    Raises:
        RuntimeError: 配置未初始化时抛出。
    """
    if _config is None:
        raise RuntimeError(
            "配置未初始化，请在应用启动时先调用 init_config()"
        )
    return _config


def init_config(
    *,
    env_file: str | None = ".env",
    **overrides,
) -> EvalAgentConfig:
    """
    初始化全局配置，应用启动时调用一次。

    同时设置全局 _config 实例，后续通过 get_config() 获取。

    Args:
        env_file: .env 文件路径。
        **overrides: 需要覆盖的配置项。

    Returns:
        初始化后的 EvalAgentConfig 实例。
    """
    global _config
    _config = load_config(env_file=env_file, **overrides)
    return _config
