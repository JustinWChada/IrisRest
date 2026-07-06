# ─────────────────────────────────────────────────────────────
# PART 6 — TRAY ICON
#
# Renders the system tray icon and right-click menu.
# Shows live timer countdown in the menu.
# Provides: Pause/Resume, Reset, and Exit controls.
#
# MUST run on the main thread (pystray requirement).
# All other modules run on background threads and are
# coordinated from here.
#
# Public API:
#   tray.run()    → blocks main thread, starts tray loop
#   tray.stop()   → called internally on Exit click
# ─────────────────────────────────────────────────────────────

import threading
import logging
from PIL import Image, ImageDraw, ImageFont
import pystray
from pystray import MenuItem, Menu

log = logging.getLogger("TrayIcon")


class TrayIcon:

    def __init__(self, timer_engine, activity_monitor, context_detector):
        self._timer    = timer_engine
        self._activity = activity_monitor
        self._context  = context_detector
        self._icon     = None
        self._paused   = False

        # Start background thread that refreshes the tray menu every second
        self._refresh_thread = threading.Thread(
            target=self._refresh_loop,
            daemon=True,
            name="TrayRefreshThread"
        )

    # ── Public API ───────────────────────────────────────────

    def run(self):
        """
        Builds the tray icon and starts the pystray loop.
        Blocks the main thread — call this last in main().
        """
        icon_image = self._build_icon()
        self._icon = pystray.Icon(
            name="EyeSaver",
            icon=icon_image,
            title="20-20-20 Eye Saver",
            menu=self._build_menu()
        )

        self._refresh_thread.start()
        log.info("Tray icon started.")
        self._icon.run()   # ← blocks here until exit_action() calls icon.stop()

    def stop(self):
        """Stops the tray icon loop. Called by exit_action."""
        if self._icon:
            self._icon.stop()

    # ── Menu Construction ────────────────────────────────────

    def _build_menu(self):
        """
        Builds the right-click context menu.
        Menu items with dynamic text use lambda so they
        re-evaluate every time the menu is opened.
        """
        return Menu(
            # Status line — shows time remaining (non-clickable)
            MenuItem(
                lambda item: self._status_label(),
                action=None,
                enabled=False
            ),

            # Context line — shows what app is currently detected
            MenuItem(
                lambda item: self._context_label(),
                action=None,
                enabled=False
            ),

            Menu.SEPARATOR,

            # Pause / Resume toggle
            MenuItem(
                lambda item: "Resume Timer" if self._paused else "Pause Timer",
                action=self._toggle_pause
            ),

            # Force reset to full 20 minutes
            MenuItem(
                "Reset Timer",
                action=self._reset_action
            ),

            Menu.SEPARATOR,

            # Exit
            MenuItem(
                "Exit Eye Saver",
                action=self._exit_action
            ),
        )

    # ── Menu Label Helpers ───────────────────────────────────

    def _status_label(self):
        """
        Builds the top status line shown in the tray menu.
        Reads live data from TimerEngine.get_status().

        Examples:
          ⏱ 18:42 remaining  [RUNNING]
          ⏸ Timer paused
          ⏳ Waiting for fullscreen to end
        """
        if self._paused:
            return "⏸  Timer paused"

        status = self._timer.get_status()
        state  = status["state"]
        secs   = status["remaining"]

        mins = secs // 60
        sec  = secs % 60

        state_labels = {
            "GRACE":   f"⏳  Grace period — {mins:02d}:{sec:02d} left",
            "RUNNING": f"⏱  {mins:02d}:{sec:02d} remaining",
            "WARNING": f"⚠️   Break in {mins:02d}:{sec:02d}",
            "WAITING": f"🎮  Waiting for fullscreen to end",
            "SNOOZED": f"💤  Snoozed — {mins:02d}:{sec:02d} left",
            "STOPPED": f"⏹  Timer stopped",
        }

        return state_labels.get(state, f"⏱  {mins:02d}:{sec:02d}")

    def _context_label(self):
        """
        Shows the currently detected foreground window title.
        Helps the user understand why a notification was suppressed.

        Example:
          🖥  VLC media player
          🖥  Desktop
        """
        title = self._context.get_foreground_window_title()
        if not title:
            title = "Desktop"
        # Truncate long titles so the menu doesn't stretch too wide
        if len(title) > 40:
            title = title[:37] + "..."
        return f"🖥  {title}"

    # ── Menu Actions ─────────────────────────────────────────

    def _toggle_pause(self, icon, item):
        """
        Pauses or resumes the timer.
        Pause is implemented by stopping the TimerEngine thread.
        Resume restarts it from where the elapsed count was.
        Note: on resume, elapsed resets to 0 (clean restart)
        rather than resuming mid-count — simpler and more reliable.
        """
        if self._paused:
            log.info("Resuming timer from tray.")
            self._paused = False
            self._timer.reset()
        else:
            log.info("Pausing timer from tray.")
            self._paused = True
            self._timer.stop()

    def _reset_action(self, icon, item):
        """Forces an immediate reset to the full 20-minute countdown."""
        log.info("Manual reset triggered from tray.")
        self._paused = False
        self._timer.reset()

    def _exit_action(self, icon, item):
        """
        Clean shutdown sequence:
          1. Stop the timer thread
          2. Stop the activity monitor listeners
          3. Stop the tray icon loop (releases main thread)
        """
        log.info("Exit triggered from tray.")
        self._timer.stop()
        self._activity.stop()
        self.stop()

    # ── Icon Drawing ─────────────────────────────────────────

    def _build_icon(self):
        """
        Draws the system tray icon dynamically using Pillow.
        A dark blue square with white '20' text.
        64x64px — standard tray icon size.
        """
        size  = 64
        image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(image)

        # Background circle
        draw.ellipse(
            [2, 2, size - 2, size - 2],
            fill=(26, 54, 93)       # Dark navy blue
        )

        # '20' text centered
        draw.text(
            (14, 18),
            "20",
            fill=(255, 255, 255),
            # Default font — no external font file needed
        )

        return image

    # ── Background Refresh ───────────────────────────────────

    def _refresh_loop(self):
        """
        Refreshes the tray menu every second so the countdown
        display stays live. pystray requires calling
        icon.update_menu() to redraw dynamic menu items.
        """
        import time
        while True:
            time.sleep(1)
            if self._icon:
                try:
                    self._icon.update_menu()
                except Exception:
                    pass   # Icon may not be ready yet on first tick


