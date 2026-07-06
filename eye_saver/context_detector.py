# ─────────────────────────────────────────────────────────────
# PART 3 — CONTEXT DETECTOR
#
# Determines whether the user is currently in a fullscreen
# application (game, movie, presentation) that should not
# be interrupted mid-session.
#
# Other modules call:
#   context_detector.is_fullscreen()     → True if fullscreen app active
#   context_detector.is_media_or_game()  → True if known media/game title
#   context_detector.should_suppress()   → True if notifications should wait
#
# Should_suppress() is the main method everything else uses.
# It combines both checks into one clean answer.
# ─────────────────────────────────────────────────────────────

import logging
import threading

from config import (
    MEDIA_AND_GAME_KEYWORDS,
)

log = logging.getLogger("ContextDetector")


class ContextDetector:
    """
    Inspects the current foreground window to determine
    whether the user is in a context that should not be
    interrupted by a notification popup.

    Internally queries Windows via pywin32:
      - GetForegroundWindow()  → handle to active window
      - GetWindowRect()        → pixel bounds of that window
      - GetWindowText()        → title bar text
      - GetSystemMetrics()     → full screen resolution
    """

    def __init__(self):
        self._lock = threading.Lock()

    # ── Public API ───────────────────────────────────────────

    def should_suppress(self):
        """
        Master method. Returns True if notifications should be
        held back right now.

        Suppresses if EITHER:
          - The foreground window is fullscreen (geometry check), OR
          - The foreground window title matches a media/game keyword

        The OR logic is intentional:
          - A game might not be geometrically fullscreen (windowed mode)
            but we still don't want to interrupt it.
          - A fullscreen app might have a generic title that doesn't
            match keywords, but geometry alone is enough to suppress.
        """
        try:
            fullscreen = self.is_fullscreen()
            media_game = self.is_media_or_game()

            if fullscreen or media_game:
                log.info(
                    f"Suppressing notification. "
                    f"Fullscreen={fullscreen}, Media/Game={media_game}"
                )
                return True

        except Exception as e:
            log.warning(f"should_suppress() check failed: {e}")
            # If the check fails, default to NOT suppressing.
            # Better to show a notification than to silently skip it.
            return False

        return False

    def is_fullscreen(self):
        """
        Compares the foreground window's pixel dimensions against
        the full screen resolution.

        A window is considered fullscreen if its bounds match or
        exceed the screen's width and height.

        A small tolerance (2px) is applied because some apps render
        1px outside screen bounds intentionally (common in games).
        """
        try:
            import win32gui
            import win32api
            import win32con

            # Get the active window handle and its pixel rect
            hwnd      = win32gui.GetForegroundWindow()
            win_rect  = win32gui.GetWindowRect(hwnd)   # (left, top, right, bottom)

            win_left, win_top, win_right, win_bottom = win_rect
            win_width  = win_right  - win_left
            win_height = win_bottom - win_top

            # Get the primary monitor's full resolution
            screen_width  = win32api.GetSystemMetrics(win32con.SM_CXSCREEN)
            screen_height = win32api.GetSystemMetrics(win32con.SM_CYSCREEN)

            TOLERANCE = 2  # pixels

            width_match  = win_width  >= (screen_width  - TOLERANCE)
            height_match = win_height >= (screen_height - TOLERANCE)

            is_fs = width_match and height_match

            if is_fs:
                title = win32gui.GetWindowText(hwnd)
                log.debug(f"Fullscreen window detected: '{title}' "
                          f"({win_width}x{win_height} vs "
                          f"{screen_width}x{screen_height})")

            return is_fs

        except Exception as e:
            log.warning(f"is_fullscreen() check failed: {e}")
            return False

    def is_media_or_game(self):
        """
        Checks whether the foreground window title contains any
        keyword from MEDIA_AND_GAME_KEYWORDS.

        This catches windowed-mode games and media players that
        aren't technically fullscreen but are clearly active.

        Matching is case-insensitive. Partial matches count
        (e.g. 'netflix' matches '- Netflix - Google Chrome').
        """
        try:
            import win32gui

            hwnd  = win32gui.GetForegroundWindow()
            title = win32gui.GetWindowText(hwnd).lower().strip()

            if not title:
                return False

            for keyword in MEDIA_AND_GAME_KEYWORDS:
                if keyword.lower() in title:
                    log.debug(f"Media/game keyword '{keyword}' "
                              f"matched window title: '{title}'")
                    return True

        except Exception as e:
            log.warning(f"is_media_or_game() check failed: {e}")

        return False

    def get_foreground_window_title(self):
        """
        Utility method. Returns the current foreground window
        title as a plain string.

        Used by the TrayIcon (Part 6) to display current context
        in the tray menu for debugging purposes.
        """
        try:
            import win32gui
            hwnd = win32gui.GetForegroundWindow()
            return win32gui.GetWindowText(hwnd)
        except Exception:
            return "Unknown"


