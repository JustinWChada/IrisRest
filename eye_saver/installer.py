# ─────────────────────────────────────────────────────────────
# PART 7 — SELF INSTALLER
#
# Registers the app in the Windows Registry Run key so it
# starts automatically on every login.
#
# Registry path used:
#   HKEY_CURRENT_USER\Software\Microsoft\Windows\
#   CurrentVersion\Run
#
# This is the same mechanism Windows uses for OneDrive,
# Teams, and other tray apps. No admin rights required
# since we write to HKCU (current user) not HKLM (machine).
#
# Public API:
#   installer.is_registered()   → True if already in registry
#   installer.install()         → writes registry entry
#   installer.uninstall()       → removes registry entry
#   installer.ensure_installed()→ installs only if not already registered
# ─────────────────────────────────────────────────────────────

import logging
import winreg

from config import APP_NAME, SCRIPT_PATH, PYTHON_EXE

log = logging.getLogger("Installer")

# The registry key where startup entries live
REGISTRY_KEY  = r"Software\Microsoft\Windows\CurrentVersion\Run"

# The command Windows will run at login
STARTUP_CMD   = f'"{PYTHON_EXE}" "{SCRIPT_PATH}"'


class Installer:

    # ── Public API ───────────────────────────────────────────

    def is_registered(self):
        """
        Checks if EyeSaver already has an entry in the Run key.
        Returns True if found, False if not or if check fails.
        """
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                REGISTRY_KEY,
                0,
                winreg.KEY_READ
            )
            value, _ = winreg.QueryValueEx(key, APP_NAME)
            winreg.CloseKey(key)
            log.info(f"Registry entry found: {value}")
            return True

        except FileNotFoundError:
            # Key exists but APP_NAME entry does not
            return False
        except Exception as e:
            log.warning(f"is_registered() check failed: {e}")
            return False

    def install(self):
        """
        Writes the startup entry to the registry.
        Uses pythonw.exe (not python.exe) so no terminal
        window appears when Windows launches the app at login.
        """
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                REGISTRY_KEY,
                0,
                winreg.KEY_SET_VALUE
            )
            winreg.SetValueEx(
                key,
                APP_NAME,           # Entry name visible in Task Manager > Startup
                0,
                winreg.REG_SZ,      # Plain string value type
                STARTUP_CMD
            )
            winreg.CloseKey(key)
            log.info(f"Installed to registry: {STARTUP_CMD}")
            return True

        except Exception as e:
            log.error(f"install() failed: {e}")
            return False

    def uninstall(self):
        """
        Removes the registry entry.
        Called if user selects 'Remove from Startup' in tray menu.
        Does not close the app — just stops it auto-starting next login.
        """
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                REGISTRY_KEY,
                0,
                winreg.KEY_SET_VALUE
            )
            winreg.DeleteValue(key, APP_NAME)
            winreg.CloseKey(key)
            log.info("Registry entry removed.")
            return True

        except FileNotFoundError:
            log.info("No registry entry to remove.")
            return True
        except Exception as e:
            log.error(f"uninstall() failed: {e}")
            return False

    def ensure_installed(self):
        """
        Called once at startup by main().
        Installs silently if not already registered.
        Does nothing if already registered — safe to call every run.
        """
        if not self.is_registered():
            log.info("Not registered. Installing now.")
            success = self.install()
            if success:
                log.info("Auto-start registered successfully.")
            else:
                log.warning("Auto-start registration failed silently.")
        else:
            log.info("Already registered. Skipping install.")


