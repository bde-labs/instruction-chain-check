from typing import Dict, List

from . import rules
from .codex import Loaded
from .globs import matches, split_apply_to
from .model import Finding
from .paths import base, directory, join, shown
from .tree import Entry, Tree


def live(files: Dict[str, Entry], path: str) -> bool:
    entry = files.get(path)
    return entry is not None and not entry.empty


def is_path_specific_name(path: str) -> bool:
    return path.endswith(rules.INSTRUCTIONS_SUFFIX) and len(base(path)) > len(rules.INSTRUCTIONS_SUFFIX)


def path_specific(tree: Tree, target: str) -> List[Finding]:
    found: List[Finding] = []
    per_agent: Dict[str, List[Finding]] = {kind: [] for kind in rules.AGENT_KINDS}
    for path in sorted(tree.files):
        if not is_path_specific_name(path):
            continue
        entry = tree.files[path]
        if not path.startswith(rules.INSTRUCTIONS_DIR):
            found.append(Finding("copilot", "warning", "%s ends in %s but is not under %s, so it is ignored" % (path, rules.INSTRUCTIONS_SUFFIX, rules.INSTRUCTIONS_DIR), rules.SRC_COPILOT))
            continue
        if entry.exclude_agent is not None and entry.exclude_agent not in rules.AGENT_KINDS:
            found.append(Finding("copilot", "warning", "%s has an excludeAgent other than code-review or cloud-agent; it is treated as not excluding anything" % path, rules.SRC_COPILOT))
        apply_to = entry.apply_to
        globs = split_apply_to(apply_to) if apply_to is not None else []
        if not globs:
            found.append(Finding("copilot", "warning", "%s has no applyTo, which the page requires, so it applies to nothing here" % path, rules.SRC_COPILOT))
            continue
        if any(c not in rules.GLOB_CHARS for g in globs for c in g):
            found.append(Finding("copilot", "warning", "%s has an applyTo with characters this checker does not support, so it is not matched" % path, rules.SRC_COPILOT))
            continue
        hits = [name for name in sorted(tree.files) if any(matches(g, name) for g in globs)]
        if not hits:
            found.append(Finding("copilot", "warning", "applyTo %s in %s matches no file in the tree" % (shown(apply_to or ""), path), rules.SRC_COPILOT))
        for kind in rules.AGENT_KINDS:
            if entry.exclude_agent == kind:
                found.append(Finding("copilot", "info", "%s is excluded for %s by excludeAgent" % (path, kind), rules.SRC_COPILOT))
            else:
                per_agent[kind].append(Finding("copilot", "info", "%s path-specific %s applies to %d file(s); target matched: %s" % (kind, path, len(hits), "yes" if any(matches(g, target) for g in globs) else "no"), rules.SRC_COPILOT))
    for kind in rules.AGENT_KINDS:
        found += per_agent[kind]
    return found


def agent_instructions(tree: Tree, target: str, chain: List[Loaded]) -> List[Finding]:
    found: List[Finding] = []
    folder = directory(target)
    nearest = ""
    while True:
        if live(tree.files, join(folder, rules.AGENTS)):
            nearest = join(folder, rules.AGENTS)
            break
        if folder == "":
            break
        folder = directory(folder)
    if nearest:
        found.append(Finding("copilot", "info", "agent instructions: the nearest %s is %s, and it takes precedence over farther ones" % (rules.AGENTS, nearest), rules.SRC_COPILOT))
    else:
        found.append(Finding("copilot", "info", "agent instructions: no %s exists above the target" % rules.AGENTS, rules.SRC_COPILOT))
    roots = [name for name in (rules.CLAUDE, rules.GEMINI) if live(tree.files, name)]
    for name in roots:
        found.append(Finding("copilot", "info", "agent instructions: root %s is present" % name, rules.SRC_COPILOT))
    if len(roots) == 2:
        found.append(Finding("copilot", "warning", "both root %s and %s are present; the page describes a single root file and does not say which one wins" % (rules.CLAUDE, rules.GEMINI), rules.SRC_COPILOT))
    loaded = len([item for item in chain if item.scope == "project" and item.name in rules.CODEX_NAMES])
    if loaded > (1 if nearest else 0):
        found.append(Finding("copilot", "info", "Codex loads %d instruction files for this target but the nearest-only rule loads %d; the vendors' docs differ (the closest one wins on agents.md)" % (loaded, 1 if nearest else 0), rules.SRC_FAQ))
    return found


def head_branch(tree: Tree) -> List[Finding]:
    hits = [p for p in tree.changed if p == rules.REPO_WIDE or (p.startswith(rules.INSTRUCTIONS_DIR) and is_path_specific_name(p)) or base(p) in (rules.AGENTS, rules.OVERRIDE) or p in (rules.CLAUDE, rules.GEMINI)]
    if not hits:
        return []
    return [Finding("copilot", "warning", "the pull request changes %d instruction file(s) (%s); code review reads instructions from the pull request's head branch, so those changes affect its own review" % (len(hits), ", ".join(sorted(hits))), rules.SRC_COPILOT)]


def repo_wide(tree: Tree) -> List[Finding]:
    entry = tree.files.get(rules.REPO_WIDE)
    if entry is None:
        return []
    if entry.empty:
        return [Finding("copilot", "info", "%s is empty and is skipped" % rules.REPO_WIDE, rules.SRC_COPILOT)]
    return [Finding("copilot", "info", "repository-wide %s is listed (%d bytes)" % (rules.REPO_WIDE, entry.size), rules.SRC_COPILOT)]


def copilot_findings(tree: Tree, target: str, chain: List[Loaded]) -> List[Finding]:
    return repo_wide(tree) + path_specific(tree, target) + agent_instructions(tree, target, chain) + head_branch(tree)
