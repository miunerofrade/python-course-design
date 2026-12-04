import argparse, re, uuid
from pathlib import Path
from .config import Config
from .core.state import AgentState
from .core.nodes import build_graph
from .llm.deepseek import DeepSeekProvider
from .ui.console import show, show_markdown, show_approval, approval_choice

def main():
    parser = argparse.ArgumentParser(description="Lightweight agent runtime")
    parser.add_argument("goal", nargs="?")
    parser.add_argument("--run-id")
    parser.add_argument("--once", action="store_true", help="exit after one answer")
    parser.add_argument("--list-runs", action="store_true")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--no-thinking", action="store_true")
    parser.add_argument("--compact-limit", type=int, default=24000)
    args = parser.parse_args()
    workspace = args.workspace.resolve()
    directory = workspace / ".pyharness" / "runs"
    if args.list_runs:
        for path in sorted(directory.glob("*.json")): show(path.stem)
        return
    run_id = args.run_id or uuid.uuid4().hex
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id): parser.error("Invalid run ID")
    path = directory / f"{run_id}.json"
    if path.exists(): state = AgentState.load(path)
    else:
        if args.once and not args.goal: parser.error("A goal is required with --once for a new run")
        state = AgentState(run_id, args.goal or "", messages=[{"role": "system", "content": "You are a helpful agent. Use tools when appropriate."}])
        if args.goal:
            state.messages.append({"role": "user", "content": args.goal})
        else:
            state.status = "completed"
        state.save(directory)
    config = Config(thinking_enabled=not args.no_thinking)
    graph = build_graph(DeepSeekProvider(config), workspace, directory, args.compact_limit)
    try:
        show("Run ID: " + run_id, "dim")
        while True:
            if state.status == "completed":
                if args.once: return
                try:
                    prompt = input("\n你> ").strip()
                except EOFError:
                    return
                if prompt.lower() in ("/exit", "/quit"):
                    return
                if not prompt: continue
                if not state.goal: state.goal = prompt
                state.messages.append({"role": "user", "content": prompt})
                state.status, state.next_node, state.step, state.error = "running", "llm_node", 0, ""
                state.save(directory)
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
