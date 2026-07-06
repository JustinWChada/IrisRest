# ─────────────────────────────────────────────────────────────
# PART 2 — ACTIVITY MONITOR
#
# Listens to mouse and keyboard events in the background.
# Tracks the last moment the user was active.
# Also checks whether the current foreground window is exempt
# from idle detection (e.g. a movie or game is playing).
#
# Other modules call:
#   activity_monitor.is_idle()        → True if user inactive > threshold
#   activity_monitor.is_idle_exempt() → True if a media/game app is active
#   activity_monitor.start()          → begins listening
#   activity_monitor.stop()           → stops listening cleanly
# ─────────────────────────────────────────────────────────────

import time
import threading
import logging
from pynput import mouse, keyboard

# We import our config values from Part 1
from config import (
    IDLE_RESET_THRESHOLD,
    IDLE_EXEMPT_KEYWORDS,
    MEDIA_AND_GAME_KEYWORDS,
)

log = logging.getLogger("ActivityMonitor")


class ActivityMonitor:
    """
    Tracks user input activity and foreground window context.

    Internally maintains:
      _last_active  → timestamp of the last detected input event
      _running      → whether the listeners are active
      _listeners    → the pynput listener objects (mouse + keyboard)
    """

    def __init__(self):
        self._last_active = time.time()   # Assume active on startup
        self._running     = False
        self._lock        = threading.Lock()
        self._listeners   = []

    # ── Public API ───────────────────────────────────────────

    def start(self):
        """
        Spins up two background listeners:
          1. Mouse listener  → tracks movement and clicks
          2. Keyboard listener → tracks any key press
        Both are daemon threads so they die automatically if the
        main app exits.
        """
        if self._running:
            return

        self._running = True

        mouse_listener = mouse.Listener(
            on_move=self._on_activity,
            on_click=self._on_activity,
            on_scroll=self._on_activity,
        )
        keyboard_listener = keyboard.Listener(
            on_press=self._on_activity,
        )

        # Mark as daemon so they don't block app shutdown
        mouse_listener.daemon    = True
        keyboard_listener.daemon = True

        mouse_listener.start()
        keyboard_listener.start()

        self._listeners = [mouse_listener, keyboard_listener]
        log.info("ActivityMonitor started.")

    def stop(self):
        """
        Gracefully stops all input listeners.
        Called when the user exits the app from the tray.
        """
        self._running = False
        for listener in self._listeners:
            listener.stop()
        log.info("ActivityMonitor stopped.")

    def is_idle(self):
        """
        Returns True if the user has had NO input activity
        for longer than IDLE_RESET_THRESHOLD seconds.

        BUT — if the foreground window is a media player or game,
        this always returns False (idle check is bypassed).
        We don't want the timer resetting during a movie just
        because no keys were pressed.
        """
        if self.is_idle_exempt():
            # Media or game is active — treat as non-idle always
            return False

        with self._lock:
            idle_duration = time.time() - self._last_active

        is_currently_idle = idle_duration >= IDLE_RESET_THRESHOLD

        if is_currently_idle:
            log.info(f"Idle detected: {idle_duration:.0f}s since last input.")

        return is_currently_idle

    def is_idle_exempt(self):
        """
        Checks the title of the currently active foreground window.
        If it matches any keyword in IDLE_EXEMPT_KEYWORDS, returns True.

        This means: even if there's no mouse/keyboard input, we assume
        the user is engaged (watching something or in a game).

        Uses pywin32 to query Windows for the active window title.
        Falls back to False safely if the call fails.
        """
        try:
            import win32gui
            hwnd  = win32gui.GetForegroundWindow()
            title = win32gui.GetWindowText(hwnd).lower()

            for keyword in IDLE_EXEMPT_KEYWORDS:
                if keyword.lower() in title:
                    log.debug(f"Idle exempt window detected: '{title}'")
                    return True

        except Exception as e:
            log.warning(f"is_idle_exempt() check failed: {e}")

        return False

    def reset_active_time(self):
        """
        Manually marks the user as active right now.
        Called by the TimerEngine after a break is acknowledged,
        so the idle clock restarts cleanly.
        """
        with self._lock:
            self._last_active = time.time()

    # ── Private ──────────────────────────────────────────────

    def _on_activity(self, *args):
        """
        Callback fired by pynput on any mouse or keyboard event.
        Simply stamps the current time. Thread-safe via lock.
        The *args absorbs different signatures from mouse vs keyboard.
        """
        with self._lock:
            self._last_active = time.time()


