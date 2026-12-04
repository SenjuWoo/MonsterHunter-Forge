"""Regenerate docs/COMMANDS.md from the live parser: python tools/gen_docs.py [--check]

--check exits 1 when the file is out of date, so the command reference cannot drift from the code.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from mhforge import docgen  # noqa: E402

OUT = ROOT / "docs" / "COMMANDS.md"

if __name__ == "__main__":
    text = docgen.render()
    if "--check" in sys.argv:
        current = OUT.read_text(encoding="utf-8") if OUT.is_file() else ""
        if current != text:
            print("docs/COMMANDS.md is out of date: run python tools/gen_docs.py", file=sys.stderr)
            sys.exit(1)
        sys.exit(0)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(OUT)
