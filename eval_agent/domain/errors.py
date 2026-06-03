"""
EvalAgent 领域错误定义。

所有底层异常（HTTP 错误、LLM 调用失败、存储异常等）都必须映射为统一 TaskError，
才能写入 TaskFailureRecord 和传递给 API 层。

原则：
- 不向 Controller 直接冒泡底层异常（如 httpx.HTTPError, asyncpg.Error）
- user_message 面向用户，不包含密钥、堆栈、完整 prompt
- technical_message 面向管理员，只存排查摘要
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from eval_agent.domain.enums import ErrorCategory, ErrorCode, RecoverAction


@dataclass(slots=True)
class TaskError:
    """
    服务层内部错误归一化结构。

    所有底层异常通过 error_mapper 映射为此结构，
    然后由 TaskService.fail_step() 写入 TaskFailureRecord。

    Attributes:
        error_code: 统一错误码（枚举值）。
        error_category: 错误分类，用于管理端展示和运维排查。
        user_message: 面向用户展示的错误信息，不能包含密钥、堆栈、完整 prompt。
        technical_message: 面向管理员的排查摘要。
        retryable: 是否可重试。
        recover_action: 推荐的恢复动作。
        safe_detail_json: 面向前端的额外信息（不含敏感数据）。
        raw_error_ref: 指向受控存储的详细错误对象引用。
    """

    error_code: ErrorCode
    """统一错误码。"""

    error_category: ErrorCategory
    """错误分类。"""

    user_message: str
    """面向用户的错误信息。不能包含 API Key、完整堆栈、完整 prompt。"""

    technical_message: str | None = None
    """面向管理员的排查摘要。可包含 HTTP 状态码、字段名、异常类型。"""

    retryable: bool = False
    """此错误是否支持重试。"""

    recover_action: RecoverAction | None = None
    """推荐的恢复动作。"""

    safe_detail_json: dict[str, object] | None = None
    """安全的错误详情，可在管理端展示。"""

    raw_error_ref: str | None = None
    """指向受控存储中的详细错误对象。默认只有管理员可访问。"""


# =============================================================================
# 常用错误工厂函数
# =============================================================================


def model_auth_failed(detail: str = "") -> TaskError:
    """
    模型 API Key 无效或鉴权失败（HTTP 401/403）。

    不可重试，需要用户修改模型配置。

    Args:
        detail: 排查用详情（不要包含密钥）。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=ErrorCode.MODEL_AUTH_FAILED,
        error_category=ErrorCategory.MODEL_CONFIG,
        user_message="模型 API Key 无效或鉴权失败，请检查模型配置。",
        technical_message=f"LLM API 返回 401/403。{detail}".strip(),
        retryable=False,
        recover_action=RecoverAction.EDIT_MODEL_CONFIG,
    )


def model_rate_limited(detail: str = "") -> TaskError:
    """
    模型接口限流（HTTP 429）。

    可重试，建议退避后重试。

    Args:
        detail: 排查用详情。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=ErrorCode.MODEL_RATE_LIMITED,
        error_category=ErrorCategory.LLM_CALL,
        user_message="模型接口请求过于频繁，请稍后重试。",
        technical_message=f"LLM API 返回 429。{detail}".strip(),
        retryable=True,
        recover_action=RecoverAction.RETRY_STEP,
    )


def model_timeout(detail: str = "") -> TaskError:
    """
    模型调用超时。

    可重试。

    Args:
        detail: 排查用详情。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=ErrorCode.MODEL_TIMEOUT,
        error_category=ErrorCategory.TIMEOUT,
        user_message="模型调用超时，请稍后重试。",
        technical_message=f"LLM API 请求超时。{detail}".strip(),
        retryable=True,
        recover_action=RecoverAction.RETRY_STEP,
    )


def model_schema_invalid(detail: str = "") -> TaskError:
    """
    LLM 输出不符合 JSON Schema 校验。

    可重试。harness 会先尝试修复 JSON 一次，再要求模型重新格式化一次。

    Args:
        detail: 排查用详情（如校验失败的具体字段）。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=ErrorCode.MODEL_SCHEMA_INVALID,
        error_category=ErrorCategory.LLM_SCHEMA,
        user_message="模型输出格式异常，正在重试。",
        technical_message=f"LLM 输出 schema 校验失败。{detail}".strip(),
        retryable=True,
        recover_action=RecoverAction.RETRY_STEP,
    )


def pdf_parse_empty_text(detail: str = "") -> TaskError:
    """
    PDF 无法提取到文本（扫描件且未启用 OCR）。

    不可通过重试解决，需要用户重新上传或启用 OCR 扩展。

    Args:
        detail: 排查用详情。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=ErrorCode.PDF_PARSE_EMPTY_TEXT,
        error_category=ErrorCategory.PDF_PARSE,
        user_message="PDF 文件无法提取文本内容，请确认简历不是扫描件，或联系管理员启用 OCR。",
        technical_message=f"PDF 文本提取结果为空。{detail}".strip(),
        retryable=False,
        recover_action=RecoverAction.REUPLOAD_PDF,
    )


