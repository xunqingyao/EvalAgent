"""
用户模型和用户服务。

自部署模式下用户管理简化（本地管理员账户）。
托管服务模式下将扩展为完整的多租户用户体系。

当前阶段聚焦于 Workspace + 权限基础设施，
用户认证的完整实现（JWT/OAuth）在后续阶段补充。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, UTC
from typing import Literal

# =============================================================================
# 用户角色定义
# =============================================================================

UserRole = Literal["admin", "interviewer", "viewer"]
"""
系统用户角色：

- admin: 管理员，可以创建面试、查看所有报告、管理候选人画像、配置模型
- interviewer: 面试官，可以查看分配的面试和报告
- viewer: 只读角色，只能查看被授权的报告
"""

@dataclass(slots=True)
class User:
    """
    系统用户。

    自部署模式下通常只有一个 admin 用户。
    托管服务模式下每个 workspace 可以有多个用户。

    Attributes:
        user_id: 用户唯一 ID。
        email: 登录邮箱。
        display_name: 显示名称。
        role: 用户角色。
        workspace_id: 归属 workspace ID。
        is_active: 是否启用。
        created_at: 创建时间。
    """

    user_id: str
    email: str
    display_name: str = ""
    role: UserRole = "admin"
    workspace_id: str = ""
    is_active: bool = True
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


# =============================================================================
# 简单用户存储（自部署模式用）
# =============================================================================

# 自部署模式下的默认管理员
DEFAULT_ADMIN = User(
    user_id="admin_00000000",
    email="admin@evalagent.local",
    display_name="管理员",
    role="admin",
    workspace_id="default",
)
"""自部署模式的默认管理员用户。"""
