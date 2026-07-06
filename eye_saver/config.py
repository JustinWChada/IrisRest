# ─────────────────────────────────────────────────────────────
# PART 1 — CONFIG & CONSTANTS
# All tunable values live here. Change these to adjust behaviour.
# ─────────────────────────────────────────────────────────────

import os
import sys

# ── Timers (in seconds) ──────────────────────────────────────
WORK_DURATION        = 20 * 60   # Full 20-minute work cycle
STARTUP_GRACE        =  5 * 60   # Extra 5 min on first launch
WARNING_BEFORE_BREAK =  1 * 60   # Pre-warning fires 1 min before break
SNOOZE_DURATION      =  5 * 60   # Snooze delay if user clicks No
IDLE_RESET_THRESHOLD =  5 * 60   # Reset timer if idle for 5 min

# ── App Identity ─────────────────────────────────────────────
APP_NAME    = "EyeSaver"
APP_VERSION = "1.0.0"

# ── Path to this script (used by the self-installer) ─────────
SCRIPT_PATH = os.path.abspath(sys.argv[0])
PYTHON_EXE  = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")

# ── Known fullscreen apps to KEEP timer running (media/games) ─
# The timer keeps running if these are in the foreground window title.
# Add any app you use regularly. Case-insensitive matching.
MEDIA_AND_GAME_KEYWORDS = [
    # Media Players
    "vlc", "mpv", "mpc-hc", "pot player", "kmplayer", "windows media player",
    "movies & tv", "prime video", "netflix", "disney+", "youtube",
    "spotify", "plex", "jellyfin", "kodi",
    # Browsers in video mode (common titles when fullscreen video plays)
    "- youtube", "- netflix", "- prime video",
    # Games (process-based detection handles most, but title hints help)
    "steam", "epic games", "roblox", "minecraft", "valorant",
    "league of legends", "fortnite", "gta", "cyberpunk",
]

# ── Idle behaviour override ───────────────────────────────────
# If the foreground window matches these, idle detection is DISABLED
# (i.e., no input needed — we assume the user is actively watching).
IDLE_EXEMPT_KEYWORDS = MEDIA_AND_GAME_KEYWORDS 
