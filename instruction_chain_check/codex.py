from typing import Dict, List, NamedTuple, Optional, Tuple

from . import rules
from .model import Finding
from .paths import base, directory, join, walk_down
from .tree import Entry, Tree


class Loaded(NamedTuple):
    scope: str
    path: str
    size: int
    name: str


def children(files: Dict[str, Entry], folder: str) -> List[str]:
    return [base(p) for p in files if directory(p) == folder]


def pick(files: Dict[str, Entry], folder: str, names: List[str]) -> Optional[Entry]:
    for name in names:
        entry = files.get(join(folder, name))
        if entry is not None and not entry.empty:
            return entry
    return None


def scan(scope: str, files: Dict[str, Entry], folder: str, fallbacks: List[str], out: List[Loaded], found: List[Finding]) -> None:
    names = list(rules.CODEX_NAMES) + [n for n in fallbacks if n not in rules.CODEX_NAMES]
    for child in children(files, folder):
        if child not in names and child.lower() in [n.lower() for n in names]:
            found.append(Finding("codex-chain", "info", "%s is not loaded: Codex matches the names exactly and this one differs only in case" % join(folder, child), rules.SRC_GUIDE))
    chosen = pick(files, folder, names)
    if chosen is None:
        return
    name = base(chosen.path)
    label = "global " + chosen.path if scope == "global" else chosen.path
    out.append(Loaded(scope, chosen.path, chosen.size, name))
    plain = files.get(join(folder, rules.AGENTS))
    if name == rules.OVERRIDE and plain is not None and not plain.empty:
        found.append(Finding("codex-chain", "warning", "%s hides the non-empty %s in the same folder; Codex reads one file per folder" % (label, plain.path), rules.SRC_GUIDE))
    if name not in rules.CODEX_NAMES:
        found.append(Finding("codex-chain", "info", "%s is loaded only because its name is in project_doc_fallback_filenames" % label, rules.SRC_CONFIG))


def build_chain(tree: Tree, target: str) -> Tuple[List[Loaded], List[Finding]]:
    out: List[Loaded] = []
    found: List[Finding] = []
    scan("global", tree.home, "", [], out, found)
    if tree.trusted:
        for folder in walk_down(tree.root, directory(target)):
            scan("project", tree.files, folder, tree.fallbacks, out, found)
    return out, found


def chain_findings(chain: List[Loaded], found: List[Finding]) -> List[Finding]:
    lines: List[Finding] = []
    for number, item in enumerate(chain, 1):
        lines.append(Finding("codex-chain", "info", "%d. %s %s (%d bytes)" % (number, item.scope, item.path, item.size), rules.SRC_GUIDE))
    if not chain:
        lines.append(Finding("codex-chain", "info", "no instruction file would be loaded for this target", rules.SRC_GUIDE))
    return lines + found


def size_findings(chain: List[Loaded], cap: int) -> List[Finding]:
    total = 0
    first = -1
    for index, item in enumerate(chain):
        before, total = total, total + item.size
        if first < 0 and (total > cap or before >= cap):
            first = index
    if first < 0:
        return [Finding("codex-size", "info", "combined size is %d bytes, under the cap of %d bytes" % (total, cap), rules.SRC_CONFIG)]
    names = ", ".join(item.path for item in chain[first:])
    note = ("the running total reaches the cap of %d bytes at %s; %s may not be loaded. The guide says Codex stops adding files once the combined size reaches the limit "
            "and elsewhere speaks of truncation, but does not say whether the file that crosses the cap is cut or dropped%s"
            % (cap, chain[first].path, names, "; this check counts the global file too, which the docs do not settle" if any(i.scope == "global" for i in chain) else ""))
    return [Finding("codex-size", "warning", note, rules.SRC_GUIDE)]


def trust_findings(trusted: bool) -> List[Finding]:
    note = "the discovery guide does not mention trust; the rule comes from the changelog"
    if trusted:
        return [Finding("codex-trust", "info", "the project is trusted, so project-level AGENTS.md files are supplied; " + note, rules.SRC_CHANGELOG)]
    return [Finding("codex-trust", "warning", "project-level AGENTS.md is not supplied for untrusted projects, so only global files are listed; " + note, rules.SRC_CHANGELOG)]


def codex_findings(tree: Tree, target: str) -> Tuple[List[Loaded], List[Finding]]:
    chain, found = build_chain(tree, target)
    return chain, chain_findings(chain, found) + size_findings(chain, tree.cap) + trust_findings(tree.trusted)
