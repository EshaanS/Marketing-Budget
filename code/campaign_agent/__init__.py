"""Campaign budget agent."""
import os
from pathlib import Path


def _load_env() -> None:
    """Fills in settings such as ANTHROPIC_API_KEY from a local .env file (repository root, then code/).
    A variable already set in the real environment is left alone. Values are never logged or written anywhere."""
    here = Path(__file__).resolve()
    for path in (here.parents[2] / ".env", here.parents[1] / ".env"):
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip().removeprefix("export ").strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = (part.strip() for part in line.split("=", 1))
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if key and not os.environ.get(key):
                os.environ[key] = value


_load_env()
