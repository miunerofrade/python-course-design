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
    def test_sandbox_and_types(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError): validate("read_file", {"path": "../secret"}, Path(d))
            with self.assertRaises(ValueError): validate("read_file", {"path": "x", "start_line": "1"}, Path(d))

if __name__ == "__main__": unittest.main()
