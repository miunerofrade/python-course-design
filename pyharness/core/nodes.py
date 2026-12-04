import json
from .graph import StateGraph
from ..tools.registry import TOOLS, schemas, validate
from ..tools import builtin  # register built-ins

def build_graph(provider, workspace, directory, context_window=128000, once_output_max_tokens=6000, compact_threshold=0.8, max_validation_failures=3):
    def estimate(text):
        # UTF-8 bytes are a byte-based approximation, not a model tokenizer.
        return len(text.encode("utf-8"))

    def context_usage(state):
        if state.last_usage is not None:
            base = state.last_usage["prompt_tokens"] + state.last_usage["completion_tokens"]
            messages = state.messages[state.usage_message_count:]
        else:
            base, messages = 0, state.messages
        return base + sum(estimate(json.dumps(m, ensure_ascii=False)) for m in messages)

    def result(state, call, content):
        state.messages.append({"role": "tool", "tool_call_id": call["id"], "content": content})

    def llm(state):
        turn = provider.chat(state.messages, schemas())
        msg = {"role": "assistant", "content": turn.content}
        if turn.tool_calls:
            msg["tool_calls"] = turn.tool_calls
            if turn.reasoning_content is not None: msg["reasoning_content"] = turn.reasoning_content
        state.messages.append(msg)
        if turn.prompt_tokens is not None and turn.completion_tokens is not None:
            state.last_usage = {"prompt_tokens": turn.prompt_tokens, "completion_tokens": turn.completion_tokens}
            state.usage_message_count = len(state.messages)
        else:
            state.last_usage, state.usage_message_count = None, 0
        state.pending_tool_calls = turn.tool_calls
        if not turn.tool_calls: state.status = "completed"
        return state

    def validation(state):
        errors = {}
        for call in state.pending_tool_calls:
            try:
                fn = call["function"]
                validate(fn["name"], json.loads(fn["arguments"]), workspace)
            except (ValueError, TypeError, KeyError) as exc: errors[call["id"]] = str(exc)
        if errors:
            for call in state.pending_tool_calls:
                result(state, call, json.dumps({"error": errors.get(call["id"], "Skipped because another call failed validation")}, ensure_ascii=False))
            state.pending_tool_calls = []
            state.validation_failures += 1
            if state.validation_failures >= max_validation_failures:
                state.status, state.error = "failed", "Too many consecutive validation failures"
        elif any(TOOLS[c["function"]["name"]][1] == "sensitive" and c["id"] not in state.approved_call_ids for c in state.pending_tool_calls):
            state.status = "waiting_approval"
        else: state.validation_failures = 0
        return state

    def execute(state):
        for call in state.pending_tool_calls:
            try:
                fn = call["function"]
                output = str(TOOLS[fn["name"]][0](workspace, **json.loads(fn["arguments"])))
            except Exception as exc: output = json.dumps({"error": str(exc)}, ensure_ascii=False)
            raw = output.encode("utf-8")
            if len(raw) > once_output_max_tokens:
                original_length = len(output)
                output = raw[:once_output_max_tokens].decode("utf-8", errors="ignore")
                output += f"[输出过长已从 {original_length} 字符截断，请缩小范围或指定行号重试]"
            result(state, call, output)
        state.pending_tool_calls = []
        return state

    def compact(state):
        # The latest assistant tool-call and its tool results form the latest round.
        last = max((i for i, m in enumerate(state.messages) if m["role"] == "assistant"), default=0)
        for msg in state.messages[:last]:
            if msg["role"] == "tool": msg["content"] = "[历史工具输出已清理]"
        state.last_usage, state.usage_message_count = None, 0
        return state

    def route_validation(s):
        if s.status == "waiting_approval": return "validate_node"
        return "tool_node" if s.pending_tool_calls else "llm_node"

    return StateGraph({"llm_node": llm, "validate_node": validation, "tool_node": execute, "compact_node": compact},
        {"llm_node": lambda s: "validate_node" if s.pending_tool_calls else "llm_node", "validate_node": route_validation,
         "tool_node": lambda s: "compact_node" if context_usage(s) >= context_window * compact_threshold else "llm_node", "compact_node": "llm_node"}, directory)
