"""
EvalAgent 配置模块测试。

覆盖：
- 默认值载入
- 环境变量覆盖
- 部署模式校验
- effective_database_url 转换
- 关键字段合法性
"""

import os
import tempfile
from pathlib import Path

import pytest

from eval_agent.config import EvalAgentConfig, load_config, init_config


# =============================================================================
# 辅助函数：创建临时 .env 文件
# =============================================================================


def _write_env(content: str) -> str:
    """
    将字符串写入临时 .env 文件，返回文件路径。

    Args:
        content: .env 文件内容。

    Returns:
        临时文件的完整路径。
    """
    tmp = tempfile.NamedTemporaryFile(
        mode="w", suffix=".env", delete=False, encoding="utf-8"
    )
    tmp.write(content)
    tmp.close()
    return tmp.name


# =============================================================================
# 默认值测试
# =============================================================================


class TestDefaultValues:
    """测试所有配置项都有合法默认值。"""

    def test_default_app_env_is_development(self):
        """默认运行环境为 development。"""
        config = load_config(env_file=None)
        assert config.app_env == "development"

    def test_default_deployment_mode_is_self_hosted(self):
        """默认部署模式为自部署。"""
        config = load_config(env_file=None)
        assert config.deployment_mode == "self_hosted"

    def test_default_host_and_port(self):
        """默认绑定 127.0.0.1:8900。"""
        config = load_config(env_file=None)
        assert config.host == "127.0.0.1"
        assert config.port == 8900

    def test_default_storage_backend_is_postgresql(self):
        """默认存储后端必须是 postgresql，不能是 sqlite。"""
        config = load_config(env_file=None)
        assert config.storage_backend == "postgresql"
        # 确保配置中不存在 sqlite 字样
        assert "sqlite" not in config.storage_backend.lower()

    def test_default_knowledge_provider_is_noop(self):
        """默认知识库 provider 是 noop。"""
        config = load_config(env_file=None)
        assert config.knowledge_provider == "noop"

    def test_default_llm_provider_is_openai_compatible(self):
        """默认 LLM provider 是 openai_compatible。"""
        config = load_config(env_file=None)
        assert config.llm_provider_type == "openai_compatible"

    def test_default_retryable_codes_are_set(self):
        """默认重试错误码列表不为空，核心错误码在其中。"""
        config = load_config(env_file=None)
        assert "MODEL_RATE_LIMITED" in config.retryable_task_error_codes
        assert "PLAN_GENERATION_FAILED" in config.retryable_task_error_codes
        assert len(config.retryable_task_error_codes) > 5

    def test_default_duration_is_45_minutes(self):
        """默认面试时长 45 分钟。"""
        config = load_config(env_file=None)
        assert config.default_duration_minutes == 45


# =============================================================================
# 环境变量覆盖测试
# =============================================================================


class TestEnvOverride:
    """测试环境变量可以正确覆盖默认值。"""

    def test_env_overrides_app_env(self, monkeypatch):
        """APP_ENV=production 覆盖默认 development。"""
        monkeypatch.setenv("APP_ENV", "production")
        config = load_config(env_file=None)
        assert config.app_env == "production"

    def test_env_overrides_deployment_mode(self, monkeypatch):
        """DEPLOYMENT_MODE=hosted_service 覆盖默认 self_hosted。"""
        monkeypatch.setenv("DEPLOYMENT_MODE", "hosted_service")
        config = load_config(env_file=None)
        assert config.deployment_mode == "hosted_service"

    def test_env_overrides_port(self, monkeypatch):
        """PORT 环境变量覆盖默认 8900。"""
        monkeypatch.setenv("PORT", "9999")
        config = load_config(env_file=None)
        assert config.port == 9999

    def test_env_overrides_database_url(self, monkeypatch):
        """DATABASE_URL 环境变量覆盖默认连接串。"""
        custom_url = "postgresql://user:pass@db.example.com:5432/eval"
        monkeypatch.setenv("DATABASE_URL", custom_url)
        config = load_config(env_file=None)
        assert config.database_url == custom_url


# =============================================================================
# .env 文件载入测试
# =============================================================================


class TestDotenvLoading:
    """测试 .env 文件载入。"""

    def test_dotenv_overrides_defaults(self):
        """.env 文件中的值覆盖默认值。"""
        env_content = "APP_ENV=staging\nPORT=7777\n"
        env_path = _write_env(env_content)
        try:
            config = load_config(env_file=env_path)
            assert config.app_env == "staging"
            assert config.port == 7777
        finally:
            os.unlink(env_path)

    def test_explicit_overrides_beat_dotenv(self):
        """编程式 overrides 优先级高于 .env 文件。"""
        env_content = "PORT=7777\n"
        env_path = _write_env(env_content)
        try:
            config = load_config(env_file=env_path, port=1234)
            assert config.port == 1234
        finally:
            os.unlink(env_path)

    def test_env_file_none_skips_dotenv(self):
        """env_file=None 时不读取 .env 文件。"""
        config = load_config(env_file=None)
        # 应使用默认值，不会报文件不存在的错误
        assert config.app_env == "development"


