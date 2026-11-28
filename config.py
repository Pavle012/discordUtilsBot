"""Central configuration. IDs can be overridden with environment variables;
the defaults are the values that used to be hardcoded in main.py."""
import os


def _int_env(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


TOKEN = os.environ["DISCORD_BOT_TOKEN"]

# ── Guild / channel / role IDs ─────────────────────────────────
ADMIN_ROLE_ID = _int_env("ADMIN_ROLE_ID", 1492838235209076846)
DM_NOTIFICATION_USER_ID = _int_env("DM_NOTIFICATION_USER_ID", 1244275554631548939)
MODERATOR_ONLY_CHANNEL_ID = _int_env("MODERATOR_ONLY_CHANNEL_ID", 1492865328261234841)
STATUS_VOICE_CHANNEL_ID = _int_env("STATUS_VOICE_CHANNEL_ID", 1526969043783909548)
PLAYER_COUNT_VOICE_CHANNEL_ID = _int_env("PLAYER_COUNT_VOICE_CHANNEL_ID", 1526969052491157626)
MODPACK_UPDATE_CHANNEL_ID = int(os.environ["MODPACK_UPDATE_CHANNEL_ID"])

# ── Forum posts ────────────────────────────────────────────────
SOLVED_TAG = "[SOLVED] "
WAITING_TAG = "[WAITING FOR OP] "
INACTIVE_TAG = "[INACTIVE] "
CHECKMARK_EMOJIS = {"✅", "✔", "☑"}

# Help points are only awarded for posts in this forum channel.
HELP_POINTS_FORUM_ID = _int_env("HELP_POINTS_FORUM_ID", 1512129703878590625)
HELP_POINTS_FILE = "help_points.json"
FORUM_STATE_FILE = "forum_state.json"
PRIVATE_CHATS_FILE = "private_chats.json"

# Posts left "waiting for OP": DM a reminder, then close automatically.
STALE_CHECK_MINUTES = 30
STALE_REMIND_AFTER_HOURS = 72
STALE_CLOSE_AFTER_HOURS = 168

# ── Minecraft server status ────────────────────────────────────
PLAYIT_SERVER_HOST = os.environ.get("PLAYIT_SERVER_HOST", "season3.kubabin.dev")
PLAYIT_SERVER_PORT = int(os.environ.get("PLAYIT_SERVER_PORT", "25565"))
SERVER_STATUS_TIMEOUT_SECONDS = 5
SERVER_STATUS_POLL_SECONDS = 30
# Discord allows ~2 channel renames per 10 minutes, so renames are throttled per channel.
STATUS_CHANNEL_MIN_INTERVAL_SECONDS = 300
# Consecutive failed pings needed before the server counts as offline (avoids flapping alerts).
FAILS_BEFORE_OFFLINE = 2
SERVER_STATUS_FILE = "server_status.json"

# ── Modpack update watcher ─────────────────────────────────────
MODRINTH_PROJECT_SLUG = "assembly-line-smp"
MODRINTH_API_URL = f"https://api.modrinth.com/v2/project/{MODRINTH_PROJECT_SLUG}/version"
CHECK_INTERVAL_MINUTES = 20
LAST_VERSION_FILE = "last_modpack_version.json"
# Optional role to ping on modpack updates (0 = don't ping anyone).
MODPACK_PING_ROLE_ID = _int_env("MODPACK_PING_ROLE_ID", 0)

# ── Suggestion activity watcher ─────────────────────────────────
SUGGESTIONS_ACTIVITY_CHANNEL_ID = _int_env("SUGGESTIONS_ACTIVITY_CHANNEL_ID", 0)
SUGGESTIONS_API_URL = os.environ.get(
    "SUGGESTIONS_API_URL",
    "https://raspi.kubabin.dev/suggest/api/recent-activity",
)
SUGGESTIONS_CHECK_INTERVAL_MINUTES = int(os.environ.get("SUGGESTIONS_CHECK_INTERVAL_MINUTES", "10"))
LAST_SUGGESTION_ACTIVITY_FILE = "last_suggestion_activity.json"
SUGGESTIONS_API_BASE = os.environ.get(
    "SUGGESTIONS_API_BASE",
    "https://raspi.kubabin.dev/suggest/api",
)

# ── Misc ───────────────────────────────────────────────────────
EXPLANATIONS_FILE = "explanations.json"
BACKUP_DIR = "backups"
BACKUP_KEEP_DAYS = 14
DATA_FILES = (
    SERVER_STATUS_FILE,
    LAST_VERSION_FILE,
    EXPLANATIONS_FILE,
    HELP_POINTS_FILE,
    FORUM_STATE_FILE,
    PRIVATE_CHATS_FILE,
    LAST_SUGGESTION_ACTIVITY_FILE,
)
USER_AGENT = "Pavle012/assembly-line-smp-discord-bot (contact: via GitHub)"
