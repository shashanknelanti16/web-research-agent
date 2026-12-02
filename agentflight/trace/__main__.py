"""python -m agentflight.trace RUN.trace.jsonl [--out RUN.md]"""

import argparse
from pathlib import Path

from agentflight.trace.viewer import render_markdown

parser = argparse.ArgumentParser(prog="python -m agentflight.trace")
parser.add_argument("trace")
parser.add_argument("--out", help="write the Markdown here instead of printing it")
args = parser.parse_args()
text = render_markdown(args.trace)
if args.out:
    Path(args.out).write_text(text, encoding="utf-8")
    print(f"wrote {args.out}")
else:
    print(text)
