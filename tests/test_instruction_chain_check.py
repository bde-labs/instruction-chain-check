import contextlib
import io
import json
import os
import unittest
from typing import Any, Dict, List, Optional, Tuple

from instruction_chain_check import cli
from instruction_chain_check.codex import codex_findings
from instruction_chain_check.copilot import copilot_findings
from instruction_chain_check.globs import match_segment, matches, split_apply_to
from instruction_chain_check.model import Finding, InputError
from instruction_chain_check.tree import check_target, load_tree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Item = Dict[str, Any]


def f(path: str, size: int = 100, **extra: Any) -> Item:
    item: Item = {"path": path, "bytes": size}
    item.update(extra)
    return item


def meta(apply_to: Optional[str] = None, exclude: Optional[str] = None) -> Dict[str, Any]:
    found: Dict[str, Any] = {}
    if apply_to is not None:
        found["applyTo"] = apply_to
    if exclude is not None:
        found["excludeAgent"] = exclude
    return {"frontmatter": found}


def report(files: List[Item], target: str, cap: Optional[int] = None, **top: Any) -> List[Finding]:
    doc: Dict[str, Any] = {"files": files}
    doc.update(top)
    tree = load_tree(json.dumps(doc), "t.json", cap)
    check_target(tree, target)
    chain, found = codex_findings(tree, target)
    return found + copilot_findings(tree, target, chain)


def texts(found: List[Finding], check: str, severity: Optional[str] = None) -> List[str]:
    return [x.message for x in found if x.check == check and (severity is None or x.severity == severity)]


def chain(found: List[Finding]) -> List[str]:
    return [m.split(" ", 1)[1].rsplit(" (", 1)[0] for m in texts(found, "codex-chain", "info") if m[0].isdigit()]


def has(found: List[Finding], check: str, severity: str, part: str) -> bool:
    return any(part in m for m in texts(found, check, severity))


