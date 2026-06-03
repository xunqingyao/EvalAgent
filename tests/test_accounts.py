"""
Accounts / Workspace / Auth / Permissions 测试。

覆盖：
- ensure_default_workspace 幂等性
- TenancyMiddleware 解析逻辑
- 权限映射和校验
- 候选人 token 哈希计算
"""

import hashlib

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = pytest.mark.integration


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
async def db_session():
    from eval_agent.config import init_config
    from eval_agent.persistence.postgres import init_db, close_db
    init_config(env_file=".env")
    session_factory = init_db()
    async with session_factory() as session:
        yield session
    await close_db()


@pytest.fixture
async def client():
    """FastAPI 测试客户端（需要先初始化配置和数据库）。"""
    from eval_agent.config import init_config
    from eval_agent.persistence.postgres import init_db, close_db
    from eval_agent.cache.redis import RedisClientProvider
    init_config(env_file=".env")
    init_db()
    RedisClientProvider.init()
    from eval_agent.api.main import app
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    await close_db()


# =============================================================================
# Workspace 初始化测试
# =============================================================================


class TestEnsureDefaultWorkspace:
    """测试 default workspace 的幂等创建。"""

    @pytest.mark.asyncio
    async def test_create_default_workspace(self, db_session):
        """ensure_default_workspace 创建 default workspace。"""
        from eval_agent.accounts.workspaces import ensure_default_workspace
        ws = await ensure_default_workspace(db_session)
        assert ws is not None
        assert ws.workspace_id == "default"
        assert ws.deployment_mode == "self_hosted"

    @pytest.mark.asyncio
    async def test_ensure_is_idempotent(self, db_session):
        """多次调用 ensure_default_workspace 不报错。"""
        from eval_agent.accounts.workspaces import ensure_default_workspace
        ws1 = await ensure_default_workspace(db_session)
        ws2 = await ensure_default_workspace(db_session)
        assert ws1.workspace_id == ws2.workspace_id


# =============================================================================
# Tenancy 中间件测试
# =============================================================================


class TestWorkspaceContext:
    """测试 WorkspaceContext 数据类。"""

    def test_default_context_values(self):
        """WorkspaceContext 默认值。"""
        from eval_agent.accounts.tenancy import WorkspaceContext
        ctx = WorkspaceContext(workspace_id="ws_1")
        assert ctx.workspace_id == "ws_1"
        assert ctx.is_admin is False
        assert ctx.is_candidate is False
        assert ctx.source == "default"


# =============================================================================
# 权限测试
# =============================================================================


class TestPermissions:
    """测试权限映射和校验。"""

    def test_admin_has_all_permissions(self):
        """admin 拥有所有权限。"""
        from eval_agent.accounts.permissions import (
            Permission,
            get_permissions,
        )
        perms = get_permissions("admin")
        assert len(perms) == len(Permission)
        for p in Permission:
            assert p in perms

    def test_interviewer_can_read_not_create(self):
        """interviewer 可以查看但不可以创建面试。"""
        from eval_agent.accounts.permissions import (
            Permission,
            has_permission,
        )
        assert has_permission("interviewer", Permission.INTERVIEW_READ) is True
        assert has_permission("interviewer", Permission.INTERVIEW_CREATE) is False

    def test_viewer_is_readonly(self):
        """viewer 只有只读权限。"""
        from eval_agent.accounts.permissions import (
            Permission,
            has_permission,
        )
        assert has_permission("viewer", Permission.REPORT_READ) is True
        assert has_permission("viewer", Permission.CANDIDATE_EDIT) is False
        assert has_permission("viewer", Permission.MODEL_CONFIG_CREATE) is False

    def test_unknown_role_has_no_permissions(self):
        """未知角色无权限。"""
        from eval_agent.accounts.permissions import get_permissions
        perms = get_permissions("unknown_role")  # type: ignore
        assert len(perms) == 0


# =============================================================================
# Token 哈希测试
# =============================================================================


