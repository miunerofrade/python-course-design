import json
from .graph import StateGraph
from ..tools.registry import TOOLS, schemas, validate
from ..tools import builtin  # register built-ins

def build_graph(provider, workspace, directory, compact_threshold=24000, output_limit=6000, max_validation_failures=3):
    def result(state, call, content):
        state.messages.append({"role": "tool", "tool_call_id": call["id"], "content": content})

    def llm(state):
        turn = provider.chat(state.messages, schemas())
        msg = {"role": "assistant", "content": turn.content}
        if turn.tool_calls:
            msg["tool_calls"] = turn.tool_calls
            if turn.reasoning_content is not None: msg["reasoning_content"] = turn.reasoning_content
        state.messages.append(msg)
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
            if len(output) > output_limit:
                n = len(output)
                output = output[:output_limit] + f"[输出过长已从 {n} 字符截断，请缩小范围或指定行号重试]"
            result(state, call, output)
        state.pending_tool_calls = []
        return state

    def compact(state):
        # The latest assistant tool-call and its tool results form the latest round.
        last = max((i for i, m in enumerate(state.messages) if m["role"] == "assistant"), default=0)
        for msg in state.messages[:last]:
            if msg["role"] == "tool": msg["content"] = "[历史工具输出已清理]"
        return state

    def route_validation(s):
        if s.status == "waiting_approval": return "validate_node"
        return "tool_node" if s.pending_tool_calls else "llm_node"

    return StateGraph({"llm_node": llm, "validate_node": validation, "tool_node": execute, "compact_node": compact},
        {"llm_node": lambda s: "validate_node" if s.pending_tool_calls else "llm_node", "validate_node": route_validation,
         "tool_node": lambda s: "compact_node" if sum(len(json.dumps(m, ensure_ascii=False)) for m in s.messages) > compact_threshold else "llm_node", "compact_node": "llm_node"}, directory)
