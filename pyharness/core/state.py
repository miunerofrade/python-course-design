from dataclasses import dataclass, field, asdict
from pathlib import Path
import json, os, tempfile

@dataclass
class AgentState:
    """一次会话的完整可持久化状态；恢复时不需要重新推断执行位置。

    messages 保存发给模型的对话记录；pending_tool_calls 保存尚待处理的一批调用。
    next_node 指向下一个要执行的节点，status 决定图是继续、等待审批还是结束。
    所有字段都使用 JSON 可表示的类型，方便跨进程加载。
    """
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
    # 最近一次接口返回的 token 用量，以及当时已有的消息数量。
    # 后来追加的消息没有服务端用量，压缩判断时需要另外估算。
    last_usage: dict | None = None
    usage_message_count: int = 0

    def save(self, directory: Path):
        """先写同目录临时文件，再原子替换正式文件，避免留下半份 JSON。"""
        directory.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            # 临时文件与目标在同一目录，替换时读者只会看到旧文件或新文件。
            os.replace(name, directory / f"{self.run_id}.json")
        finally:
            if os.path.exists(name): os.unlink(name)

    @classmethod
    def load(cls, path: Path):
        return cls(**json.loads(path.read_text(encoding="utf-8")))
