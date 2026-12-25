"""GeoVPN Windows entrypoint with Local single-instance mutex."""

from __future__ import annotations

import ctypes
import sys

from geovpn.ui.app import GeoVpnApp

_MUTEX_NAME = "Local\\GeoVPN_SingleInstance_Mutex"
_MUTEX_HANDLE = None


def _acquire_single_instance() -> bool:
    global _MUTEX_HANDLE
    if sys.platform != "win32":
        return True
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
        last_error = kernel32.GetLastError()
        _MUTEX_HANDLE = handle
        return handle != 0 and last_error != 183
    except Exception:
        return True


def main() -> None:
    if not _acquire_single_instance():
        return
    app = GeoVpnApp()
    app.mainloop()


if __name__ == "__main__":
    main()
