"""
tray_manager.py - Windows System Tray integration using pystray.
"""

import threading
from typing import Callable, Optional
from PIL import Image, ImageDraw, ImageFont
import pystray
from pystray import MenuItem as item


def create_tray_image(ram_percent: float = 50.0, width: int = 64, height: int = 64) -> Image.Image:
    """
    Generate a sleek, crisp RAM chip icon for the Windows system tray.
    Color codes based on RAM load: Green (<60%), Yellow (60-75%), Red (>75%).
    """
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Pick status color
    if ram_percent >= 75.0:
        accent_color = (235, 87, 87, 255)    # Red / Coral
        bg_color = (60, 20, 20, 240)
    elif ram_percent >= 60.0:
        accent_color = (242, 201, 76, 255)   # Amber / Gold
        bg_color = (55, 45, 15, 240)
    else:
        accent_color = (39, 174, 96, 255)    # Emerald Green
        bg_color = (18, 48, 32, 240)

    # Outer chip body (rounded rectangle)
    chip_margin = 10
    draw.rounded_rectangle(
        [chip_margin, chip_margin, width - chip_margin, height - chip_margin],
        radius=8,
        fill=bg_color,
        outline=accent_color,
        width=3
    )

    # Chip pins on left and right
    pin_color = (180, 190, 205, 255)
    for y in [18, 28, 38, 48]:
        draw.line([3, y, chip_margin, y], fill=pin_color, width=2)
        draw.line([width - chip_margin, y, width - 4, y], fill=pin_color, width=2)

    # Inner memory bars
    bar_x0 = chip_margin + 6
    bar_x1 = width - chip_margin - 6
    total_bar_h = 24
    bar_y0 = 20

    # Draw background bar
    draw.rounded_rectangle(
        [bar_x0, bar_y0, bar_x1, bar_y0 + total_bar_h],
        radius=4,
        fill=(40, 44, 52, 255)
    )

    # Fill percentage bar
    fill_ratio = max(0.05, min(1.0, ram_percent / 100.0))
    fill_h = int(total_bar_h * fill_ratio)
    draw.rounded_rectangle(
        [bar_x0, bar_y0 + total_bar_h - fill_h, bar_x1, bar_y0 + total_bar_h],
        radius=4,
        fill=accent_color
    )

    return image


class SystemTrayManager:
    def __init__(
        self,
        on_open_dashboard: Callable[[], None],
        on_boost_now: Callable[[], None],
        on_deep_cleanup: Callable[[], None],
        on_toggle_auto: Callable[[], None],
        on_exit: Callable[[], None],
        get_status_text: Callable[[], str],
        is_auto_boost_enabled: Callable[[], bool]
    ):
        self.on_open_dashboard = on_open_dashboard
        self.on_boost_now = on_boost_now
        self.on_deep_cleanup = on_deep_cleanup
        self.on_toggle_auto = on_toggle_auto
        self.on_exit = on_exit
        self.get_status_text = get_status_text
        self.is_auto_boost_enabled = is_auto_boost_enabled

        self._icon: Optional[pystray.Icon] = None
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def _build_menu(self):
        def auto_label(item):
            status = "ON" if self.is_auto_boost_enabled() else "OFF"
            return f"⚡ Smart Boost: {status}"

        def status_label(item):
            return self.get_status_text()

        return pystray.Menu(
            item(status_label, lambda: None, enabled=False),
            pystray.Menu.SEPARATOR,
            item("🚀 Boost Now", lambda: self.on_boost_now()),
            item("🧹 Deep Cleanup", lambda: self.on_deep_cleanup()),
            item(auto_label, lambda: self.on_toggle_auto()),
            pystray.Menu.SEPARATOR,
            item("📊 Open Dashboard", lambda: self.on_open_dashboard(), default=True),
            item("❌ Exit", lambda: self.on_exit())
        )

    def start(self):
        """Start the system tray icon in a dedicated daemon thread."""
        img = create_tray_image(50.0)
        self._icon = pystray.Icon(
            "FreeRAMOptimizer",
            img,
            "RAM Optimizer - Smart Boost",
            menu=self._build_menu()
        )
        self._thread = threading.Thread(target=self._icon.run, daemon=True)
        self._thread.start()

    def update_icon(self, ram_percent: float, status_tooltip: Optional[str] = None):
        """Update system tray icon visuals and tooltip with current RAM percentage."""
        if self._icon:
            try:
                self._icon.icon = create_tray_image(ram_percent)
                if status_tooltip:
                    self._icon.title = status_tooltip
                self._icon.update_menu()
            except Exception:
                pass

    def notify(self, title: str, message: str):
        """Send a Windows desktop notification via system tray icon."""
        if self._icon:
            try:
                self._icon.notify(message, title)
            except Exception:
                pass

    def stop(self):
        """Stop and remove system tray icon."""
        if self._icon:
            try:
                self._icon.stop()
            except Exception:
                pass
