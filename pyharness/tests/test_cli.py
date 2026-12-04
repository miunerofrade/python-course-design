import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pyharness.llm.base import ModelTurn
from pyharness.llm.mock import MockProvider
from pyharness.main import main
from pyharness.ui.console import approval_choice


class CliTests(unittest.TestCase):
    def test_interactive_conversation_and_resume(self):
        with tempfile.TemporaryDirectory() as d:
            provider = MockProvider([ModelTurn("first"), ModelTurn("second"), ModelTurn("third")])
            args = ["pyharness", "--workspace", d, "--run-id", "chat"]
            with patch.object(sys, "argv", args), patch("pyharness.main.DeepSeekProvider", return_value=provider), patch("builtins.input", side_effect=["hello", "follow up", "/exit"]):
                main()
            self.assertEqual(provider.requests[1][-1]["content"], "follow up")
            with patch.object(sys, "argv", args), patch("pyharness.main.DeepSeekProvider", return_value=provider), patch("builtins.input", side_effect=["again", "/exit"]):
                main()
            self.assertEqual(provider.requests[2][-2]["content"], "second")
            self.assertEqual(provider.requests[2][-1]["content"], "again")

    def test_new_sessions_are_isolated_and_resume_by_selection(self):
        with tempfile.TemporaryDirectory() as d:
            provider = MockProvider([ModelTurn("answer one"), ModelTurn("answer two"), ModelTurn("resumed")])
            args = ["pyharness", "--workspace", d]
            with patch.object(sys, "argv", args), patch("pyharness.main.DeepSeekProvider", return_value=provider), patch("builtins.input", side_effect=["first title", "/exit"]):
                main()
            with patch.object(sys, "argv", args), patch("pyharness.main.DeepSeekProvider", return_value=provider), patch("builtins.input", side_effect=["second title", "/resume", "2", "continue first", "/exit"]):
                main()
            self.assertNotIn("first title", str(provider.requests[1]))
            self.assertIn("first title", str(provider.requests[2]))
            self.assertNotIn("second title", str(provider.requests[2]))
            files = list((Path(d) / ".pyharness" / "runs").glob("*.json"))
            self.assertEqual(len(files), 2)

    def test_approval_aliases(self):
        for value, expected in [("yes", "y"), (" YES ", "y"), ("No", "n"), ("quit", "q"), ("y", "y"), ("maybe", None)]:
            self.assertEqual(approval_choice(value), expected)

    def test_yes_approves_sensitive_call(self):
        with tempfile.TemporaryDirectory() as d:
            call = {"id": "one", "type": "function", "function": {"name": "write_file", "arguments": '{"path":"hello.txt","content":"hello"}'}}
            provider = MockProvider([ModelTurn(None, [call]), ModelTurn("done")])
            with patch.object(sys, "argv", ["pyharness", "write", "--workspace", d, "--once"]), patch("pyharness.main.DeepSeekProvider", return_value=provider), patch("builtins.input", side_effect=["yes"]):
                main()
            self.assertEqual((Path(d) / "hello.txt").read_text(encoding="utf-8"), "hello")

    def test_once_does_not_prompt(self):
        with tempfile.TemporaryDirectory() as d:
            provider = MockProvider([ModelTurn("done")])
            with patch.object(sys, "argv", ["pyharness", "hello", "--workspace", d, "--once"]), patch("pyharness.main.DeepSeekProvider", return_value=provider), patch("builtins.input", side_effect=AssertionError("unexpected prompt")):
                main()

if __name__ == "__main__": unittest.main()
