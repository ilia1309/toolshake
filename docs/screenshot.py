"""Render real command output as an SVG terminal picture.

Usage: uv run --with rich python docs/screenshot.py OUT.svg TITLE -- COMMAND...
"""

import subprocess
import sys

from rich.console import Console
from rich.text import Text

out, title, _, *command = sys.argv[1:]
done = subprocess.run(command, capture_output=True, text=True)
console = Console(record=True, width=110, file=open("/dev/null", "w"))
console.print(Text("$ " + title, style="bold green"))
console.print(Text((done.stdout + done.stderr).rstrip()))
console.save_svg(out, title="toolshake")