def run(argv: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


def sample(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


class CodexChainTests(unittest.TestCase):
    def test_root_agents_md_only(self) -> None:
        found = report([f("AGENTS.md", 1200), f("src/a.py")], "src/a.py")
        self.assertEqual(chain(found), ["project AGENTS.md"])
        self.assertEqual(texts(found, "codex-chain", "warning"), [])

    def test_override_hides_agents_md_in_the_same_folder(self) -> None:
        files = [f("AGENTS.md"), f("services/payments/AGENTS.override.md"), f("services/payments/AGENTS.md")]
        found = report(files, "services/payments/x.py")
        self.assertEqual(chain(found), ["project AGENTS.md", "project services/payments/AGENTS.override.md"])
        self.assertEqual(texts(found, "codex-chain", "warning"), ["services/payments/AGENTS.override.md hides the non-empty services/payments/AGENTS.md in the same folder; Codex reads one file per folder"])

    def test_empty_files_are_skipped(self) -> None:
        found = report([f("AGENTS.md", 0)], "src/a.py")
        self.assertEqual(chain(found), [])
        self.assertIn("no instruction file would be loaded for this target", texts(found, "codex-chain"))

    def test_whitespace_only_text_counts_as_empty(self) -> None:
        self.assertEqual(chain(report([f("AGENTS.md", 5, text="  " + chr(10))], "a.py")), [])
        self.assertEqual(chain(report([f("AGENTS.md", 5, text="rules")], "a.py")), ["project AGENTS.md"])

    def test_global_scope_uses_only_the_first_non_empty_file(self) -> None:
        home = [f("AGENTS.override.md", 300), f("AGENTS.md", 700)]
        found = report([], "a.py", codex_home_files=home)
        self.assertEqual(chain(found), ["global AGENTS.override.md"])
        self.assertTrue(has(found, "codex-chain", "warning", "global AGENTS.override.md hides the non-empty AGENTS.md"))

    def test_fallback_name_is_used_when_agents_md_is_missing(self) -> None:
        files = [f("tools/TEAM_GUIDE.md"), f("tools/GUIDE.md"), f("tools/run.py")]
        found = report(files, "tools/run.py", codex={"project_doc_fallback_filenames": ["TEAM_GUIDE.md"]})
        self.assertEqual(chain(found), ["project tools/TEAM_GUIDE.md"])
        self.assertTrue(has(found, "codex-chain", "info", "tools/TEAM_GUIDE.md is loaded only because its name is in project_doc_fallback_filenames"))

    def test_a_name_not_on_the_list_is_ignored(self) -> None:
        found = report([f("GUIDE.md")], "a.py", codex={"project_doc_fallback_filenames": ["TEAM_GUIDE.md"]})
        self.assertEqual(chain(found), [])

    def test_at_most_one_file_per_folder(self) -> None:
        files = [f("AGENTS.override.md"), f("AGENTS.md"), f("TEAM_GUIDE.md")]
        found = report(files, "a.py", codex={"project_doc_fallback_filenames": ["TEAM_GUIDE.md"]})
        self.assertEqual(chain(found), ["project AGENTS.override.md"])

    def test_chain_runs_from_the_root_down(self) -> None:
        files = [f("a/b/AGENTS.md"), f("AGENTS.md"), f("a/AGENTS.md"), f("other/AGENTS.md")]
        self.assertEqual(chain(report(files, "a/b/c.py")), ["project AGENTS.md", "project a/AGENTS.md", "project a/b/AGENTS.md"])

    def test_name_that_differs_only_in_case_is_not_loaded(self) -> None:
        found = report([f("tools/agents.md")], "tools/run.py")
        self.assertEqual(chain(found), [])
        self.assertTrue(has(found, "codex-chain", "info", "tools/agents.md is not loaded: Codex matches the names exactly"))

    def test_project_root_setting_limits_the_walk(self) -> None:
        files = [f("AGENTS.md"), f("svc/AGENTS.md"), f("svc/api/AGENTS.md")]
        found = report(files, "svc/api/x.py", codex={"project_root": "svc"})
        self.assertEqual(chain(found), ["project svc/AGENTS.md", "project svc/api/AGENTS.md"])

    def test_target_outside_project_root_is_an_input_error(self) -> None:
        with self.assertRaises(InputError):
            report([f("svc/AGENTS.md")], "other/x.py", codex={"project_root": "svc"})


class CodexSizeTests(unittest.TestCase):
    FILES = [f("AGENTS.md", 20000), f("pkg/AGENTS.md", 20000)]

    def test_second_file_crosses_the_default_cap(self) -> None:
        found = report(self.FILES, "pkg/x.py")
        warning = texts(found, "codex-size", "warning")
        self.assertEqual(len(warning), 1)
        self.assertIn("at pkg/AGENTS.md; pkg/AGENTS.md may not be loaded", warning[0])
        self.assertIn("stops adding files once the combined size reaches the limit", warning[0])
        self.assertIn("does not say whether the file that crosses the cap is cut or dropped", warning[0])

    def test_larger_cap_from_the_command_line_clears_it(self) -> None:
        found = report(self.FILES, "pkg/x.py", cap=65536)
        self.assertEqual(texts(found, "codex-size"), ["combined size is 40000 bytes, under the cap of 65536 bytes"])

    def test_cap_from_the_tree_settings_and_the_override(self) -> None:
        found = report(self.FILES, "pkg/x.py", codex={"project_doc_max_bytes": 65536})
        self.assertEqual(texts(found, "codex-size", "warning"), [])
        found = report(self.FILES, "pkg/x.py", cap=100, codex={"project_doc_max_bytes": 65536})
        self.assertEqual(len(texts(found, "codex-size", "warning")), 1)

    def test_exactly_at_the_cap_only_matters_if_files_follow(self) -> None:
        last = report([f("AGENTS.md", 100), f("a/AGENTS.md", 100)], "a/x.py", cap=200)
        self.assertEqual(texts(last, "codex-size", "warning"), [])
        more = report([f("AGENTS.md", 100), f("a/AGENTS.md", 100), f("a/b/AGENTS.md", 1)], "a/b/x.py", cap=200)
        self.assertIn("at a/b/AGENTS.md; a/b/AGENTS.md may not", texts(more, "codex-size", "warning")[0])

    def test_the_global_file_counts_and_is_said_to_be_unsettled(self) -> None:
        found = report([f("AGENTS.md", 20000)], "a.py", codex_home_files=[f("AGENTS.md", 20000)])
        message = texts(found, "codex-size", "warning")[0]
        self.assertIn("this check counts the global file too", message)



class CodexTrustTests(unittest.TestCase):
    FILES = [f("AGENTS.md", 1200), f("src/a.py")]

    def test_untrusted_removes_project_files(self) -> None:
        found = report(self.FILES, "src/a.py", codex_home_files=[f("AGENTS.md", 700)], trusted=False)
        self.assertEqual(chain(found), ["global AGENTS.md"])
        message = texts(found, "codex-trust", "warning")[0]
        self.assertTrue(message.startswith("project-level AGENTS.md is not supplied for untrusted projects"))
        self.assertIn("the discovery guide does not mention trust; the rule comes from the changelog", message)

    def test_trusted_is_an_info_only(self) -> None:
        found = report(self.FILES, "src/a.py")
        self.assertEqual(texts(found, "codex-trust", "warning"), [])
        self.assertIn("the discovery guide does not mention trust", texts(found, "codex-trust", "info")[0])



class GlobTests(unittest.TestCase):
    def test_segment_matching(self) -> None:
        self.assertTrue(match_segment("*.py", "a.py"))
        self.assertFalse(match_segment("*.py", "a.pyc"))
        self.assertTrue(match_segment("a?c", "abc"))
        self.assertFalse(match_segment("a?c", "ac"))
        self.assertTrue(match_segment("*", "anything"))
        self.assertTrue(match_segment("a*b*c", "aXXbYYc"))

    def test_star_stays_in_one_directory(self) -> None:
        self.assertTrue(matches("src/*.py", "src/a.py"))
        self.assertFalse(matches("src/*.py", "src/a/b.py"))
        self.assertTrue(matches("*.py", "a.py"))
        self.assertFalse(matches("*.py", "src/a.py"))

    def test_double_star_matches_everywhere(self) -> None:
        self.assertTrue(matches("**", "a/b/c.txt"))
        self.assertTrue(matches("**/*", "a.txt"))
        self.assertTrue(matches("**/*", "a/b/c.txt"))
        self.assertTrue(matches("src/**/*.py", "src/a/b.py"))
        self.assertTrue(matches("src/**/*.py", "src/a.py"))
        self.assertFalse(matches("src/**/*.py", "lib/a.py"))
        self.assertTrue(matches("**/subdir/**/*.py", "x/subdir/y/z.py"))

    def test_double_star_matches_a_root_level_file_by_assumption(self) -> None:
        self.assertTrue(matches("**/*.py", "foo.py"))

    def test_many_double_stars_do_not_backtrack_exponentially(self) -> None:
        pattern = "/".join(["**"] * 16) + "/no.py"
        path = "/".join(["a"] * 20) + "/yes.py"
        self.assertFalse(matches(pattern, path))
        self.assertTrue(matches("/".join(["**"] * 16) + "/yes.py", path))
        self.assertFalse(matches("**", ""))

    def test_apply_to_is_split_on_commas(self) -> None:
        self.assertEqual(split_apply_to("**/*.ts, **/*.tsx,,"), ["**/*.ts", "**/*.tsx"])
        self.assertEqual(split_apply_to("  "), [])


class CopilotTests(unittest.TestCase):
    D = ".github/instructions/"

    def test_repository_wide_file_is_listed_when_non_empty(self) -> None:
        found = report([f(".github/copilot-instructions.md", 600)], "a.py")
        self.assertIn("repository-wide .github/copilot-instructions.md is listed (600 bytes)", texts(found, "copilot", "info"))
        found = report([f(".github/copilot-instructions.md", 0)], "a.py")
        self.assertIn(".github/copilot-instructions.md is empty and is skipped", texts(found, "copilot", "info"))

    def test_apply_to_with_two_globs(self) -> None:
        files = [f(self.D + "web.instructions.md", **meta("**/*.ts,**/*.tsx")), f("a/b.ts"), f("c.tsx"), f("d.py")]
        found = report(files, "a/b.ts")
        self.assertIn("cloud-agent path-specific .github/instructions/web.instructions.md applies to 2 file(s); target matched: yes", texts(found, "copilot", "info"))
        self.assertEqual(texts(found, "copilot", "warning"), [])

    def test_src_star_py_does_not_match_a_nested_file(self) -> None:
        files = [f(self.D + "py.instructions.md", **meta("src/*.py")), f("src/a/b.py")]
        found = report(files, "src/a/b.py")
        self.assertTrue(has(found, "copilot", "warning", "applyTo src/*.py in .github/instructions/py.instructions.md matches no file in the tree"))
        self.assertIn("applies to 0 file(s); target matched: no", " ".join(texts(found, "copilot", "info")))

    def test_src_double_star_matches_a_nested_file(self) -> None:
        files = [f(self.D + "py.instructions.md", **meta("src/**/*.py")), f("src/a/b.py")]
        found = report(files, "src/a/b.py")
        self.assertEqual(texts(found, "copilot", "warning"), [])

    def test_apply_to_that_matches_nothing_warns(self) -> None:
        files = [f(self.D + "x.instructions.md", **meta("docs/**/*.rst")), f("src/a.py")]
        self.assertTrue(has(report(files, "src/a.py"), "copilot", "warning", "matches no file in the tree"))

    def test_missing_or_blank_apply_to_warns(self) -> None:
        for front in ({}, meta(), meta("  "), meta(",")):
            files = [f(self.D + "x.instructions.md", **front), f("a.py")]
            self.assertTrue(has(report(files, "a.py"), "copilot", "warning", "has no applyTo, which the page requires"), str(front))

    def test_exclude_agent_code_review_removes_the_file_for_code_review_only(self) -> None:
        files = [f(self.D + "x.instructions.md", **meta("**", "code-review")), f("a.py")]
        found = report(files, "a.py")
        info = texts(found, "copilot", "info")
        self.assertTrue(any(m.startswith("cloud-agent path-specific") for m in info))
        self.assertFalse(any(m.startswith("code-review path-specific") for m in info))
        self.assertIn(".github/instructions/x.instructions.md is excluded for code-review by excludeAgent", info)

    def test_instructions_file_outside_the_folder_is_ignored(self) -> None:
        found = report([f("notes/foo.instructions.md"), f("a.py")], "a.py")
        self.assertTrue(has(found, "copilot", "warning", "notes/foo.instructions.md ends in .instructions.md but is not under .github/instructions/, so it is ignored"))

    def test_unsupported_glob_characters_are_not_matched(self) -> None:
        files = [f(self.D + "x.instructions.md", **meta("src/{a,b}.py")), f("src/a.py")]
        self.assertTrue(has(report(files, "src/a.py"), "copilot", "warning", "characters this checker does not support"))

    def test_nearest_agents_md_takes_precedence(self) -> None:
        files = [f("AGENTS.md"), f("pkg/AGENTS.md"), f("pkg/x.py")]
        self.assertTrue(has(report(files, "pkg/x.py"), "copilot", "info", "the nearest AGENTS.md is pkg/AGENTS.md"))

    def test_no_agents_md_at_all(self) -> None:
        self.assertTrue(has(report([f("a.py")], "a.py"), "copilot", "info", "no AGENTS.md exists above the target"))

    def test_root_claude_and_gemini_files(self) -> None:
        found = report([f("CLAUDE.md")], "a.py")
        self.assertTrue(has(found, "copilot", "info", "root CLAUDE.md is present"))
        self.assertEqual(texts(found, "copilot", "warning"), [])
        both = report([f("CLAUDE.md"), f("GEMINI.md")], "a.py")
        self.assertTrue(has(both, "copilot", "warning", "does not say which one wins"))

    def test_nested_agents_md_files_differ_between_codex_and_copilot(self) -> None:
        found = report([f("AGENTS.md"), f("pkg/AGENTS.md")], "pkg/x.py")
        self.assertEqual(chain(found), ["project AGENTS.md", "project pkg/AGENTS.md"])
        self.assertTrue(has(found, "copilot", "info", "Codex loads 2 instruction files for this target but the nearest-only rule loads 1"))
        self.assertEqual([x.source for x in found if "Codex loads" in x.message], ["agents.md faq"])

    def test_changed_instruction_file_warns_about_the_head_branch(self) -> None:
        found = report([f("a.py")], "a.py", pr_changed=[".github/copilot-instructions.md"])
        message = texts(found, "copilot", "warning")[0]
        self.assertIn("code review reads instructions from the pull request's head branch", message)
        self.assertIn("(.github/copilot-instructions.md)", message)

    def test_other_instruction_file_kinds_in_a_pull_request(self) -> None:
        for path in (".github/instructions/x.instructions.md", "pkg/AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            self.assertTrue(has(report([f("a.py")], "a.py", pr_changed=[path]), "copilot", "warning", "head branch"), path)

    def test_changed_code_review_excluded_instruction_file_with_and_without_base_files(self) -> None:
        excluded = self.D + "cloud.instructions.md"
        included = self.D + "review.instructions.md"
        files = [f(excluded, **meta("**", "code-review")), f(included, **meta("**", "cloud-agent")), f("a.py")]
        # Without base_files, changing a head-excluded file still warns because the PR may have added the exclusion.
        only_excluded = report(files, "a.py", pr_changed=[excluded])
        self.assertTrue(has(only_excluded, "copilot", "warning", "without base_files"))
        self.assertFalse(has(only_excluded, "copilot", "warning", "so those changes affect its own review"))
        both = report(files, "a.py", pr_changed=[excluded, included])
        warnings = [m for m in texts(both, "copilot", "warning") if "head branch" in m]
        self.assertEqual(len(warnings), 2)
        self.assertTrue(any("1 instruction file(s) (" + included + ")" in m for m in warnings))
        self.assertTrue(any("without base_files" in m and excluded in m for m in warnings))
        # With base_files confirming exclusion on base (or absence on base), no warning is emitted.
        already_excluded = report(files, "a.py", pr_changed=[excluded], base_files=[f(excluded, **meta("**", "code-review")), f("a.py")])
        self.assertFalse(has(already_excluded, "copilot", "warning", "head branch"))
        newly_added_excluded = report(files, "a.py", pr_changed=[excluded], base_files=[f("a.py")])
        self.assertFalse(has(newly_added_excluded, "copilot", "warning", "head branch"))
        deleted_excluded = report([f("a.py")], "a.py", pr_changed=[excluded], base_files=[f(excluded, **meta("**", "code-review")), f("a.py")])
        self.assertFalse(has(deleted_excluded, "copilot", "warning", "head branch"))
        # With base_files showing the file was active on base, adding excludeAgent: code-review warns.
        added_exclusion = report(files, "a.py", pr_changed=[excluded], base_files=[f(excluded, **meta("**")), f("a.py")])
        self.assertTrue(has(added_exclusion, "copilot", "warning", "so those changes affect its own review"))
        self.assertTrue(has(added_exclusion, "copilot", "warning", excluded))
        # Removing excludeAgent: code-review also warns.
        removed_exclusion = report([f(excluded, **meta("**")), f("a.py")], "a.py", pr_changed=[excluded], base_files=[f(excluded, **meta("**", "code-review")), f("a.py")])
        self.assertTrue(has(removed_exclusion, "copilot", "warning", "so those changes affect its own review"))

    def test_invalid_base_files_raises(self) -> None:
        with self.assertRaises(InputError):
            load_tree(json.dumps({"files": [f("a.py")], "base_files": "bad"}), "t.json", None)



class InputTests(unittest.TestCase):
    def load(self, text: str) -> None:
        load_tree(text, "t.json", None)

    def test_malformed_and_wrong_shapes(self) -> None:
        for text in ("{", "[]", '{"files": {}}', '{"files": [1]}', '{"codex": []}', '{"trusted": "yes"}', '{"pr_changed": "x"}', '{"codex": {"project_doc_fallback_filenames": "x"}}'):
            with self.assertRaises(InputError, msg=text):
                self.load(text)

    def test_paths_with_odd_characters_or_shapes_are_rejected(self) -> None:
        for bad in ("", "/a.md", "a/", "a//b", "../a.md", "a/./b", "a b.md", "a$b.md", "a" + chr(92) + "b", "x" * 201):
            with self.assertRaises(InputError, msg=bad):
                self.load(json.dumps({"files": [f(bad)]}))

    def test_a_rejected_path_is_not_echoed(self) -> None:
        try:
            self.load(json.dumps({"files": [f("token$value.md")]}))
        except InputError as exc:
            self.assertNotIn("token", str(exc))

    def test_bad_sizes_and_duplicates(self) -> None:
        for item in ({"path": "a.md", "bytes": -1}, {"path": "a.md", "bytes": True}, {"path": "a.md", "bytes": "5"}, {"path": "a.md"}):
            with self.assertRaises(InputError):
                self.load(json.dumps({"files": [item]}))
        with self.assertRaises(InputError):
            self.load(json.dumps({"files": [f("a.md"), f("a.md")]}))

    def test_bad_settings(self) -> None:
        for codex in ({"project_doc_max_bytes": 0}, {"project_doc_max_bytes": "5"}, {"project_doc_fallback_filenames": ["a/b.md"]}, {"project_root": "a b"}):
            with self.assertRaises(InputError, msg=str(codex)):
                self.load(json.dumps({"codex": codex}))

    def test_the_input_files_never_get_read_as_real_folders(self) -> None:
        names = {
            "AGENTS.md",
            "AGENTS.override.md",
            "CLAUDE.md",
            "GEMINI.md",
            "copilot-instructions.md",
        }
        for folder, dirs, files in os.walk(ROOT):
            if ".git" in dirs:
                dirs.remove(".git")
            if folder != ROOT:
                self.assertNotIn(".github", dirs)
            else:
                gh_dir = os.path.join(ROOT, ".github")
                self.assertFalse(os.path.exists(os.path.join(gh_dir, "instructions")))
                self.assertFalse(os.path.exists(os.path.join(gh_dir, "copilot-instructions.md")))
            self.assertEqual(names & set(files), set())
            self.assertFalse(any(name.endswith(".instructions.md") for name in files))


class CliTests(unittest.TestCase):
    def test_codex_sample_exits_0(self) -> None:
        code, out, _ = run([sample("tree-codex.json"), "--target", "services/payments/x.py"])
        self.assertEqual(code, 0)
        self.assertTrue(out.endswith("findings: 0 errors, 2 warnings, 7 infos" + chr(10)))
        self.assertIn("codex-chain warning: services/payments/AGENTS.override.md hides the non-empty services/payments/AGENTS.md", out)

    def test_big_sample_warns_and_a_larger_cap_clears_it(self) -> None:
        code, out, _ = run([sample("tree-big.json"), "--target", "pkg/x.py"])
        self.assertEqual(code, 0)
        self.assertIn("codex-size warning:", out)
        code, out, _ = run(["--max-bytes", "65536", sample("tree-big.json"), "--target", "pkg/x.py"])
        self.assertIn("codex-size info: combined size is 40000 bytes, under the cap of 65536 bytes", out)

    def test_copilot_sample(self) -> None:
        code, out, _ = run([sample("tree-copilot.json"), "--target", "src/a.py"])
        self.assertEqual(code, 0)
        self.assertIn("cloud-agent path-specific .github/instructions/py.instructions.md applies to 1 file(s); target matched: yes", out)
        self.assertNotIn("code-review path-specific .github/instructions/web.instructions.md", out)
        self.assertTrue(out.endswith("findings: 0 errors, 4 warnings, 12 infos" + chr(10)))

    def test_json_output(self) -> None:
        code, out, _ = run(["--json", sample("tree-big.json"), "--target", "pkg/x.py"])
        doc = json.loads(out)
        self.assertEqual((code, doc["summary"]), (0, {"errors": 0, "infos": 5, "warnings": 1}))
        self.assertEqual(sorted(doc["findings"][0]), ["check", "message", "severity", "source"])

    def test_malformed_and_missing_files_exit_2(self) -> None:
        code, out, err = run([sample("broken.json"), "--target", "a.py"])
        self.assertEqual((code, out, err), (2, "", "error: broken.json: the file is not valid JSON" + chr(10)))
        code, out, err = run([sample("missing.json"), "--target", "a.py"])
        self.assertEqual((code, out, err), (2, "", "error: missing.json: cannot read the file" + chr(10)))

    def test_a_bad_target_exits_2(self) -> None:
        code, out, err = run([sample("tree-big.json"), "--target", "a b.py"])
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.startswith("error: the target"))
        self.assertNotIn("a b", err)

    def test_usage_errors(self) -> None:
        tree = sample("tree-big.json")
        cases = [[], [tree], ["--target", "a.py"], [tree, tree, "--target", "a.py"], [tree, "--target"], [tree, "--target", "a.py", "--target", "b.py"],
                 ["--json", "--json", tree, "--target", "a.py"], [tree, "--target", "a.py", "--max-bytes", "0"], [tree, "--target", "a.py", "--max-bytes", "x"],
                 [tree, "--target", "a.py", "--max-bytes", "\u00b2"], [tree, "--target", "a.py", "--max-bytes", "9" * 5000],
                 [tree, "--target", "a.py", "--bogus"], [tree, "--target", ""], [""]]
        for argv in cases:
            code, out, err = run(argv)
            self.assertEqual((code, out, err), (2, "", "error: expected [--json] [--max-bytes N] TREE.json --target PATH" + chr(10)), str(argv))


if __name__ == "__main__":
    unittest.main()
