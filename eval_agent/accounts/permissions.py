"""
权限定义和校验。

权限模型：
- admin: 完全访问（创建面试、查看所有报告、管理画像、管理配置）
- interviewer: 可以查看分配的面试和报告
- viewer: 只读访问被授权的报告
- candidate: 候选人通过 token 访问自己的面试（不要求登录）

权限校验不在此模块连接数据库，仅做角色→权限映射和判断逻辑。
实际的跨 workspace 隔离由 tenancy.py 中间件负责。
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from eval_agent.accounts.users import UserRole


# =============================================================================
# 权限动作枚举
# =============================================================================


class Permission(StrEnum):
    """
    系统权限动作枚举。

    每个 API 端点对应一个或多个权限。
    """

    # --- 面试管理 ---
    INTERVIEW_CREATE = "interview:create"
    """创建面试（上传 PDF、输入 JD、配置模型）。"""

    INTERVIEW_READ = "interview:read"
    """查看面试详情和状态。"""

    INTERVIEW_LIST = "interview:list"
    """列出 workspace 下的面试列表。"""

    INTERVIEW_DELETE = "interview:delete"
    """删除面试（管理员）。"""

    # --- 报告 ---
    REPORT_READ = "report:read"
    """查看评估报告。"""

    REPORT_LIST = "report:list"
    """列出所有报告。"""

    # --- 候选人画像 ---
    CANDIDATE_READ = "candidate:read"
    """查看候选人画像。"""

    CANDIDATE_EDIT = "candidate:edit"
    """编辑候选人画像和长期记忆。"""

    CANDIDATE_DELETE = "candidate:delete"
    """删除候选人画像。"""

    # --- 模型配置 ---
    MODEL_CONFIG_CREATE = "model_config:create"
    """创建模型配置。"""

    MODEL_CONFIG_READ = "model_config:read"
    """查看模型配置（不含密钥）。"""

    MODEL_CONFIG_DELETE = "model_config:delete"
    """删除模型配置。"""

    MODEL_CONFIG_VALIDATE = "model_config:validate"
    """验证模型配置。"""

    # --- Task 管理 ---
    TASK_READ = "task:read"
    """查看 task 状态和 failure records。"""

    TASK_RETRY = "task:retry"
    """重试失败的 task step。"""

    TASK_RESOLVE = "task:resolve"
    """手动解决失败。"""

    # --- Workspace 管理 ---
    WORKSPACE_READ = "workspace:read"
    """查看 workspace 信息。"""

    WORKSPACE_EDIT = "workspace:edit"
    """编辑 workspace 配置。"""


# =============================================================================
# 角色 → 权限 映射
# =============================================================================


# admin 角色拥有所有权限
ADMIN_PERMISSIONS: frozenset[Permission] = frozenset(Permission)

# interviewer 角色权限
INTERVIEWER_PERMISSIONS: frozenset[Permission] = frozenset({
    Permission.INTERVIEW_READ,
    Permission.INTERVIEW_LIST,
    Permission.REPORT_READ,
    Permission.REPORT_LIST,
    Permission.CANDIDATE_READ,
    Permission.MODEL_CONFIG_READ,
    Permission.TASK_READ,
    Permission.WORKSPACE_READ,
})

# viewer 角色权限（只读）
VIEWER_PERMISSIONS: frozenset[Permission] = frozenset({
    Permission.INTERVIEW_READ,
    Permission.INTERVIEW_LIST,
    Permission.REPORT_READ,
    Permission.REPORT_LIST,
    Permission.CANDIDATE_READ,
    Permission.TASK_READ,
    Permission.WORKSPACE_READ,
})

# 角色到权限的映射表
ROLE_PERMISSIONS: dict[UserRole, frozenset[Permission]] = {
    "admin": ADMIN_PERMISSIONS,
    "interviewer": INTERVIEWER_PERMISSIONS,
    "viewer": VIEWER_PERMISSIONS,
}


def get_permissions(role: UserRole) -> frozenset[Permission]:
    """
    获取指定角色的权限集合。

    Args:
        role: 用户角色。

    Returns:
        该角色拥有的权限集合。
    """
    return ROLE_PERMISSIONS.get(role, frozenset())


def has_permission(role: UserRole, permission: Permission) -> bool:
    """
    检查指定角色是否拥有某项权限。

    Args:
        role: 用户角色。
        permission: 权限动作枚举。

    Returns:
        True 表示有权限。
    """
    return permission in get_permissions(role)
