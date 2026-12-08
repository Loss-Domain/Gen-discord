"""Orange Gen - configuration. Edit this file (or use env vars)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

# ---- Bot ----
TOKEN = os.getenv("DISCORD_TOKEN", "MTU3OTcxODUxMDk4Mjk5NjAwMA.Gzg579.Istf0vPWoVSNgabryjwJIdRE9vcAdLAoQ13klk")
OWNER_IDS = [1229082737609150544]          # bot owner(s) Discord user IDs
PREFIX = "+"
BOT_NAME = "IH8 GEN"

# ---- Look ----
EMBED_COLOR = 0xFF8C00
FOOTER_TEXT = "IH8 GEN • Powered by Lost"

# ---- Gen ----
GEN_COOLDOWN = 30                         # seconds between gens per user (admins bypass)

# ---- Monitor ----
LOG_CHANNEL_ID = 0                        # channel for guild join/leave + error logs (0 = off)
SYNC_ON_START = True                      # sync slash commands globally on startup
SUPPORT_SERVER = ""                       # optional invite link shown in /botinfo
