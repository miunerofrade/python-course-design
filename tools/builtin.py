from pathlib import Path
import subprocess, sys
from .registry import tool

@tool()
def list_files(workspace: Path, path: str = "."):
    """List files under a workspace directory."""
    return "\n".join(str(p.relative_to(workspace)) for p in sorted((workspace / path).resolve().iterdir()))

@tool()
def read_file(workspace: Path, path: str, start_line: int = 1, end_line: int = 0):
    """Read a text file, optionally selecting inclusive line numbers."""
    if start_line < 1 or (end_line and end_line < start_line): raise ValueError("Invalid line range")
    with (workspace / path).resolve().open(encoding="utf-8") as f:
        from itertools import islice
        return "".join(islice(f, start_line - 1, end_line or None))

@tool(risk_level="sensitive")
def write_file(workspace: Path, path: str, content: str):
    """Write a text file."""
    target = (workspace / path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return "File written"

@tool(risk_level="sensitive")
def run_python(workspace: Path, code: str):
    """Run Python code in the workspace."""
    p = subprocess.run([sys.executable, "-c", code], cwd=workspace, capture_output=True, text=True, timeout=10)
    return f"exit code: {p.returncode}\nstdout:\n{p.stdout}\nstderr:\n{p.stderr}"
