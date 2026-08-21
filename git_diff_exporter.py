import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

APP_TITLE = "Git Diff Exporter"
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
SETTINGS_FILE = APP_DIR / "git_diff_exporter_settings.json"
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
ICON_FILE = BUNDLE_DIR / "git_diff_exporter.ico"

COLORS = {
    "bg": "#101820",
    "panel": "#17232d",
    "panel_2": "#1d2c38",
    "border": "#2d414e",
    "text": "#e8f0f2",
    "muted": "#9db0b8",
    "accent": "#2dd4bf",
    "accent_hover": "#5eead4",
    "danger": "#fb7185",
    "warning": "#fbbf24",
    "added": "#4ade80",
    "deleted": "#fb7185",
    "modified": "#38bdf8",
    "renamed": "#fb923c",
}


class GitDiffExporter(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        if ICON_FILE.exists():
            self.iconbitmap(str(ICON_FILE))
        self.geometry("1120x720")
        self.minsize(900, 600)
        self.configure(bg=COLORS["bg"])
        self.repo_configs = []
        self.active_index = None
        self.diff_items = []
        self.selected_paths = set()
        self.branch_values = []
        self.all_selected_var = tk.BooleanVar(value=True)
        self.log_queue = queue.Queue()
        self.detect_thread = None
        self._build_styles()
        self._build_ui()
        self._load_settings()
        self.after(100, self._drain_logs)

    def _build_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=COLORS["bg"])
        style.configure("Panel.TFrame", background=COLORS["panel"])
        style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text"], font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=COLORS["bg"], foreground=COLORS["muted"], font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=COLORS["bg"], foreground=COLORS["text"], font=("Segoe UI Semibold", 20))
        style.configure("Section.TLabel", background=COLORS["panel"], foreground=COLORS["text"], font=("Segoe UI Semibold", 11))
        style.configure("TButton", background=COLORS["panel_2"], foreground=COLORS["text"], borderwidth=0, padding=(12, 8), font=("Segoe UI Semibold", 9))
        style.map("TButton", background=[("active", COLORS["border"])])
        style.configure("Accent.TButton", background=COLORS["accent"], foreground="#062522")
        style.map("Accent.TButton", background=[("active", COLORS["accent_hover"])])
        style.configure("Danger.TButton", background="#542534", foreground="#ffd9df")
        style.map("Danger.TButton", background=[("active", "#713044")])
        style.configure("TEntry", fieldbackground=COLORS["panel_2"], foreground=COLORS["text"], insertcolor=COLORS["text"], bordercolor=COLORS["border"], padding=8)
        style.configure("TCombobox", fieldbackground=COLORS["panel_2"], background=COLORS["panel_2"], foreground=COLORS["text"], arrowcolor=COLORS["accent"], padding=7)
        style.map("TCombobox", fieldbackground=[("readonly", COLORS["panel_2"])], foreground=[("readonly", COLORS["text"])])
        style.configure("Large.TCheckbutton", background=COLORS["panel"], foreground=COLORS["text"], font=("Segoe UI Semibold", 11), padding=(5, 4))
        style.map("Large.TCheckbutton", background=[("active", COLORS["panel_2"])], foreground=[("active", COLORS["accent_hover"])])
        style.configure("Treeview", background=COLORS["panel_2"], fieldbackground=COLORS["panel_2"], foreground=COLORS["text"], rowheight=36, borderwidth=0, font=("Segoe UI", 11))
        style.configure("Treeview.Heading", background=COLORS["border"], foreground=COLORS["text"], font=("Segoe UI Semibold", 10), padding=8)
        style.map("Treeview", background=[("selected", "#155e68")])

    def _build_ui(self):
        header = ttk.Frame(self)
        header.pack(fill="x", padx=28, pady=(24, 14))
        ttk.Label(header, text="GIT DIFF", style="Muted.TLabel").pack(anchor="w")
        ttk.Label(header, text="Diff Exporter", style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text="Branch farklarını seçtiğiniz klasöre düzenli ve güvenli biçimde taşıyın.", style="Muted.TLabel").pack(anchor="w", pady=(3, 0))

        work_area = ttk.PanedWindow(self, orient="vertical")
        work_area.pack(fill="both", expand=True, padx=28, pady=(0, 20))
        body = ttk.Frame(work_area)
        work_area.add(body, weight=4)
        body.columnconfigure(0, weight=0, minsize=270)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        sidebar = ttk.Frame(body, style="Panel.TFrame", padding=18)
        sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        ttk.Label(sidebar, text="REPOSITORIES", style="Section.TLabel").pack(anchor="w")
        ttk.Label(sidebar, text="İşlem yapılacak repoyu seçin", style="Muted.TLabel").pack(anchor="w", pady=(3, 12))
        self.repo_list = tk.Listbox(sidebar, bg=COLORS["panel_2"], fg=COLORS["text"], selectbackground="#155e68", selectforeground="white", relief="flat", highlightthickness=0, activestyle="none", font=("Segoe UI", 10))
        self.repo_list.pack(fill="both", expand=True)
        self.repo_list.bind("<<ListboxSelect>>", self._on_repo_selected)
        buttons = ttk.Frame(sidebar, style="Panel.TFrame")
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="＋ Repo ekle", command=self._add_repo).pack(side="left", fill="x", expand=True, padx=(0, 5))
        ttk.Button(buttons, text="− Sil", style="Danger.TButton", command=self._remove_repo).pack(side="right")

        content = ttk.Frame(body, style="Panel.TFrame", padding=20)
        content.grid(row=0, column=1, sticky="nsew")
        content.columnconfigure(1, weight=1)
        content.rowconfigure(5, weight=1)
        ttk.Label(content, text="Diff çalışma alanı", style="Section.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        self.repo_label = ttk.Label(content, text="Bir repo seçin", style="Muted.TLabel")
        self.repo_label.grid(row=1, column=0, columnspan=3, sticky="w", pady=(3, 18))

        ttk.Label(content, text="Hedef branch").grid(row=2, column=0, sticky="w", pady=6)
        self.branch_var = tk.StringVar()
        self.branch_combo = ttk.Combobox(content, textvariable=self.branch_var, state="normal")
        self.branch_combo.grid(row=2, column=1, columnspan=2, sticky="ew", padx=(18, 0), pady=6)
        self.branch_combo.bind("<KeyRelease>", self._filter_branches)
        ttk.Label(content, text="Hedef klasör").grid(row=3, column=0, sticky="w", pady=6)
        target_row = ttk.Frame(content, style="Panel.TFrame")
        target_row.grid(row=3, column=1, columnspan=2, sticky="ew", padx=(18, 0), pady=6)
        target_row.columnconfigure(0, weight=1)
        self.target_var = tk.StringVar()
        ttk.Entry(target_row, textvariable=self.target_var).grid(row=0, column=0, sticky="ew")
        ttk.Button(target_row, text="Gözat", command=self._choose_target).grid(row=0, column=1, padx=(8, 0))

        actions = ttk.Frame(content, style="Panel.TFrame")
        actions.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(15, 14))
        ttk.Button(actions, text="↻  Farkları tespit et", style="Accent.TButton", command=self._detect_diff).pack(side="left")
        ttk.Button(actions, text="⇩  Farkları diske yaz", command=self._export_diff).pack(side="left", padx=8)
        ttk.Button(actions, text="Ayarları export et", command=self._export_settings).pack(side="right")

        result_frame = ttk.Frame(content, style="Panel.TFrame")
        result_frame.grid(row=5, column=0, columnspan=3, sticky="nsew")
        result_frame.columnconfigure(0, weight=1)
        result_frame.rowconfigure(1, weight=1)
        summary_row = ttk.Frame(result_frame, style="Panel.TFrame")
        summary_row.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        summary_row.columnconfigure(1, weight=1)
        ttk.Checkbutton(summary_row, text="Tümünü seç", style="Large.TCheckbutton", variable=self.all_selected_var, command=self._toggle_all).grid(row=0, column=0, sticky="w")
        self.summary_label = ttk.Label(summary_row, text="Henüz fark tespit edilmedi", style="Muted.TLabel")
        self.summary_label.grid(row=0, column=1, sticky="w", padx=(16, 0))
        tree_wrap = ttk.Frame(result_frame, style="Panel.TFrame")
        tree_wrap.grid(row=1, column=0, sticky="nsew")
        tree_wrap.columnconfigure(0, weight=1)
        tree_wrap.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(tree_wrap, columns=("selected", "status", "path"), show="headings")
        self.tree.heading("selected", text="SEÇ")
        self.tree.heading("status", text="DURUM")
        self.tree.heading("path", text="DOSYA")
        self.tree.column("selected", width=70, anchor="center", stretch=False)
        self.tree.column("status", width=100, anchor="center", stretch=False)
        self.tree.column("path", anchor="w")
        for tag, color in (("A", COLORS["added"]), ("D", COLORS["deleted"]), ("M", COLORS["modified"]), ("R", COLORS["renamed"])):
            self.tree.tag_configure(tag, foreground=color)
        self.tree.bind("<Button-1>", self._toggle_row)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)

        log_panel = ttk.Frame(work_area, style="Panel.TFrame", padding=(20, 12, 20, 16))
        work_area.add(log_panel, weight=1)
        log_header = ttk.Frame(log_panel, style="Panel.TFrame")
        log_header.pack(fill="x")
        ttk.Label(log_header, text="İŞLEM LOGLARI", style="Section.TLabel").pack(side="left")
        ttk.Button(log_header, text="Konsolu temizle", command=self._clear_console).pack(side="right")
        self.log_text = tk.Text(log_panel, height=7, bg="#0b1218", fg="#b8cbd0", insertbackground=COLORS["text"], relief="flat", font=("Consolas", 9), wrap="word")
        self.log_text.tag_configure("command", foreground=COLORS["accent_hover"])
        self.log_text.tag_configure("error", foreground=COLORS["danger"])
        self.log_text.tag_configure("warning", foreground=COLORS["warning"])
        self.log_text.tag_configure("success", foreground=COLORS["added"])
        self.log_text.pack(fill="both", expand=True, pady=(7, 0))

    def _default_config(self, path):
        return {"path": str(path), "target_branch": ""}

    def _load_settings(self):
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            self.repo_configs = data.get("repos", [])
            self.target_var.set(data.get("target_folder", ""))
        except (OSError, json.JSONDecodeError):
            self.repo_configs = []
        for config in self.repo_configs:
            self.repo_list.insert("end", Path(config.get("path", "")).name or config.get("path", ""))
        if self.repo_configs:
            self.repo_list.selection_set(0)
            self._activate_repo(0)
        self._log("Ayarlar yüklendi: " + str(SETTINGS_FILE))

    def _save_settings(self, path=SETTINGS_FILE):
        payload = {"target_folder": self.target_var.get().strip(), "repos": self.repo_configs, "exported_at": datetime.now().isoformat(timespec="seconds")}
        Path(path).write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")

    def _export_settings(self):
        path = filedialog.asksaveasfilename(title="Ayarları export et", defaultextension=".json", filetypes=[("JSON", "*.json")], initialfile="git_diff_exporter_settings.json")
        if not path:
            return
        try:
            self._save_settings(path)
            self._log("Ayarlar export edildi: " + path)
        except OSError as exc:
            messagebox.showerror("Ayar export hatası", str(exc))

    def _add_repo(self):
        path = filedialog.askdirectory(title="Git repository seçin")
        if not path:
            return
        if not (Path(path) / ".git").exists():
            messagebox.showwarning("Git repository değil", "Seçilen klasörde .git dizini bulunamadı.")
            return
        if any(Path(item["path"]).resolve() == Path(path).resolve() for item in self.repo_configs):
            messagebox.showinfo("Repo zaten ekli", "Bu repository zaten listede bulunuyor.")
            return
        self.repo_configs.append(self._default_config(path))
        self.repo_list.insert("end", Path(path).name)
        self.repo_list.selection_clear(0, "end")
        self.repo_list.selection_set("end")
        self._activate_repo(len(self.repo_configs) - 1)
        self._save_settings()
        self._log("Repo eklendi: " + path)

    def _remove_repo(self):
        if self.active_index is None:
            return
        name = Path(self.repo_configs[self.active_index]["path"]).name
        if not messagebox.askyesno("Repo sil", f"'{name}' listesinden silinsin mi?"):
            return
        index = self.active_index
        self.repo_configs.pop(index)
        self.repo_list.delete(index)
        self.active_index = None
        self.repo_label.config(text="Bir repo seçin")
        self.branch_combo["values"] = []
        self._save_settings()
        self._log("Repo silindi: " + name)

    def _on_repo_selected(self, _event=None):
        selection = self.repo_list.curselection()
        if selection:
            self._activate_repo(selection[0])

    def _activate_repo(self, index):
        self.active_index = index
        config = self.repo_configs[index]
        repo = Path(config["path"])
        self.repo_label.config(text=str(repo))
        self.target_var.set(self.target_var.get())
        self.branch_values = self._git_lines(repo, ["branch", "--format=%(refname:short)"])
        current = self._git_lines(repo, ["branch", "--show-current"])
        config["target_branch"] = config.get("target_branch") or (self.branch_values[0] if self.branch_values else "")
        self.branch_combo["values"] = self.branch_values
        self.branch_var.set(config.get("target_branch", ""))
        self._log(f"Aktif repo: {repo.name} | mevcut branch: {current or 'detached'}")

    def _filter_branches(self, _event=None):
        query = self.branch_var.get().strip().lower()
        matches = [branch for branch in self.branch_values if query in branch.lower()]
        self.branch_combo["values"] = matches

    def _choose_target(self):
        path = filedialog.askdirectory(title="Hedef klasör seçin")
        if path:
            self.target_var.set(path)
            self._save_settings()
            self._log("Hedef klasör seçildi: " + path)

    def _git_lines(self, repo, args):
        try:
            result = self._run_git(repo, args, text=True)
            return result.stdout.strip().splitlines()
        except (OSError, subprocess.CalledProcessError) as exc:
            self._log("Git komutu başarısız: " + str(exc), "error")
            return []

    def _run_git(self, repo, args, **kwargs):
        kwargs.setdefault("capture_output", True)
        kwargs.setdefault("check", True)
        command = "git " + " ".join(self._quote_command_arg(arg) for arg in args)
        self._log(f"$ {command}", "command")
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        result = subprocess.run(["git", *args], cwd=repo, **kwargs)
        if result.stdout:
            output = result.stdout.decode("utf-8", errors="replace") if isinstance(result.stdout, bytes) else result.stdout
            for line in output.strip().splitlines():
                self._log(line, "success")
        if result.stderr:
            error = result.stderr.decode("utf-8", errors="replace") if isinstance(result.stderr, bytes) else result.stderr
            self._log(error.strip(), "error")
        return result

    def _quote_command_arg(self, value):
        value = str(value)
        if any(char.isspace() for char in value) or '"' in value:
            return '"' + value.replace('"', '\\"') + '"'
        return value

    def _detect_diff(self):
        if self.active_index is None:
            messagebox.showwarning("Repo seçilmedi", "Önce bir repository seçin.")
            return
        if self.detect_thread and self.detect_thread.is_alive():
            return
        repo = Path(self.repo_configs[self.active_index]["path"])
        target = self.branch_var.get().strip()
        if not target:
            messagebox.showwarning("Branch seçilmedi", "Karşılaştırılacak hedef branch'i seçin.")
            return
        self.repo_configs[self.active_index]["target_branch"] = target
        self._save_settings()
        self.summary_label.config(text="Farklar tespit ediliyor...")
        self._log(f"Diff başlatıldı: {target} çalışma ağacına karşı")
        self.detect_thread = threading.Thread(target=self._detect_worker, args=(repo, target), daemon=True)
        self.detect_thread.start()

    def _detect_worker(self, repo, target):
        try:
            result = self._run_git(repo, ["diff", "--name-status", "--find-renames", "-z", target, "--"], text=False)
            items = []
            fields = result.stdout.decode("utf-8", errors="replace").split("\0")
            field_index = 0
            while field_index < len(fields) - 1:
                status = fields[field_index]
                field_index += 1
                if not status:
                    continue
                if "\t" in status:
                    status, path = status.split("\t", 1)
                    items.append((status, path))
                    continue
                path = fields[field_index]
                field_index += 1
                if status.startswith(("R", "C")) and field_index < len(fields):
                    path = fields[field_index]
                    field_index += 1
                items.append((status, path))
            for status, path in items:
                self._log(f"{status}\t{path}", "success")
            self.after(0, self._show_diff, items, None)
        except (OSError, subprocess.CalledProcessError) as exc:
            error = exc.stderr if isinstance(exc, subprocess.CalledProcessError) else str(exc)
            if isinstance(error, bytes):
                error = error.decode("utf-8", errors="replace")
            error = error.strip() or "git diff başarısız oldu"
            self.after(0, self._show_diff, [], error)

    def _show_diff(self, items, error):
        self.diff_items = items
        self.selected_paths = {path for _, path in items}
        self.all_selected_var.set(bool(items))
        for row in self.tree.get_children():
            self.tree.delete(row)
        for status, path in items:
            status_key = status[0] if status else "M"
            tag = status_key if status_key in {"A", "D", "M", "R"} else "M"
            self.tree.insert("", "end", iid=path, values=("☑", status, path), tags=(tag,))
        if error:
            self.summary_label.config(text="Diff alınamadı")
            self._log("HATA: " + error)
        else:
            self.summary_label.config(text=f"{len(items)} değişen dosya bulundu")
            self._log(f"Diff tamamlandı: {len(items)} dosya")

    def _toggle_row(self, event):
        row = self.tree.identify_row(event.y)
        column = self.tree.identify_column(event.x)
        if not row or column != "#1":
            return
        if row in self.selected_paths:
            self.selected_paths.remove(row)
            marker = "☐"
        else:
            self.selected_paths.add(row)
            marker = "☑"
        self.tree.set(row, "selected", marker)
        self.all_selected_var.set(bool(self.diff_items) and len(self.selected_paths) == len(self.diff_items))

    def _toggle_all(self):
        selected = self.all_selected_var.get()
        self.selected_paths = {path for _, path in self.diff_items} if selected else set()
        for status, path in self.diff_items:
            self.tree.set(path, "selected", "☑" if selected else "☐")

    def _safe_folder_name(self, value):
        invalid_chars = '<>:"/\\|?*'
        cleaned = "".join("_" if char in invalid_chars else char for char in value).strip(" .")
        return cleaned or "unnamed"

    def _export_diff(self):
        if self.active_index is None or not self.diff_items:
            messagebox.showwarning("Yazılacak fark yok", "Önce farkları tespit edin ve sonuç listesinde dosya olduğundan emin olun.")
            return
        selected_items = [(status, path) for status, path in self.diff_items if path in self.selected_paths]
        if not selected_items:
            messagebox.showwarning("Dosya seçilmedi", "Diske yazmak için en az bir dosyayı işaretleyin.")
            return
        target_root = Path(self.target_var.get().strip())
        if not target_root:
            messagebox.showwarning("Hedef klasör yok", "Önce bir hedef klasör belirleyin.")
            return
        repo = Path(self.repo_configs[self.active_index]["path"])
        current_branch = self._git_lines(repo, ["branch", "--show-current"])
        branch = current_branch[0] if current_branch else "detached"
        application_folder = self._safe_folder_name(repo.name)
        branch_folder = self._safe_folder_name(branch.replace("/", "__"))
        output_dir = target_root / application_folder / branch_folder
        if output_dir.exists():
            if not messagebox.askyesno("Klasör zaten var", f"'{output_dir}' zaten mevcut. İçeriği güncellemek istiyor musunuz?"):
                self._log("Export iptal edildi: hedef klasör zaten var")
                return
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            written = 0
            skipped = 0
            for status, relative_path in selected_items:
                if status.startswith("D"):
                    skipped += 1
                    self._log("Silinen dosya atlandı: " + relative_path)
                    continue
                try:
                    relative_file = Path(relative_path)
                    if relative_file.is_absolute() or ".." in relative_file.parts:
                        skipped += 1
                        self._log("Güvenli olmayan dosya yolu, atlandı: " + relative_path)
                        continue
                    source = repo / relative_file
                    destination = output_dir / relative_file
                    if not source.is_file():
                        skipped += 1
                        self._log("Dosya bulunamadı, atlandı: " + relative_path)
                        continue
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, destination)
                    written += 1
                except (OSError, ValueError) as exc:
                    skipped += 1
                    self._log(f"Dosya kopyalanamadı: {relative_path} ({exc})")
            self._save_settings()
            self._log(f"Export tamamlandı: {written} yazıldı, {skipped} silinen dosya atlandı")
            messagebox.showinfo("Export tamamlandı", f"{written} dosya yazıldı.\n\n{output_dir}")
        except (OSError, subprocess.CalledProcessError) as exc:
            self._log("HATA: Export başarısız: " + str(exc))
            messagebox.showerror("Export hatası", str(exc))

    def _clear_console(self):
        self.log_text.delete("1.0", "end")

    def _log(self, message, level="info"):
        self.log_queue.put((f"[{datetime.now():%H:%M:%S}] {message}\n", level))

    def _drain_logs(self):
        try:
            while True:
                message, level = self.log_queue.get_nowait()
                self.log_text.insert("end", message, level)
                self.log_text.see("end")
        except queue.Empty:
            pass
        self.after(100, self._drain_logs)


if __name__ == "__main__":
    GitDiffExporter().mainloop()
