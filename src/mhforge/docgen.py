"""docs/COMMANDS.md, generated from the argument parser so the reference cannot drift from the code."""


def render():
    from .cli import EXAMPLES, build_parser
    _, subs = build_parser()
    out = ["# Commands", "",
           "Generated from the parser by `python -I tools/gen_docs.py`; do not edit by hand.", "",
           "Every command prints one JSON object. Exit codes: 0 ok, 1 failed, 2 usage, 3 environment (game, REFramework",
           "or a tool is missing). `--game <wilds|rise|world>` and `--game-dir <folder>` are accepted by every command.",
           "`mhforge <command> --help` prints that command's entry below as JSON (the same as `mhforge capabilities <command>`).", ""]
    for name, sp in subs.items():
        out += ["## %s" % name, "", sp.description, "", "```", " ".join(sp.format_usage().split()[1:]), "```", ""]
        rows = [a for a in sp._actions if a.dest not in ("help", "game", "game_dir")]
        if rows:
            out += ["| Argument | Meaning |", "|---|---|"]
            for a in rows:
                flag = ", ".join(a.option_strings) or a.dest
                extra = " One of: %s." % ", ".join(str(c) for c in a.choices) if a.choices else ""
                out.append("| `%s` | %s%s |" % (flag, (a.help or "").replace("|", "\\|"), extra))
            out.append("")
        if EXAMPLES.get(name):
            out += ["Example: `%s`" % EXAMPLES[name], ""]
    return "\n".join(out)
