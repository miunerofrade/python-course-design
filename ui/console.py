import json
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.text import Text

console = Console()


def show(text, style="white"):
    console.print(text, style=style, markup=False)


def show_markdown(text):
    console.print(Markdown(text or ""))


def show_approval(calls, workspace):
    console.print("\n以下工具调用等待确认：", style="yellow")
    console.print(f"工作区: {workspace}", style="dim")
    for index, call in enumerate(calls, 1):
        function = call["function"]
        name = function["name"]
        args = json.loads(function["arguments"])
        label = {"run_python": "运行 Python 代码（可访问工作区外的资源）", "write_file": "写入文件", "read_file": "读取文件", "list_files": "列出文件"}.get(name, name)
        console.print(f"\n{index}. {label} ({name})", style="yellow")
        for key, value in args.items():
            console.print(f"  {key}:", style="bold")
            if key == "code" and isinstance(value, str):
                console.print(Panel(Syntax(value, "python", word_wrap=True), border_style="dim"))
            else:
                console.print(Text(str(value)))
    console.print("y/yes 执行本批调用 · n/no 拒绝 · q/quit 稍后继续", style="dim")


def approval_choice(value):
    return {"y": "y", "yes": "y", "n": "n", "no": "n", "q": "q", "quit": "q"}.get(value.strip().lower())
