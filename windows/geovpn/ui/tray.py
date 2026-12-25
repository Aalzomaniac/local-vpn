"""System tray controller for GeoVPN."""

from __future__ import annotations

import threading
from typing import Callable

from PIL import Image, ImageDraw
import pystray


def _build_icon(connected: bool) -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    color = (16, 185, 129, 255) if connected else (14, 165, 233, 255)
    draw.ellipse([3, 3, size - 3, size - 3], fill=(13, 18, 28, 255), outline=color, width=4)
    draw.ellipse([16, 16, 48, 48], outline=color, width=3)
    draw.ellipse([24, 16, 40, 48], outline=color, width=2)
    draw.line([(16, 32), (48, 32)], fill=color, width=2)
    return img


class TrayController:
    def __init__(
        self,
        on_open: Callable[[], None],
        on_toggle: Callable[[], None],
        on_quit: Callable[[], None],
        is_connected: Callable[[], bool],
    ) -> None:
        self._on_open = on_open
        self._on_toggle = on_toggle
        self._on_quit = on_quit
        self._is_connected = is_connected
        self._icon: pystray.Icon | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._icon is not None:
            return
        menu = pystray.Menu(
            pystray.MenuItem("Open GeoVPN", lambda *_: self._on_open(), default=True),
            pystray.MenuItem(
                lambda _: "Disconnect" if self._is_connected() else "Connect Active Profile",
                lambda *_: self._on_toggle(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit GeoVPN", lambda *_: self._on_quit()),
        )
        self._icon = pystray.Icon("GeoVPN", _build_icon(False), "GeoVPN — Disconnected", menu)
        self._thread = threading.Thread(target=self._icon.run, daemon=True)
        self._thread.start()

    def refresh(self) -> None:
        if self._icon is not None:
            try:
                conn = self._is_connected()
                self._icon.icon = _build_icon(conn)
                self._icon.title = "GeoVPN — Connected" if conn else "GeoVPN — Disconnected"
            except Exception:
                pass

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None
