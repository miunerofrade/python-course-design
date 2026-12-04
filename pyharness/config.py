from dataclasses import dataclass
from pathlib import Path
import os
import tomllib


@dataclass
class Config:
    api_key: str = ""
    model: str = "deepseek-flash"
    base_url: str = "https://api.deepseek.com"
    thinking_enabled: bool = True
    reasoning_effort: str = "high"
    compact_threshold: int = 24000
    output_limit: int = 6000
    max_steps: int = 100
    max_validation_failures: int = 3

    @classmethod
    def load(cls, path: Path, *, required: bool = False):
        config = cls()
        if path.exists():
            with path.open("rb") as f:
                sections = tomllib.load(f)
            allowed = {
                "llm": {"model", "base_url", "thinking_enabled", "reasoning_effort"},
                "runtime": {"compact_threshold", "output_limit", "max_steps", "max_validation_failures"},
            }
            for section, values in sections.items():
                if section not in allowed or not isinstance(values, dict):
                    raise ValueError(f"Unknown configuration section: {section}")
                for key, value in values.items():
                    if key not in allowed[section]:
                        raise ValueError(f"Unknown configuration option: {section}.{key}")
                    default = getattr(config, key)
                    if type(value) is not type(default) or (isinstance(value, int) and not isinstance(value, bool) and value <= 0):
                        raise ValueError(f"Invalid value for {section}.{key}")
                    if isinstance(value, str) and not value.strip():
                        raise ValueError(f"Invalid value for {section}.{key}")
                    setattr(config, key, value)
        elif required:
            raise ValueError(f"Configuration file not found: {path}")
        for key, env in (("api_key", "DEEPSEEK_API_KEY"), ("model", "DEEPSEEK_MODEL"), ("base_url", "DEEPSEEK_BASE_URL")):
            if os.environ.get(env):
                setattr(config, key, os.environ[env])
        return config
