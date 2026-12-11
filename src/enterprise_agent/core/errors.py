"""Domain errors mapped to stable HTTP responses."""

from __future__ import annotations


class AppError(Exception):
    status_code = 500
    code = "internal_error"
    message = "内部服务错误"

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict | None = None,
    ) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message
        self.code = code or self.code
        self.status_code = status_code or self.status_code
        self.details = details or {}


class AuthenticationError(AppError):
    status_code = 401
    code = "unauthorized"
    message = "API Key 无效或缺失"


class RateLimitError(AppError):
    status_code = 429
    code = "rate_limited"
    message = "请求过于频繁，请稍后再试"

    def __init__(self, retry_after: int = 60) -> None:
        super().__init__(details={"retry_after": retry_after})
        self.retry_after = retry_after


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"
    message = "输入参数不合法"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    message = "资源不存在"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"
    message = "资源状态冲突"


class PermissionDenied(AppError):
    status_code = 403
    code = "permission_denied"
    message = "没有权限执行此操作"


class AgentExecutionError(AppError):
    status_code = 502
    code = "agent_execution_failed"
    message = "Agent 执行失败，请稍后重试"


class ModelCatalogError(AppError):
    status_code = 502
    code = "model_catalog_unavailable"
    message = "无法读取 AI 服务的模型列表"
