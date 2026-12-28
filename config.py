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
SCREENS_DIR = PROJECT_ROOT / "web" / "dist"    # the screens, ready for the browser

PORT = 8600                                    # the app's address is http://localhost:8600

# --- Uploads -------------------------------------------------------------------------
ALLOWED_FILE_TYPES = ["docx", "pdf", "txt", "md"]
MAX_FILE_MB = 5
MAX_TEXT_CHARS = 60_000                        # about 20 pages; longer files are refused, never cut
MAX_PASTE_CHARS = 120_000                      # several job posts pasted together, about 20 of them

# --- Claude --------------------------------------------------------------------------
DEFAULT_MODEL = "claude-haiku-5-5"             # used until you pick another one in the app's menu
EFFORT = "medium"                              # how hard Claude thinks: low, medium or high
MAX_REPLY_TOKENS = 16_000                      # a token is roughly 3/4 of a word
FORMAT_RETRIES = 1                             # ask again this many times if a reply is unusable

# The models you can pick, with US dollars per million tokens. Used for the cost estimate and the daily limit.
# "cached" is the lower price for text Claude has just read. Current prices: https://claude.com/pricing
PRICES = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cached": 0.01},
    "claude-sonnet-5-6": {"input": 2.00, "output": 10.00, "cached": 0.10},
    "claude-opus-5-6": {"input": 4.00, "output": 20.00, "cached": 0.20},
}
MODEL_NAMES = {
    "claude-haiku-5-5": "Haiku 5.5 (cheapest)",
    "claude-sonnet-5-6": "Sonnet 5.6 (20 times the price)",
    "claude-opus-5-6": "Opus 5.6 (40 times the price)",
}
CACHE_WRITE = 1.25                             # storing text for reuse costs this many times the input price

# Once today's calls add up to this many dollars, the app stops calling Claude until tomorrow.
# This is the starting value. You can change it on the Costs page.
DAILY_BUDGET_USD = 1.00

# --- Resume review -------------------------------------------------------------------
LONG_BULLET_WORDS = 45                         # bullets longer than this get a "too long" note
SIMILAR_FACT = 0.80                            # 0 to 1: how alike two facts must be to be called similar

# --- Job matching --------------------------------------------------------------------
MIN_JOB_WORDS = 40                             # shorter text is probably a link or a snippet, not a full job post
# Fit score = points earned / points possible. A strong must-have earns 1 x 3 points, a partial one 0.5 x 3.
LEVEL_POINTS = {"strong": 1.0, "partial": 0.5, "gap": 0.0}
IMPORTANCE_WEIGHTS = {"must": 3, "nice": 1}

# --- Tracker -------------------------------------------------------------------------
FOLLOW_UP_DAYS = 7                             # after applying, the app suggests following up this many days later

# --- Find jobs -----------------------------------------------------------------------
SEARCH_TITLES = ["Product analyst", "Data analyst", "Business analyst"]      # what the search starts with
MORE_TITLES = ["Senior data analyst", "Strategy analyst", "Growth analyst", "Operations analyst",
               "Product strategy", "Operations strategy"]                   # offered next to the ones above
MORE_PLACES = ["Remote", "Dubai, United Arab Emirates", "Singapore", "London, United Kingdom", "Berlin, Germany"]
# You can type any other city or country in the app. These Indian cities have extra names listed, because
# companies write them in different ways. "place" is how Hiring Cafe wants the city written (it also covers
# about 50 miles around it), and "names" are what companies call it.
CITIES = {
    "Bengaluru": {"place": "Bengaluru, Karnataka, India", "names": ["bengaluru", "bangalore"]},
    "Delhi NCR": {"place": "Gurugram, Haryana, India", "names": ["gurugram", "gurgaon", "delhi", "noida"]},
    "Mumbai": {"place": "Mumbai, Maharashtra, India", "names": ["mumbai"]},
    "Hyderabad": {"place": "Hyderabad, Telangana, India", "names": ["hyderabad"]},
    "Pune": {"place": "Pune, Maharashtra, India", "names": ["pune"]},
}
# Companies with a public job list and jobs in India. You can follow others in the app.
COMPANIES = {
    "ashby/atlan": "Atlan", "ashby/sarvam": "Sarvam",
    "greenhouse/couchbaseinc": "Couchbase", "greenhouse/databricks": "Databricks", "greenhouse/druva": "Druva",
    "greenhouse/gitlab": "GitLab", "greenhouse/glance": "Glance", "greenhouse/groww": "Groww",
    "greenhouse/hackerrank": "HackerRank", "greenhouse/inmobi": "InMobi", "greenhouse/mongodb": "MongoDB",
    "greenhouse/okta": "Okta", "greenhouse/razorpaysoftwareprivatelimited": "Razorpay",
    "greenhouse/rubrik": "Rubrik", "greenhouse/stripe": "Stripe", "greenhouse/twilio": "Twilio",
    "lever/fampay": "FamPay", "lever/hevodata": "Hevo Data", "lever/meesho": "Meesho",
    "lever/mindtickle": "MindTickle", "lever/paytm": "Paytm", "lever/zeta": "Zeta",
}
MAX_SEARCHES = 25                              # titles times places, to stay polite to Hiring Cafe
MAX_COMPANIES = 100                            # companies looked up in one go
MAX_LINKS = 30                                 # links read in one go
SITES_AT_ONCE = 4
SITE_TIMEOUT = 30                              # seconds
