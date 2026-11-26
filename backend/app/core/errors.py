"""Single exception type used by every pipeline stage."""
from typing import Optional

from app.models.schemas import ErrorDetail


class PipelineError(Exception):
    """A stage failure that maps to the shared error response shape."""

    def __init__(
        self,
        stage: str,
        message: str,
        line: Optional[int] = None,
        column: Optional[int] = None,
        hint: Optional[str] = None,
        status_code: int = 400,
    ) -> None:
        super().__init__(message)
        self.stage = stage
        self.message = message
        self.line = line
        self.column = column
        self.hint = hint
        self.status_code = status_code

    def to_detail(self) -> ErrorDetail:
        return ErrorDetail(
            stage=self.stage, message=self.message,
            line=self.line, column=self.column, hint=self.hint,
        )