# =============================================================================
# 部署模式校验测试
# =============================================================================


class TestDeploymentMode:
    """测试部署模式相关行为。"""

    def test_self_hosted_mode_enforces_default_workspace_id(self):
        """自部署模式不允许 default_workspace_id 为空。"""
        with pytest.raises(ValueError):
            # 直接用不合法配置构造
            config = EvalAgentConfig(
                deployment_mode="self_hosted",
                default_workspace_id="",
            )
            config.validate_deployment_mode()

    def test_hosted_service_accepts_no_default(self):
        """托管服务模式下不要求 default_workspace_id 有值。"""
        # hosted_service 使用自定义 workspace，无需校验 default
        config = load_config(
            env_file=None,
            deployment_mode="hosted_service",
            default_workspace_id="",
        )
        # 不抛异常
        assert config.is_hosted_service

    def test_is_self_hosted_property(self):
        """is_self_hosted 属性正确反映部署模式。"""
        config = load_config(env_file=None, deployment_mode="self_hosted")
        assert config.is_self_hosted is True
        assert config.is_hosted_service is False

    def test_is_hosted_service_property(self):
        """is_hosted_service 属性正确反映部署模式。"""
        config = load_config(env_file=None, deployment_mode="hosted_service")
        assert config.is_hosted_service is True
        assert config.is_self_hosted is False

    def test_invalid_deployment_mode_rejected(self):
        """非法部署模式被 pydantic 拒绝。"""
        with pytest.raises(ValueError):
            load_config(env_file=None, deployment_mode="invalid_mode")


# =============================================================================
# effective_database_url 测试
# =============================================================================


class TestEffectiveDatabaseUrl:
    """测试 asyncpg 适配 URL 转换。"""

    def test_converts_postgresql_to_asyncpg(self):
        """postgresql:// 转换为 postgresql+asyncpg://。"""
        config = load_config(env_file=None)
        # 默认 URL 以 postgresql:// 开头，转换后应包含 asyncpg
        effective = config.effective_database_url
        assert effective.startswith("postgresql+asyncpg://")

    def test_preserves_already_converted_url(self):
        """已经是 asyncpg URL 时不重复转换。"""
        # 用 overrides 模拟一个已经包含 asyncpg 的 URL
        url = "postgresql+asyncpg://user:pass@host/db"
        config = load_config(env_file=None, database_url=url)
        assert config.effective_database_url == url

    def test_conversion_preserves_credentials(self):
        """URL 转换后用户名密码不丢失。"""
        url = "postgresql://myuser:mypass@myhost:5432/mydb"
        config = load_config(env_file=None, database_url=url)
        effective = config.effective_database_url
        # 替换后仍包含原始凭证信息
        assert "myuser:mypass@" in effective
        assert "myhost:5432/mydb" in effective


# =============================================================================
# 全局配置实例测试
# =============================================================================


class TestGlobalConfig:
    """测试 get_config / init_config 全局实例管理。"""

    def test_get_config_before_init_raises(self):
        """未初始化时调用 get_config 抛出 RuntimeError。"""
        # 注意：如果其他测试先跑过 init_config，_config 可能已有值
        # 这里直接测试 RuntimeError 的触发条件
        from eval_agent import config as config_module
        saved = config_module._config
        config_module._config = None
        try:
            with pytest.raises(RuntimeError, match="配置未初始化"):
                config_module.get_config()
        finally:
            config_module._config = saved

    def test_init_config_sets_global(self):
        """init_config 后 get_config 返回同一实例。"""
        cfg = init_config(env_file=None, deployment_mode="self_hosted")
        from eval_agent.config import get_config
        assert get_config() is cfg
        assert get_config().deployment_mode == "self_hosted"

    def test_init_config_overrides_work(self):
        """init_config 支持 overrides 参数。"""
        cfg = init_config(env_file=None, max_attempts=99)
        assert cfg.max_attempts == 99


# =============================================================================
# 禁止项检查
# =============================================================================


class TestForbiddenPatterns:
    """确保配置中不出现禁止项。"""

    def test_no_sqlite_anywhere(self):
        """配置字符串中不允许出现 sqlite。"""
        config = load_config(env_file=None)
        # 遍历 model_fields 检查所有 str 类型字段（避免 dir() 触发 Pydantic 废弃警告）
        for name, field_info in type(config).model_fields.items():
            value = getattr(config, name)
            if isinstance(value, str):
                assert "sqlite" not in value.lower(), (
                    f"字段 {name} 包含 sqlite: {value}"
                )

    def test_upload_dir_not_in_static(self):
        """上传目录不在常见静态目录下。"""
        config = load_config(env_file=None)
        upload = config.upload_dir.lower()
        assert "static" not in upload
        assert "public" not in upload
