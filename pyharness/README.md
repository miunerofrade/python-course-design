# pyharness

Python 3.11+ 微型 Agent 状态机。安装依赖：`uv venv`，然后 `uv pip install --python .venv openai rich`。在项目父目录运行 `python -m pyharness.main "列出文件" --workspace .`；设置环境变量 `DEEPSEEK_API_KEY`，可选 `DEEPSEEK_MODEL` 和 `DEEPSEEK_BASE_URL`。`.env.example` 仅作示例，需自行导出环境变量。`--no-thinking` 关闭思考，`--compact-limit` 调整压缩阈值，`--list-runs` 列出运行，`--run-id ID` 恢复运行。

```mermaid
stateDiagram-v2
    llm --> validate: tool calls
    llm --> completed: answer
    validate --> validate: waiting approval
    validate --> llm: invalid or denied
    validate --> tool: approved
    tool --> compact: context exceeds limit
    tool --> llm: otherwise
    compact --> llm
```

审批允许 Python 执行任意代码，它不是操作系统安全沙箱；仅对可信任务授权。每个节点完成后原子保存状态；节点执行期间中断时，该节点可能重新执行，因此外部副作用不保证恰好一次。运行离线测试：`python -m unittest discover -s pyharness/tests`。

## 交互式命令行

默认启动新会话，首条提示词作为会话标题。输入 `/resume` 列出当前工作区的会话，并选择编号恢复；输入 `/exit` 或 `/quit` 退出。每个会话以 run ID 为文件名保存在工作区的 `.pyharness/runs/` 下。

```powershell
.\.venv\Scripts\python.exe -m pyharness.main --workspace .\test-workspace
```

也可以在命令后直接提供第一条消息；若只需执行一次并退出，追加 `--once`。启动时显示的 Run ID 可通过 `--run-id` 恢复，包括已完成的对话。

终端使用 Rich 渲染 Markdown。敏感工具调用会展示完整参数，支持 `yes`/`y`、`no`/`n` 和 `quit`/`q`；确认仅适用于当前批次。`run_python` 使用启动 pyharness 的 Python 解释器在工作区执行代码，超时为 10 秒；这不是隔离沙箱。
