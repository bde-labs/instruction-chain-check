from typing import List

from . import rules
from .model import InputError


def clean_path(value: object, what: str, chars: str = rules.SAFE_CHARS) -> str:
    if not isinstance(value, str) or value == "" or len(value) > rules.MAX_PATH:
        raise InputError("%s must be a non-empty path of at most %d characters" % (what, rules.MAX_PATH))
    if any(c not in chars for c in value) or value.startswith("/") or value.endswith("/"):
        raise InputError("%s uses a character or shape the checker does not accept" % what)
    if any(part in ("", ".", "..") for part in value.split("/")):
        raise InputError("%s has an empty, dot or dot-dot segment" % what)
    return value


def parts(path: str) -> List[str]:
    return path.split("/") if path else []


def directory(path: str) -> str:
    return "/".join(parts(path)[:-1])


def base(path: str) -> str:
    return parts(path)[-1]


def join(folder: str, name: str) -> str:
    return folder + "/" + name if folder else name


def is_inside(folder: str, path: str) -> bool:
    return folder == "" or path == folder or path.startswith(folder + "/")


def walk_down(root: str, folder: str) -> List[str]:
    found = [root]
    current = root
    rest = parts(folder)[len(parts(root)):]
    for part in rest:
        current = join(current, part)
        found.append(current)
    return found


def shown(text: str) -> str:
    if len(text) <= rules.MAX_SHOWN and all(c in rules.GLOB_CHARS + ", " for c in text):
        return text
    return "(not shown)"
