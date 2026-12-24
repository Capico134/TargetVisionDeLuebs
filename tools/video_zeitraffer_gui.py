import json
import os
import re
import statistics
import subprocess
#import tempfile
import threading
import zipfile
import platform
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

try:
    import cv2
except ImportError:
    cv2 = None


# =============================================================================
# 1. HILFS- & LOGIKFUNKTIONEN (unabhängig von der GUI)
# =============================================================================

def parse_float(text, default=0.0):
    """Parst Komma- oder Punkt-Zahlen fehlertolerant."""
    try:
        return float(str(text).strip().replace(",", "."))
    except ValueError:
        return default


def format_time(seconds):
    """Formatiert Sekunden als MM:SS.s (unterstützt auch negative Werte)."""
    sign = "-" if seconds < 0 else ""
    s = abs(seconds)
    mins = int(s // 60)
    rem = s - mins * 60
    return f"{sign}{mins:02d}:{rem:04.1f}"


def parse_time(text):
    """Parst 'MM:SS.s', 'HH:MM:SS' oder reine Sekunden (z.B. '95,5')."""
    raw = text.strip().replace(",", ".")
    if ":" not in raw:
        return float(raw)
    parts = [float(p) for p in raw.split(":")]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    raise ValueError("Ungültiges Zeitformat")


def is_out_of_bounds(t_video, video_duration):
    """Prüft, ob ein Zeitpunkt vor Videostart oder nach Videoende liegt."""
    if t_video < 0.0:
        return True
    if video_duration is not None and t_video > video_duration:
        return True
    return False


def load_match_data(path):
    """Lädt match.json direkt oder ohne Entpacken aus einer .zip-Datei."""
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path, "r") as zf:
            json_files = [
                name for name in zf.namelist()
                if name.lower().endswith(".json") and not name.startswith("__MACOSX")
            ]
            if not json_files:
                raise ValueError("Keine JSON-Datei im ZIP-Archiv gefunden.")
            target = next(
                (n for n in json_files if os.path.basename(n).lower() == "match.json"),
                json_files[0]
            )
            with zf.open(target) as f:
                return json.loads(f.read().decode("utf-8")), os.path.basename(target)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f), os.path.basename(path)


def calc_offset_seconds(video_path, start_zeit_str):
    """Berechnet den Zeitversatz (Match-Start minus Video-Start) inkl. negativem Offset."""
    if not video_path or not start_zeit_str:
        return 0.0
    match = re.search(r"_(\d{8})_(\d{6})", os.path.basename(video_path))
    if not match:
        return 0.0
    try:
        vid_dt = datetime.strptime(match.group(1) + match.group(2), "%Y%m%d%H%M%S")
        match_dt = datetime.strptime(start_zeit_str, "%d.%m.%y %H:%M:%S")
        return (match_dt - vid_dt).total_seconds()
    except ValueError:
        return 0.0

def find_matching_video(match_path, start_zeit_str, max_diff_sec=240, min_size_mb=5.0, preferred_side=None):
    """Sucht im zugehörigen rec-Ordner nach der zeitlich naheliegendsten MP4-Aufnahme."""
    if not match_path or not start_zeit_str:
        return None
    try:
        match_dt = datetime.strptime(start_zeit_str, "%d.%m.%y %H:%M:%S")
    except ValueError:
        return None

    wrong_raw_prefix = None
    if preferred_side == "left":
        wrong_raw_prefix = "raw_right_"
    elif preferred_side == "right":
        wrong_raw_prefix = "raw_left_"

    match_dir = os.path.dirname(os.path.abspath(match_path))
    search_dirs = [
        os.path.join(os.path.dirname(match_dir), "rec"),
        match_dir,
    ]

    min_bytes = min_size_mb * 1024 * 1024
    best_path = None
    best_diff = max_diff_sec + 1.0

    for folder in search_dirs:
        if not os.path.isdir(folder):
            continue
        for fname in os.listdir(folder):
            low = fname.lower()
            if not low.endswith(".mp4") or "_fast_small" in low:
                continue
            if wrong_raw_prefix and low.startswith(wrong_raw_prefix):
                continue
            m = re.search(r"_(\d{8})_(\d{6})\.mp4$", fname, re.IGNORECASE)
            if not m:
                continue
            try:
                vid_dt = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
            except ValueError:
                continue

            full_path = os.path.join(folder, fname)
            try:
                if os.path.getsize(full_path) < min_bytes:
                    continue
            except OSError:
                continue

            diff = abs((match_dt - vid_dt).total_seconds())
            if diff <= max_diff_sec and diff < best_diff:
                best_diff = diff
                best_path = full_path

    return best_path


def group_timeline_events(timeline, offset, merge_tol=0.5, include_match_start=True):
    """Fasst Treffer mit gleichem/fast gleichem Zeitstempel zusammen und ergänzt optional den Match-Start."""
    sorted_entries = sorted(
        (e for e in timeline if not e.get("is_historical", False)),
        key=lambda e: e["t"]
    )
    groups = []
    for entry in sorted_entries:
        t = float(entry["t"])
        score = entry.get("score")
        if groups and abs(t - groups[-1]["t_match"]) <= merge_tol:
            groups[-1]["scores"].append(score)
        else:
            groups.append({"t_match": t, "scores": [score]})

    events = []
    if include_match_start:
        events.append({
            "active": True,
            "t_match": 0.0,
            "t_video": offset,
            "source": "Match-Start",
            "info": "Referenz / Start",
        })

    for g in groups:
        valid_scores = [s for s in g["scores"] if s is not None]
        count = len(g["scores"])
        if valid_scores:
            info = f"{count} Treffer (max {max(valid_scores):.1f})" if count > 1 else f"1 Treffer ({valid_scores[0]:.1f})"
        else:
            info = f"{count} Treffer"
        events.append({
            "active": True,
            "t_match": g["t_match"],
            "t_video": g["t_match"] + offset,
            "source": "JSON",
            "info": info,
        })
    return events


