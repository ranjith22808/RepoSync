import json
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

import repo_sync as rs

SETTINGS_FILE = Path.home() / ".repo-sync-gui.json"

DISPLAY = {
    rs.MISSING: "missing",
    rs.ONDISK: "on disk",
    rs.CLONED: "cloned",
    rs.UPDATED: "updated",
    rs.ERROR: "error",
}

ROW_TAGS = {
    rs.CLONED: "ok",
    rs.UPDATED: "ok",
    rs.ERROR: "err",
    rs.MISSING: "miss",
    rs.ONDISK: "disk",
}


def load_settings():
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_settings(data):
    try:
        SETTINGS_FILE.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


class RepoSyncApp:
    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.stop_flag = threading.Event()
        self.row_by_repo = {}
        self.state = {}
        self._build()
        settings = load_settings()
        self.dest_var.set(settings.get("dest", str(Path.home() / "Desktop")))
        self.log_line("Ready. Pick your external HDD folder, then click 'Load from GitHub'.")
        self.root.after(100, self._poll)

    def _build(self):
        self.root.title("GitHub Repo Sync - Clone / Update / Restore")
        self.root.geometry("860x640")
        self.root.minsize(720, 520)
        pad = {"padx": 10, "pady": 4}

        top = ttk.Frame(self.root)
        top.pack(fill="x", **pad)
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Destination folder:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.dest_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.dest_var).grid(row=0, column=1, sticky="we")
        ttk.Button(top, text="Browse...", command=self.choose_dest).grid(row=0, column=2, padx=(6, 0))

        opts = ttk.Frame(self.root)
        opts.pack(fill="x", **pad)
        ttk.Label(opts, text="User:").pack(side="left")
        self.owner_var = tk.StringVar()
        ttk.Entry(opts, width=16, textvariable=self.owner_var).pack(side="left", padx=(4, 12))
        ttk.Label(opts, text="Org:").pack(side="left")
        self.org_var = tk.StringVar()
        ttk.Entry(opts, width=16, textvariable=self.org_var).pack(side="left", padx=(4, 12))
        self.forks_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Include forks", variable=self.forks_var).pack(side="left", padx=(0, 12))
        self.ssh_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Use SSH", variable=self.ssh_var).pack(side="left")

        btns = ttk.Frame(self.root)
        btns.pack(fill="x", **pad)
        self.load_btn = ttk.Button(btns, text="Load from GitHub", command=self.on_load)
        self.load_btn.pack(side="left")
        self.scan_btn = ttk.Button(btns, text="Scan Folder", command=self.on_scan)
        self.scan_btn.pack(side="left", padx=(6, 0))
        self.clone_btn = ttk.Button(btns, text="Clone Missing", command=lambda: self.on_sync(rs.MISSING), state="disabled")
        self.clone_btn.pack(side="left", padx=(18, 0))
        self.sync_btn = ttk.Button(btns, text="Sync Existing", command=lambda: self.on_sync(rs.ONDISK), state="disabled")
        self.sync_btn.pack(side="left", padx=6)
        self.all_btn = ttk.Button(btns, text="Sync All", command=lambda: self.on_sync("all"), state="disabled")
        self.all_btn.pack(side="left")
        self.stop_btn = ttk.Button(btns, text="Stop", command=self.stop_flag.set, state="disabled")
        self.stop_btn.pack(side="right")

        self.progress = ttk.Progressbar(self.root, mode="determinate")
        self.progress.pack(fill="x", **pad)

        columns = ("repo", "status")
        self.tree = ttk.Treeview(self.root, columns=columns, show="headings", height=13)
        self.tree.heading("repo", text="Repository")
        self.tree.heading("status", text="Status")
        self.tree.column("repo", width=600, anchor="w")
        self.tree.column("status", width=180, anchor="center")
        self.tree.pack(fill="both", expand=True, **pad)
        for tag, color in (("ok", "#15803d"), ("err", "#b91c1c"), ("miss", "#6b7280"), ("disk", "#1d4ed8")):
            self.tree.tag_configure(tag, foreground=color)

        log_frame = ttk.LabelFrame(self.root, text="Log", padding=4)
        log_frame.pack(fill="both", padx=10, pady=(4, 10))
        self.log = scrolledtext.ScrolledText(log_frame, height=7, state="disabled", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True)

    def choose_dest(self):
        initial = self.dest_var.get() or str(Path.home() / "Desktop")
        chosen = filedialog.askdirectory(initialdir=initial, title="Choose destination folder on external HDD")
        if chosen:
            self.dest_var.set(chosen)
            save_settings({"dest": chosen})

    def log_line(self, text):
        self.log.config(state="normal")
        self.log.insert("end", f"[{time.strftime('%H:%M:%S')}] {text}\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def _set_row(self, name, code, state=None):
        values = (name, DISPLAY[code])
        tag = ROW_TAGS[code]
        iid = self.row_by_repo.get(name)
        if iid is None:
            iid = self.tree.insert("", "end", values=values, tags=(tag,))
            self.row_by_repo[name] = iid
        else:
            self.tree.item(iid, values=values, tags=(tag,))
        if state is not None:
            self.state[name] = state

    def _refresh_buttons(self):
        running = self.stop_btn["state"] == "normal"
        if running:
            return
        states = set(self.state.values())
        has_rows = bool(self.row_by_repo)
        self.load_btn.config(state="normal")
        self.scan_btn.config(state="normal")
        self.clone_btn.config(state="normal" if rs.MISSING in states else "disabled")
        self.sync_btn.config(state="normal" if rs.ONDISK in states else "disabled")
        self.all_btn.config(state="normal" if has_rows else "disabled")
        self.stop_btn.config(state="disabled")

    def start_worker(self, task):
        self.stop_flag.clear()
        for btn in (self.load_btn, self.scan_btn, self.clone_btn, self.sync_btn, self.all_btn):
            btn.config(state="disabled")
        self.stop_btn.config(state="normal")

        def wrapper():
            error = ""
            try:
                task()
            except Exception as exc:
                error = str(exc) or type(exc).__name__
            self.events.put(("done", error))

        threading.Thread(target=wrapper, daemon=True).start()

    def on_load(self):
        owner = self.owner_var.get().strip() or None
        org = self.org_var.get().strip() or None
        include_forks = self.forks_var.get()

        def task():
            target = org or owner or "your account"
            self.events.put(("log", f"Listing repositories for {target}..."))
            repos = rs.list_repos(owner, org, include_forks)
            dest = Path(self.dest_var.get()) if self.dest_var.get() else None
            local = set(rs.scan_folder(dest)) if dest and dest.is_dir() else {}
            self.events.put(("log", f"Found {len(repos)} repositories on GitHub, {len(local)} already on disk."))
            self.events.put(("clear",))
            for name in repos:
                on_disk = name in local
                yield_state = rs.ONDISK if on_disk else rs.MISSING
                self.events.put(("row", name, yield_state, yield_state))

        self.start_worker(task)

    def on_scan(self):
        dest = Path(self.dest_var.get()) if self.dest_var.get() else None
        if not dest or not dest.is_dir():
            messagebox.showwarning("Scan Folder", "Choose an existing destination folder first.")
            return

        def task():
            local = rs.scan_folder(dest)
            self.events.put(("log", f"Scanned {dest}: found {len(local)} git repository(ies)."))
            self.events.put(("scan_apply", sorted(local)))

        self.start_worker(task)

    def on_sync(self, mode):
        dest = Path(self.dest_var.get()) if self.dest_var.get() else None
        if not dest or not dest.is_dir():
            messagebox.showwarning("Sync", "Choose an existing destination folder first.")
            return
        targets = [n for n, s in self.state.items() if mode == "all" or s == mode]
        if not targets:
            messagebox.showinfo("Sync", "Nothing to do for this selection.")
            return
        save_settings({"dest": str(dest)})
        use_ssh = self.ssh_var.get()
        total = len(targets)
        self.events.put(("log", f"Syncing {total} repository(ies) to {dest} ..."))
        self.events.put(("total", total))

        def task():
            count = 0
            for name in targets:
                if self.stop_flag.is_set():
                    self.events.put(("log", "Stopped by user."))
                    break
                count += 1
                self.events.put(("log", f"[{count}/{total}] {name}: syncing..."))
                status, detail = rs.sync_repo(name, dest, use_ssh)
                new_state = rs.ONDISK if status != rs.ERROR else rs.ERROR
                self.events.put(("row", name, status, new_state))
                if detail:
                    self.events.put(("log", detail))
                self.events.put(("step",))

        self.start_worker(task)

    def _poll(self):
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "log":
                    self.log_line(event[1])
                elif kind == "clear":
                    self.tree.delete(*self.tree.get_children())
                    self.row_by_repo.clear()
                    self.state.clear()
                    self.progress.config(value=0)
                elif kind == "row":
                    _, name, code, state = event
                    self._set_row(name, code, state)
                elif kind == "scan_apply":
                    names = set(event[1])
                    for name in names:
                        if name not in self.state:
                            self.state[name] = rs.ONDISK
                            self._set_row(name, rs.ONDISK)
                        elif self.state[name] == rs.MISSING:
                            self._set_row(name, rs.ONDISK, rs.ONDISK)
                    for name, st in list(self.state.items()):
                        if name not in names and st == rs.ONDISK:
                            self.state[name] = rs.MISSING
                            self._set_row(name, rs.MISSING, rs.MISSING)
                elif kind == "total":
                    self.progress.config(maximum=max(event[1], 1), value=0)
                elif kind == "step":
                    self.progress.step(1)
                elif kind == "done":
                    error = event[1]
                    if error:
                        self.log_line(f"ERROR: {error}")
                        messagebox.showerror("GitHub Repo Sync", error)
                    else:
                        self.log_line("Done.")
        except queue.Empty:
            pass
        self._refresh_buttons()
        self.root.after(100, self._poll)


def main():
    root = tk.Tk()
    style = ttk.Style(root)
    for theme in ("vista", "clam"):
        if theme in style.theme_names():
            style.theme_use(theme)
            break
    RepoSyncApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
