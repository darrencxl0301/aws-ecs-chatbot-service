"""Provider interface shared by the mock and real implementations."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LLMResult:
    text: str
    tokens_in: int
    tokens_out: int


class LLMError(Exception):
    """Raised when a provider cannot produce a reply. Never carries response bodies or keys."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class LLMProvider(Protocol):
    name: str

    def complete(self, messages: list[dict[str, str]]) -> LLMResult: ...
