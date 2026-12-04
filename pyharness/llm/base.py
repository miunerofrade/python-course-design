from dataclasses import dataclass, field
from typing import Protocol

@dataclass
class ModelTurn:
    content: str | None = None
    tool_calls: list = field(default_factory=list)
    reasoning_content: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None

class BaseProvider(Protocol):
    def chat(self, messages: list, tool_schemas: list) -> ModelTurn: ...
