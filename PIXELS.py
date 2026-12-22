"""
Auto Key Presser v4
-------------------
Presses a key over and over at a speed you choose.

The start/stop trigger can be a keyboard key OR a mouse button (the side
buttons or the middle button). The little window lets you change:

  Key to press - any keyboard key                      (default: G)
  Trigger      - any key, or a mouse side button       (default: mouse BACK button)
  Speed        - presses per second                    (default: 60)
  Mode         - Toggle: press the trigger once to start, again to stop
                 Hold:   only presses while you hold the trigger down
  Theme        - the button at the bottom switches dark / light mode
                 (the window's title bar follows on Windows)

Setup (once):   pip install pynput
Run:            python autoclicker_v4.py     (or use the desktop icon)

When started from a desktop icon the black console window closes by itself,
so only the app window stays open.

The trigger works even when this window is not focused. Note that the
program only listens to your buttons, it does not block them, so a side
button still does its normal job (e.g. "back" in a browser) in other apps.
"""

import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from pynput import keyboard, mouse

DEFAULT_CHAR = "g"
DEFAULT_RATE = 60
MIN_RATE, MAX_RATE = 1, 1000
DEFAULT_THEME = "dark"   # "dark" or "light"

# Default trigger: the mouse "back" side button (X1) if pynput has one on this
# system, otherwise F6. Change it any time with the Change button.
DEFAULT_HOTKEY = getattr(mouse.Button, "x1", keyboard.Key.f6)

MOUSE_NAMES = {
    "x1": "MOUSE BACK", "button8": "MOUSE BACK",
    "x2": "MOUSE FORWARD", "button9": "MOUSE FORWARD",
    "middle": "MOUSE MIDDLE",
}

THEMES = {
    "dark": dict(
        bg="#1e1e1e", fg="#e8e8e8", field="#2b2b2b", button="#3a3a3a",
        active="#4a4a4a", border="#5a5a5a", muted="#8a8a8a", select="#3b82f6",
    ),
    "light": dict(
        bg="#f3f3f3", fg="#1a1a1a", field="#ffffff", button="#e4e4e4",
        active="#d4d4d4", border="#adadad", muted="#8a8a8a", select="#2563eb",
    ),
}


def make_char_key(char):
    """Key for a letter. On Windows the virtual-key code is used because
    games and apps react to it more reliably than to unicode input."""
    if sys.platform == "win32":
        return keyboard.KeyCode.from_vk(ord(char.upper()), char=char)
    return keyboard.KeyCode.from_char(char)


def input_id(inp):
    """A comparable identity for a key or a mouse button."""
    if isinstance(inp, mouse.Button):
        return ("mouse", inp.name)
    if isinstance(inp, keyboard.Key):
        return ("special", inp.name)
    if getattr(inp, "char", None):
        return ("char", inp.char.lower())
    return ("vk", getattr(inp, "vk", None))


def input_name(inp):
    """Human readable name shown in the window."""
    if isinstance(inp, mouse.Button):
        return MOUSE_NAMES.get(inp.name, "MOUSE " + inp.name.upper())
    if isinstance(inp, keyboard.Key):
        return inp.name.upper()
    if getattr(inp, "char", None) and inp.char.isprintable():
        return inp.char.upper()
    return f"KEY {getattr(inp, 'vk', '?')}"


