from dataclasses import dataclass, field, asdict
from pathlib import Path
import json, os, tempfile

@dataclass
class AgentState:
    run_id: str
    goal: str
    next_node: str = "llm_node"
    status: str = "running"
    step: int = 0
    max_steps: int = 100
    messages: list = field(default_factory=list)
    pending_tool_calls: list = field(default_factory=list)
    approved_call_ids: list = field(default_factory=list)
    error: str = ""
    validation_failures: int = 0
    last_usage: dict | None = None
    usage_message_count: int = 0

    def save(self, directory: Path):
        directory.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(name, directory / f"{self.run_id}.json")
        finally:
            if os.path.exists(name): os.unlink(name)

    @classmethod
    def load(cls, path: Path):
        return cls(**json.loads(path.read_text(encoding="utf-8")))
