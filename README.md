# pyharness

python 课程大作业
## 快速开始

在项目根目录使用 PowerShell 创建虚拟环境并安装依赖：

```powershell
uv venv .venv
uv pip install --python .venv\Scripts\python.exe openai rich
```

设置环境变量`DEEPSEEK_API_KEY`，创建一个工作区，然后启动交互界面：

```powershell
$env:DEEPSEEK_API_KEY = "你的 API Key"
New-Item -ItemType Directory -Force .\test-workspace
.\.venv\Scripts\python.exe main.py --workspace .\test-workspace
```

可以直接在命令中提供第一条消息。默认是循环交互，加上 `--once` 后，助手完成这次任务就会退出：

```powershell
.\.venv\Scripts\python.exe main.py "列出工作区里的文件" --workspace .\test-workspace --once
```

## 会话与审批

每次启动默认创建新会话。输入 `/resume` 可查看当前工作区的历史会话，选择编号后继续；输入 `/exit` 或 `/quit` 退出。

审批提示接受 `yes` / `y`（执行）、`no` / `n`（拒绝）和 `quit` / `q`（保留现场并退出）。Python 工具通过本机子进程运行代码，需要注意审批行为。

## 配置

通过 [`pyharness.toml`](pyharness.toml) 配置相关参数。常用字段如下：

| 配置                                            | 用途                          |
| --------------------------------------------- | --------------------------- |
| `llm.model`、`llm.base_url`                    | 模型名称和 OpenAI 兼容接口地址         |
| `llm.thinking_enabled`、`llm.reasoning_effort` | 思考模式及推理强度                   |
| `runtime.context_window`                      | 上下文窗口大小，以 token 为单位         |
| `runtime.compact_threshold`                   | 触发历史清理的窗口占比，例如 `0.8` 表示 80% |
| `runtime.once_output_max_tokens`              | 单次工具输出的估算上限                 |
| `runtime.max_steps`                           | 一轮任务最多执行的图节点数               |
| `runtime.max_validation_failures`             | 连续工具参数校验失败的次数上限             |

API Key 通过环境变量 `DEEPSEEK_API_KEY` 提供。配置优先级为命令行选项、环境变量、TOML、内置默认值。

临时调整时，可使用 `--config 路径` 指定其他 TOML，或使用 `--no-thinking` 关闭思考、`--compact-limit 数值` 按 token 数指定压缩触发点。`max_steps` 随会话保存，恢复时沿用会话中的值。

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