class TestTokenHashing:
    """测试候选人 token 哈希。"""

    def test_hash_is_deterministic(self):
        """相同 token 产生相同哈希。"""
        from eval_agent.api.auth import _hash_token
        h1 = _hash_token("test_token_abc")
        h2 = _hash_token("test_token_abc")
        assert h1 == h2

    def test_hash_is_unique(self):
        """不同 token 产生不同哈希。"""
        from eval_agent.api.auth import _hash_token
        h1 = _hash_token("token_a")
        h2 = _hash_token("token_b")
        assert h1 != h2

    def test_hash_is_sha256_hex(self):
        """哈希为标准 SHA-256 64 位 hex 字符串。"""
        from eval_agent.api.auth import _hash_token
        h = _hash_token("test")
        assert len(h) == 64
        assert all(c in "0123456789abcdef" for c in h)


# =============================================================================
# API 路由测试
# =============================================================================


class TestHealthEndpoint:
    """测试健康检查 API。"""

    @pytest.mark.asyncio
    async def test_health_returns_200(self, client):
        """GET /api/health 返回 200。"""
        response = await client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "app_env" in data
        assert "deployment_mode" in data


class TestWorkspaceRoutes:
    """测试 workspace 管理 API。"""

    @pytest.mark.asyncio
    async def test_get_default_workspace(self, client, db_session):
        """GET /api/admin/workspaces/default 返回 default workspace。"""
        # 确保 default workspace 存在
        from eval_agent.accounts.workspaces import ensure_default_workspace
        await ensure_default_workspace(db_session)

        response = await client.get("/api/admin/workspaces/default")
        assert response.status_code == 200
        data = response.json()
        assert data["workspace_id"] == "default"
        assert data["deployment_mode"] == "self_hosted"

    @pytest.mark.asyncio
    async def test_get_workspace_by_id(self, client):
        """GET /api/admin/workspaces/default 返回 workspace 详情。"""
        response = await client.get("/api/admin/workspaces/default")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] is not None

    @pytest.mark.asyncio
    async def test_create_workspace_rejected_in_self_hosted(self, client):
        """自部署模式 POST /api/admin/workspaces 返回 400。"""
        response = await client.post("/api/admin/workspaces", json={
            "name": "Test",
            "owner_user_id": "user_1",
        })
        assert response.status_code == 400
        data = response.json()
        assert "自部署" in data["detail"]


# =============================================================================
# API schemas 测试
# =============================================================================


class TestApiSchemas:
    """测试 API request/response schema 校验。"""

    def test_create_interview_request_validation(self):
        """CreateInterviewRequest 必填字段校验。"""
        from pydantic import ValidationError
        from eval_agent.api.schemas import CreateInterviewRequest
        # 至少需要 jd_text, position_title, model_* 字段
        with pytest.raises(ValidationError):
            CreateInterviewRequest.model_validate({})  # 缺少必填字段

    def test_validate_model_config_request(self):
        """ValidateModelConfigRequest 正常构造。"""
        from eval_agent.api.schemas import ValidateModelConfigRequest
        req = ValidateModelConfigRequest.model_validate({
            "base_url": "https://api.example.com/v1",
            "api_key": "sk-test",
            "model": "gpt-4",
        })
        assert req.base_url == "https://api.example.com/v1"
        assert req.model == "gpt-4"

    def test_error_response(self):
        """ErrorResponse 正常构造。"""
        from eval_agent.api.schemas import ErrorResponse
        err = ErrorResponse.model_validate({
            "detail": "面试不存在",
            "error_code": "NOT_FOUND",
        })
        assert err.detail == "面试不存在"
        assert err.error_code == "NOT_FOUND"


# =============================================================================
# 用户模型测试
# =============================================================================


class TestUserModel:
    """测试 User 数据类。"""

    def test_default_admin_exists(self):
        """DEFAULT_ADMIN 存在且角色正确。"""
        from eval_agent.accounts.users import DEFAULT_ADMIN
        assert DEFAULT_ADMIN.role == "admin"
        assert DEFAULT_ADMIN.workspace_id == "default"
        assert DEFAULT_ADMIN.is_active is True
