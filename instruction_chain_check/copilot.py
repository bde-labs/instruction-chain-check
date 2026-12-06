from typing import Dict, List, Optional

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


def _active_for_code_review(entry: Optional[Entry]) -> bool:
    return entry is not None and entry.exclude_agent != "code-review"


def _is_non_path_specific_instruction(path: str) -> bool:
    return path == rules.REPO_WIDE or base(path) in (rules.AGENTS, rules.OVERRIDE) or path in (rules.CLAUDE, rules.GEMINI)


def _is_path_specific_instruction(path: str) -> bool:
    return path.startswith(rules.INSTRUCTIONS_DIR) and is_path_specific_name(path)


def head_branch(tree: Tree) -> List[Finding]:
    hits: List[str] = []
    excluded_without_base: List[str] = []
    for path in sorted(set(tree.changed)):
        if _is_non_path_specific_instruction(path):
            hits.append(path)
        elif _is_path_specific_instruction(path):
            head_entry = tree.files.get(path)
            if tree.base_files is not None:
                if _active_for_code_review(head_entry) or _active_for_code_review(tree.base_files.get(path)):
                    hits.append(path)
            elif head_entry is None or head_entry.exclude_agent != "code-review":
                hits.append(path)
            else:
                excluded_without_base.append(path)
    found: List[Finding] = []
    if hits:
        found.append(Finding("copilot", "warning", "the pull request changes %d instruction file(s) (%s); code review reads instructions from the pull request's head branch, so those changes affect its own review" % (len(hits), ", ".join(hits)), rules.SRC_COPILOT))
    if excluded_without_base:
        found.append(Finding("copilot", "warning", "the pull request changes %d path-specific instruction file(s) excluded for code-review on the head branch (%s); without base_files, this checker cannot tell whether the pull request newly added excludeAgent: code-review, which would drop base-branch instructions from its own review" % (len(excluded_without_base), ", ".join(excluded_without_base)), rules.SRC_COPILOT))
    return found


def repo_wide(tree: Tree) -> List[Finding]:
    entry = tree.files.get(rules.REPO_WIDE)
    if entry is None:
        return []
    if entry.empty:
        return [Finding("copilot", "info", "%s is empty and is skipped" % rules.REPO_WIDE, rules.SRC_COPILOT)]
    return [Finding("copilot", "info", "repository-wide %s is listed (%d bytes)" % (rules.REPO_WIDE, entry.size), rules.SRC_COPILOT)]


def copilot_findings(tree: Tree, target: str, chain: List[Loaded]) -> List[Finding]:
    return repo_wide(tree) + path_specific(tree, target) + agent_instructions(tree, target, chain) + head_branch(tree)
