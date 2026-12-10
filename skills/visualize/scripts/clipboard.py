"""Copy a .excalidraw file to the clipboard in Excalidraw's own paste format,
so Cmd/Ctrl+V on an open excalidraw.com canvas (or your existing board) drops
the diagram in as editable shapes.

    python3 copy.py diagram.excalidraw
"""
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
payload = json.dumps({"type": "excalidraw/clipboard",
                      "elements": data["elements"], "files": data.get("files", {})})

cmds = []
system = platform.system()
if system == "Darwin":
    cmds = [["pbcopy"]]
elif system == "Windows" or shutil.which("clip.exe"):
    cmds = [["clip.exe"]]
cmds += [["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]]

for c in cmds:
    if shutil.which(c[0]):
        subprocess.run(c, input=payload.encode("utf-8"), check=True)
        print(f"copied {len(data['elements'])} elements — paste into Excalidraw with Cmd/Ctrl+V")
        break
else:
    sys.exit("no clipboard tool found (pbcopy / clip.exe / wl-copy / xclip). Open the .excalidraw file instead.")
