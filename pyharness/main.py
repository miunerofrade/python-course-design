import argparse, re, uuid
from pathlib import Path
from .config import Config
from .core.state import AgentState
from .core.nodes import build_graph
from .llm.deepseek import DeepSeekProvider
from .ui.console import show, show_markdown, show_approval, approval_choice

def list_sessions(directory):
    """读取当前工作区的会话，按最近修改时间排列；跳过损坏的文件。"""
    sessions = []
    for path in directory.glob("*.json"):
        try:
            state = AgentState.load(path)
            if state.run_id != path.stem:
                continue
            sessions.append((path.stat().st_mtime_ns, state))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return [state for _, state in sorted(sessions, key=lambda item: item[0], reverse=True)]


def select_session(directory):
    """让用户选择已有会话；取消或没有可选会话时返回 None。"""
    sessions = [state for state in list_sessions(directory) if state.goal]
    if not sessions:
        show("没有可恢复的会话。", "yellow")
        return None
    show("\n选择要恢复的会话：", "yellow")
    for index, state in enumerate(sessions, 1):
        title = " ".join(state.goal.split())
        show(f"{index}. {title}  [{state.run_id}] ({state.status})")
    while True:
        choice = input("编号（回车或 q 取消）> ").strip().lower()
        if choice in ("", "q", "quit"):
            return None
        if choice.isdecimal() and 1 <= int(choice) <= len(sessions):
            return sessions[int(choice) - 1]
        show("请输入列表中的编号，或输入 q 取消。", "yellow")


def main():
    parser = argparse.ArgumentParser(description="Lightweight agent runtime")
    parser.add_argument("goal", nargs="?")
    parser.add_argument("--run-id")
    parser.add_argument("--once", action="store_true", help="exit after one answer")
    parser.add_argument("--list-runs", action="store_true")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--no-thinking", action="store_true")
    parser.add_argument("--compact-limit", type=int, help="override the TOML compact threshold")
    parser.add_argument("--config", type=Path, help="path to TOML configuration")
    args = parser.parse_args()
    # 配置覆盖顺序：默认值 -> TOML -> 环境变量 -> 明确提供的 CLI 选项。
    try:
        config_path = args.config or Path(__file__).resolve().parent.parent / "pyharness.toml"
        config = Config.load(config_path, required=args.config is not None)
        if args.compact_limit is not None:
            if args.compact_limit <= 0: parser.error("--compact-limit must be positive")
            config.compact_threshold = args.compact_limit / config.context_window
            if config.compact_threshold > 1: parser.error("--compact-limit cannot exceed context_window")
        if args.no_thinking: config.thinking_enabled = False
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    workspace = args.workspace.resolve()
    directory = workspace / ".pyharness" / "runs"
    if args.list_runs:
        for session in list_sessions(directory):
            show(f"{session.run_id}  {session.goal or '（空会话）'}  ({session.status})")
        return
    run_id = args.run_id or uuid.uuid4().hex
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id): parser.error("Invalid run ID")
    path = directory / f"{run_id}.json"
    # 显式指定已有 run ID 时直接加载；否则创建新的独立状态。
    if path.exists(): state = AgentState.load(path)
    else:
        if args.once and not args.goal: parser.error("A goal is required with --once for a new run")
        state = AgentState(run_id, args.goal or "", max_steps=config.max_steps, messages=[{"role": "system", "content": "You are a helpful agent. Use tools when appropriate."}])
        if args.goal:
            state.messages.append({"role": "user", "content": args.goal})
        else:
            state.status = "completed"
        if args.goal: state.save(directory)
    graph = build_graph(DeepSeekProvider(config), workspace, directory, config.context_window, config.once_output_max_tokens, config.compact_threshold, config.max_validation_failures)
    try:
        show("Run ID: " + run_id, "dim")
        while True:
            if state.status == "completed":
                if args.once: return
                try:
                    prompt = input("\n你> ").strip()
                except EOFError:
                    return
                # /resume 只切换当前 state，图本身无会话数据，可以复用。
                if prompt.lower() == "/resume":
                    selected = select_session(directory)
                    if selected is not None:
                        if selected.status == "failed":
                            show("该会话已失败，无法继续：" + selected.error, "red")
                            continue
                        state = selected
                        run_id = state.run_id
                        show(f"已恢复：{state.goal} [{run_id}]", "green")
                        if state.status == "completed":
                            continue
                    else:
                        continue
                elif prompt.lower() in ("/exit", "/quit"):
                    return
                else:
                    if not prompt: continue
                    if not state.goal: state.goal = prompt
                    # 新一轮从 llm_node 开始；已有 messages 继续保留上下文。
                    state.messages.append({"role": "user", "content": prompt})
                    state.status, state.next_node, state.step, state.error = "running", "llm_node", 0, ""
                    state.save(directory)
            # 挂起状态由 CLI 处理。批准后仍从 validate_node 继续，
            # 让校验节点检查授权，再路由到工具节点。
            if state.status == "waiting_approval":
                show_approval(state.pending_tool_calls, workspace)
                choice = approval_choice(input("确认执行？[y/n/q] "))
                if choice == "q": return
                if choice not in ("y", "n"):
                    show("请输入 yes、no 或 quit（也可输入 y、n 或 q）。", "yellow")
                    continue
                if choice == "y":
                    state.approved_call_ids.extend(c["id"] for c in state.pending_tool_calls)
                    state.status = "running"
                else:
                    # 拒绝整批调用时，也要为每个调用补齐 tool 结果，
                    # 才能将原因作为完整的一轮工具结果交还模型。
                    for c in state.pending_tool_calls:
                        state.messages.append({"role": "tool", "tool_call_id": c["id"], "content": "User denied approval; call not executed."})
                    state.pending_tool_calls = []
                    state.next_node, state.status = "llm_node", "running"
                state.save(directory)
            graph.run(state)
            if state.status == "waiting_approval": continue
            if state.status == "completed":
                show_markdown(state.messages[-1].get("content"))
            else:
                show(state.error, "red")
            if state.status != "completed" or args.once: break
    except KeyboardInterrupt:
        show("Interrupted; resume with --run-id " + run_id, "yellow")
    except Exception as exc:
        show(f"Run interrupted: {exc}; resume with --run-id {run_id}", "red")

if __name__ == "__main__": main()
