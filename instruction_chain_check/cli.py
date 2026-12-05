import sys
from typing import List, Optional, Tuple

from . import rules
from .codex import codex_findings
from .copilot import copilot_findings
from .model import Finding, InputError, counts, render_json, render_text
from .paths import clean_path
from .tree import check_target, load_tree, read_text

Args = Tuple[bool, Optional[int], str, str]


def _parse_cap(value: str) -> Optional[int]:
    if not (value.isascii() and value.isdigit()):
        return None
    try:
        parsed = int(value)
    except ValueError:
        return None
    return parsed if 0 < parsed <= rules.MAX_CAP else None


def parse_args(argv: List[str]) -> Optional[Args]:
    as_json = False
    cap: Optional[int] = None
    target: Optional[str] = None
    paths: List[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--json" and not as_json:
            as_json = True
        elif arg in ("--max-bytes", "--target") and i + 1 < len(argv):
            value = argv[i + 1]
            i += 1
            if arg == "--target" and target is None and value != "":
                target = value
            elif arg == "--max-bytes" and cap is None:
                parsed_cap = _parse_cap(value)
                if parsed_cap is None:
                    return None
                cap = parsed_cap
            else:
                return None
        elif arg == "" or arg.startswith("-"):
            return None
        else:
            paths.append(arg)
        i += 1
    if target is None or len(paths) != 1:
        return None
    return as_json, cap, paths[0], target


def run(path: str, cap: Optional[int], target_text: str) -> List[Finding]:
    name = path.replace(chr(92), "/").split("/")[-1]
    tree = load_tree(read_text(path), name, cap)
    target = clean_path(target_text, "the target")
    check_target(tree, target)
    chain, codex = codex_findings(tree, target)
    return codex + copilot_findings(tree, target, chain)


def main(argv: List[str]) -> int:
    parsed = parse_args(argv)
    if parsed is None:
        sys.stderr.write(rules.USAGE + chr(10))
        return 2
    as_json, cap, path, target = parsed
    try:
        found = run(path, cap, target)
    except InputError as exc:
        sys.stderr.write("error: %s%s" % (exc, chr(10)))
        return 2
    sys.stdout.write(render_json(found) if as_json else render_text(found))
    return 1 if counts(found)["error"] else 0


def main_cli():
    return main(sys.argv[1:])
