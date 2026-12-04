from .base import ModelTurn

class DeepSeekProvider:
    """把统一的 chat 调用翻译为 DeepSeek 兼容的 Chat Completions 请求。"""
    def __init__(self, config):
        from openai import OpenAI
        self.client = OpenAI(api_key=config.api_key, base_url=config.base_url)
        self.config = config

    def chat(self, messages, tool_schemas):
        # thinking 是 DeepSeek 的扩展字段，通过 extra_body 传入。
        args = dict(model=self.config.model, messages=messages, tools=tool_schemas,
                    extra_body={"thinking": {"type": "enabled" if self.config.thinking_enabled else "disabled"}})
        if self.config.thinking_enabled:
            args["reasoning_effort"] = self.config.reasoning_effort
        response = self.client.chat.completions.create(**args)
        msg = response.choices[0].message
        usage = getattr(response, "usage", None)
        # SDK 对象转为普通字典，才能写入 JSON 状态并在下次请求中回传。
        calls = [c.model_dump(exclude_none=True) for c in (msg.tool_calls or [])]
        return ModelTurn(msg.content, calls, getattr(msg, "reasoning_content", None),
                         getattr(usage, "prompt_tokens", None), getattr(usage, "completion_tokens", None))
