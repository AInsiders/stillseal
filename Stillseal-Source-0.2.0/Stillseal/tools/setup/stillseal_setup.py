"""Graphical installer for the StillSeal Linux archive."""
from __future__ import annotations

import os
import shutil
import sys
import tarfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

BG = "#0c161e"
CARD = "#17202a"
FG = "#e6eaf0"
MUTED = "#b5bec9"
ACCENT = "#0092ff"
ACCENT_TEXT = "#041018"
ARCHIVE_NAME = "Stillseal-Linux-0.2.3-x86_64.tar.xz"


def program_directory() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def logo_path() -> Path | None:
    candidates = []
    if getattr(sys, "frozen", False):
        meipass = Path(getattr(sys, "_MEIPASS", program_directory()))
        candidates += [meipass / "logo.png", program_directory() / "logo.png"]
    here = Path(__file__).resolve()
    candidates += [
        here.parent / "logo.png",
        here.parents[2] / "ui" / "assets" / "logo.png",
        Path.cwd() / "ui" / "assets" / "logo.png",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def default_archive() -> Path | None:
    chosen = os.environ.get("STILLSEAL_ARCHIVE")
    if chosen and Path(chosen).is_file():
        return Path(chosen)
    sibling = program_directory() / ARCHIVE_NAME
    return sibling if sibling.is_file() else None


def glibc_ok() -> str | None:
    try:
        import ctypes
        gnu = ctypes.CDLL(None).gnu_get_libc_version
        gnu.restype = ctypes.c_char_p
        raw = gnu().decode()
    except (OSError, AttributeError):
        return None
    major, minor = (int(part) for part in raw.split(".", 1))
    if (major, minor) < (2, 39):
        return f"This system has glibc {raw}. StillSeal needs glibc 2.39 or later."
    return None


def seccomp_ok() -> str | None:
    candidates = (
        Path("/lib/x86_64-linux-gnu/libseccomp.so.2"),
        Path("/usr/lib64/libseccomp.so.2"),
        Path("/lib64/libseccomp.so.2"),
    )
    if any(path.exists() for path in candidates):
        return None
    try:
        text = Path("/etc/ld.so.cache").read_bytes()
    except OSError:
        text = b""
    if b"libseccomp.so.2" in text:
        return None
    return "libseccomp.so.2 is missing. On Debian or Ubuntu, install the libseccomp2 package, then run setup again."


class Setup(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("StillSeal Setup")
        self.configure(bg=BG)
        self.geometry("640x460")
        self.minsize(640, 460)
        self.archive = tk.StringVar(value=str(default_archive() or ""))
        home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        self.destination = tk.StringVar(value=str(home / "stillseal"))
        self.status = tk.StringVar(value="Choose the StillSeal archive, then install.")
        self.installing = False
        self._build()

    def _build(self) -> None:
        pad = {"padx": 28, "pady": 0}
        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=28, pady=(24, 6))
        logo = logo_path()
        if logo is not None:
            try:
                image = tk.PhotoImage(file=str(logo))
                factor = max(1, image.height() // 56)
                if factor > 1:
                    image = image.subsample(factor, factor)
                self._logo = image
                tk.Label(header, image=image, bg=BG).pack(side="left", padx=(0, 14))
            except tk.TclError:
                self._logo = None
        tk.Label(header, text="Install StillSeal", bg=BG, fg=FG, font=("Segoe UI", 22, "bold"), anchor="w").pack(side="left", fill="x", expand=True)
        tk.Label(
            self,
            text="Installs StillSeal for this account and adds an application menu entry.\nThe vault stays in your profile and is not removed if you uninstall later.",
            bg=BG, fg=MUTED, font=("Segoe UI", 11), justify="left", anchor="w",
        ).pack(fill="x", **pad)
        card = tk.Frame(self, bg=CARD)
        card.pack(fill="x", padx=28, pady=22)
        self._row(card, "Archive", self.archive, self.browse_archive)
        self._row(card, "Install to", self.destination, self.browse_destination)
        tk.Button(
            self, text="Install", command=self.start, bg=ACCENT, fg=ACCENT_TEXT,
            activebackground="#1fc2fc", activeforeground=ACCENT_TEXT, relief="flat",
            font=("Segoe UI", 12, "bold"), padx=18, pady=8, cursor="hand2",
        ).pack(anchor="w", padx=28)
        tk.Label(self, textvariable=self.status, bg=BG, fg=FG, font=("Segoe UI", 11), wraplength=580, justify="left", anchor="w").pack(fill="x", padx=28, pady=18)

    def _row(self, parent: tk.Frame, label: str, variable: tk.StringVar, browse) -> None:
        tk.Label(parent, text=label, bg=CARD, fg=MUTED, font=("Segoe UI", 10), anchor="w").pack(fill="x", padx=16, pady=(12, 2))
        line = tk.Frame(parent, bg=CARD)
        line.pack(fill="x", padx=16, pady=(0, 8))
        tk.Entry(line, textvariable=variable, bg="#0e1822", fg=FG, insertbackground=FG, relief="flat", font=("Segoe UI", 11)).pack(side="left", fill="x", expand=True, ipady=6)
        tk.Button(line, text="Browse", command=browse, bg="#1c2834", fg=FG, relief="flat", padx=12, pady=6).pack(side="left", padx=(8, 0))

    def browse_archive(self) -> None:
        picked = filedialog.askopenfilename(parent=self, title="StillSeal archive", filetypes=[("StillSeal archive", "*.tar.xz"), ("All files", "*.*")])
        if picked:
            self.archive.set(picked)

    def browse_destination(self) -> None:
        picked = filedialog.askdirectory(parent=self, title="Install folder")
        if picked:
            self.destination.set(picked)

    def start(self) -> None:
        if self.installing:
            return
        archive = Path(self.archive.get().strip())
        destination = Path(self.destination.get().strip()).expanduser()
        if not archive.is_file():
            messagebox.showerror("StillSeal Setup", "Choose the StillSeal Linux archive.", parent=self)
            return
        problem = glibc_ok() or seccomp_ok()
        if problem:
            messagebox.showerror("StillSeal Setup", problem, parent=self)
            return
        self.installing = True
        self.status.set("Installing…")
        threading.Thread(target=self._install, args=(archive, destination), daemon=True).start()

    def _install(self, archive: Path, destination: Path) -> None:
        try:
            if destination.exists():
                shutil.rmtree(destination)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tarfile.open(archive, "r:xz") as bundle:
                member = next((item for item in bundle.getmembers() if item.name == "Stillseal/Stillseal"), None)
                if member is None:
                    raise RuntimeError("This archive does not contain the StillSeal program.")
                bundle.extractall(destination.parent, filter="data")
            extracted = destination.parent / "Stillseal"
            if extracted.resolve() != destination.resolve():
                extracted.rename(destination)
            program = destination / "Stillseal"
            program.chmod(0o755)
            apps = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "applications"
            apps.mkdir(parents=True, exist_ok=True)
            icon = destination / "ui" / "assets" / "logo.png"
            lines = [
                "[Desktop Entry]",
                "Type=Application",
                "Name=StillSeal",
                "Comment=Offline encryption and password vault",
                f"Exec={program}",
                f"Path={destination}",
                "Terminal=false",
                "Categories=Utility;Security;",
                "StartupWMClass=StillSeal",
            ]
            if icon.is_file():
                lines.append(f"Icon={icon}")
            (apps / "stillseal.desktop").write_text("\n".join(lines) + "\n", encoding="utf-8")
        except Exception as error:
            self.after(0, lambda: self._failed(str(error)))
            return
        self.after(0, lambda: self._finished(destination))

    def _failed(self, message: str) -> None:
        self.installing = False
        self.status.set("Setup did not finish.")
        messagebox.showerror("StillSeal Setup", message, parent=self)

    def _finished(self, destination: Path) -> None:
        self.installing = False
        self.status.set("StillSeal is installed. You can open it from the application menu.")
        if messagebox.askyesno("StillSeal Setup", "StillSeal is installed. Open it now?", parent=self):
            os.spawnl(os.P_NOWAIT, str(destination / "Stillseal"), str(destination / "Stillseal"))
            self.destroy()


if __name__ == "__main__":
    Setup().mainloop()
