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
    p_len = len(pattern)
    s_len = len(path)
    dp = [False] * (s_len + 1)
    dp[s_len] = True
    for pi in range(p_len - 1, -1, -1):
        head = pattern[pi]
        nxt = [False] * (s_len + 1)
        if head == "**":
            if pi == p_len - 1:
                for si in range(s_len):
                    nxt[si] = True
            else:
                seen = False
                for si in range(s_len, -1, -1):
                    seen = seen or dp[si]
                    nxt[si] = seen
        else:
            for si in range(s_len):
                if dp[si + 1] and match_segment(head, path[si]):
                    nxt[si] = True
        dp = nxt
    return dp[0]


def matches(pattern: str, path: str) -> bool:
    return match_parts(parts(pattern), parts(path))


def split_apply_to(text: str) -> List[str]:
    return [piece.strip() for piece in text.split(",") if piece.strip() != ""]