def set_title_bar_dark(window, dark):
    """Windows only: make the window's title bar dark or light.
    Does nothing (and never crashes) on other systems."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi
        user32.GetParent.argtypes = [wintypes.HWND]
        user32.GetParent.restype = wintypes.HWND
        user32.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        dwmapi.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
        ]

        window.update_idletasks()
        hwnd = user32.GetParent(window.winfo_id()) or window.winfo_id()
        value = ctypes.c_int(1 if dark else 0)
        for attribute in (20, 19):  # 20 = Windows 11 / newer Win 10, 19 = older Win 10
            result = dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
            )
            if result == 0:
                break
        # NOSIZE | NOMOVE | NOZORDER | NOACTIVATE | FRAMECHANGED:
        # makes Windows redraw the title bar right away.
        user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
    except Exception:
        pass


def detach_from_console():
    """Windows: if this program was started from a desktop icon or by
    double-clicking it (so a black console window opened with it), start a
    copy with no console and quit this one. You then only see the app window.
    When started from a terminal that is still in use (e.g. in VS Code),
    nothing changes."""
    if (sys.platform != "win32" or getattr(sys, "frozen", False)
            or os.environ.get("AUTOCLICKER_DETACHED") == "1"):
        return
    try:
        import ctypes
        import subprocess

        kernel32 = ctypes.windll.kernel32
        if not kernel32.GetConsoleWindow():
            return  # no console window to get rid of
        pids = (ctypes.c_uint * 4)()
        if kernel32.GetConsoleProcessList(pids, 4) > 1:
            return  # started from a terminal that is still in use: leave it
        exe = sys.executable
        pythonw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(pythonw):
            exe = pythonw
        subprocess.Popen(
            [exe, os.path.abspath(__file__)],
            env=dict(os.environ, AUTOCLICKER_DETACHED="1"),
            creationflags=0x00000008 | 0x00000200,  # DETACHED_PROCESS | NEW_PROCESS_GROUP
            close_fds=True,
        )
    except Exception:
        return  # something went wrong: just keep going in this window
    sys.exit(0)


class AutoPresser:
    def __init__(self, root):
        self.root = root
        self.controller = keyboard.Controller()

        self.target_key = make_char_key(DEFAULT_CHAR)   # key that gets pressed
        self.hotkey = DEFAULT_HOTKEY                    # key/button that starts it
        self.rate = float(DEFAULT_RATE)
        self.mode = "toggle"          # "toggle" or "hold"
        self.theme = DEFAULT_THEME    # "dark" or "light"
        self.capturing = None         # None, "target" or "hotkey"

        self.active = threading.Event()   # set = currently pressing
        self.quit = threading.Event()
        self.events = queue.Queue()       # listener/worker threads -> UI thread
        self._held = set()                # physically held inputs (ignore auto-repeat)

        self._build_ui()
        self._refresh()

        threading.Thread(target=self._press_loop, daemon=True).start()
        self.kb_listener = keyboard.Listener(
            on_press=self._on_press, on_release=self._on_release
        )
        self.mouse_listener = mouse.Listener(on_click=self._on_click)
        for listener in (self.kb_listener, self.mouse_listener):
            listener.daemon = True
            listener.start()

        self.root.after(30, self._drain_events)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        root = self.root
        root.title("PIXELS")

        try:
            root.iconbitmap(default=os.path.abspath("PIXELS.ico"))
        except Exception as e:
            print("ICON ERROR:", e)
        root.resizable(False, False)
        root.attributes("-topmost", True)

        self.style = ttk.Style(root)

        frm = ttk.Frame(root, padding=14)
        frm.grid()

        # Key to press
        ttk.Label(frm, text="Key to press").grid(row=0, column=0, sticky="w", pady=4)
        self.key_label = ttk.Label(frm, width=17, anchor="center", style="Field.TLabel")
        self.key_label.grid(row=0, column=1, padx=8)
        ttk.Button(
            frm, text="Change", width=8,
            command=lambda: self._begin_capture("target"),
        ).grid(row=0, column=2)

        # Trigger (keyboard key or mouse button)
        ttk.Label(frm, text="Start/stop with").grid(row=1, column=0, sticky="w", pady=4)
        self.hotkey_label = ttk.Label(frm, width=17, anchor="center", style="Field.TLabel")
        self.hotkey_label.grid(row=1, column=1, padx=8)
        ttk.Button(
            frm, text="Change", width=8,
            command=lambda: self._begin_capture("hotkey"),
        ).grid(row=1, column=2)

        # Speed
        ttk.Label(frm, text="Speed").grid(row=2, column=0, sticky="w", pady=4)
        self.rate_var = tk.StringVar(value=str(DEFAULT_RATE))
        spin = ttk.Spinbox(
            frm, from_=MIN_RATE, to=MAX_RATE, increment=1, width=15,
            textvariable=self.rate_var,
        )
        spin.grid(row=2, column=1, padx=8)
        # Put the last valid speed back if the box is left empty or invalid.
        spin.bind("<FocusOut>", lambda e: self.rate_var.set(f"{self.rate:g}"))
        spin.bind("<Return>", lambda e: self.root.focus_set())
        ttk.Label(frm, text="per second").grid(row=2, column=2, sticky="w")

        # Mode
        ttk.Label(frm, text="Mode").grid(row=3, column=0, sticky="w", pady=4)
        self.mode_var = tk.StringVar(value=self.mode)
        mode_frm = ttk.Frame(frm)
        mode_frm.grid(row=3, column=1, columnspan=2, sticky="w", padx=8)
        for text, value in (("Toggle", "toggle"), ("Hold", "hold")):
            ttk.Radiobutton(
                mode_frm, text=text, value=value, variable=self.mode_var,
                command=self._mode_changed,
            ).pack(side="left", padx=(0, 12))

        # Start/stop button + status
        self.start_btn = ttk.Button(frm, command=self._button_clicked)
        self.start_btn.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(10, 4))
        self.status = ttk.Label(frm, wraplength=320, justify="center")
        self.status.grid(row=5, column=0, columnspan=3, pady=(4, 0))

        # Dark / light mode button
        self.theme_btn = ttk.Button(frm, width=14, command=self._toggle_theme)
        self.theme_btn.grid(row=6, column=0, columnspan=3, sticky="e", pady=(10, 0))

        self._apply_theme()
        # Some Windows versions only repaint the title bar once the window is
        # actually on screen, so apply it once more a moment after start-up.
        self.root.after(200, self._apply_title_bar)

        # Only start watching the speed box once every widget exists.
        self.rate_var.trace_add("write", self._rate_changed)

    # ---------------------------------------------------------------- theme
    def _apply_theme(self):
        c = THEMES[self.theme]
        st = self.style
        st.theme_use("clam")  # the default Windows theme ignores most colours

        self.root.configure(bg=c["bg"])
        st.configure(
            ".", background=c["bg"], foreground=c["fg"], fieldbackground=c["field"],
            bordercolor=c["border"], lightcolor=c["bg"], darkcolor=c["bg"],
            troughcolor=c["field"], focuscolor=c["bg"],
        )
        st.configure("TLabel", background=c["bg"], foreground=c["fg"])
        st.configure(
            "Field.TLabel", background=c["field"], foreground=c["fg"],
            bordercolor=c["border"], relief="sunken", borderwidth=1, padding=2,
        )
        st.configure(
            "TButton", background=c["button"], foreground=c["fg"],
            bordercolor=c["border"], lightcolor=c["button"], darkcolor=c["button"],
            focuscolor=c["button"], padding=4,
        )
        st.map(
            "TButton",
            background=[("disabled", c["bg"]), ("pressed", c["active"]), ("active", c["active"])],
            foreground=[("disabled", c["muted"])],
        )
        st.configure(
            "TRadiobutton", background=c["bg"], foreground=c["fg"],
            indicatorcolor=c["field"], upperbordercolor=c["border"],
            lowerbordercolor=c["border"],
        )
        st.map(
            "TRadiobutton",
            background=[("active", c["bg"])],
            foreground=[("active", c["fg"])],
            indicatorcolor=[("selected", c["select"]), ("pressed", c["active"])],
        )
        st.configure(
            "TSpinbox", fieldbackground=c["field"], foreground=c["fg"],
            background=c["button"], arrowcolor=c["fg"], bordercolor=c["border"],
            lightcolor=c["field"], darkcolor=c["field"], insertcolor=c["fg"],
            selectbackground=c["select"], selectforeground="#ffffff",
        )

        self.theme_btn.config(
            text="Light mode" if self.theme == "dark" else "Dark mode"
        )
        self._apply_title_bar()

    def _apply_title_bar(self):
        set_title_bar_dark(self.root, self.theme == "dark")

    def _toggle_theme(self):
        self.theme = "light" if self.theme == "dark" else "dark"
        self._apply_theme()

    def _refresh(self, note=None):
        running = self.active.is_set()
        trigger = input_name(self.hotkey)

        self.key_label.config(
            text="Press a key…" if self.capturing == "target"
            else input_name(self.target_key)
        )
        self.hotkey_label.config(
            text="Press a button…" if self.capturing == "hotkey" else trigger
        )

        if self.mode == "toggle":
            self.start_btn.config(
                state="normal",
                text=f"Stop ({trigger})" if running else f"Start ({trigger})",
            )
        else:
            self.start_btn.config(state="disabled", text=f"Hold {trigger} to press")

        if note:
            text = note
        elif self.capturing == "target":
            text = "Press the new key (Esc cancels)"
        elif self.capturing == "hotkey":
            text = "Press a key or a mouse side button (Esc cancels)"
        elif running:
            text = f"Pressing {input_name(self.target_key)} at {self.rate:g}/sec"
        elif self.mode == "toggle":
            text = f"Stopped. Press {trigger} to start."
        else:
            text = f"Stopped. Hold {trigger} to press."
        self.status.config(text=text)

    # ------------------------------------------------------------- settings
    def _rate_changed(self, *_):
        try:
            value = float(self.rate_var.get())
        except ValueError:
            return  # keep the old speed until the box holds a number
        self.rate = max(MIN_RATE, min(MAX_RATE, value))
        self._refresh()

    def _mode_changed(self):
        self.mode = self.mode_var.get()
        self.active.clear()
        self.root.focus_set()
        self._refresh()

    def _button_clicked(self):
        if self.capturing or self.mode != "toggle":
            return
        self._flip()
        self._after_state_change()

    def _flip(self):
        if self.active.is_set():
            self.active.clear()
        else:
            self.active.set()

    def _after_state_change(self):
        self._refresh()
        if self.active.is_set():
            # Keep pressed letters from being typed into the speed box.
            self.root.focus_set()

    # --------------------------------------------------------- key capture
    def _begin_capture(self, which):
        self.active.clear()  # our own presses must not be captured
        self.capturing = which
        self.root.focus_set()
        self._refresh()

    def _finish_capture(self, which, inp):
        if isinstance(inp, keyboard.Key) and inp == keyboard.Key.esc:
            self._refresh(note="Cancelled.")
            return
        other = self.hotkey if which == "target" else self.target_key
        if input_id(inp) == input_id(other):
            self._refresh(note="That key is already used by the other setting.")
            return
        if which == "target":
            self.target_key = inp
        else:
            self.hotkey = inp
        self._refresh()

    # ------------------------------------------------------- input listeners
    # These run in pynput's listener threads, so they only touch thread-safe
    # things (Events, a Queue) and never the Tk widgets.
    def _on_click(self, x, y, button, pressed):
        if pressed:
            self._on_press(button)
        else:
            self._on_release(button)

    def _on_press(self, inp):
        if inp is None:
            return
        which = self.capturing
        if isinstance(inp, mouse.Button) and which:
            # While choosing: the key to press must be a keyboard key, and the
            # left/right buttons can't be the trigger (you need them for the
            # window itself).
            if which == "target" or inp in (mouse.Button.left, mouse.Button.right):
                return

        iid = input_id(inp)
        if iid in self._held:
            return  # keyboard auto-repeat of a key that is already down
        self._held.add(iid)

        if which:
            self.capturing = None
            self.events.put(("captured", which, inp))
            return

        if iid == input_id(self.hotkey):
            if self.mode == "toggle":
                self._flip()
            else:  # hold
                self.active.set()
            self.events.put(("refresh",))

    def _on_release(self, inp):
        if inp is None:
            return
        iid = input_id(inp)
        self._held.discard(iid)
        if self.mode == "hold" and not self.capturing and iid == input_id(self.hotkey):
            self.active.clear()
            self.events.put(("refresh",))

    def _drain_events(self):
        try:
            while True:
                ev = self.events.get_nowait()
                if ev[0] == "refresh":
                    self._after_state_change()
                elif ev[0] == "captured":
                    self._finish_capture(ev[1], ev[2])
                elif ev[0] == "error":
                    self._refresh(note=f"Error: {ev[1]}")
        except queue.Empty:
            pass
        if not self.quit.is_set():
            self.root.after(30, self._drain_events)

    # ------------------------------------------------------ worker thread
    def _press_loop(self):
        winmm = None
        if sys.platform == "win32":
            try:  # ask Windows for 1 ms timer resolution so 60+/sec is steady
                import ctypes
                winmm = ctypes.windll.winmm
                winmm.timeBeginPeriod(1)
            except Exception:
                winmm = None

        was_active = False
        next_time = time.perf_counter()
        try:
            while not self.quit.is_set():
                if not self.active.wait(0.1):
                    was_active = False
                    continue
                if not was_active:
                    next_time = time.perf_counter()
                    was_active = True

                try:
                    key = self.target_key
                    self.controller.press(key)
                    self.controller.release(key)
                except Exception as exc:  # e.g. missing OS permission
                    self.active.clear()
                    self.events.put(("error", str(exc)))
                    continue

                next_time += 1.0 / self.rate
                now = time.perf_counter()
                if next_time < now - 0.25:  # fell far behind: don't burst
                    next_time = now

                # Sleep most of the gap, spin for the last couple of ms.
                while self.active.is_set() and not self.quit.is_set():
                    remaining = next_time - time.perf_counter()
                    if remaining <= 0:
                        break
                    if remaining > 0.003:
                        time.sleep(min(remaining - 0.002, 0.05))
        finally:
            if winmm is not None:
                winmm.timeEndPeriod(1)

    # -------------------------------------------------------------- close
    def _close(self):
        self.active.clear()
        self.quit.set()
        self.kb_listener.stop()
        self.mouse_listener.stop()
        self.root.destroy()


def main():
    detach_from_console()
    root = tk.Tk()
    AutoPresser(root)
    root.mainloop()


if __name__ == "__main__":
    main()