def detect_gap_suggestions(
    events,
    threshold_factor=1.75,
    video_duration=None,
    extrapolate_to_end=True,
    max_extrapolated=50,
):
    """Erkennt Lücken anhand des Median-Intervalls und extrapoliert optional bis zum Video-Ende."""
    active_times = sorted(
        e["t_video"] for e in events
        if e["active"] and e.get("source") != "Match-Start"
    )
    if len(active_times) < 2:
        return [], 0.0

    diffs = [active_times[i] - active_times[i - 1] for i in range(1, len(active_times))]
    median_gap = statistics.median(diffs)
    if median_gap <= 1.0:
        return [], median_gap

    existing_times = [e["t_video"] for e in events]
    suggestions = []

    # 1. Lücken zwischen vorhandenen Treffern füllen
    for i in range(1, len(active_times)):
        t1, t2 = active_times[i - 1], active_times[i]
        gap = t2 - t1
        if gap >= threshold_factor * median_gap:
            n_intervals = max(2, round(gap / median_gap))
            step = gap / n_intervals
            for k in range(1, n_intervals):
                t_sugg = t1 + k * step
                if all(abs(t_sugg - et) > 2.0 for et in existing_times):
                    suggestions.append({
                        "active": True,
                        "t_match": None,
                        "t_video": t_sugg,
                        "source": "Auto-Vorschlag",
                        "info": f"Lücke (~{median_gap:.1f}s Takt)",
                    })
                    existing_times.append(t_sugg)

    # 2. Bis zum Video-Ende extrapolieren
    if extrapolate_to_end and video_duration is not None:
        t_curr = active_times[-1] + median_gap
        added = 0
        # Kleiner Puffer am Ende, damit kein Vorschlag direkt auf der letzten Millisekunde klebt
        end_limit = video_duration - max(1.0, median_gap * 0.25)
        while t_curr <= end_limit and added < max_extrapolated:
            if all(abs(t_curr - et) > 2.0 for et in existing_times):
                suggestions.append({
                    "active": True,
                    "t_match": None,
                    "t_video": t_curr,
                    "source": "Auto-Vorschlag",
                    "info": f"Extrapolation (~{median_gap:.1f}s Takt)",
                })
                existing_times.append(t_curr)
                added += 1
            t_curr += median_gap

    return suggestions, median_gap


def build_merged_windows(active_events, vorlauf, dauer, max_duration=None):
    """Erzeugt sortierte, überlappungsfreie Echtzeit-Fenster."""
    raw = []
    for ev in active_events:
        if is_out_of_bounds(ev["t_video"], max_duration):
            continue
        start = max(0.0, ev["t_video"] - vorlauf)
        end = start + dauer
        if max_duration is not None:
            if start >= max_duration:
                continue
            end = min(end, max_duration)
        raw.append((start, end))

    raw.sort()
    merged = []
    for start, end in raw:
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    return merged


def estimate_output_duration(merged_windows, total_duration, speed_factor):
    """Berechnet die geschätzte Endlänge des gekürzten Videos."""
    if total_duration is None or total_duration <= 0:
        return None
    normal_time = sum(end - start for start, end in merged_windows)
    fast_time = max(0.0, total_duration - normal_time)
    return normal_time + (fast_time / speed_factor)


def build_ffmpeg_filter(merged_windows, speed_factor, total_duration=None):
    """Erstellt den FFmpeg filter_complex_script Text."""
    filter_parts = []
    concat_inputs = []
    idx = 0
    current_pos = 0.0

    for start, end in merged_windows:
        if start > current_pos + 0.01:
            filter_parts.append(
                f"[0:v]trim=start={current_pos:.3f}:end={start:.3f},"
                f"setpts=(PTS-STARTPTS)/{speed_factor}[v{idx}];"
            )
            concat_inputs.append(f"[v{idx}]")
            idx += 1

        filter_parts.append(
            f"[0:v]trim=start={start:.3f}:end={end:.3f},"
            f"setpts=PTS-STARTPTS[v{idx}];"
        )
        concat_inputs.append(f"[v{idx}]")
        idx += 1
        current_pos = end

    if total_duration is None or current_pos < total_duration - 0.1:
        filter_parts.append(
            f"[0:v]trim=start={current_pos:.3f},"
            f"setpts=(PTS-STARTPTS)/{speed_factor}[v{idx}];"
        )
        concat_inputs.append(f"[v{idx}]")
        idx += 1

    filter_parts.append(f"{''.join(concat_inputs)}concat=n={idx}:v=1:a=0[outv]")
    return "\n".join(filter_parts)


# =============================================================================
# 2. TKINTER GUI
# =============================================================================

