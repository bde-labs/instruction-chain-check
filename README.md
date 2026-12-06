# instruction-chain-check

List the Codex and Copilot instruction files that apply to one path in a described tree.

[![Checks](https://github.com/bde-labs/instruction-chain-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/instruction-chain-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing. Pass a file on your machine.
uvx --from git+https://github.com/bde-labs/instruction-chain-check instruction-chain-check path/to/tree.json --target path/in/tree.py

# Or install as a CLI command, then pass a local file
pipx install git+https://github.com/bde-labs/instruction-chain-check
instruction-chain-check path/to/tree.json --target path/in/tree.py

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/instruction-chain-check.git && cd instruction-chain-check
python3 -B -m instruction_chain_check samples/tree-codex.json --target services/payments/x.py
```

`uvx` and `pipx` do not ship the bundled samples. Pass a file that already exists on your machine. After you clone the repository, the bundled sample prints:

```
codex-chain info: 1. global AGENTS.override.md (300 bytes) [codex agents-md guide]
codex-chain info: 2. project AGENTS.md (1200 bytes) [codex agents-md guide]
codex-chain info: 3. project services/payments/AGENTS.override.md (800 bytes) [codex agents-md guide]
codex-chain warning: global AGENTS.override.md hides the non-empty AGENTS.md in the same folder; Codex reads one file per folder [codex agents-md guide]
codex-chain warning: services/payments/AGENTS.override.md hides the non-empty services/payments/AGENTS.md in the same folder; Codex reads one file per folder [codex agents-md guide]
codex-size info: combined size is 2300 bytes, under the cap of 32768 bytes [codex config reference]
codex-trust info: the project is trusted, so project-level AGENTS.md files are supplied; the discovery guide does not mention trust; the rule comes from the changelog [codex changelog 0.150.0]
copilot info: agent instructions: the nearest AGENTS.md is services/payments/AGENTS.md, and it takes precedence over farther ones [copilot docs]
copilot info: Codex loads 2 instruction files for this target but the nearest-only rule loads 1; the vendors' docs differ (the closest one wins on agents.md) [agents.md faq]
findings: 0 errors, 2 warnings, 7 infos
```

An offline resolver for one question: "If this coding agent works on this file, which instruction files does it read, in what order, and what gets left out?" You describe a repository in a JSON file (paths and byte sizes only) and name a target file; the tool lists the chain OpenAI Codex would build, the files GitHub Copilot (cloud agent and code review) would read, and silent mistakes: an override that hides an `AGENTS.md`, a chain past Codex's size cap, a path-specific file that matches nothing or is named so that Copilot ignores it, and a pull request that changes the instructions its own review reads. It only reads that description: no agent is run, no real folder or `~/.codex` is read, no network is used. Python 3.9 or later, standard library only.

The rules follow the vendors' documentation as read on Nov 27, 2026 (re-read Dec 1, 2026): the Codex AGENTS.md guide, the Codex config reference, the Codex changelog (0.150.0, untrusted projects), the agents.md site and the GitHub Docs page on repository custom instructions. They are documentation claims, not tested behaviour or the vendors' code; the real tools may differ. All samples are invented, and no real instruction file is committed.

## Use

Run from this folder:

    python3 -B -m instruction_chain_check samples/tree-codex.json --target services/payments/x.py
    python3 -B -m instruction_chain_check --max-bytes 65536 --json samples/tree-big.json --target pkg/x.py
    bash check

Output: one line per finding, `CHECK-ID SEVERITY: message [source]`, then a summary line; `--json` gives one document. Exit 1 if any finding is an `error` (none is reported today), else 0; 2 for bad usage, an unusable file, a path with characters other than letters, digits and `. _ - / @ +`, or a target outside `project_root`.

## Input

A JSON object with `files` (`{path, bytes}`, optional `text`, used only to tell that a file is empty, and optional `frontmatter` with `applyTo` and `excludeAgent`), optional `base_files` (same shape as `files`, for base-branch `excludeAgent` comparison when `pr_changed` is set), optional `codex_home_files` (the global scope), `codex` (`project_doc_fallback_filenames`, `project_doc_max_bytes` default 32768, `project_root`), `trusted` (default true) and `pr_changed`. `--max-bytes N` overrides the cap.

## Checks

- `codex-chain`: the global first non-empty of `AGENTS.override.md`, `AGENTS.md`; then, from `project_root` down to the target's folder, the first non-empty of those names and the fallback names, one file per folder, empty files skipped. Warning when an override hides a non-empty `AGENTS.md`.
- `codex-size`: sizes added in chain order; a warning names the file that reaches the cap and every later file as "may not be loaded". The docs do not say whether the file that crosses the cap is cut or dropped.
- `codex-trust`: untrusted projects lose project-level files (the rule is from the changelog, not the discovery guide).
- `copilot`: the repository-wide file; path-specific files (only `.instructions.md` names under `.github/instructions/`, else "ignored"); `applyTo` globs (`*` stays in one folder, `**` crosses folders), warnings for a missing or unmatched `applyTo`; `excludeAgent` per agent; the nearest `AGENTS.md`, root `CLAUDE.md` or `GEMINI.md`; the Codex versus nearest-only difference; and a warning when a pull request changes an instruction file, because code review reads the head branch.

## Facts not checked

- Whether the cap counts the global file (this tool counts it and says so); whether a parent override affects a child folder.
- Whether `**/*.py` matches a root-level file (assumed yes). Brace patterns are reported, not guessed.
- Copilot IDE behaviour and other tools' rules; instruction text, paths named inside it, skills, permission files and quality.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/instruction-chain-check/issues) or start a [discussion](https://github.com/bde-labs/instruction-chain-check/discussions). Run `bash check` from the repository root to verify all tests offline.
