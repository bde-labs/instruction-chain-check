from typing import List

from .paths import parts


def match_segment(pattern: str, name: str) -> bool:
    """Match one path segment: * is any run of characters, ? is one character; neither crosses a slash."""
    p, n = 0, 0
    star, mark = -1, 0
    while n < len(name):
        if p < len(pattern) and pattern[p] == "*":
            star, mark = p, n
            p += 1
        elif p < len(pattern) and (pattern[p] == "?" or pattern[p] == name[n]):
            p += 1
            n += 1
        elif star >= 0:
            p = star + 1
            mark += 1
            n = mark
        else:
            return False
    while p < len(pattern) and pattern[p] == "*":
        p += 1
    return p == len(pattern)


def match_parts(pattern: List[str], path: List[str]) -> bool:
    if not pattern:
        return not path
    head = pattern[0]
    if head == "**":
        if len(pattern) == 1:
            return len(path) >= 1
        return any(match_parts(pattern[1:], path[i:]) for i in range(len(path) + 1))
    if not path:
        return False
    return match_segment(head, path[0]) and match_parts(pattern[1:], path[1:])


def matches(pattern: str, path: str) -> bool:
    return match_parts(parts(pattern), parts(path))


def split_apply_to(text: str) -> List[str]:
    return [piece.strip() for piece in text.split(",") if piece.strip() != ""]
