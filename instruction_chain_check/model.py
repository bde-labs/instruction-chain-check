import json
from typing import Any, Dict, List, NamedTuple

from . import rules


class InputError(Exception):
    pass


class Finding(NamedTuple):
    check: str
    severity: str
    message: str
    source: str


def counts(found: List[Finding]) -> Dict[str, int]:
    return {s: sum(1 for f in found if f.severity == s) for s in rules.SEVERITIES}


def render_text(found: List[Finding]) -> str:
    lines = ["%s %s: %s [%s]" % (f.check, f.severity, f.message, f.source) for f in found]
    n = counts(found)
    lines.append("findings: %d errors, %d warnings, %d infos" % (n["error"], n["warning"], n["info"]))
    return chr(10).join(lines) + chr(10)


def render_json(found: List[Finding]) -> str:
    n = counts(found)
    doc: Dict[str, Any] = {
        "findings": [dict(f._asdict()) for f in found],
        "summary": {"errors": n["error"], "infos": n["info"], "warnings": n["warning"]},
    }
    return json.dumps(doc, indent=2, sort_keys=True) + chr(10)
