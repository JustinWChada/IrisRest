# ─────────────────────────────────────────────────────────────
# PART 8 — MAIN ENTRY POINT
#
# Assembles and starts all modules in the correct order.
# Wires circular dependencies (NotificationManager ↔ TimerEngine)
# Sets up logging so every module writes to the same log file.
#
# Startup sequence:
#   1. Logging
#   2. Self-installer (registry)
#   3. ActivityMonitor
#   4. ContextDetector
#   5. NotificationManager
#   6. TimerEngine (injected with 3, 4, 5)
#   7. Wire NotificationManager → TimerEngine (breaks circular dep)
#   8. TrayIcon (injected with 6, 3, 4)
#   9. Start ActivityMonitor background listeners
#  10. Start TimerEngine countdown
#  11. Start TrayIcon — blocks main thread here until exit
# ─────────────────────────────────────────────────────────────

import logging
import os
import sys


def setup_logging():
    """
    Writes logs to eye_saver.log in the same folder as the script.
    Also prints to console when running manually for debugging.
    Log rotates each run (mode='w') so it never grows too large.
    """
    log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eye_saver.log")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  [%(name)-20s]  %(levelname)s  %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.FileHandler(log_path, mode='w', encoding='utf-8'),
            logging.StreamHandler(sys.stdout),   # Remove this line for silent mode
        ]
    )
    logging.getLogger("PIL").setLevel(logging.WARNING)      # Suppress Pillow noise
    logging.getLogger("pystray").setLevel(logging.WARNING)  # Suppress pystray noise
    return logging.getLogger("Main")


def main():
    log = setup_logging()
    log.info("=" * 55)
    log.info(f"  EyeSaver starting up")
    log.info("=" * 55)

    # ── Step 1: Config is already loaded (Part 1 constants) ──
    # Import here so all parts can reference __main__ constants
    from config import APP_NAME, APP_VERSION, SCRIPT_PATH, PYTHON_EXE

    log.info(f"  Version   : {APP_VERSION}")
    log.info(f"  Script    : {SCRIPT_PATH}")
    log.info(f"  Interpreter: {PYTHON_EXE}")

    # ── Step 2: Self-installer ────────────────────────────────
    from installer import Installer
    installer = Installer()
    installer.ensure_installed()

    # ── Step 3: Activity Monitor ──────────────────────────────
    from activity_monitor import ActivityMonitor
    activity_monitor = ActivityMonitor()

    # ── Step 4: Context Detector ──────────────────────────────
    from context_detector import ContextDetector
    context_detector = ContextDetector()

    # ── Step 5: Notification Manager ─────────────────────────
    from notification_manager import NotificationManager
    notification_manager = NotificationManager()

    # ── Step 6: Timer Engine ──────────────────────────────────
    # Receives activity_monitor and context_detector so it can
    # query them each tick. Receives notification_manager so it
    # can fire warnings and break dialogs at the right moments.
    from timer_engine import TimerEngine
    timer_engine = TimerEngine(
        activity_monitor=activity_monitor,
        context_detector=context_detector,
        notification_manager=notification_manager,
    )

    # ── Step 7: Wire circular dependency ─────────────────────
    # NotificationManager needs TimerEngine to call reset/snooze
    # after the user responds to the dialog. Both now exist,
    # so we can safely inject TimerEngine into NotificationManager.
    notification_manager.set_timer_engine(timer_engine)

    # ── Step 8: Tray Icon ─────────────────────────────────────
    from tray_icon import TrayIcon
    tray_icon = TrayIcon(
        timer_engine=timer_engine,
        activity_monitor=activity_monitor,
        context_detector=context_detector,
    )

    # ── Step 9: Start background modules ─────────────────────
    log.info("Starting ActivityMonitor listeners...")
    activity_monitor.start()

    log.info("Starting TimerEngine countdown...")
    timer_engine.start()

    # ── Step 10: Start tray icon — blocks here until exit ────
    log.info("Starting TrayIcon on main thread...")
    log.info("App is running. Right-click the tray icon to control.")
    log.info("-" * 55)

    try:
        tray_icon.run()   # ← main thread blocks here
    except KeyboardInterrupt:
        log.info("KeyboardInterrupt received. Shutting down.")
        timer_engine.stop()
        activity_monitor.stop()

    log.info("EyeSaver exited cleanly.")


if __name__ == "__main__":
    main()