def extraction_failed(
    error_code: ErrorCode,
    step_name: str,
    detail: str = "",
) -> TaskError:
    """
    简历/JD 结构化提取失败。

    可重试。

    Args:
        error_code: 具体错误码（RESUME_EXTRACT_FAILED / JD_EXTRACT_FAILED）。
        step_name: 步骤名称，用于 user_message。
        detail: 排查用详情。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=error_code,
        error_category=ErrorCategory.LLM_SCHEMA,
        user_message=f"{step_name}失败，请重试。",
        technical_message=f"{step_name} LLM 提取失败。{detail}".strip(),
        retryable=True,
        recover_action=RecoverAction.RETRY_STEP,
    )


def planning_failed(detail: str = "") -> TaskError:
    """
    面试计划生成失败。

    可重试。

    Args:
        detail: 排查用详情。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=ErrorCode.PLAN_GENERATION_FAILED,
        error_category=ErrorCategory.PLANNING,
        user_message="面试计划生成失败，请重试或检查模型配置。",
        technical_message=f"PlannerCouncil 或 PlannerAgent 失败。{detail}".strip(),
        retryable=True,
        recover_action=RecoverAction.RETRY_STEP,
    )


def interview_runtime_failed(error_code: ErrorCode, detail: str = "") -> TaskError:
    """
    面试执行过程中的运行时错误（回答分析/追问生成/证据收集）。

    可重试。

    Args:
        error_code: 具体错误码。
        detail: 排查用详情。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=error_code,
        error_category=ErrorCategory.INTERVIEW_RUNTIME,
        user_message="面试处理异常，请重试。如果问题持续，请联系管理员。",
        technical_message=f"面试运行时错误。{detail}".strip(),
        retryable=True,
        recover_action=RecoverAction.RETRY_STEP,
    )


def evaluation_failed(detail: str = "") -> TaskError:
    """
    评估阶段失败。

    可重试。

    Args:
        detail: 排查用详情。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=ErrorCode.EVALUATION_FAILED,
        error_category=ErrorCategory.EVALUATION,
        user_message="评估生成失败，请重试。",
        technical_message=f"EvaluatorCouncil 失败。{detail}".strip(),
        retryable=True,
        recover_action=RecoverAction.RETRY_STEP,
    )


def report_failed(detail: str = "") -> TaskError:
    """
    报告渲染失败。

    可重试。

    Args:
        detail: 排查用详情。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=ErrorCode.REPORT_RENDER_FAILED,
        error_category=ErrorCategory.REPORT,
        user_message="报告生成失败，请重试。",
        technical_message=f"ReportRenderer 失败。{detail}".strip(),
        retryable=True,
        recover_action=RecoverAction.RETRY_STEP,
    )


def profile_update_failed(detail: str = "") -> TaskError:
    """
    候选人画像更新失败（非关键步骤）。

    可重试，但不阻塞报告交付。task 可进入 PARTIAL_FAILED。

    Args:
        detail: 排查用详情。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=ErrorCode.PROFILE_UPDATE_FAILED,
        error_category=ErrorCategory.PROFILE_MEMORY,
        user_message="候选人画像更新失败，报告仍可查看。可稍后重试。",
        technical_message=f"ProfileMemoryService 失败。{detail}".strip(),
        retryable=True,
        recover_action=RecoverAction.RETRY_STEP,
    )


def storage_write_failed(detail: str = "") -> TaskError:
    """
    数据写入失败。

    可重试。

    Args:
        detail: 排查用详情。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=ErrorCode.STORAGE_WRITE_FAILED,
        error_category=ErrorCategory.STORAGE,
        user_message="数据保存失败，请重试。",
        technical_message=f"数据库或文件写入失败。{detail}".strip(),
        retryable=True,
        recover_action=RecoverAction.RETRY_STEP,
    )


def permission_denied(detail: str = "") -> TaskError:
    """
    权限拒绝错误。

    不可重试。

    Args:
        detail: 排查用详情。

    Returns:
        TaskError 实例。
    """
    return TaskError(
        error_code=ErrorCode.MODEL_AUTH_FAILED,  # 复用，表示鉴权失败
        error_category=ErrorCategory.PERMISSION,
        user_message="无权限访问此资源。",
        technical_message=f"权限校验失败。{detail}".strip(),
        retryable=False,
        recover_action=RecoverAction.CONTACT_ADMIN,
    )
