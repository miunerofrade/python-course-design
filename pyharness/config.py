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
    context_window: int = 128000
    once_output_max_tokens: int = 6000
    compact_threshold: float = 0.8
    max_steps: int = 100
    max_validation_failures: int = 3

    @classmethod
    def load(cls, path: Path, *, required: bool = False):
        """按内置默认值、TOML、环境变量的顺序加载并校验配置。"""
        config = cls()
        if path.exists():
            with path.open("rb") as f:
                sections = tomllib.load(f)
            # 显式列出可用字段，避免拼错配置项后被悄悄忽略。
            allowed = {
                "llm": {"model", "base_url", "thinking_enabled", "reasoning_effort"},
                "runtime": {"context_window", "once_output_max_tokens", "compact_threshold", "max_steps", "max_validation_failures"},
            }
            for section, values in sections.items():
                if section not in allowed or not isinstance(values, dict):
                    raise ValueError(f"Unknown configuration section: {section}")
                for key, value in values.items():
                    if key not in allowed[section]:
                        raise ValueError(f"Unknown configuration option: {section}.{key}")
                    if key == "compact_threshold":
                        if type(value) not in (int, float) or not 0 < value <= 1:
                            raise ValueError("runtime.compact_threshold must be between 0 and 1")
                        setattr(config, key, float(value))
                        continue
                    default = getattr(config, key)
                    if type(value) is not type(default) or (isinstance(value, int) and not isinstance(value, bool) and value <= 0):
                        raise ValueError(f"Invalid value for {section}.{key}")
                    if isinstance(value, str) and not value.strip():
                        raise ValueError(f"Invalid value for {section}.{key}")
                    setattr(config, key, value)
        elif required:
            raise ValueError(f"Configuration file not found: {path}")
        # 密钥只从环境变量读取；模型和地址也允许用环境变量覆盖文件。
        for key, env in (("api_key", "DEEPSEEK_API_KEY"), ("model", "DEEPSEEK_MODEL"), ("base_url", "DEEPSEEK_BASE_URL")):
            if os.environ.get(env):
                setattr(config, key, os.environ[env])
        return config
