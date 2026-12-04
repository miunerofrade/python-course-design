import json
from .graph import StateGraph
from ..tools.registry import TOOLS, schemas, validate
from ..tools import builtin  # register built-ins

def build_graph(provider, workspace, directory, context_window=128000, once_output_max_tokens=6000, compact_threshold=0.8, max_validation_failures=3):
    """组装四个节点和它们的路由；闭包共享 provider、工作区和配置。"""
    def estimate(text):
        # 不能从尚未发送的内容获得 API 用量，用 UTF-8 字节数近似 token。
        return len(text.encode("utf-8"))

    def context_usage(state):
        # 用最近一次 API 用量作为基准，再加上之后新增消息的估算值。
        # 没有用量或压缩改变了旧消息时，则只能估算当前全部消息。
        if state.last_usage is not None:
            base = state.last_usage["prompt_tokens"] + state.last_usage["completion_tokens"]
            messages = state.messages[state.usage_message_count:]
        else:
            base, messages = 0, state.messages
        return base + sum(estimate(json.dumps(m, ensure_ascii=False)) for m in messages)

    def result(state, call, content):
        # 工具结果必须带原调用 ID，模型才能对应调用与结果。
        state.messages.append({"role": "tool", "tool_call_id": call["id"], "content": content})

    def llm(state):
        # 工具 Schema 和完整消息一起发送；返回的调用先存起来，不立即执行。
        turn = provider.chat(state.messages, schemas())
        msg = {"role": "assistant", "content": turn.content}
        if turn.tool_calls:
            msg["tool_calls"] = turn.tool_calls
            # DeepSeek 思考模式的工具调用需要在后续请求中原样回传推理内容。
            if turn.reasoning_content is not None: msg["reasoning_content"] = turn.reasoning_content
        state.messages.append(msg)
        # 保存服务端实际用量及对应消息位置，供后续上下文估算使用。
        if turn.prompt_tokens is not None and turn.completion_tokens is not None:
            state.last_usage = {"prompt_tokens": turn.prompt_tokens, "completion_tokens": turn.completion_tokens}
            state.usage_message_count = len(state.messages)
        else:
            state.last_usage, state.usage_message_count = None, 0
        state.pending_tool_calls = turn.tool_calls
        if not turn.tool_calls: state.status = "completed"
        return state

    def validation(state):
        # 一批调用全部通过校验后才执行，避免先执行一部分再发现另一部分无效。
        errors = {}
        for call in state.pending_tool_calls:
            try:
                fn = call["function"]
                validate(fn["name"], json.loads(fn["arguments"]), workspace)
            except (ValueError, TypeError, KeyError) as exc: errors[call["id"]] = str(exc)
        if errors:
            # 无论哪个调用出错，都补齐每个 tool_call_id 的结果；
            # 合法调用标记为跳过，让模型看到完整错误后重新生成。
            for call in state.pending_tool_calls:
                result(state, call, json.dumps({"error": errors.get(call["id"], "Skipped because another call failed validation")}, ensure_ascii=False))
            state.pending_tool_calls = []
            state.validation_failures += 1
            if state.validation_failures >= max_validation_failures:
                state.status, state.error = "failed", "Too many consecutive validation failures"
        # 敏感调用必须按调用 ID 授权；挂起后仍回到校验节点重新检查。
        elif any(TOOLS[c["function"]["name"]][1] == "sensitive" and c["id"] not in state.approved_call_ids for c in state.pending_tool_calls):
            state.status = "waiting_approval"
        else: state.validation_failures = 0
        return state

    def execute(state):
        # 一条 assistant 消息可能包含多个调用，依次执行并分别追加结果。
        # 单个调用失败也转为 tool 消息，不影响处理同批其他调用。
        for call in state.pending_tool_calls:
            try:
                fn = call["function"]
                output = str(TOOLS[fn["name"]][0](workspace, **json.loads(fn["arguments"])))
            except Exception as exc: output = json.dumps({"error": str(exc)}, ensure_ascii=False)
            # 当前没有模型分词器：按 UTF-8 字节近似截断，不是精确 token 上限。
            raw = output.encode("utf-8")
            if len(raw) > once_output_max_tokens:
                original_length = len(output)
                output = raw[:once_output_max_tokens].decode("utf-8", errors="ignore")
                output += f"[输出过长已从 {original_length} 字符截断，请缩小范围或指定行号重试]"
            result(state, call, output)
        state.pending_tool_calls = []
        return state

    def compact(state):
        # 最近的 assistant 消息和后续工具结果构成最新一轮，保留不动。
        # 更早的工具消息只替换内容，不删除消息，保持调用与结果配对。
        last = max((i for i, m in enumerate(state.messages) if m["role"] == "assistant"), default=0)
        for msg in state.messages[:last]:
            if msg["role"] == "tool": msg["content"] = "[历史工具输出已清理]"
        # 历史发生变化后，旧 API 用量不再对应当前消息，清除基准。
        state.last_usage, state.usage_message_count = None, 0
        return state

    def route_validation(s):
        if s.status == "waiting_approval": return "validate_node"
        return "tool_node" if s.pending_tool_calls else "llm_node"

    # 每个节点执行完都由图引擎选择下一条边并保存；审批时路由回自身。
    return StateGraph({"llm_node": llm, "validate_node": validation, "tool_node": execute, "compact_node": compact},
        {"llm_node": lambda s: "validate_node" if s.pending_tool_calls else "llm_node", "validate_node": route_validation,
         "tool_node": lambda s: "compact_node" if context_usage(s) >= context_window * compact_threshold else "llm_node", "compact_node": "llm_node"}, directory)
