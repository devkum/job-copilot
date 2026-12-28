"""
config.py: every setting in one place, like the assumptions tab of a spreadsheet.
"""

from pathlib import Path

# --- Folders and files ---------------------------------------------------------------
PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data"               # private, never goes to GitHub
DATABASE_PATH = DATA_DIR / "job_copilot.db"
UPLOADS_DIR = DATA_DIR / "uploads"
PROMPTS_DIR = PROJECT_ROOT / "ai" / "prompts"

# --- Uploads -------------------------------------------------------------------------
ALLOWED_FILE_TYPES = ["docx", "pdf", "txt", "md"]
MAX_FILE_MB = 5
MAX_TEXT_CHARS = 60_000                        # about 20 pages; longer files are refused, never cut

# --- Claude --------------------------------------------------------------------------
MODEL = "claude-sonnet-5-6"
EFFORT = "medium"                              # how hard Claude thinks: low, medium or high
MAX_REPLY_TOKENS = 16_000                      # a token is roughly 3/4 of a word
FORMAT_RETRIES = 1                             # ask again this many times if a reply is unusable

# US dollars per million tokens, used for the cost estimate and the daily limit.
# Current prices: https://claude.com/pricing
PRICES = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
    "claude-sonnet-5-6": {"input": 2.00, "output": 10.00},
    "claude-opus-5-6": {"input": 4.00, "output": 20.00},
}

# Once today's calls add up to this many dollars, the app stops calling Claude until tomorrow.
DAILY_BUDGET_USD = 1.00

# --- Resume review -------------------------------------------------------------------
LONG_BULLET_WORDS = 45                         # bullets longer than this get a "too long" note
SIMILAR_FACT = 0.80                            # 0 to 1: how alike two facts must be to be called similar

# --- Job matching --------------------------------------------------------------------
MIN_JOB_WORDS = 40                             # shorter text is probably a link or a snippet, not a full job post
# Fit score = points earned / points possible. A strong must-have earns 1 x 3 points, a partial one 0.5 x 3.
LEVEL_POINTS = {"strong": 1.0, "partial": 0.5, "gap": 0.0}
IMPORTANCE_WEIGHTS = {"must": 3, "nice": 1}
