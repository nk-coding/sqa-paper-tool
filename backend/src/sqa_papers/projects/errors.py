"""Store errors carrying an HTTP status; routes turn them into ``{"detail", "code"}`` errors."""

from __future__ import annotations


class ProjectError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFound(ProjectError):
    status, code = 404, "not_found"


class Conflict(ProjectError):
    status, code = 409, "conflict"


class HasFiles(Conflict):
    """The manuscript has files: it cannot be switched off (files are never deleted implicitly)."""

    code = "has_files"


class ReadOnly(ProjectError):
    """Generated files (``project_files.generated``) cannot be changed by users."""

    status, code = 409, "read_only"


class Invalid(ProjectError):
    status, code = 422, "invalid"


class TooLarge(ProjectError):
    status, code = 413, "too_large"


class Forbidden(ProjectError):
    status, code = 403, "forbidden"


class QuotaExceeded(TooLarge):
    """The write would take the project past ``PROJECT_MAX_MB`` or ``PROJECT_MAX_FILES``."""

    code = "quota_exceeded"
