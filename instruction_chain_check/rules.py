from typing import Tuple

MAX_BYTES = 1000000
MAX_FILES = 2000
MAX_PATH = 200
MAX_SHOWN = 120
MAX_FALLBACKS = 20
MAX_CAP = 1000000000
DEFAULT_CAP = 32768
USAGE = "error: expected [--json] [--max-bytes N] TREE.json --target PATH"
SEVERITIES = ("error", "warning", "info")
SAFE_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-/@+"
GLOB_CHARS = SAFE_CHARS + "*?"
OVERRIDE = "AGENTS.override.md"
AGENTS = "AGENTS.md"
CODEX_NAMES: Tuple[str, str] = (OVERRIDE, AGENTS)
CLAUDE = "CLAUDE.md"
GEMINI = "GEMINI.md"
INSTRUCTIONS_DIR = ".github/instructions/"
INSTRUCTIONS_SUFFIX = ".instructions.md"
REPO_WIDE = ".github/copilot-instructions.md"
AGENT_KINDS = ("cloud-agent", "code-review")

SRC_GUIDE = "codex agents-md guide"
SRC_CONFIG = "codex config reference"
SRC_CHANGELOG = "codex changelog 0.150.0"
SRC_COPILOT = "copilot docs"
SRC_FAQ = "agents.md faq"
