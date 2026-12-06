import json
from typing import Any, Dict, List, NamedTuple, Optional

from . import rules
from .model import InputError
from .paths import clean_path, is_inside


class Entry(NamedTuple):
    path: str
    size: int
    empty: bool
    apply_to: Optional[str]
    exclude_agent: Optional[str]


class Tree(NamedTuple):
    files: Dict[str, Entry]
    home: Dict[str, Entry]
    fallbacks: List[str]
    cap: int
    root: str
    trusted: bool
    changed: List[str]
    base_files: Optional[Dict[str, Entry]] = None


def read_text(path: str) -> str:
    name = path.replace(chr(92), "/").split("/")[-1]
    try:
        with open(path, "rb") as fh:
            blob = fh.read(rules.MAX_BYTES + 1)
    except OSError:
        raise InputError("%s: cannot read the file" % name)
    if len(blob) > rules.MAX_BYTES:
        raise InputError("%s: the file is too large (limit is %d bytes)" % (name, rules.MAX_BYTES))
    try:
        return blob.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("%s: the file is not UTF-8 text" % name)


def positive_int(value: Any, what: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1 or value > rules.MAX_CAP:
        raise InputError("%s must be a whole number from 1 to %d" % (what, rules.MAX_CAP))
    return value


def optional_text(value: Any, what: str) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > rules.MAX_PATH:
        raise InputError("%s must be a short text" % what)
    return value


def read_entries(value: Any, what: str) -> Dict[str, Entry]:
    if not isinstance(value, list) or len(value) > rules.MAX_FILES:
        raise InputError("%s must be a list of at most %d objects" % (what, rules.MAX_FILES))
    found: Dict[str, Entry] = {}
    for item in value:
        if not isinstance(item, dict):
            raise InputError("%s must be a list of objects" % what)
        path = clean_path(item.get("path"), "a path in " + what)
        size = item.get("bytes")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0 or size > rules.MAX_CAP * 10:
            raise InputError("bytes in %s must be a whole number of at least 0" % what)
        text = item.get("text")
        if text is not None and not isinstance(text, str):
            raise InputError("text in %s must be a string" % what)
        meta = item.get("frontmatter")
        if meta is not None and not isinstance(meta, dict):
            raise InputError("frontmatter in %s must be an object" % what)
        meta = meta or {}
        if path in found:
            raise InputError("%s lists a path twice" % what)
        empty = size == 0 or (text is not None and text.strip() == "")
        found[path] = Entry(path, size, empty, optional_text(meta.get("applyTo"), "applyTo"), optional_text(meta.get("excludeAgent"), "excludeAgent"))
    return found


def load_tree(text: str, name: str, max_bytes: Optional[int]) -> Tree:
    try:
        data = json.loads(text)
    except ValueError:
        raise InputError("%s: the file is not valid JSON" % name)
    if not isinstance(data, dict):
        raise InputError("%s: expected a JSON object" % name)
    settings = data.get("codex", {})
    if not isinstance(settings, dict):
        raise InputError("%s: codex must be an object" % name)
    fallbacks = settings.get("project_doc_fallback_filenames", [])
    if not isinstance(fallbacks, list) or len(fallbacks) > rules.MAX_FALLBACKS:
        raise InputError("%s: project_doc_fallback_filenames must be a list of at most %d names" % (name, rules.MAX_FALLBACKS))
    names = [clean_path(f, "a fallback file name") for f in fallbacks]
    if any("/" in n for n in names):
        raise InputError("%s: a fallback file name must not contain a slash" % name)
    cap = max_bytes if max_bytes is not None else positive_int(settings.get("project_doc_max_bytes", rules.DEFAULT_CAP), "project_doc_max_bytes")
    root = settings.get("project_root", "")
    root = "" if root == "" else clean_path(root, "project_root")
    trusted = data.get("trusted", True)
    if not isinstance(trusted, bool):
        raise InputError("%s: trusted must be true or false" % name)
    changed = data.get("pr_changed", [])
    if not isinstance(changed, list) or len(changed) > rules.MAX_FILES:
        raise InputError("%s: pr_changed must be a list of paths" % name)
    raw_base = data.get("base_files")
    base_files = None if raw_base is None else read_entries(raw_base, "base_files")
    return Tree(read_entries(data.get("files", []), "files"), read_entries(data.get("codex_home_files", []), "codex_home_files"),
                names, cap, root, trusted, [clean_path(c, "a path in pr_changed") for c in changed], base_files)


def check_target(tree: Tree, target: str) -> None:
    if not is_inside(tree.root, target):
        raise InputError("the target is not inside project_root")
