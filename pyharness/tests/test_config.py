import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pyharness.config import Config
from pyharness.llm.base import ModelTurn
from pyharness.llm.mock import MockProvider
from pyharness.main import main


class ConfigTests(unittest.TestCase):
    def test_file_and_environment_precedence(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "settings.toml"
            path.write_text('[llm]\nmodel = "file-model"\nthinking_enabled = false\n[runtime]\ncontext_window = 1234\nonce_output_max_tokens = 100\n', encoding="utf-8")
            with patch.dict(os.environ, {"DEEPSEEK_MODEL": "env-model", "DEEPSEEK_API_KEY": "secret"}, clear=True):
                config = Config.load(path)
            self.assertEqual((config.model, config.api_key, config.thinking_enabled), ("env-model", "secret", False))
            self.assertEqual((config.context_window, config.once_output_max_tokens), (1234, 100))

    def test_invalid_and_missing_config(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "settings.toml"
            with self.assertRaises(ValueError): Config.load(path, required=True)
            for content in ('[runtime]\ncompact_threshold = 0', '[runtime]\nonce_output_max_tokens = "bad"', '[runtime]\nunknown = 1'):
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(ValueError): Config.load(path)

    def test_cli_override_reaches_graph(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "settings.toml"
            path.write_text('[llm]\nthinking_enabled = true\n[runtime]\ncontext_window = 999\nonce_output_max_tokens = 42\nmax_validation_failures = 4\n', encoding="utf-8")
            args = ["pyharness", "hi", "--workspace", d, "--once", "--config", str(path), "--compact-limit", "123", "--no-thinking"]
            from pyharness.core.nodes import build_graph
            with patch.object(sys, "argv", args), patch("pyharness.main.DeepSeekProvider", return_value=MockProvider([ModelTurn("done")])) as provider, patch("pyharness.main.build_graph", wraps=build_graph) as graph:
                main()
            self.assertFalse(provider.call_args.args[0].thinking_enabled)
            self.assertEqual(graph.call_args.args[3:], (999, 42, 123 / 999, 4))

if __name__ == "__main__": unittest.main()
