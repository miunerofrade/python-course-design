# pyharness

一个用 Python 编写的轻量级 Agent 运行时。它把模型对话、工具调用、人工审批和会话恢复串成一张小型状态图，适合用来学习 Agent 的基本工作方式，也可以作为自己的实验起点。

核心基于 Python 3.11+ 标准库；`openai` 负责连接 DeepSeek 的兼容接口，`rich` 负责终端显示。

## 快速开始

在项目根目录使用 PowerShell 创建虚拟环境并安装依赖：

```powershell
uv venv .venv
uv pip install --python .venv\Scripts\python.exe openai rich
```

设置 DeepSeek API Key，创建一个工作区，然后启动交互界面：

```powershell
$env:DEEPSEEK_API_KEY = "你的 API Key"
New-Item -ItemType Directory -Force .\test-workspace
.\.venv\Scripts\python.exe -m pyharness.main --workspace .\test-workspace
```

现在可以输入任务，例如“列出工作区里的文件”或“读取 README 并概括内容”。回答支持 Markdown 渲染；助手需要写文件或运行代码时，终端会展示具体操作并等待确认。

也可以直接在命令中提供第一条消息。加上 `--once` 后，助手完成这次任务就会退出：

```powershell
.\.venv\Scripts\python.exe -m pyharness.main "列出工作区里的文件" --workspace .\test-workspace --once
```

## 会话与审批

每次启动默认创建新会话，第一条消息就是会话标题。输入 `/resume` 可查看当前工作区的历史会话，选择编号后继续；输入 `/exit` 或 `/quit` 退出。会话状态保存在工作区的 `.pyharness/runs/<run_id>.json` 中，每个节点完成后自动更新。

如果已经知道 run ID，也可以直接恢复，或者列出工作区里的会话：

```powershell
.\.venv\Scripts\python.exe -m pyharness.main --workspace .\test-workspace --run-id <run_id>
.\.venv\Scripts\python.exe -m pyharness.main --workspace .\test-workspace --list-runs
```

审批提示接受 `yes` / `y`（执行）、`no` / `n`（拒绝）和 `quit` / `q`（保留现场并退出）。确认适用于当前显示的一批调用。Python 工具通过本机子进程运行代码；它不是隔离沙箱，请在批准前查看代码。

## 配置

项目根目录的 [`pyharness.toml`](../pyharness.toml) 控制模型和运行时行为。常用字段如下：

| 配置 | 用途 |
| --- | --- |
| `llm.model`、`llm.base_url` | 模型名称和 OpenAI 兼容接口地址 |
| `llm.thinking_enabled`、`llm.reasoning_effort` | 思考模式及推理强度 |
| `runtime.context_window` | 上下文窗口大小，以 token 为单位 |
| `runtime.compact_threshold` | 触发历史清理的窗口占比，例如 `0.8` 表示 80% |
| `runtime.once_output_max_tokens` | 单次工具输出的估算上限 |
| `runtime.max_steps` | 一轮任务最多执行的图节点数 |
| `runtime.max_validation_failures` | 连续工具参数校验失败的次数上限 |

API Key 通过环境变量 `DEEPSEEK_API_KEY` 提供；`DEEPSEEK_MODEL` 和 `DEEPSEEK_BASE_URL` 可覆盖文件中的模型与接口地址。配置优先级为命令行选项、环境变量、TOML、内置默认值。`.env.example` 仅作参考，不会自动加载。

临时调整时，可使用 `--config 路径` 指定其他 TOML，或使用 `--no-thinking` 关闭思考、`--compact-limit 数值` 按 token 数指定压缩触发点。`max_steps` 随会话保存，恢复时沿用会话中的值。

上下文用量以接口返回的 token 数为基础，尚未发送的内容按 UTF-8 字节数估算；工具输出的截断上限也使用这种近似。达到阈值后，图在工具执行完成时清理较早的工具输出。

## 工作方式

一次任务从模型节点开始：模型可以直接回答，也可以请求一个或多个工具。工具调用先经过参数和路径校验，敏感操作经用户批准后执行；结果回到模型，直到任务完成。

```mermaid
stateDiagram-v2
    [*] --> llm
    llm --> validate: 请求工具
    llm --> [*]: 完成回答
    validate --> validate: 等待审批
    validate --> llm: 校验失败或拒绝
    validate --> tool: 校验通过
    tool --> compact: 达到压缩阈值
    tool --> llm: 继续
    compact --> llm
```

内置工具包括 `list_files`、`read_file`、`write_file` 和 `run_python`。恢复会话时，图从已保存的下一节点继续执行。

## 运行测试

离线测试使用模拟模型，无需 API Key：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s pyharness/tests -v
```
