# ─────────────────────────────────────────────────────────────
# PART 4 — TIMER ENGINE
#
# The central coordinator of the app. Runs the 20-minute
# countdown on its own background thread. Talks to:
#
#   ActivityMonitor  → to detect idle and reset the timer
#   ContextDetector  → to delay notifications during fullscreen
#   NotificationManager → to trigger warnings and break dialogs
#
# Public API:
#   timer_engine.start()        → begins the countdown
#   timer_engine.stop()         → shuts down cleanly
#   timer_engine.snooze()       → restarts with snooze duration
#   timer_engine.reset()        → restarts with full work duration
#   timer_engine.get_status()   → returns current state as a dict
#                                  (used by tray icon to show time left)
# ─────────────────────────────────────────────────────────────

import time
import threading
import logging

from config import (
    WORK_DURATION,
    STARTUP_GRACE,
    WARNING_BEFORE_BREAK,
    SNOOZE_DURATION,
    IDLE_RESET_THRESHOLD,
)

log = logging.getLogger("TimerEngine")


class TimerEngine:
    """
    Drives the 20-minute countdown loop.

    Internal state machine has four modes:
      GRACE    → startup buffer (5 min), no idle checking
      RUNNING  → normal countdown, idle checking active
      WARNING  → 1-min warning fired, counting final minute
      WAITING  → break time but fullscreen detected, retrying
      SNOOZED  → user clicked No, short snooze countdown
      STOPPED  → app is shutting down
    """

    # State constants
    GRACE   = "GRACE"
    RUNNING = "RUNNING"
    WARNING = "WARNING"
    WAITING = "WAITING"
    SNOOZED = "SNOOZED"
    STOPPED = "STOPPED"

    def __init__(self, activity_monitor, context_detector, notification_manager):
        """
        Receives references to the other modules.
        The TimerEngine never imports them directly — they are
        injected here. This makes each module independently testable.
        """
        self._activity   = activity_monitor
        self._context    = context_detector
        self._notifier   = notification_manager

        self._state      = self.STOPPED
        self._elapsed    = 0          # seconds counted so far in current cycle
        self._duration   = 0          # total seconds in current cycle
        self._first_run  = True       # flag to trigger grace period once
        self._lock       = threading.Lock()
        self._stop_event = threading.Event()  # signals the thread to stop
        self._thread     = None

    # ── Public API ───────────────────────────────────────────

    def start(self):
        """
        Starts the countdown loop on a background daemon thread.
        On the very first call, uses STARTUP_GRACE instead of
        WORK_DURATION so the user has time to settle in.
        """
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            daemon=True,
            name="TimerEngineThread"
        )
        self._thread.start()
        log.info("TimerEngine started.")

    def stop(self):
        """
        Signals the countdown loop to exit cleanly.
        Called when the user exits via the tray menu.
        """
        with self._lock:
            self._state = self.STOPPED
        self._stop_event.set()
        log.info("TimerEngine stopped.")

    def snooze(self):
        """
        Called by NotificationManager when the user clicks No
        on the break dialog. Restarts the loop with the shorter
        snooze duration instead of the full work duration.
        """
        log.info("Snooze triggered.")
        self._restart(SNOOZE_DURATION, self.SNOOZED)

    def reset(self):
        """
        Called either when:
          - User confirms they took the break (clicks Yes), or
          - Idle reset was triggered by ActivityMonitor
        Restarts with the full WORK_DURATION.
        """
        log.info("Timer reset to full work duration.")
        self._activity.reset_active_time()
        self._restart(WORK_DURATION, self.RUNNING)

    def get_status(self):
        """
        Returns a snapshot of the current timer state.
        Used by the TrayIcon to show time remaining in the menu.

        Returns a dict:
          {
            "state":     "RUNNING",
            "remaining": 847,        ← seconds left
            "elapsed":   353,        ← seconds counted
            "duration":  1200,       ← total cycle length
          }
        """
        with self._lock:
            remaining = max(0, self._duration - self._elapsed)
            return {
                "state":     self._state,
                "remaining": remaining,
                "elapsed":   self._elapsed,
                "duration":  self._duration,
            }

    # ── Private — Core Loop ──────────────────────────────────

    def _run_loop(self):
        """
        The main countdown loop. Runs on its own thread.

        Each iteration sleeps 1 second then:
          1. Checks if stop was requested
          2. Checks for idle (resets if inactive)
          3. Increments elapsed time
          4. Fires WARNING at the right moment
          5. Fires BREAK check when duration is reached
        """

        # ── Determine starting duration ──────────────────────
        if self._first_run:
            duration = STARTUP_GRACE
            state    = self.GRACE
            log.info(f"Grace period started: {STARTUP_GRACE}s")
            self._first_run = False
        else:
            duration = WORK_DURATION
            state    = self.RUNNING

        with self._lock:
            self._duration = duration
            self._elapsed  = 0
            self._state    = state

        warning_fired = False   # Ensure warning only fires once per cycle

        # ── Tick loop ────────────────────────────────────────
        while not self._stop_event.is_set():
            time.sleep(1)

            if self._stop_event.is_set():
                break

            with self._lock:
                current_state = self._state

            # ── Idle check (skip during GRACE and SNOOZED) ───
            if current_state in (self.RUNNING, self.WARNING):
                if self._activity.is_idle():
                    log.info("Idle reset triggered.")
                    # Reset elapsed but keep the loop running —
                    # don't spawn a new thread, just zero the counter
                    with self._lock:
                        self._elapsed  = 0
                        self._state    = self.RUNNING
                        self._duration = WORK_DURATION
                    warning_fired = False
                    self._activity.reset_active_time()
                    continue

            # ── Increment elapsed time ───────────────────────
            with self._lock:
                self._elapsed += 1
                elapsed   = self._elapsed
                duration  = self._duration

            remaining = duration - elapsed

            # ── Fire WARNING at 1 minute remaining ───────────
            warning_threshold = WARNING_BEFORE_BREAK
            if (not warning_fired
                    and remaining <= warning_threshold
                    and remaining > 0
                    and current_state not in (self.GRACE, self.SNOOZED)):

                warning_fired = True
                with self._lock:
                    self._state = self.WARNING

                log.info("Warning threshold reached. Firing pre-warning.")
                # Fire in a separate thread so the loop keeps ticking
                threading.Thread(
                    target=self._notifier.show_warning,
                    daemon=True
                ).start()

            # ── Fire BREAK when countdown finishes ───────────
            if elapsed >= duration:
                log.info("Countdown complete. Checking context before break.")
                self._handle_break_time()
                return   # _handle_break_time restarts the loop itself

        log.info("TimerEngine loop exited.")

    def _handle_break_time(self):
        """
        Called when the countdown reaches zero.

        Checks ContextDetector first. If fullscreen is active,
        waits in a retry loop (every 30 seconds) until the
        user exits fullscreen, then fires the break notification.

        This is what prevents the app from rudely interrupting
        a game or movie at the exact moment it ends.
        """
        RETRY_INTERVAL = 30   # seconds between fullscreen rechecks

        with self._lock:
            self._state = self.WAITING

        while not self._stop_event.is_set():
            if self._context.should_suppress():
                log.info(
                    f"Break suppressed (fullscreen/media active). "
                    f"Retrying in {RETRY_INTERVAL}s."
                )
                # Wait in small increments so stop_event is responsive
                for _ in range(RETRY_INTERVAL):
                    if self._stop_event.is_set():
                        return
                    time.sleep(1)
            else:
                # Context is clear — fire the break notification
                log.info("Context clear. Firing break notification.")
                with self._lock:
                    self._state = self.RUNNING
                self._notifier.show_break_dialog()
                return

    # ── Private — Helpers ────────────────────────────────────

    def _restart(self, duration, state):
        """
        Stops the current loop thread and starts a fresh one
        with the given duration and state.

        Used by snooze() and reset() to restart cleanly without
        leaving orphaned threads behind.
        """
        # Signal current thread to stop
        self._stop_event.set()

        # Wait briefly for it to exit
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)

        # Clear the stop signal and launch fresh
        self._stop_event.clear()

        with self._lock:
            self._duration = duration
            self._elapsed  = 0
            self._state    = state
            self._first_run = False   # Grace only happens once

        self._thread = threading.Thread(
            target=self._run_loop,
            daemon=True,
            name="TimerEngineThread"
        )
        self._thread.start()
        log.info(f"Timer restarted: duration={duration}s, state={state}")