class ZeitrafferApp:
    def __init__(self, root):
        self.root = root
        self.root.title("TargetVision Video-Zeitraffer")
        
        #Smarte Anzeigenskallierung je nach Windowseinstellung
        self.sf = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        win_w = min(int(1260 * self.sf), sw - 60)
        win_h = min(int(750 * self.sf), sh - 100)
        self.root.geometry(f"{win_w}x{win_h}")
        self.root.minsize(min(int(1040 * self.sf), sw - 60), min(int(620 * self.sf), sh - 100))

        # Zustand
        self.video_path = tk.StringVar()
        self.json_path = tk.StringVar()
        self.offset_var = tk.StringVar(value="0.0")
        self.vorlauf_var = tk.StringVar(value="2.0")
        self.dauer_var = tk.StringVar(value="10.0")
        self.speed_var = tk.StringVar(value="4.0")
        self.crf_var = tk.StringVar(value="23")

        self.events = []
        self.video_cap = None
        self.video_duration = None
        self.video_fps = 30.0
        self.preview_photo = None
        self.current_preview_sec = 0.0
        self._updating_slider = False
        self.is_rendering = False
        self._ffmpeg_proc = None

        self._build_ui()
        self._bind_param_updates()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        
        #Smarte Anzeigenskallierung
        ttk.Style(self.root).configure("Treeview", rowheight=int(24 * self.sf))
        
        pad = {"padx": 8, "pady": 5}

        # --- 1. Dateien ---
        file_frame = ttk.LabelFrame(self.root, text="1. Dateien", padding=8)
        file_frame.pack(fill="x", **pad)
        file_frame.columnconfigure(1, weight=1)

        ttk.Label(file_frame, text="Match-Daten (.json / .zip):").grid(row=0, column=0, sticky="w", padx=4)
        ttk.Entry(file_frame, textvariable=self.json_path, state="readonly").grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Button(file_frame, text="Auswählen...", command=self._select_json).grid(row=0, column=2, padx=4)

        ttk.Label(file_frame, text="Video (.mp4):").grid(row=1, column=0, sticky="w", padx=4, pady=(4, 0))
        ttk.Entry(file_frame, textvariable=self.video_path, state="readonly").grid(row=1, column=1, sticky="ew", padx=4, pady=(4, 0))
        ttk.Button(file_frame, text="Auswählen...", command=self._select_video).grid(row=1, column=2, padx=4, pady=(4, 0))

        # --- 2. Parameter & Offset ---
        param_frame = ttk.LabelFrame(self.root, text="2. Parameter (Echtzeit-Fenster & Zeitraffer)", padding=8)
        param_frame.pack(fill="x", **pad)

        ttk.Label(param_frame, text="Offset (s):").grid(row=0, column=0, sticky="w", padx=(4, 2))
        ttk.Entry(param_frame, textvariable=self.offset_var, width=10).grid(row=0, column=1, sticky="w", padx=(0, 2))
        ttk.Button(param_frame, text="0", width=3, command=lambda: self.offset_var.set("0.0")).grid(row=0, column=2, padx=(0, 6))

        self.offset_warn_lbl = tk.Label(param_frame, text="", fg="#B00020", font=("Segoe UI", 9, "bold"))
        self.offset_warn_lbl.grid(row=0, column=3, sticky="w", padx=(0, 12))

        params = [
            ("Vorlauf (s):", self.vorlauf_var, 6),
            ("Gesamtdauer (s):", self.dauer_var, 6),
            ("Zeitraffer (x):", self.speed_var, 6),
            ("CRF (Qualität):", self.crf_var, 5),
        ]
        col = 4
        for label, var, width in params:
            ttk.Label(param_frame, text=label).grid(row=0, column=col, sticky="w", padx=(6, 2))
            ttk.Entry(param_frame, textvariable=var, width=width).grid(row=0, column=col + 1, sticky="w", padx=(0, 6))
            col += 2

        ttk.Button(param_frame, text="Lücken vorschlagen", command=self._run_gap_detection).grid(row=0, column=col, padx=(12, 4))

        # --- 3. Hauptbereich: Tabelle links + Vorschau rechts ---
        main_pane = ttk.PanedWindow(self.root, orient="horizontal")
        main_pane.pack(fill="both", expand=True, **pad)

        # Linke Seite: Tabelle
        left_frame = ttk.LabelFrame(main_pane, text="3. Treffer-Zeitpunkte (Klick auf ☑ zum Umschalten, Doppelklick zum Bearbeiten)", padding=6)
        main_pane.add(left_frame, weight=3)

        cols = ("active", "time", "window", "orig_gap", "ff_pause", "new_gap", "source", "info")
        #self.tree = ttk.Treeview(left_frame, columns=cols, show="headings", selectmode="browse")
        self.tree = ttk.Treeview(left_frame, columns=cols, show="headings", selectmode="extended")
        
        headers = {
            "active": ("Aktiv", 45, "center"),
            "time": ("Video-Zeit", 82, "center"),
            "window": ("Echtzeit-Fenster", 125, "center"),
            "orig_gap": ("Abstand Orig.", 88, "e"),
            "ff_pause": ("Pause (Zeitraffer)", 105, "e"),
            "new_gap": ("Abstand Neu", 88, "e"),
            "source": ("Quelle", 100, "center"),
            "info": ("Info", 140, "w"),
        }
        for c, (text, width, anchor) in headers.items():
          self.tree.heading(c, text=text)
          self.tree.column(c, width=int(width * self.sf), anchor=anchor, stretch=(c == "info"))

        self.tree.tag_configure("match_start", background="#E8F4FD")
        self.tree.tag_configure("auto", background="#FFF7D6")
        self.tree.tag_configure("manual", background="#E6F4EA")
        self.tree.tag_configure("oob", background="#FADBD8", foreground="#922B21")
        self.tree.tag_configure("inactive", foreground="#999999")

        scroll = ttk.Scrollbar(left_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="top", fill="both", expand=True)
        scroll.place(relx=1.0, rely=0, relheight=0.88, anchor="ne")

        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.bind("<Double-1>", self._on_tree_double_click)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Delete>", lambda _e: self._delete_selected())  # <--- NEU

        btn_bar = ttk.Frame(left_frame)
        btn_bar.pack(fill="x", pady=(6, 0))
        ttk.Button(btn_bar, text="+ Manuell hinzufügen", command=self._add_manual_dialog).pack(side="left", padx=2)
        ttk.Button(btn_bar, text="Zeit bearbeiten", command=self._edit_selected_time).pack(side="left", padx=2)
        ttk.Button(btn_bar, text="Zeile löschen", command=self._delete_selected).pack(side="left", padx=2)
        ttk.Button(btn_bar, text="Alle Auto-Vorschläge entfernen", command=self._clear_suggestions).pack(side="right", padx=2)

        # Rechte Seite: Vorschauvideo
        right_frame = ttk.LabelFrame(main_pane, text="Vorschau & Kalibrierung", padding=6)
        main_pane.add(right_frame, weight=2)

        self.preview_label = tk.Label(
            right_frame,
            text="Video laden für Vorschau" if cv2 else "OpenCV (cv2) nicht gefunden –\nVorschau deaktiviert",
            bg="#1E1E1E", fg="#CCCCCC", width=54, height=16
        )
        self.preview_label.pack(fill="both", expand=True, pady=(0, 6))

        self.slider_var = tk.DoubleVar(value=0.0)
        self.slider = ttk.Scale(right_frame, from_=0.0, to=100.0, variable=self.slider_var, command=self._on_slider_move)
        self.slider.pack(fill="x", padx=4)

        nav_frame = ttk.Frame(right_frame)
        nav_frame.pack(fill="x", pady=4)
        ttk.Button(nav_frame, text="◀ -5s", width=6, command=lambda: self._nudge_preview(-5.0)).pack(side="left", padx=2)
        ttk.Button(nav_frame, text="◀ -1s", width=6, command=lambda: self._nudge_preview(-1.0)).pack(side="left", padx=2)
        self.preview_time_lbl = ttk.Label(nav_frame, text="00:00.0 / --:--.-", anchor="center")
        self.preview_time_lbl.pack(side="left", fill="x", expand=True)
        ttk.Button(nav_frame, text="+1s ▶", width=6, command=lambda: self._nudge_preview(1.0)).pack(side="right", padx=2)
        ttk.Button(nav_frame, text="+5s ▶", width=6, command=lambda: self._nudge_preview(5.0)).pack(side="right", padx=2)

        ttk.Button(
            right_frame,
            text="+ Aktuelle Vorschau-Position als Treffer setzen",
            command=self._add_from_preview
        ).pack(fill="x", pady=(4, 2))

        ttk.Button(
            right_frame,
            text="Offset an ausgewähltem Treffer ausrichten",
            command=self._calibrate_offset_from_preview
        ).pack(fill="x", pady=(2, 0))

        # --- 4. Zusammenfassung, Fortschritt & Start ---
        bottom_frame = ttk.Frame(self.root, padding=(8, 4, 8, 8))
        bottom_frame.pack(fill="x")

        self.summary_lbl = ttk.Label(bottom_frame, text="Bitte Video und Match-Daten laden.")
        self.summary_lbl.pack(side="left", fill="x", expand=True)

        self.start_btn = ttk.Button(bottom_frame, text="Video erstellen (FFmpeg)", command=self._start_render)
        self.start_btn.pack(side="right", padx=4)

        #self.progress_bar = ttk.Progressbar(bottom_frame, mode="determinate", length=200, maximum=100)
        self.progress_bar = ttk.Progressbar(bottom_frame, mode="determinate", length=int(200 * self.sf), maximum=100)


    def _bind_param_updates(self):
        self.offset_var.trace_add("write", lambda *_: self._apply_offset_change())
        for var in (self.vorlauf_var, self.dauer_var, self.speed_var):
            var.trace_add("write", lambda *_: self._refresh_table())

    # -------------------------------------------------------------------------
    # Datei-Handling & Video-Vorschau
    # -------------------------------------------------------------------------

    def _select_video(self):
        path = filedialog.askopenfilename(
            title="Video auswählen",
            parent=self.root,
            filetypes=[("Video-Dateien", "*.mp4 *.mkv *.avi *.mov"), ("Alle Dateien", "*.*")]
        )
        if not path:
            return
        self.video_path.set(path)
        self._open_video_preview(path)
        self._recalc_auto_offset_if_json_loaded()
        self._refresh_table()

    def _select_json(self):
        initial_dir = os.path.dirname(self.video_path.get()) if self.video_path.get() else None
        path = filedialog.askopenfilename(
            title="match.json oder Match-ZIP auswählen",
            parent=self.root,
            initialdir=initial_dir,
            filetypes=[("Match-Daten (JSON / ZIP)", "*.json *.zip"), ("Alle Dateien", "*.*")]
        )
        if not path:
            return
        try:
            data, inner_name = load_match_data(path)
        except Exception as exc:
            messagebox.showerror("Fehler beim Laden", f"Konnte Datei nicht lesen:\n{exc}", parent=self.root)
            return

        self.json_path.set(f"{path}  [{inner_name}]" if path.lower().endswith(".zip") else path)
        self._raw_match_data = data

        start_zeit = data.get("metadata", {}).get("start_zeit", "")

        if not self.video_path.get():
            auto_vid = self._resolve_video_for_match(path, start_zeit, parent=self.root)
            if auto_vid:
                self.video_path.set(auto_vid)
                self._open_video_preview(auto_vid)

        offset = calc_offset_seconds(self.video_path.get(), start_zeit)
        self.offset_var.set(f"{offset:.1f}")

        self.events = group_timeline_events(data.get("timeline", []), offset)
        self._refresh_table()

    def _recalc_auto_offset_if_json_loaded(self):
        if hasattr(self, "_raw_match_data"):
            start_zeit = self._raw_match_data.get("metadata", {}).get("start_zeit", "")
            offset = calc_offset_seconds(self.video_path.get(), start_zeit)
            self.offset_var.set(f"{offset:.1f}")

    def _open_video_preview(self, path):
        if self.video_cap is not None:
            self.video_cap.release()
            self.video_cap = None
        self.video_duration = None

        if cv2 is None:
            return
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            return
        self.video_cap = cap
        fps = cap.get(cv2.CAP_PROP_FPS)
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        self.video_fps = fps if fps and fps > 0 else 30.0
        if frames and frames > 0:
            self.video_duration = frames / self.video_fps
            self.slider.configure(to=self.video_duration)
        self._show_frame_at(0.0)

    def _show_frame_at(self, seconds):
        if self.video_cap is None or cv2 is None:
            return
        if self.video_duration is not None:
            seconds = max(0.0, min(seconds, max(0.0, self.video_duration - 0.05)))
        self.current_preview_sec = seconds

        self._updating_slider = True
        self.slider_var.set(seconds)
        self._updating_slider = False

        dur_str = format_time(self.video_duration) if self.video_duration else "--:--.-"
        self.preview_time_lbl.config(text=f"{format_time(seconds)} / {dur_str}")

        self.video_cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000.0)
        ok, frame = self.video_cap.read()
        if not ok or frame is None:
            return

        #max_w, max_h = 460, 300
        max_w, max_h = int(460 * self.sf), int(300 * self.sf)
        
        h, w = frame.shape[:2]
        scale = min(max_w / w, max_h / h)
        new_w, new_h = max(1, int(w * scale)), max(1, int(h * scale))
        resized = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)

        ppm_bytes = f"P6 {new_w} {new_h} 255\n".encode("ascii") + rgb.tobytes()
        self.preview_photo = tk.PhotoImage(master=self.root, data=ppm_bytes)
        self.preview_label.config(image=self.preview_photo, text="")

    def _on_slider_move(self, val):
        if self._updating_slider:
            return
        self._show_frame_at(float(val))

    def _nudge_preview(self, delta):
        self._show_frame_at(self.current_preview_sec + delta)

    def _add_from_preview(self):
        if not self.video_path.get():
            messagebox.showinfo("Hinweis", "Bitte zuerst ein Video auswählen.", parent=self.root)
            return
        self.events.append({
            "active": True,
            "t_match": None,
            "t_video": self.current_preview_sec,
            "source": "Manuell",
            "info": "Aus Vorschau",
        })
        self._refresh_table()

    def _calibrate_offset_from_preview(self):
        """Richtet den globalen Offset anhand der aktuellen Vorschau-Position und des gewählten Treffers aus."""
        if not self.video_path.get():
            messagebox.showinfo("Hinweis", "Bitte zuerst ein Video auswählen.", parent=self.root)
            return
        idx = self._get_selected_index()
        if idx is None:
            messagebox.showinfo("Hinweis", "Bitte zuerst in der Tabelle einen JSON-Treffer oder Match-Start anklicken.", parent=self.root)
            return
        ev = self.events[idx]
        if ev["t_match"] is None:
            messagebox.showinfo(
                "Hinweis",
                "Dieser Eintrag hat keinen JSON-Zeitstempel (manuell/Vorschlag).\n"
                "Bitte einen JSON-Treffer oder Match-Start in der Tabelle auswählen.",
                parent=self.root
            )
            return
        new_offset = self.current_preview_sec - ev["t_match"]
        self.offset_var.set(f"{new_offset:.1f}")

    # -------------------------------------------------------------------------
    # Tabellen-Logik & Interaktionen
    # -------------------------------------------------------------------------

    def _apply_offset_change(self):
        offset = parse_float(self.offset_var.get(), None)
        if offset is None:
            return
        for ev in self.events:
            if ev["t_match"] is not None:
                ev["t_video"] = ev["t_match"] + offset
        self._refresh_table()

    def _refresh_table(self):
        self.events.sort(key=lambda e: e["t_video"])
        selected_idx = self._get_selected_index()

        self.tree.delete(*self.tree.get_children())

        vorlauf = max(0.0, parse_float(self.vorlauf_var.get(), 2.0))
        dauer = max(0.5, parse_float(self.dauer_var.get(), 10.0))
        speed = max(0.5, parse_float(self.speed_var.get(), 4.0))
        offset = parse_float(self.offset_var.get(), 0.0)

        prev_active_ev = None
        prev_win_end = None
        oob_active_count = 0

        for idx, ev in enumerate(self.events):
            t_vid = ev["t_video"]
            oob = is_out_of_bounds(t_vid, self.video_duration)
            if oob and ev["active"]:
                oob_active_count += 1

            win_start = max(0.0, t_vid - vorlauf)
            win_end = win_start + dauer
            if self.video_duration is not None:
                win_end = min(win_end, self.video_duration)

            orig_gap_str = "-"
            ff_pause_str = "-"
            new_gap_str = "-"
            win_str = "Außerhalb" if oob else f"{format_time(win_start)} - {format_time(win_end)}"

            if ev["active"] and not oob:
                if prev_active_ev is not None:
                    orig_gap = t_vid - prev_active_ev["t_video"]
                    orig_gap_str = f"{orig_gap:.1f} s"

                    if win_start >= prev_win_end:
                        pause_orig = win_start - prev_win_end
                        pause_new = pause_orig / speed
                        new_gap = (prev_win_end - prev_active_ev["t_video"]) + pause_new + (t_vid - win_start)
                        ff_pause_str = f"{pause_new:.1f} s"
                        new_gap_str = f"{new_gap:.1f} s"
                    else:
                        ff_pause_str = "0.0 s (überl.)"
                        new_gap_str = f"{orig_gap:.1f} s"

                prev_active_ev = ev
                prev_win_end = win_end

            if not ev["active"]:
                tag = "inactive"
            elif oob:
                tag = "oob"
            elif ev["source"] == "Match-Start":
                tag = "match_start"
            elif ev["source"] == "Auto-Vorschlag":
                tag = "auto"
            elif ev["source"] == "Manuell":
                tag = "manual"
            else:
                tag = ""

            self.tree.insert(
                "", "end", iid=str(idx),
                values=(
                    "☑" if ev["active"] else "☐",
                    format_time(t_vid),
                    win_str,
                    orig_gap_str,
                    ff_pause_str,
                    new_gap_str,
                    ev["source"],
                    ev["info"],
                ),
                tags=(tag,) if tag else ()
            )

        if selected_idx is not None and 0 <= selected_idx < len(self.events):
            self.tree.selection_set(str(selected_idx))
            self.tree.focus(str(selected_idx))

        # Offset-Warnung aktualisieren
        offset_implausible = (self.video_duration is not None and abs(offset) > self.video_duration)
        if oob_active_count > 0 or offset_implausible:
            self.offset_warn_lbl.config(text="⚠ Offset prüfen!")
        else:
            self.offset_warn_lbl.config(text="")

        if not self.is_rendering:
            self._update_summary(vorlauf, dauer, speed, oob_active_count)

    def _update_summary(self, vorlauf, dauer, speed, oob_active_count):
        active = [e for e in self.events if e["active"]]
        merged = build_merged_windows(active, vorlauf, dauer, self.video_duration)
        est = estimate_output_duration(merged, self.video_duration, speed)

        warn_suffix = f"  |  ⚠ {oob_active_count} Einträge außerhalb des Videos!" if oob_active_count > 0 else ""

        if self.video_duration and est is not None:
            self.summary_lbl.config(
                text=f"Aktive Fenster: {len(merged)} ({len(active)} Einträge)  |  "
                     f"Original: {format_time(self.video_duration)}  →  Geschätzt neu: ~{format_time(est)}{warn_suffix}"
            )
        else:
            self.summary_lbl.config(
                text=f"Aktive Fenster: {len(merged)} ({len(active)} Einträge){warn_suffix}"
            )

    def _get_selected_index(self):
        sel = self.tree.selection()
        if not sel:
            return None
        focused = self.tree.focus()
        return int(focused) if focused in sel else int(sel[0])

    def _on_tree_click(self, event):
        col = self.tree.identify_column(event.x)
        row_id = self.tree.identify_row(event.y)
        if col == "#1" and row_id:
            idx = int(row_id)
            self.events[idx]["active"] = not self.events[idx]["active"]
            self._refresh_table()

    def _on_tree_double_click(self, event):
        col = self.tree.identify_column(event.x)
        if col == "#1":
            return
        self._edit_selected_time()

    def _on_tree_select(self, _event):
        idx = self._get_selected_index()
        if idx is not None:
            t_vid = self.events[idx]["t_video"]
            if not is_out_of_bounds(t_vid, self.video_duration):
                self._show_frame_at(t_vid)

    def _add_manual_dialog(self):
        default_str = format_time(self.current_preview_sec)
        val = simpledialog.askstring(
            "Treffer hinzufügen",
            "Video-Zeitpunkt eingeben (MM:SS.s oder Sekunden):",
            initialvalue=default_str,
            parent=self.root
        )
        if not val:
            return
        try:
            t_vid = parse_time(val)
        except ValueError:
            messagebox.showerror("Ungültige Eingabe", "Bitte Format MM:SS.s oder reine Sekunden eingeben.", parent=self.root)
            return
        self.events.append({
            "active": True,
            "t_match": None,
            "t_video": max(0.0, t_vid),
            "source": "Manuell",
            "info": "Manuell eingetragen",
        })
        self._refresh_table()

    def _edit_selected_time(self):
        idx = self._get_selected_index()
        if idx is None:
            return
        ev = self.events[idx]
        val = simpledialog.askstring(
            "Zeitpunkt anpassen",
            "Neuer Video-Zeitpunkt (MM:SS.s oder Sekunden):",
            initialvalue=format_time(ev["t_video"]),
            parent=self.root
        )
        if not val:
            return
        try:
            t_vid = parse_time(val)
        except ValueError:
            messagebox.showerror("Ungültige Eingabe", "Bitte Format MM:SS.s oder reine Sekunden eingeben.", parent=self.root)
            return
        ev["t_video"] = max(0.0, t_vid)
        ev["t_match"] = None
        self._refresh_table()

    def _delete_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        for idx in sorted((int(i) for i in sel), reverse=True):
            del self.events[idx]
        self._refresh_table()

    def _run_gap_detection(self):
        suggestions, median_gap = detect_gap_suggestions(
            self.events,
            video_duration=self.video_duration,
            extrapolate_to_end=True,
        )
        if not suggestions:
            msg = (
                f"Keine offensichtliche Lücke gefunden (Median-Abstand: {median_gap:.1f} s)."
                if median_gap > 0 else "Mindestens 2 aktive Treffer erforderlich."
            )
            messagebox.showinfo("Lückenanalyse", msg, parent=self.root)
            return

        ext_count = sum(1 for s in suggestions if s["info"].startswith("Extrapolation"))
        gap_count = len(suggestions) - ext_count

        self.events.extend(suggestions)
        self._refresh_table()

        details = []
        if gap_count:
            details.append(f"{gap_count} Lücken-Vorschlag/-Vorschläge")
        if ext_count:
            details.append(f"{ext_count} bis Video-Ende extrapoliert")

        messagebox.showinfo(
            "Vorschläge ergänzt",
            f"{' und '.join(details)} hinzugefügt (Basis-Takt: ~{median_gap:.1f} s).\n"
            "Dank Mehrfachauswahl kannst du unerwünschte Zeilen mit Entf schnell entfernen.",
            parent=self.root
        )

    def _clear_suggestions(self):
        self.events = [e for e in self.events if e["source"] != "Auto-Vorschlag"]
        self._refresh_table()


    def _resolve_video_for_match(self, match_path, start_zeit, preferred_side=None, parent=None):
        dlg_parent = parent or self.root
        auto_vid = find_matching_video(match_path, start_zeit, preferred_side=preferred_side)
        if auto_vid:
            return auto_vid

        fallback_vid = find_matching_video(
            match_path, start_zeit, max_diff_sec=43200, preferred_side=preferred_side
        )
        if not fallback_vid:
            return None

        diff_s = calc_offset_seconds(fallback_vid, start_zeit)
        if messagebox.askyesno(
            "Kein direkt passendes Video gefunden",
            f"Es wurde keine Aufnahme innerhalb von ±4 Min. zum Match-Start gefunden.\n\n"
            f"Nächstgelegene Datei (Best-Fit):\n{os.path.basename(fallback_vid)}\n"
            f"Zeitversatz: {format_time(diff_s)}\n\n"
            "Möchtest du dieses Video laden?",
            parent=dlg_parent
        ):
            return fallback_vid
        return None


    # -------------------------------------------------------------------------
    # FFmpeg Rendering mit Live-Fortschritt (im Hintergrund-Thread)
    # -------------------------------------------------------------------------

    def _start_render(self):
        if self.is_rendering:
            return
        video = self.video_path.get()
        if not video or not os.path.exists(video):
            messagebox.showwarning("Kein Video", "Bitte zuerst eine Video-Datei auswählen.", parent=self.root)
            return

        vorlauf = max(0.0, parse_float(self.vorlauf_var.get(), 2.0))
        dauer = max(0.5, parse_float(self.dauer_var.get(), 10.0))
        speed = max(0.5, parse_float(self.speed_var.get(), 4.0))
        crf = int(max(0, min(51, parse_float(self.crf_var.get(), 23))))

        active = [e for e in self.events if e["active"]]
        oob_active = [e for e in active if is_out_of_bounds(e["t_video"], self.video_duration)]

        if oob_active:
            proceed = messagebox.askyesno(
                "Einträge außerhalb des Videos",
                f"{len(oob_active)} von {len(active)} aktiven Einträgen liegen außerhalb der Videolänge "
                f"(rot markiert) und werden ignoriert.\n\n"
                "Bitte prüfe ggf. zuerst den Offset. Trotzdem rendern?",
                parent=self.root
            )
            if not proceed:
                return

        if not active:
            if not messagebox.askyesno("Keine Fenster aktiv", "Keine aktiven Einträge. Komplettes Video beschleunigen?", parent=self.root):
                return

        merged = build_merged_windows(active, vorlauf, dauer, self.video_duration)
        est_duration = estimate_output_duration(merged, self.video_duration, speed)
        filter_script = build_ffmpeg_filter(merged, speed, self.video_duration)

        base, ext = os.path.splitext(video)
        default_out = f"{base}_fast_small{ext}"
        output_path = filedialog.asksaveasfilename(
            title="Ausgabevideo speichern unter",
            parent=self.root,
            initialdir=os.path.dirname(video),
            initialfile=os.path.basename(default_out),
            defaultextension=ext,
            filetypes=[("MP4-Video", "*.mp4"), ("Alle Dateien", "*.*")]
        )
        if not output_path:
            return

        self.is_rendering = True
        self.start_btn.config(state="disabled", text="FFmpeg läuft...")
        self.summary_lbl.config(text=f"Starte FFmpeg für {os.path.basename(output_path)} ...")

        if est_duration and est_duration > 0:
            self.progress_bar.config(mode="determinate", value=0)
        else:
            self.progress_bar.config(mode="indeterminate")
            self.progress_bar.start(15)
        self.progress_bar.pack(side="right", padx=(8, 8))

        threading.Thread(
            target=self._run_ffmpeg_thread,
            args=(video, output_path, filter_script, crf, est_duration),
            daemon=True
        ).start()

    def _run_ffmpeg_thread(self, video_path, output_path, filter_script, crf, est_duration):
        try:
            cmd = [
                "ffmpeg", "-y",
                "-i", video_path,
                "-filter_complex", filter_script,
                "-map", "[outv]",
                "-vcodec", "libx264",
                "-crf", str(crf),
                "-preset", "fast",
                "-loglevel", "error",
                "-progress", "pipe:1",
                "-nostats",
                output_path,
            ]

            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creationflags,
            )
            self._ffmpeg_proc = proc

            # stderr nebenläufig einsammeln, damit der Puffer nie blockiert
            stderr_chunks = []
            stderr_thread = threading.Thread(
                target=lambda: stderr_chunks.append(proc.stderr.read()),
                daemon=True
            )
            stderr_thread.start()

            info = {}
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if "=" not in line:
                    continue
                key, val = line.split("=", 1)
                info[key] = val.strip()
                if key == "progress":
                    frame = info.get("frame", "?")
                    speed_txt = info.get("speed", "").strip()
                    out_sec = None
                    try:
                        out_sec = int(info.get("out_time_us", "")) / 1_000_000.0
                    except ValueError:
                        pass

                    self.root.after(
                        0,
                        lambda f=frame, t=out_sec, sp=speed_txt, est=est_duration, done=(val.strip() == "end"):
                            self._update_render_progress(f, t, sp, est, done)
                    )

            proc.wait()
            stderr_thread.join(timeout=2.0)
            self._ffmpeg_proc = None

            if proc.returncode != 0:
                err_text = "".join(stderr_chunks).strip()
                raise RuntimeError(err_text[-600:] if err_text else "Unbekannter FFmpeg-Fehler")

            size_mb = os.path.getsize(output_path) / (1024 * 1024)
            self.root.after(0, lambda p=output_path, s=size_mb: self._on_render_done(True, p, s))
        except Exception as exc:
            self._ffmpeg_proc = None
            self.root.after(0, lambda err=str(exc): self._on_render_done(False, err))
       # finally:
       #     if filter_file and os.path.exists(filter_file):
       #         os.remove(filter_file)

    def _update_render_progress(self, frame, out_sec, speed_txt, est_duration, is_done):
        if not self.is_rendering:
            return

        parts = [f"Frame {frame}"]
        if out_sec is not None and out_sec >= 0:
            if est_duration and est_duration > 0:
                pct = 100.0 if is_done else min(99.0, (out_sec / est_duration) * 100.0)
                self.progress_bar.config(value=pct)
                parts.insert(0, f"{pct:.0f}%")
                parts.append(f"Zeit {format_time(out_sec)} / ~{format_time(est_duration)}")
            else:
                parts.append(f"Zeit {format_time(out_sec)}")

        if speed_txt and speed_txt != "N/A":
            parts.append(f"Speed {speed_txt}")

        self.summary_lbl.config(text="Rendere: " + "  |  ".join(parts))

    def _on_render_done(self, success, payload, size_mb=None):
        self.is_rendering = False
        self.progress_bar.stop()
        self.progress_bar.pack_forget()
        self.start_btn.config(state="normal", text="Video erstellen (FFmpeg)")
        self._refresh_table()
        if success:
            self._show_render_saved_popup(payload, size_mb)
        else:
            messagebox.showerror("FFmpeg-Fehler", payload, parent=self.root)

    def _show_render_saved_popup(self, output_path, size_mb=None):
        """Zeigt ein Erfolgs-Popup mit Direkt-Button zum Öffnen im Explorer (analog TargetVisionDeLuebs)."""
        abs_file = os.path.abspath(output_path)
        folder_path = os.path.dirname(abs_file)
        size_txt = f" ({size_mb:.1f} MB)" if size_mb is not None else ""

        dialog = tk.Toplevel(self.root)
        dialog.title("Video erfolgreich erstellt")
        dialog.transient(self.root)
        dialog.resizable(False, False)

        #w, h = 480, 230
        w, h = int(480 * self.sf), int(230 * self.sf)
        
        screen_w, screen_h = dialog.winfo_screenwidth(), dialog.winfo_screenheight()
        dialog.geometry(f"{w}x{h}+{(screen_w - w) // 2}+{(screen_h - h) // 2}")

        tk.Label(dialog, text="🎬 Zeitraffer-Video fertig!", font=("Arial", 13, "bold"), fg="#2E7D32").pack(pady=(15, 5))
        tk.Label(dialog, text=f"Datei: {os.path.basename(abs_file)}{size_txt}", font=("Arial", 10, "bold")).pack(pady=(0, 5))
        tk.Label(dialog, text=f"Speicherort:\n{folder_path}", font=("Arial", 9), fg="#555555", wraplength=int(440 * self.sf), justify="center").pack(pady=(0, 15))

        def open_folder(e=None):
            try:
                if platform.system() == "Windows":
                    subprocess.Popen(["explorer", "/select,", abs_file])
                elif platform.system() == "Darwin":
                    subprocess.Popen(["open", "-R", abs_file])
                else:
                    subprocess.Popen(["xdg-open", folder_path])
            except Exception as exc:
                messagebox.showerror("Fehler", f"Ordner konnte nicht geöffnet werden:\n{exc}", parent=dialog)
            dialog.destroy()

        def close_dialog(e=None):
            dialog.destroy()

        btn_frame = tk.Frame(dialog)
        btn_frame.pack(pady=5)
        tk.Button(btn_frame, text="📂 Ordner im Explorer öffnen", command=open_folder, font=("Arial", 10, "bold"), bg="#2196F3", fg="white", width=25, pady=5).pack(side=tk.LEFT, padx=10)
        tk.Button(btn_frame, text="OK", command=close_dialog, font=("Arial", 10), width=10, pady=5).pack(side=tk.LEFT, padx=10)

        dialog.bind("<Return>", open_folder)
        dialog.bind("<Escape>", close_dialog)
        dialog.protocol("WM_DELETE_WINDOW", close_dialog)
        dialog.grab_set()
        dialog.focus_force()

    def _on_close(self):
        if self.is_rendering and self._ffmpeg_proc is not None:
            if not messagebox.askyesno(
                "FFmpeg läuft noch",
                "Die Videokonvertierung läuft noch. Wirklich abbrechen und schließen?",
                parent=self.root
            ):
                return
            try:
                self._ffmpeg_proc.terminate()
            except Exception:
                pass
        if self.video_cap is not None:
            self.video_cap.release()
        self.root.destroy()


