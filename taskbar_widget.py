import ctypes
from ctypes import wintypes
import json
import os
import threading
import tkinter as tk
from typing import Dict, List, Optional, Tuple

from PIL import ImageTk

from autostart import is_autostart_enabled, set_autostart
from models import DeviceBattery
from providers import poll_all_devices
from widget_renderer import render_taskbar_widget

DEFAULT_POLL_INTERVAL_SECONDS = 5
INTERVAL_OPTIONS = (3, 5, 10, 30, 60)
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

# Win32 constants
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


_user32.FindWindowW.restype = wintypes.HWND
_user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.UINT
]
_user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
_user32.GetSystemMetrics.argtypes = [ctypes.c_int]


def _enable_dpi_awareness() -> None:
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)
    except Exception:
        try:
            _user32.SetProcessDPIAware()
        except Exception:
            pass


def _load_config() -> dict:
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return data
    except (OSError, ValueError):
        pass
    return {}


def _save_config(data: dict) -> None:
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except OSError:
        pass


def _get_taskbar_rect() -> Optional[Tuple[int, int, int, int]]:
    hwnd = _user32.FindWindowW("Shell_TrayWnd", None)
    if not hwnd:
        return None
    r = RECT()
    if _user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return (r.left, r.top, r.right, r.bottom)
    return None


def _is_fullscreen_app_active(my_hwnd: int) -> bool:
    fg = _user32.GetForegroundWindow()
    if not fg or fg == my_hwnd:
        return False
    cls = ctypes.create_unicode_buffer(128)
    _user32.GetClassNameW(fg, cls, 128)
    if cls.value in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW", "Windows.UI.Core.CoreWindow"):
        return False
    r = RECT()
    if not _user32.GetWindowRect(fg, ctypes.byref(r)):
        return False
    sw = _user32.GetSystemMetrics(0)
    sh = _user32.GetSystemMetrics(1)
    return r.left <= 0 and r.top <= 0 and r.right >= sw and r.bottom >= sh


