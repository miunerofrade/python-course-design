from .base import ModelTurn

class DeepSeekProvider:
    def __init__(self, config):
        from openai import OpenAI
        self.client = OpenAI(api_key=config.api_key, base_url=config.base_url)
        self.config = config

    def chat(self, messages, tool_schemas):
        args = dict(model=self.config.model, messages=messages, tools=tool_schemas,
                    extra_body={"thinking": {"type": "enabled" if self.config.thinking_enabled else "disabled"}})
        if self.config.thinking_enabled:
            args["reasoning_effort"] = self.config.reasoning_effort
        response = self.client.chat.completions.create(**args)
        msg = response.choices[0].message
        usage = getattr(response, "usage", None)
        calls = [c.model_dump(exclude_none=True) for c in (msg.tool_calls or [])]
        return ModelTurn(msg.content, calls, getattr(msg, "reasoning_content", None),
                         getattr(usage, "prompt_tokens", None), getattr(usage, "completion_tokens", None))