def start_ui(parent_root, labor_app=None):
    """Startet den Video-Zeitraffer als eigenes Fenster aus dem Labor heraus."""
    win = tk.Toplevel(parent_root)
    win.transient(parent_root)
    app = ZeitrafferApp(win)

    # Bonus: Wenn im Labor bereits ein Match-ZIP geladen ist, direkt übernehmen
    zip_path = getattr(labor_app, "current_zip_path", None) if labor_app else None
    if zip_path and os.path.exists(zip_path):
        try:
            data, inner_name = load_match_data(zip_path)
            app.json_path.set(f"{zip_path}  [{inner_name}]")
            app._raw_match_data = data

            start_zeit = data.get("metadata", {}).get("start_zeit", "")
            preferred_side = (
                labor_app.active_camera_var.get()
                if labor_app and hasattr(labor_app, "active_camera_var")
                else None
            )
            auto_vid = app._resolve_video_for_match(
                zip_path, start_zeit, preferred_side=preferred_side, parent=win
            )
            if not auto_vid:
                fallback_vid = find_matching_video(
                    zip_path, start_zeit, max_diff_sec=43200, preferred_side=preferred_side
                )
                if fallback_vid:
                    diff_s = calc_offset_seconds(fallback_vid, start_zeit)
                    if messagebox.askyesno(
                        "Kein direkt passendes Video gefunden",
                        f"Es wurde keine Aufnahme innerhalb von ±4 Min. zum Match-Start gefunden.\n\n"
                        f"Nächstgelegene Datei (Best-Fit):\n{os.path.basename(fallback_vid)}\n"
                        f"Zeitversatz: {format_time(diff_s)}\n\n"
                        "Möchtest du dieses Video laden?",
                        parent=win
                    ):
                        auto_vid = fallback_vid

            if auto_vid:
                app.video_path.set(auto_vid)
                app._open_video_preview(auto_vid)

            offset = calc_offset_seconds(app.video_path.get(), start_zeit)
            app.offset_var.set(f"{offset:.1f}")
            app.events = group_timeline_events(data.get("timeline", []), offset)
            app._refresh_table()
        except Exception:
            pass

    win.lift()
    win.focus_force()
    return app


if __name__ == "__main__":
    if platform.system() == "Windows":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    ZeitrafferApp(root)
    root.mainloop()