class TaskbarBatteryWidget:
    def __init__(self) -> None:
        _enable_dpi_awareness()
        self._config = _load_config()
        interval = int(self._config.get("poll_interval_seconds", DEFAULT_POLL_INTERVAL_SECONDS))
        self._poll_interval = interval if interval in INTERVAL_OPTIONS else DEFAULT_POLL_INTERVAL_SECONDS

        self._stop_event = threading.Event()
        self._refresh_event = threading.Event()
        self._data_lock = threading.Lock()
        self._devices: List[DeviceBattery] = []
        self._last_known: Dict[str, DeviceBattery] = {}
        self._last_render_key = None

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.configure(bg="#202024")
        self.root.attributes("-topmost", True)

        self._photo = None
        self._label = tk.Label(self.root, bg="#202024", bd=0, highlightthickness=0, cursor="fleur")
        self._label.pack(fill="both", expand=True)

        # Drag state
        self._drag_start_x = 0
        self._drag_start_y = 0
        self._win_start_x = 0
        self._win_start_y = 0
        self._dragging = False
        self._hidden_for_fullscreen = False

        self._label.bind("<ButtonPress-1>", self._on_drag_start)
        self._label.bind("<B1-Motion>", self._on_drag_motion)
        self._label.bind("<ButtonRelease-1>", self._on_drag_end)
        self._label.bind("<Button-3>", self._on_right_click)

        # Render initial placeholder so window has real dimensions
        self._apply_render([])
        self.root.update_idletasks()
        self._hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        self._configure_win32_style()
        self._position_initial()

        # Start background polling thread
        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._poll_thread.start()

        # UI timers
        self.root.after(200, self._ui_tick)
        self.root.after(800, self._keep_on_top_tick)

    def _configure_win32_style(self) -> None:
        # Hide from Alt+Tab and Taskbar
        ex_style = _user32.GetWindowLongW(self._hwnd, GWL_EXSTYLE)
        _user32.SetWindowLongW(self._hwnd, GWL_EXSTYLE, ex_style | WS_EX_TOOLWINDOW)

        # Native Windows 11 rounded corners
        pref = ctypes.c_int(DWMWCP_ROUND)
        try:
            _dwmapi.DwmSetWindowAttribute(
                self._hwnd,
                DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(pref),
                ctypes.sizeof(pref),
            )
        except Exception:
            pass

    def _default_position(self, side: str = "left") -> Tuple[int, int]:
        w = self.root.winfo_width() or 160
        h = self.root.winfo_height() or 34
        tb = _get_taskbar_rect()
        if tb:
            left, top, right, bottom = tb
            y = top + max(0, (bottom - top - h) // 2)
            if side == "right":
                # Placed near system tray area (to the left of typical tray icons)
                x = max(left + 12, right - w - 340)
            else:
                x = left + 14
            return (x, y)
        return (14, 14)

    def _position_initial(self) -> None:
        saved_x = self._config.get("widget_x")
        saved_y = self._config.get("widget_y")
        if isinstance(saved_x, int) and isinstance(saved_y, int):
            self.root.geometry(f"+{saved_x}+{saved_y}")
        else:
            x, y = self._default_position("left")
            self.root.geometry(f"+{x}+{y}")

    def _snap_to_side(self, side: str) -> None:
        x, y = self._default_position(side)
        self.root.geometry(f"+{x}+{y}")
        self._config["widget_x"] = x
        self._config["widget_y"] = y
        _save_config(self._config)

    def _on_drag_start(self, event) -> None:
        self._dragging = True
        self._drag_start_x = event.x_root
        self._drag_start_y = event.y_root
        self._win_start_x = self.root.winfo_x()
        self._win_start_y = self.root.winfo_y()

    def _on_drag_motion(self, event) -> None:
        if not self._dragging:
            return
        dx = event.x_root - self._drag_start_x
        dy = event.y_root - self._drag_start_y
        nx = self._win_start_x + dx
        ny = self._win_start_y + dy

        # Gentle vertical snap when near the taskbar
        tb = _get_taskbar_rect()
        if tb:
            _, top, _, bottom = tb
            h = self.root.winfo_height() or 34
            center_y = top + max(0, (bottom - top - h) // 2)
            if abs(ny - center_y) < 18:
                ny = center_y

        self.root.geometry(f"+{nx}+{ny}")

    def _on_drag_end(self, _event) -> None:
        self._dragging = False
        self._config["widget_x"] = self.root.winfo_x()
        self._config["widget_y"] = self.root.winfo_y()
        _save_config(self._config)

    def _format_status(self, dev: DeviceBattery) -> str:
        if dev.percent is None:
            return f"{dev.name}: sem leitura ({dev.source})"
        if not dev.online:
            return f"{dev.name}: {dev.percent}% (dormindo)"
        if dev.charging:
            return f"{dev.name}: {dev.percent}% (carregando)"
        return f"{dev.name}: {dev.percent}% (na bateria)"

    def _set_interval(self, seconds: int) -> None:
        self._poll_interval = seconds
        self._config["poll_interval_seconds"] = seconds
        _save_config(self._config)
        self._refresh_event.set()

    def _toggle_autostart(self) -> None:
        set_autostart(not is_autostart_enabled())

    def _on_right_click(self, event) -> None:
        menu = tk.Menu(self.root, tearoff=0)
        with self._data_lock:
            devs = list(self._devices)

        if devs:
            for dev in devs:
                menu.add_command(label=self._format_status(dev), state="disabled")
        else:
            menu.add_command(label="Nenhum periférico detectado", state="disabled")

        menu.add_separator()
        menu.add_command(label="Atualizar agora", command=lambda: self._refresh_event.set())

        interval_menu = tk.Menu(menu, tearoff=0)
        iv_var = tk.IntVar(value=self._poll_interval)
        for sec in INTERVAL_OPTIONS:
            interval_menu.add_radiobutton(
                label=f"{sec} segundos",
                variable=iv_var,
                value=sec,
                command=lambda s=sec: self._set_interval(s),
            )
        menu.add_cascade(label="Intervalo de atualização", menu=interval_menu)

        pos_menu = tk.Menu(menu, tearoff=0)
        pos_menu.add_command(label="Esquerda da barra", command=lambda: self._snap_to_side("left"))
        pos_menu.add_command(label="Perto do relógio", command=lambda: self._snap_to_side("right"))
        menu.add_cascade(label="Posição na barra", menu=pos_menu)

        auto_var = tk.BooleanVar(value=is_autostart_enabled())
        menu.add_checkbutton(
            label="Iniciar com o Windows",
            variable=auto_var,
            command=self._toggle_autostart,
        )

        menu.add_separator()
        menu.add_command(label="Sair", command=self.quit)

        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _poll_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                polled = poll_all_devices()
                merged: List[DeviceBattery] = []
                for dev in polled:
                    prev = self._last_known.get(dev.device_id)
                    if dev.percent is None and prev is not None and prev.percent is not None:
                        dev = DeviceBattery(
                            device_id=dev.device_id,
                            name=dev.name,
                            kind=dev.kind,
                            percent=prev.percent,
                            charging=False,
                            online=False,
                            source=dev.source,
                        )
                    if dev.percent is not None:
                        self._last_known[dev.device_id] = dev
                    merged.append(dev)

                with self._data_lock:
                    self._devices = merged
            except Exception:
                pass

            has_unknown = any(d.percent is None for d in self._devices)
            wait_s = min(3, self._poll_interval) if has_unknown else self._poll_interval
            self._refresh_event.wait(timeout=wait_s)
            self._refresh_event.clear()

    def _apply_render(self, devs: List[DeviceBattery]) -> None:
        img = render_taskbar_widget(devs)
        self._photo = ImageTk.PhotoImage(img)
        self._label.configure(image=self._photo)
        w, h = img.size
        x = self.root.winfo_x()
        y = self.root.winfo_y()
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _ui_tick(self) -> None:
        if self._stop_event.is_set():
            return
        with self._data_lock:
            devs = list(self._devices)
        key = tuple((d.device_id, d.name, d.kind, d.percent, d.charging, d.online) for d in devs)
        if key != self._last_render_key:
            self._last_render_key = key
            self._apply_render(devs)
        self.root.after(400, self._ui_tick)

    def _keep_on_top_tick(self) -> None:
        if self._stop_event.is_set():
            return
        try:
            fs = _is_fullscreen_app_active(self._hwnd)
            if fs and not self._hidden_for_fullscreen:
                self.root.withdraw()
                self._hidden_for_fullscreen = True
            elif not fs:
                if self._hidden_for_fullscreen:
                    self.root.deiconify()
                    self._hidden_for_fullscreen = False
                if not self._dragging:
                    _user32.SetWindowPos(
                        self._hwnd,
                        HWND_TOPMOST,
                        0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
                    )
        except Exception:
            pass
        self.root.after(800, self._keep_on_top_tick)

    def quit(self) -> None:
        self._stop_event.set()
        self._refresh_event.set()
        try:
            self.root.destroy()
        except Exception:
            pass

    def run(self) -> None:
        self.root.mainloop()
