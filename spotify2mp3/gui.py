"""Interface graphique Tkinter (incluse avec Python, rien à installer).

Le travail long (connexion, téléchargements) tourne dans un thread séparé pour que
la fenêtre ne se fige pas. Le thread envoie ses messages dans une file (queue), et
la fenêtre la lit toutes les 100 ms : Tkinter ne doit être modifié que depuis le
thread principal.
"""

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from .config import load_config, save_config
from .converter import ERROR, NOT_FOUND, OK, SKIPPED, Converter, Options, summary
from .sources import load_tracks

APP_TITLE = "Playlist -> MP3 (Spotify / Apple Music)"
STATUS_COLORS = {OK: "#1a7f37", SKIPPED: "#6e7781", NOT_FOUND: "#bc4c00", ERROR: "#cf222e"}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("860x650")
        self.minsize(700, 500)

        self.config_data = load_config()
        self.events = queue.Queue()
        self.stop_flag = threading.Event()
        self.worker = None
        self.playlist_name = ""
        self.tracks = []

        self._build_widgets()
        self.after(100, self._process_events)

    # ------------------------------------------------------------------ UI --

    def _build_widgets(self):
        pad = {"padx": 6, "pady": 4}
        form = ttk.Frame(self, padding=10)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)

        self.source_var = tk.StringVar()
        self.client_var = tk.StringVar(value=self.config_data.get("client_id", ""))
        self.apple_var = tk.StringVar(value=self.config_data.get("apple_developer_token", ""))
        self.output_var = tk.StringVar(value=self.config_data.get("output_dir")
                                       or str(Path.cwd() / "musique"))
        self.bitrate_var = tk.StringVar(value=self.config_data.get("bitrate", "192k"))

        ttk.Label(form, text="Playlist (lien ou .txt) :").grid(row=0, column=0, sticky="w", **pad)
        ttk.Entry(form, textvariable=self.source_var).grid(row=0, column=1, sticky="ew", **pad)
        ttk.Button(form, text="Fichier...", command=self._choose_file).grid(row=0, column=2, **pad)

        ttk.Label(form, text="Client ID Spotify :").grid(row=1, column=0, sticky="w", **pad)
        ttk.Entry(form, textvariable=self.client_var, show="•").grid(row=1, column=1, sticky="ew", **pad)

        ttk.Label(form, text="Jeton Apple Music :").grid(row=2, column=0, sticky="w", **pad)
        ttk.Entry(form, textvariable=self.apple_var, show="•").grid(row=2, column=1, sticky="ew", **pad)
        ttk.Label(form, text="(optionnel)", foreground="#6e7781").grid(row=2, column=2, sticky="w", **pad)

        ttk.Label(form, text="Dossier de sortie :").grid(row=3, column=0, sticky="w", **pad)
        ttk.Entry(form, textvariable=self.output_var).grid(row=3, column=1, sticky="ew", **pad)
        ttk.Button(form, text="Parcourir...", command=self._choose_folder).grid(row=3, column=2, **pad)

        ttk.Label(form, text="Qualité :").grid(row=4, column=0, sticky="w", **pad)
        ttk.Combobox(form, textvariable=self.bitrate_var, state="readonly", width=8,
                     values=["128k", "192k", "256k", "320k"]).grid(row=4, column=1, sticky="w", **pad)

        buttons = ttk.Frame(self, padding=(10, 0))
        buttons.pack(fill="x")
        self.list_btn = ttk.Button(buttons, text="1. Charger les morceaux", command=self._on_list)
        self.convert_btn = ttk.Button(buttons, text="2. Convertir en MP3", command=self._on_convert)
        self.stop_btn = ttk.Button(buttons, text="Arrêter", command=self._on_stop, state="disabled")
        for b in (self.list_btn, self.convert_btn, self.stop_btn):
            b.pack(side="left", padx=4, pady=6)

        # Tableau des morceaux
        table_frame = ttk.Frame(self, padding=(10, 0))
        table_frame.pack(fill="both", expand=True)
        columns = ("num", "title", "artist", "duration", "status")
        self.table = ttk.Treeview(table_frame, columns=columns, show="headings", height=10)
        for col, label, width, anchor in [
            ("num", "#", 40, "e"), ("title", "Titre", 260, "w"), ("artist", "Artiste", 200, "w"),
            ("duration", "Durée", 60, "center"), ("status", "Statut", 110, "w"),
        ]:
            self.table.heading(col, text=label)
            self.table.column(col, width=width, anchor=anchor, stretch=col in ("title", "artist"))
        for status, color in STATUS_COLORS.items():
            self.table.tag_configure(status, foreground=color)
        self.table.tag_configure("running", background="#ddf4ff")
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.progress = ttk.Progressbar(self, mode="determinate")
        self.progress.pack(fill="x", padx=10, pady=6)

        self.log_box = ScrolledText(self, height=8, state="disabled", font=("Consolas", 9))
        self.log_box.pack(fill="both", padx=10, pady=(0, 10))

    def _choose_file(self):
        path = filedialog.askopenfilename(
            filetypes=[("Liste de morceaux ou export Musique/iTunes", "*.txt")])
        if path:
            self.source_var.set(path)

    def _choose_folder(self):
        path = filedialog.askdirectory()
        if path:
            self.output_var.set(path)

    def _set_busy(self, busy: bool):
        state = "disabled" if busy else "normal"
        self.list_btn.configure(state=state)
        self.convert_btn.configure(state=state)
        self.stop_btn.configure(state="normal" if busy else "disabled")

    def _write_log(self, text: str):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _fill_table(self):
        self.table.delete(*self.table.get_children())
        for i, t in enumerate(self.tracks):
            self.table.insert("", "end", iid=str(i),
                              values=(i + 1, t.title, t.artist, t.duration_str(), ""))
        self.progress.configure(maximum=max(len(self.tracks), 1), value=0)

    # ------------------------------------------------------------ actions --

    def _remember_settings(self):
        self.config_data.update(client_id=self.client_var.get().strip(),
                                apple_developer_token=self.apple_var.get().strip(),
                                output_dir=self.output_var.get().strip(),
                                bitrate=self.bitrate_var.get())
        try:
            save_config(self.config_data)
        except OSError:
            pass

    def _start_worker(self, target):
        if not self.source_var.get().strip():
            messagebox.showwarning(APP_TITLE, "Indique un lien de playlist ou un fichier .txt.")
            return
        self._remember_settings()
        self.stop_flag.clear()
        self._set_busy(True)
        self.worker = threading.Thread(target=target, daemon=True)
        self.worker.start()

    def _on_list(self):
        self._start_worker(self._task_load)

    def _on_convert(self):
        self._start_worker(self._task_convert)

    def _on_stop(self):
        self.stop_flag.set()
        self._write_log("Arrêt après le morceau en cours...")

    # --------------------------------------- code exécuté dans le thread --

    def _send(self, *event):
        self.events.put(event)

    def _load(self):
        name, tracks = load_tracks(self.source_var.get().strip(), dict(self.config_data),
                                   log=lambda m: self._send("log", m))
        self._send("tracks", name, tracks)
        self._send("log", f"Playlist « {name} » : {len(tracks)} morceau(x)")
        return name, tracks

    def _task_load(self):
        try:
            self._load()
        except Exception as exc:
            self._send("error", str(exc))
        finally:
            self._send("done")

    def _task_convert(self):
        try:
            name, tracks = self._load()
            converter = Converter(
                Options(output_dir=Path(self.output_var.get()), bitrate=self.bitrate_var.get()),
                log=lambda m: self._send("log", m),
                on_start=lambda i, t: self._send("start", i),
                on_result=lambda i, r: self._send("result", i, r.status),
                should_stop=self.stop_flag.is_set,
            )
            results = converter.convert_all(name, tracks)
            self._send("log", f"Terminé. {summary(results)}")
        except Exception as exc:
            self._send("error", str(exc))
        finally:
            self._send("done")

    # -------------------------------- lecture des messages (thread UI) --

    def _process_events(self):
        try:
            while True:
                kind, *data = self.events.get_nowait()
                if kind == "log":
                    self._write_log(data[0])
                elif kind == "tracks":
                    self.playlist_name, self.tracks = data
                    self._fill_table()
                elif kind == "start":
                    iid = str(data[0])
                    self.table.item(iid, tags=("running",))
                    self.table.set(iid, "status", "En cours...")
                    self.table.see(iid)
                elif kind == "result":
                    iid, status = str(data[0]), data[1]
                    self.table.set(iid, "status", status)
                    self.table.item(iid, tags=(status,))
                    self.progress.step(1)
                elif kind == "error":
                    self._write_log(f"Erreur : {data[0]}")
                    messagebox.showerror(APP_TITLE, data[0])
                elif kind == "done":
                    self._set_busy(False)
        except queue.Empty:
            pass
        self.after(100, self._process_events)


def launch():
    App().mainloop()
