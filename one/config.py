import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("ONE_DATA", ROOT / "data" / "project_alpha"))
DB_PATH = Path(os.environ.get("ONE_DB", ROOT / "one_state.db"))
LOG_PATH = Path(os.environ.get("ONE_LOG", ROOT / "one_audit.jsonl"))

# Free-tier Gemini by default. Override with ONE_MODEL / ONE_FALLBACK_MODEL.
MODEL = os.environ.get("ONE_MODEL", "gemini-3.5-flash-lite")
FALLBACK_MODEL = os.environ.get("ONE_FALLBACK_MODEL", "gemini-3.5-flash")
API_KEY = os.environ.get("GEMINI_API_KEY", "")
if not API_KEY and os.environ.get("GEMINI_API_KEY_FILE"):
    API_KEY = Path(os.environ["GEMINI_API_KEY_FILE"]).read_text().strip()

CONFIDENCE_THRESHOLD = 0.6   # below this a finding is handed to a human
MAX_STEPS = int(os.environ.get("ONE_MAX_STEPS", "90"))
CHAOS = os.environ.get("ONE_CHAOS", "0") == "1"  # inject a flaky send_email for the demo
