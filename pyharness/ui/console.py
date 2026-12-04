from rich.console import Console
console = Console()

def show(text, style="white"):
    console.print(text, style=style, markup=False)
