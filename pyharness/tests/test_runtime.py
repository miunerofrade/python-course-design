import json, tempfile, unittest
from pathlib import Path
from pyharness.core.state import AgentState
from pyharness.core.nodes import build_graph
from pyharness.llm.base import ModelTurn
from pyharness.llm.mock import MockProvider
from pyharness.tools.registry import validate

class RuntimeTests(unittest.TestCase):
    def test_calls_and_reasoning(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d)
            calls = [{"id": str(i), "type": "function", "function": {"name": "list_files", "arguments": "{}"}} for i in range(2)]
            p = MockProvider([ModelTurn(None, calls, "thinking"), ModelTurn("done")])
            s = AgentState("test", "goal", messages=[{"role": "user", "content": "goal"}])
            build_graph(p, w, w / "runs").run(s)
            self.assertEqual(s.status, "completed")
            self.assertEqual(p.requests[1][1]["reasoning_content"], "thinking")
            self.assertEqual(len([m for m in s.messages if m["role"] == "tool"]), 2)
            self.assertEqual(AgentState.load(w / "runs" / "test.json").status, "completed")
    def test_reported_usage_triggers_compaction_and_is_saved(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d)
            call = {"id": "new", "type": "function", "function": {"name": "list_files", "arguments": "{}"}}
            provider = MockProvider([ModelTurn(None, [call], None, 90, 5), ModelTurn("done", prompt_tokens=12, completion_tokens=3)])
            history = [{"role": "user", "content": "goal"}, {"role": "assistant", "content": None, "tool_calls": [{"id": "old", "type": "function", "function": {"name": "list_files", "arguments": "{}"}}]}, {"role": "tool", "tool_call_id": "old", "content": "old output"}]
            state = AgentState("usage", "goal", messages=history)
            build_graph(provider, w, w / "runs", context_window=100, compact_threshold=0.8).run(state)
            self.assertEqual(provider.requests[1][2]["content"], "[历史工具输出已清理]")
            self.assertEqual(state.last_usage, {"prompt_tokens": 12, "completion_tokens": 3})
            self.assertEqual(AgentState.load(w / "runs" / "usage.json").last_usage, state.last_usage)

    def test_provider_reads_usage(self):
        from types import SimpleNamespace
        from pyharness.llm.deepseek import DeepSeekProvider
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="hi", tool_calls=[], reasoning_content="thought"))], usage=SimpleNamespace(prompt_tokens=9, completion_tokens=4))
        provider = DeepSeekProvider.__new__(DeepSeekProvider)
        provider.config = SimpleNamespace(model="example", thinking_enabled=True, reasoning_effort="high")
        provider.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs: response)))
        turn = provider.chat([], [])
        self.assertEqual((turn.prompt_tokens, turn.completion_tokens), (9, 4))

    def test_sandbox_and_types(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError): validate("read_file", {"path": "../secret"}, Path(d))
            with self.assertRaises(ValueError): validate("read_file", {"path": "x", "start_line": "1"}, Path(d))

if __name__ == "__main__": unittest.main()
