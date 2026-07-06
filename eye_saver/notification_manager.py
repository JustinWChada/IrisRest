# ─────────────────────────────────────────────────────────────
# PART 5 — NOTIFICATION MANAGER
#
# Fires two types of notifications at the right moments:
#   show_warning()      → soft toast 1 min before break
#   show_break_dialog() → modal dialog at break time
#
# Calls timer_engine.reset() or timer_engine.snooze()
# based on user response. TimerEngine is injected after
# instantiation via set_timer_engine() to avoid circular imports.
# ─────────────────────────────────────────────────────────────

import threading
import logging
import winsound
import tkinter as tk
from tkinter import messagebox

log = logging.getLogger("NotificationManager")


class NotificationManager:

    def __init__(self):
        self._timer_engine = None   # Injected after TimerEngine is created
        self._lock         = threading.Lock()

    def set_timer_engine(self, timer_engine):
        """Called by main() after both objects exist, breaking the circular dependency."""
        self._timer_engine = timer_engine

    # ── Public API ───────────────────────────────────────────

    def show_warning(self):
        """
        Fires a Windows toast notification 1 minute before break.
        Non-blocking — auto-dismisses after ~5 seconds.
        Uses plyer for the toast. Falls back to a soft beep if plyer fails.
        """
        log.info("Showing 1-minute warning toast.")
        try:
            from plyer import notification
            notification.notify(
                title="Break coming up in 1 minute",
                message="Finish what you're doing and prepare to look away.",
                app_name="EyeSaver",
                timeout=6,          # Auto-dismisses after 6 seconds
            )
        except Exception as e:
            log.warning(f"Toast notification failed: {e}. Falling back to beep.")
            self._beep(frequency=1000, duration=500)

    def show_break_dialog(self):
        """
        Shows the modal Yes/No break dialog.
        Plays a louder alert beep first to get attention.
        Runs on its own thread to keep the tray icon responsive.
        Must create its own Tk root because tkinter requires
        GUI calls to happen on the thread that owns the window.
        """
        log.info("Showing break dialog.")
        threading.Thread(
            target=self._show_dialog_on_thread,
            daemon=True
        ).start()

    # ── Private ──────────────────────────────────────────────

    def _show_dialog_on_thread(self):
        """
        Builds and shows the Tk dialog.
        Destroyed immediately after user responds to free memory.
        """
        self._beep(frequency=2500, duration=1000)

        # Invisible root window needed to host the messagebox
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)   # Float above all other windows

        response = messagebox.askyesno(
            "Eye Break Time!",
            "Look 20 feet away for 20 seconds.\n\n"
            "✅  YES — I took the break\n"
            "❌  NO  — Snooze for 5 minutes",
            parent=root
        )

        root.destroy()

        # Route response back to TimerEngine
        if self._timer_engine is None:
            log.error("TimerEngine not injected into NotificationManager.")
            return

        if response:
            log.info("User confirmed break. Resetting timer.")
            self._timer_engine.reset()
        else:
            log.info("User snoozed. Starting snooze countdown.")
            self._timer_engine.snooze()

    def _beep(self, frequency, duration):
        """
        Thin wrapper around winsound.Beep.
        Silently swallows errors (e.g. no audio device connected).
        """
        try:
            winsound.Beep(frequency, duration)
        except Exception as e:
            log.warning(f"Beep failed: {e}")

