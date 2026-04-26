"""yesAI-IR command-line entry point.

Usage:
    python -m yesai_ir visualize <module.ir.json>
    python -m yesai_ir diff <a.ir.json> <b.ir.json>

Run a subcommand to see its specific help.
"""
import sys

USAGE = """\
usage: python -m yesai_ir <subcommand> [args]

subcommands:
  visualize  pretty-print an IR module as a tree
  diff       structural diff between two IR modules
"""


def main() -> int:
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE, end="")
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "visualize":
        from yesai_ir.tools.visualize import main as _m
        return _m(rest)
    if cmd == "diff":
        from yesai_ir.tools.diff import main as _m
        return _m(rest)
    print(f"unknown subcommand: {cmd}\n", file=sys.stderr)
    print(USAGE, end="", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
