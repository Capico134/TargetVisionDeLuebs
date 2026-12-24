import tkinter as tk
from tkinter import ttk, messagebox
import json
import os
import re
import zipfile
import io
import datetime as dt
from PIL import Image, ImageTk, ImageDraw, ImageFont
import configparser  

import LoggerDeLuebs
from DetectionDeLuebs import TargetDetector
from DateiManagerDeLuebs import DateiManager
from AuditedConfig import AuditedConfigParser
from HelperDeLuebs import Helfer

class MatchDetailWindow(tk.Toplevel):
    def __init__(self, parent, match_id, zip_path):
        super().__init__(parent)
        self.match_id = match_id
        self.geometry("1400x800")
        self.configure(bg="#2c3e50")
        
        self.zoom_factor = 1.0
        self.zip_path = zip_path
        
        self.orig_img_l = None
        self.orig_img_r = None
        self.timeline = []
        self.match_metadata = {}
        self.match_config = None
        
        self.load_data()
        
        # ---> NEU: Aufgehübschter Titel (Muss nach load_data kommen, da wir die Metadaten brauchen) <---
        self.update_window_title()
        
        self.build_gui()
        self.update_images()

    def update_window_title(self):
        """Setzt den eleganten Fenstertitel aus den Metadaten der JSON zusammen."""
        version = self.match_metadata.get("version", "???")
        titel_teile = [
            f"TargetVision Detailauswertung  -  MATCH {self.match_id:06d}",
            f"v{version}"
        ]
        
        zeit = self.match_metadata.get("timestamp", self.match_metadata.get("start_zeit", ""))
        if zeit:
            zeit_ohne_sekunden = zeit[:-3] if len(zeit) > 10 else zeit
            titel_teile.append(f"🕒 {zeit_ohne_sekunden}")
            
        spieler = self.match_metadata.get("spieler", "")
        if spieler:
            titel_teile.append(f"👤 {spieler}")
            
        self.title("  |  ".join(titel_teile))

    def load_data(self):
        try:
            with zipfile.ZipFile(self.zip_path, 'r') as zipf:
                match_data = json.loads(zipf.read("match.json").decode('utf-8'))
                
                #self.timeline = match_data.get("timeline", [])
                self.timeline = [h for h in match_data.get("timeline", []) if not h.get("is_historical", False)]
                
                self.match_metadata = match_data.get("metadata", {}) # <--- NEU: Metadaten sichern!
                
                # ---> DER FIX: Spion statt Standard-Parser (stumm) <---
                config = AuditedConfigParser(log_callback=lambda msg: None) 
                config.optionxform = str
                try:
                    config_str = zipf.read("config.ini").decode('utf-8')
                    config.read_string(config_str)
                except KeyError:
                    config.read("config.ini")
                    
                self.match_config = config # <--- NEU: Config im RAM sichern!
                
                try:
                    targets = json.loads(zipf.read("zielscheiben.json").decode('utf-8'))
                except KeyError:
                    d_dm = DateiManager()
                    targets = d_dm.load_targets()
                
                ringwertung_aktiv = config.getboolean('Zielscheibe', 'ringwertung_aktiv', fallback=False)
                aktive_scheibe = config.get('Zielscheibe', 'aktive_scheibe', fallback='Luftpistole_10m')
                
                if ringwertung_aktiv and aktive_scheibe in targets:
                    offizielles_kaliber_mm = float(targets[aktive_scheibe].get('kaliber_mm', 4.5))
                else:
                    val = config.get('Erkennung', 'caliber_durchmesser', fallback='4.5')
                    if str(val).strip().lower() == 'auto':
                        offizielles_kaliber_mm = float(targets.get(aktive_scheibe, {}).get('kaliber_mm', 4.5))
                    else:
                        try: offizielles_kaliber_mm = float(val)
                        except ValueError: offizielles_kaliber_mm = 4.5
                
                px_x_l = config.getfloat('Kameras', 'px_pro_mm_x_links', fallback=5.0)
                px_y_l = config.getfloat('Kameras', 'px_pro_mm_y_links', fallback=5.0)
                avg_px_l = (px_x_l + px_y_l) / 2.0
                self.radius_left = (offizielles_kaliber_mm / 2.0) * avg_px_l
                
                px_x_r = config.getfloat('Kameras', 'px_pro_mm_x_rechts', fallback=5.0)
                px_y_r = config.getfloat('Kameras', 'px_pro_mm_y_rechts', fallback=5.0)
                avg_px_r = (px_x_r + px_y_r) / 2.0
                self.radius_right = (offizielles_kaliber_mm / 2.0) * avg_px_r
                
                # ---> DER FIX: Robuste Bildsuche, die garantiert ein Bild aus dem ZIP holt! <---
                def get_best_image_from_zip(side):
                    # 1. Prio: Das Originalbild des allerletzten Schusses! (Ist am sichersten)
                    orig_files = [f for f in zipf.namelist() if f.startswith("debug_bilder/Schuss_") and f.endswith("_orig.png") and f"_{side}_" in f]
                    if orig_files:
                        orig_files.sort() # Sortiert chronologisch, das Letzte gewinnt
                        try: return Image.open(io.BytesIO(zipf.read(orig_files[-1])))
                        except KeyError: pass
                    
                    # 2. Prio: Letzte Aufnahme (Falls GUI lief, aber kein Schuss fiel)
                    for ext in ['.png', '.jpg']:
                        try: return Image.open(io.BytesIO(zipf.read(f"debug_bilder/letzte_aufnahme_{side}{ext}")))
                        except KeyError: pass
                        
                    # 3. Prio: Cumulative Orig (Für ganz alte Savegames vor dem Update)
                    for ext in ['.png', '.jpg']:
                        try: return Image.open(io.BytesIO(zipf.read(f"debug_bilder/cumulative_orig_{side}{ext}")))
                        except KeyError: pass
                        
                    # 4. Prio: Referenzbild (Das nackte Blatt Papier ohne Löcher)
                    for ext in ['.png', '.jpg']:
                        try: return Image.open(io.BytesIO(zipf.read(f"debug_bilder/referenz_{side}{ext}")))
                        except KeyError: pass
                        
                    return None

                self.orig_img_l = get_best_image_from_zip('left')
                self.orig_img_r = get_best_image_from_zip('right')
                
                # =========================================================================
                # ---> NEU ELA: Originalbilder dynamisch anhand der JSON-Daten verschieben!
                # =========================================================================
                def shift_pil_image(img, side_char):
                    if img is None: 
                        return None
                    # Wir suchen den allerletzten Treffer dieser Seite in der Timeline
                    last_shot = next((s for s in reversed(self.timeline) if s['s'] == side_char), None)
                    if not last_shot: 
                        return img
                    
                    dx = last_shot.get('shift_x', 0)
                    dy = last_shot.get('shift_y', 0)
                    if dx == 0 and dy == 0: 
                        return img
                    
                    # Verschieben: Wir erstellen einen leeren Hintergrund (35,35,35 passend zur GUI) 
                    # und kleben das Bild um dx, dy verschoben darauf!
                    shifted = Image.new(img.mode, img.size, (35, 35, 35))
                    shifted.paste(img, (dx, dy))
                    return shifted
                    
                self.orig_img_l = shift_pil_image(self.orig_img_l, 'l')
                self.orig_img_r = shift_pil_image(self.orig_img_r, 'r')
                # =========================================================================
                # Optikdaten beider Seiten für exakte Linsen-Projektion sichern
                self.kaliber_mm = offizielles_kaliber_mm
                self.optics = {}
                for short_side, full_side, seite_de, img_obj in (
                    ('l', 'left', 'links', self.orig_img_l),
                    ('r', 'right', 'rechts', self.orig_img_r),
                ):
                    px_x = config.getfloat('Kameras', f'px_pro_mm_x_{seite_de}', fallback=5.0)
                    px_y = config.getfloat('Kameras', f'px_pro_mm_y_{seite_de}', fallback=5.0)
                    korr = config.getfloat('Kameras', f'linsen_verzerrung_{seite_de}', fallback=0.0)
                    korr_r4 = config.getfloat('Kameras', f'linsen_verzerrung_{seite_de}_r4', fallback=0.0)
                    cfg_limit = config.getfloat('Kameras', f'linsen_verzerrung_limit_{seite_de}', fallback=0.0)

                    frame_shape = (img_obj.height, img_obj.width) if img_obj is not None else None
                    lens_cx, lens_cy = Helfer.get_optical_center_from_frame(config, full_side, frame_shape)
                    r_limit = Helfer.get_r_limit(targets, aktive_scheibe, config_limit_mm=cfg_limit)

                    self.optics[short_side] = {
                        'px_x': px_x,
                        'px_y': px_y,
                        'korr': korr,
                        'korr_r4': korr_r4,
                        'lens_cx': lens_cx,
                        'lens_cy': lens_cy,
                        'r_limit': r_limit,
                        'center': self.match_metadata.get(f'center_{short_side}'),
                    }
        except Exception as e:
            messagebox.showerror("Fehler beim Lesen", f"Das ZIP konnte nicht gelesen werden:\n{e}")

    def build_gui(self):
        main_container = tk.Frame(self, bg="#2c3e50")
        main_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        has_l = self.orig_img_l is not None
        has_r = self.orig_img_r is not None

        # =====================================================================
        # ---> Die dynamische Layout-Weiche für 1 vs. 2 Kameras <---
        # =====================================================================
        if has_l and has_r:
            self.paned = tk.PanedWindow(main_container, orient=tk.HORIZONTAL, sashwidth=8, sashrelief=tk.RAISED, bg="#555555")
            self.paned.pack(fill=tk.BOTH, expand=True)
            parent_l = tk.Frame(self.paned, bg="#2c3e50")
            parent_r = tk.Frame(self.paned, bg="#2c3e50")
            self.paned.add(parent_l, stretch="always")
            self.paned.add(parent_r, stretch="always")
        elif has_l:
            parent_l = tk.Frame(main_container, bg="#2c3e50")
            parent_l.pack(fill=tk.BOTH, expand=True)
            parent_r = None
        elif has_r:
            parent_r = tk.Frame(main_container, bg="#2c3e50")
            parent_r.pack(fill=tk.BOTH, expand=True)
            parent_l = None
        else:
            tk.Label(main_container, text="Keine Bilder im ZIP gefunden.", font=('Arial', 14), fg="white", bg="#2c3e50").pack(pady=50)
            return

        # =====================================================================
        # ---> Schablonen-Funktion für das Bauen einer Seite <---
        # =====================================================================
        def build_side(parent, title_text):
            if not parent: return None, None, None, None

            # Rechts das schlanke Info-Panel (Wird zuerst gepackt, damit es an der Seite klebt)
            side_panel = tk.Frame(parent, bg="#34495e", width=200) 
            side_panel.pack(side=tk.RIGHT, fill=tk.Y)
            side_panel.pack_propagate(False)

            # Links der Hauptbereich für Bild (oben) UND Serien (unten)
            main_left_area = tk.Frame(parent, bg="#2c3e50")
            main_left_area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))

            # Container für die Serien unten im Bild-Bereich
            series_container = tk.Frame(main_left_area, bg="#1a252f")
            series_container.pack(side=tk.BOTTOM, fill=tk.X, pady=(5, 0))

            # Links das Canvas (Nimmt den restlichen Platz oben ein)
            canvas = tk.Canvas(main_left_area, bg="#1a252f", highlightthickness=0, cursor="fleur")
            canvas.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
            self.setup_canvas_bindings(canvas)

            # --- Das rechte Panel (Tabellen) befüllen ---
            tk.Label(side_panel, text=title_text, font=('Arial', 14, 'bold'), bg="#34495e", fg="white").pack(pady=(5,0))

            tree_frame = tk.Frame(side_panel)
            tree_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=2)

            scrollbar = ttk.Scrollbar(tree_frame, orient="vertical")
            scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

            tree = ttk.Treeview(tree_frame, columns=("Nr", "Ringe"), show="headings", yscrollcommand=scrollbar.set)
            scrollbar.config(command=tree.yview)

            tree.heading("Nr", text="#")
            tree.heading("Ringe", text="Ringe")
            tree.column("Nr", width=50, anchor="center")
            tree.column("Ringe", width=100, anchor="center")
            tree.tag_configure("high_score", foreground="#00aa00")
            tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

            lbl_sum = tk.Label(side_panel, text="Gesamt: 0.0", font=('Arial', 14, 'bold'), bg="#34495e", fg="#00ff00")
            lbl_sum.pack(pady=(5, 5))

            return canvas, tree, lbl_sum, series_container

        self.canvas_l, self.tree_l, self.lbl_sum_l, self.series_cont_l = build_side(parent_l, "Treffer Links")
        self.canvas_r, self.tree_r, self.lbl_sum_r, self.series_cont_r = build_side(parent_r, "Treffer Rechts")

        if getattr(self, 'tree_l', None): self.tree_l.bind("<<TreeviewSelect>>", lambda e: self.on_tree_select(e, 'l'))
        if getattr(self, 'tree_r', None): self.tree_r.bind("<<TreeviewSelect>>", lambda e: self.on_tree_select(e, 'r'))

        tk.Label(self, text="Mausrad: Zoomen | Klick+Ziehen: Pannen", font=('Arial', 10), bg="#2c3e50", fg="#bdc3c7").pack(side=tk.BOTTOM, pady=5)

        self.populate_data()

    @property
    def is_coupled(self) -> bool:
        return bool(self.match_metadata.get("kamera_kopplung", False))

    def _get_numbered_timeline(self):
        """Liefert (timeline_idx, schuss_nr, hit) – bei Kopplung fortlaufend 1..N."""
        if self.is_coupled:
            return [(i, i + 1, hit) for i, hit in enumerate(self.timeline)]

        numbered = []
        counters = {"l": 0, "r": 0}
        for i, hit in enumerate(self.timeline):
            s = hit.get("s", "l")
            counters[s] = counters.get(s, 0) + 1
            numbered.append((i, counters[s], hit))
        return numbered

    def _project_hit_coords(self, hit, target_side: str):
        """
        Rechnet einen Treffer über echte physikalische mm (inkl. Linsenentzerrung
        und -verzerrung beider Kameras) auf target_side um.
        Rückgabe: (x_px, y_px, is_foreign) oder None.
        """
        src_side = hit.get("s", "l")
        x = float(hit.get("x", 0.0))
        y = float(hit.get("y", 0.0))

        if src_side == target_side:
            return x, y, False

        if not self.is_coupled:
            return None

        src = getattr(self, "optics", {}).get(src_side)
        dst = getattr(self, "optics", {}).get(target_side)
        if not src or not dst:
            return None

        src_c = src.get("center")
        dst_c = dst.get("center")
        if not (src_c and dst_c and len(src_c) == 2 and len(dst_c) == 2):
            return None
        if (src_c[0] == 0 and src_c[1] == 0) or (dst_c[0] == 0 and dst_c[1] == 0):
            return None

        # 1. Quell-Treffer & Quell-Zentrum in wahre mm entzerren
        shot_mm_x, shot_mm_y = Helfer.undistort_point_mm(
            x, y,
            src["lens_cx"], src["lens_cy"],
            src["px_x"], src["px_y"],
            src["korr"], src["korr_r4"],
            src["r_limit"]
        )
        null_src_x, null_src_y = Helfer.undistort_point_mm(
            float(src_c[0]), float(src_c[1]),
            src["lens_cx"], src["lens_cy"],
            src["px_x"], src["px_y"],
            src["korr"], src["korr_r4"],
            src["r_limit"]
        )

        # Physischer Versatz relativ zur Scheibenmitte (in mm)
        rel_x_mm = shot_mm_x - null_src_x
        rel_y_mm = shot_mm_y - null_src_y

        # 2. Ziel-Zentrum entzerren, Versatz addieren und auf Ziel-Sensor verzerren
        null_dst_x, null_dst_y = Helfer.undistort_point_mm(
            float(dst_c[0]), float(dst_c[1]),
            dst["lens_cx"], dst["lens_cy"],
            dst["px_x"], dst["px_y"],
            dst["korr"], dst["korr_r4"],
            dst["r_limit"]
        )
        dst_true_x_mm = null_dst_x + rel_x_mm
        dst_true_y_mm = null_dst_y + rel_y_mm

        px, py = Helfer.distort_point_px(
            dst_true_x_mm, dst_true_y_mm,
            dst["lens_cx"], dst["lens_cy"],
            dst["px_x"], dst["px_y"],
            dst["korr"], dst["korr_r4"],
            dst["r_limit"]
        )
        return px, py, True

    def _draw_dashed_ellipse(self, draw, cx, cy, rx, ry, outline, width=1, dash_deg=12, gap_deg=8):
        bbox = (cx - rx, cy - ry, cx + rx, cy + ry)
        step = dash_deg + gap_deg
        for start in range(0, 360, step):
            draw.arc(bbox, start=start, end=min(360, start + dash_deg), fill=outline, width=width)

    def _get_hit_radii_px(self, side: str):
        opt = getattr(self, "optics", {}).get(side)
        if opt and getattr(self, "kaliber_mm", None):
            r_mm = self.kaliber_mm / 2.0
            rx = max(2, int(round(r_mm * opt["px_x"] * self.zoom_factor)))
            ry = max(2, int(round(r_mm * opt["px_y"] * self.zoom_factor)))
            return rx, ry
        base_r = self.radius_left if side == "l" else self.radius_right
        r = max(2, int(round(base_r * self.zoom_factor)))
        return r, r

    def populate_data(self):
        total_l, total_r = 0.0, 0.0
        hits_l, hits_r = [], []

        decimals = self.match_config.getint('Zielscheibe', 'ringwertung_nachkommastellen', fallback=1)

        for i, schuss_nr, hit in self._get_numbered_timeline():
            score = hit.get('score', 0.0)
            tag = ("high_score",) if score >= 10.0 else ()

            if hit['s'] == 'l' and getattr(self, 'tree_l', None):
                self.tree_l.insert("", "end", iid=str(i), values=(schuss_nr, f"{score:.{decimals}f}"), tags=tag)
                total_l += score
                hits_l.append(score)
            elif hit['s'] == 'r' and getattr(self, 'tree_r', None):
                self.tree_r.insert("", "end", iid=str(i), values=(schuss_nr, f"{score:.{decimals}f}"), tags=tag)
                total_r += score
                hits_r.append(score)

        if getattr(self, 'lbl_sum_l', None): self.lbl_sum_l.config(text=f"Gesamt: {total_l:.{decimals}f}")
        if getattr(self, 'lbl_sum_r', None): self.lbl_sum_r.config(text=f"Gesamt: {total_r:.{decimals}f}")

        ringwertung_aktiv = self.match_config.getboolean('Zielscheibe', 'ringwertung_aktiv', fallback=False)
        serien_grp = self.match_config.getint('Anzeige', 'serien_gruppierung', fallback=0)

        if ringwertung_aktiv and serien_grp > 0:
            if getattr(self, 'series_cont_l', None) and hits_l:
                self.build_series(self.series_cont_l, hits_l, serien_grp)
            if getattr(self, 'series_cont_r', None) and hits_r:
                self.build_series(self.series_cont_r, hits_r, serien_grp)

    def build_series(self, series_container, hits, serien_grp):
        """Erzeugt ein flaches, einzeiliges Textfeld für die Serien unter dem Bild."""
        # Padding für eine schöne Optik setzen
        series_container.config(padx=10, pady=5)
        
        # ---> NEU: Nachkommastellen auch für die Serien holen <---
        decimals = self.match_config.getint('Zielscheibe', 'ringwertung_nachkommastellen', fallback=1)

        tk.Label(series_container, text="Serien:", font=('Arial', 12, 'bold'), bg="#1a252f", fg="white").pack(side=tk.LEFT, padx=(0, 10))

        txt_frame = tk.Frame(series_container, bg="#1a252f")
        txt_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

        text_series = tk.Text(txt_frame, height=1, wrap="none", bg="#1e1e1e", fg="#00ff00", 
                              font=("Consolas", 12, "bold"), bd=0, highlightthickness=0, pady=4, padx=5)
        text_series.pack(side=tk.TOP, fill=tk.X, expand=True)

        lines = []
        for i in range(0, len(hits), serien_grp):
            serie_hits = hits[i:i+serien_grp]
            serie_sum = sum(serie_hits)
            # ---> DER FIX: Dynamische Nachkommastellen anwenden <---
            lines.append(f"{i+1:02d}-{i+len(serie_hits):02d}: {serie_sum:.{decimals}f}")

        text_series.insert(tk.END, "  |  ".join(lines))
        text_series.config(state=tk.DISABLED)

    def setup_canvas_bindings(self, canvas):
        canvas.bind("<MouseWheel>", self.on_zoom)      
        canvas.bind("<Button-4>", self.on_zoom)        
        canvas.bind("<Button-5>", self.on_zoom)        
        canvas.bind("<ButtonPress-1>", self.on_pan_start)
        canvas.bind("<B1-Motion>", self.on_pan_move)

    def on_pan_start(self, event):
        event.widget.scan_mark(event.x, event.y)

    def on_pan_move(self, event):
        event.widget.scan_dragto(event.x, event.y, gain=1)

    def on_zoom(self, event):
        if event.num == 4 or getattr(event, 'delta', 0) > 0:
            self.zoom_factor *= 1.15
        elif event.num == 5 or getattr(event, 'delta', 0) < 0:
            self.zoom_factor /= 1.15
            
        self.zoom_factor = max(0.5, min(self.zoom_factor, 5.0))
        self.update_images()

    def update_images(self):
        try:
            # Ein leicht fetterer Font liest sich im Kreis besser
            font = ImageFont.truetype("arialbd.ttf", int(14 * (self.zoom_factor * 0.7)))
        except IOError:
            try: font = ImageFont.truetype("arial.ttf", int(14 * (self.zoom_factor * 0.7)))
            except: font = ImageFont.load_default()

        if getattr(self, 'orig_img_l', None) and getattr(self, 'canvas_l', None):
            new_w = int(self.orig_img_l.width * self.zoom_factor)
            new_h = int(self.orig_img_l.height * self.zoom_factor)
            img_l = self.orig_img_l.resize((new_w, new_h), Image.LANCZOS)
            draw_l = ImageDraw.Draw(img_l)
            self.draw_hits(draw_l, 'l', font)
            
            self.photo_l = ImageTk.PhotoImage(img_l)
            self.canvas_l.delete("all")
            self.canvas_l.create_image(0, 0, anchor="nw", image=self.photo_l)
            self.canvas_l.config(scrollregion=self.canvas_l.bbox("all"))
            
        if getattr(self, 'orig_img_r', None) and getattr(self, 'canvas_r', None):
            new_w = int(self.orig_img_r.width * self.zoom_factor)
            new_h = int(self.orig_img_r.height * self.zoom_factor)
            img_r = self.orig_img_r.resize((new_w, new_h), Image.LANCZOS)
            draw_r = ImageDraw.Draw(img_r)
            self.draw_hits(draw_r, 'r', font)
            
            self.photo_r = ImageTk.PhotoImage(img_r)
            self.canvas_r.delete("all")
            self.canvas_r.create_image(0, 0, anchor="nw", image=self.photo_r)
            self.canvas_r.config(scrollregion=self.canvas_r.bbox("all"))
            
        self.on_tree_select(None, None)

    def draw_hits(self, draw, side, font):
        rx, ry = self._get_hit_radii_px(side)
        soft_cyan = "#4da6b8"      # Dezent für projizierte Gegenseiten-Treffer
        soft_cyan_txt = "#9ac8d2"

        for _, schuss_nr, hit in self._get_numbered_timeline():
            projected = self._project_hit_coords(hit, side)
            if projected is None:
                continue

            x, y, is_foreign = projected
            cx = int(round(x * self.zoom_factor))
            cy = int(round(y * self.zoom_factor))
            score = hit.get('score', 0.0)

            if is_foreign:
                self._draw_dashed_ellipse(draw, cx, cy, rx, ry, outline=soft_cyan, width=1)
            else:
                draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline="red", width=1)

            id_str = str(schuss_nr)
            try:
                bbox = font.getbbox(id_str)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
            except AttributeError:
                tw, th = draw.textsize(id_str, font=font)

            text_x = int(round(cx - (tw / 2.0)))
            text_y = int(round(cy - (th / 2.0) - (2.0 * self.zoom_factor)))

            for ox, oy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                draw.text((text_x + ox, text_y + oy), id_str, fill="black", font=font)

            color = soft_cyan_txt if is_foreign else ("#00ff00" if score >= 10.0 else "#ffffff")
            draw.text((text_x, text_y), id_str, fill=color, font=font)

    def on_tree_select(self, event, side):
        if side not in ('l', 'r'):
            return

        tree = self.tree_l if side == 'l' else self.tree_r
        if not tree:
            return

        selected = tree.selection()
        if not selected or getattr(self, '_ignore_selection', False):
            return

        if getattr(self, 'orig_img_l', None) and getattr(self, 'canvas_l', None):
            self.canvas_l.delete("highlight")
        if getattr(self, 'orig_img_r', None) and getattr(self, 'canvas_r', None):
            self.canvas_r.delete("highlight")

        self._ignore_selection = True
        try:
            if side == 'l' and getattr(self, 'tree_r', None) and self.tree_r.selection():
                self.tree_r.selection_remove(self.tree_r.selection())
            elif side == 'r' and getattr(self, 'tree_l', None) and self.tree_l.selection():
                self.tree_l.selection_remove(self.tree_l.selection())
        finally:
            self._ignore_selection = False

        timeline_idx = int(selected[0])
        if timeline_idx < 0 or timeline_idx >= len(self.timeline):
            return

        hit = self.timeline[timeline_idx]

        for canvas_side, canvas in (('l', getattr(self, 'canvas_l', None)), ('r', getattr(self, 'canvas_r', None))):
            if not canvas:
                continue
            projected = self._project_hit_coords(hit, canvas_side)
            if projected is None:
                continue

            x, y, is_foreign = projected
            cx = int(round(x * self.zoom_factor))
            cy = int(round(y * self.zoom_factor))
            rx, ry = self._get_hit_radii_px(canvas_side)

            canvas.create_oval(
                cx - rx, cy - ry, cx + rx, cy + ry,
                outline="#4da6b8" if is_foreign else "#56b4c7",
                width=2 if is_foreign else 3,
                dash=(4, 3) if is_foreign else (),
                tags="highlight"
            )

class HighscoreViewer:
    def __init__(self, root):
        self.root = root
        self.root.title("TargetVision - Highscore")
        self.root.geometry('1400x800')
        self.root['background'] = '#2c3e50'
        
        self.file_path = os.path.join("savegames", "highscore.json")
        self.data = []
        
        self.columns = ("ID", "Datum", "Spieler", "Kameras", "Schüsse", "Ringe")
        
        self.tooltip_window = None
        self.current_hover_item = None
        self.hover_job = None
        
        self.customize_style()
        self.build_gui()
        self.load_and_display_data()

    def customize_style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", font=("Arial", 16), rowheight=35, background="#ecf0f1", fieldbackground="#ecf0f1")
        style.configure("Treeview.Heading", font=("Arial", 18, "bold"), background="#34495e", foreground="white")
        style.map("Treeview", background=[('selected', '#3498db')])

    def build_gui(self):
        top_frame = tk.Frame(self.root, bg='#2c3e50')
        top_frame.pack(fill="x", padx=20, pady=10)
        
        # =====================================================================
        # ---> NEU: Halbtransparentes Logo GANZ LINKS einfügen <---
        # =====================================================================
        logo_pfad = "LogoHighscore.png"
        if os.path.exists(logo_pfad):
            try:
                # Bild laden, Transparenz erhalten (RGBA) und skalieren
                img = Image.open(logo_pfad).convert("RGBA")
                
                ziel_hoehe = 70 
                aspekt_ratio = img.width / img.height
                ziel_breite = int(ziel_hoehe * aspekt_ratio)
                
                img_resized = img.resize((ziel_breite, ziel_hoehe), Image.LANCZOS)
                
                # Transparenz-Trick für Tkinter
                bg_img = Image.new("RGBA", img_resized.size, "#2c3e50")
                bg_img.paste(img_resized, (0, 0), img_resized)
                
                self.logo_tk = ImageTk.PhotoImage(bg_img)
                
                # Logo-Label erstellen und als ALLERERSTES ganz links anheften
                logo_label = tk.Label(top_frame, image=self.logo_tk, bg='#2c3e50', bd=0)
                logo_label.pack(side="left", padx=(0, 15))
            except Exception as e:
                print(f"Fehler beim Laden des Logos: {e}")
        # =====================================================================

        # 1. Titel direkt daneben packen (rutscht automatisch rechts neben das Logo)
        title_label = tk.Label(top_frame, text="TargetVision Match-Historie", font=('Arial', 24, 'bold'), bg='#2c3e50', fg='white')
        title_label.pack(side="left")
        
        # 2. Aktualisieren-Button ganz rechts
        refresh_btn = tk.Button(top_frame, text="↻ Aktualisieren", command=self.load_and_display_data, font=('Arial', 16), bg='#3498db', fg='white', relief="flat", padx=10)
        refresh_btn.pack(side="right", padx=10)

        frame = tk.Frame(self.root)
        frame.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        
        scrollbar = tk.Scrollbar(frame, width=25)
        scrollbar.pack(side="right", fill="y")
        
        self.tree = ttk.Treeview(frame, columns=self.columns, show="headings", yscrollcommand=scrollbar.set, selectmode="extended")
        
        for col in self.columns:
            self.tree.heading(col, text=col, command=lambda c=col: self.sort_column(c, True))
            
        self.tree.column("ID", width=60, anchor="center")
        self.tree.column("Datum", width=200, anchor="center")
        self.tree.column("Spieler", width=250)
        self.tree.column("Kameras", width=150, anchor="center")
        self.tree.column("Schüsse", width=100, anchor="center")
        self.tree.column("Ringe", width=120, anchor="center") 
        
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=self.tree.yview)

        filter_frame = tk.Frame(self.root, bg='#2c3e50')
        filter_frame.pack(fill="x", padx=20, pady=(0, 20))
        
        self.filters = {}
        for col in self.columns:
            feld_breite = 5 if col == "ID" else 15 
            entry = tk.Entry(filter_frame, font=('Arial', 16), width=feld_breite)
            entry.pack(side="left", padx=2)
            self.filters[col] = entry
            entry.bind("<Return>", lambda event: self.apply_filters())

        filter_button = tk.Button(filter_frame, text="Filter anwenden", command=self.apply_filters, font=('Arial', 14))
        filter_button.pack(side="right", padx=(10, 0))

        self.tree.bind("<Button-3>", self.show_context_menu)
        self.tree.bind("<Delete>", lambda event: self.delete_selected_entries())
        self.tree.bind("<Double-1>", self.on_double_click)
        # ---> NEU: Tooltip Bindings <---
        self.tree.bind("<Motion>", self.on_tree_hover)
        self.tree.bind("<Leave>", self.hide_tooltip)
        self.tree.bind("<Button-1>", self.hide_tooltip)
    
    def on_tree_hover(self, event):
        item = self.tree.identify_row(event.y)
        # Ignorieren, wenn wir immer noch über derselben Zeile schweben
        if self.current_hover_item == item:
            return

        self.current_hover_item = item
        self.hide_tooltip()

        if item:
            # 400 Millisekunden warten, um Flackern beim schnellen Drüberwischen zu verhindern
            self.hover_job = self.root.after(400, lambda: self.show_tooltip(item))

    def show_tooltip(self, item):
        values = self.tree.item(item, "values")
        if not values: return
        match_id = int(values[0])

        # Kommentar direkt aus der im RAM geladenen JSON suchen
        hs_entry = next((d for d in self.data if d.get('match_id') == match_id), {})
        kommentar = hs_entry.get("kommentar", "").strip()

        if kommentar:
            self.tooltip_window = tk.Toplevel(self.root)
            self.tooltip_window.wm_overrideredirect(True) # Entfernt den Windows-Fensterrahmen
            self.tooltip_window.attributes('-topmost', True)
            
            # Positioniert das Tooltip leicht rechts unterhalb des Mauszeigers
            x = self.root.winfo_pointerx() + 15
            y = self.root.winfo_pointery() + 15
            self.tooltip_window.wm_geometry(f"+{x}+{y}")
            
            label = tk.Label(self.tooltip_window, text=f"💬 {kommentar}", 
                             background="#34495e", foreground="#f1c40f", 
                             relief="solid", borderwidth=1, 
                             font=("Arial", 12), padx=8, pady=4)
            label.pack()

    def hide_tooltip(self, event=None):
        if self.hover_job:
            self.root.after_cancel(self.hover_job)
            self.hover_job = None
        if self.tooltip_window:
            self.tooltip_window.destroy()
            self.tooltip_window = None
        if event and event.type == tk.EventType.Leave:
            self.current_hover_item = None
    
    def on_double_click(self, event):
        item = self.tree.identify_row(event.y)
        if item:
            self.show_hit_images()
    
    def load_and_display_data(self):
        try:
            with open(self.file_path, "r", encoding="utf-8") as file:
                self.data = json.load(file)
        except (FileNotFoundError, json.JSONDecodeError):
            self.data = []

        self.update_treeview(self.data)
        self.sort_column("ID", True)

    def sort_column(self, col, reverse):
        def convert_value(value):
            try:
                if col == "Datum":
                    return dt.datetime.strptime(value, "%d.%m.%y %H:%M:%S")
                elif col == "ID":
                    return int(value)
                elif col == "Schüsse":
                    # Splittet z.B. "10 / 5" und addiert es (15), damit korrekt nach Summe sortiert wird
                    if "/" in str(value):
                        return sum(int(v.strip()) for v in str(value).split("/"))
                    return int(value) if str(value).isdigit() else 0
                elif col == "Ringe":
                    if "/" in str(value):
                        return sum(float(v.strip()) for v in str(value).split("/"))
                    return float(value) if value != "-" else -1.0
                return value
            except ValueError:
                return value
                
        data = [(convert_value(self.tree.set(k, col)), k) for k in self.tree.get_children('')]
        data.sort(reverse=reverse, key=lambda t: t[0])
        
        for index, (_, k) in enumerate(data):
            self.tree.move(k, '', index)
            
        self.tree.heading(col, command=lambda: self.sort_column(col, not reverse))

    def update_treeview(self, data):
        for row in self.tree.get_children():
            self.tree.delete(row)
            
        for hs in data:
            match_id = hs.get('match_id', 0)
            datum = hs.get("timestamp", "-")
            
            # --- ELA: Dynamischer Zusammenbau des Anzeigenamens ---
            spieler = hs.get("spieler", "Unbekannt")
            kommentar = hs.get("kommentar", "").strip()
            if kommentar:
                # Auf 15 Zeichen kürzen (mit "..." falls es länger war)
                kurz = kommentar if len(kommentar) <= 15 else kommentar[:15] + "..."
                spieler = f"{spieler} : {kurz}"
            
            kameras = hs.get("kameras", "Unbekannt")
            
            schuesse_str = hs.get("gesamtpunkte_anzeige")
            if not schuesse_str:
                schuesse_str = str(hs.get("gesamtpunkte", 0))
            
            ringe_str = hs.get("gesamt_ringe_anzeige")
            if not ringe_str:
                ringe = hs.get("gesamt_ringe", 0.0) 
                ringe_str = f"{ringe:.1f}" if ringe > 0.0 else "-"
            
            self.tree.insert("", "end", values=(match_id, datum, spieler, kameras, schuesse_str, ringe_str))
            
    def apply_filters(self):
        self.update_treeview(self.data)
        filtered_items = []
        
        for row_id in self.tree.get_children():
            values = self.tree.item(row_id, "values")
            match = True
    
            for i, col in enumerate(self.columns):
                val = self.filters[col].get().strip()
                if not val: continue
                
                cell_value = str(values[i])
                pattern = re.compile(val, re.IGNORECASE)
                if not pattern.search(cell_value): 
                    match = False
                    break
    
            if match: filtered_items.append(row_id)
    
        for row_id in self.tree.get_children():
            if row_id not in filtered_items:
                self.tree.delete(row_id)

    def show_context_menu(self, event):
        item = self.tree.identify_row(event.y)
        if item:
            # ---> DER FIX: Nur neu markieren, wenn die Zeile nicht schon Teil einer Mehrfachauswahl ist! <---
            if item not in self.tree.selection():
                self.tree.selection_set(item)
                
            context_menu = tk.Menu(self.root, tearoff=0)
            context_menu.add_command(label="🎯 Treffer-Bilder anzeigen", command=self.show_hit_images, font=('Arial', 14))
            context_menu.add_command(label="📋 Log & Config anzeigen", command=self.show_text_log, font=('Arial', 14))
            context_menu.add_command(label="🔬 Im Labor öffnen", command=self.open_in_labor, font=('Arial', 14))
            context_menu.add_separator()
            # ---> NEU: Offline-First Upload an WM-Shot <---
            context_menu.add_command(label="📤 An WM-Shot übertragen", command=self.export_to_wmshot, font=('Arial', 14))
            context_menu.add_separator()
            context_menu.add_command(label="🗑️ Match löschen", command=self.delete_selected_entries, font=('Arial', 14))
            context_menu.post(event.x_root, event.y_root)

    def open_in_labor(self):
        """Öffnet das selektierte Match direkt in der Zeitmaschine (Labor)."""
        selected = self.tree.selection()
        if not selected: return
        
        match_id = int(self.tree.item(selected[0], "values")[0])
        zip_path = os.path.join("savegames", "logs", f"MATCH{match_id:06d}.zip")
        
        if not os.path.exists(zip_path):
            messagebox.showerror("Fehler", f"Die Datei {zip_path} existiert nicht mehr auf der Festplatte.")
            return

        import subprocess
        # Startet das Labor völlig autark und übergibt direkt den ZIP-Pfad
        subprocess.Popen(["python", "LaborDeLuebs.py", zip_path])

    def _get_zip_optics(self, zipf, config, side, targets, aktive_scheibe):
        """ELAK: Holt alle Entzerrungs-Parameter (inkl. realer Bildgröße aus dem ZIP) für eine Seite."""
        seite_de = "links" if side == 'left' else "rechts"
        px_x = config.getfloat('Kameras', f'px_pro_mm_x_{seite_de}', fallback=5.0)
        px_y = config.getfloat('Kameras', f'px_pro_mm_y_{seite_de}', fallback=5.0)
        korr = config.getfloat('Kameras', f'linsen_verzerrung_{seite_de}', fallback=0.0)
        korr_r4 = config.getfloat('Kameras', f'linsen_verzerrung_{seite_de}_r4', fallback=0.0)
        cfg_limit = config.getfloat('Kameras', f'linsen_verzerrung_limit_{seite_de}', fallback=0.0)

        # Bildgröße (h, w) aus dem ZIP-Header lesen
        frame_shape = None
        names = zipf.namelist()
        candidates = [
            f"debug_bilder/referenz_{side}.png",
            f"debug_bilder/referenz_{side}.jpg",
            f"debug_bilder/letzte_aufnahme_{side}.png",
            f"debug_bilder/letzte_aufnahme_{side}.jpg",
            f"debug_bilder/cumulative_orig_{side}.png",
            f"debug_bilder/cumulative_orig_{side}.jpg",
        ]
        origs = sorted(f for f in names if f.startswith("debug_bilder/Schuss_") and f.endswith("_orig.png") and f"_{side}_" in f)
        if origs:
            candidates.append(origs[-1])

        for fname in candidates:
            if fname in names:
                try:
                    with Image.open(io.BytesIO(zipf.read(fname))) as im:
                        frame_shape = (im.height, im.width)
                        break
                except Exception:
                    pass

        lens_cx, lens_cy = Helfer.get_optical_center_from_frame(config, side, frame_shape)
        r_limit = Helfer.get_r_limit(targets, aktive_scheibe, cfg_limit)
        return lens_cx, lens_cy, px_x, px_y, korr, korr_r4, r_limit

    def export_to_wmshot(self):
        """Generiert eine Standard-CSV-Datei für den WM-Shot Import inkl. Startnummern-Korrektur-Dialog."""
        selected = self.tree.selection()
        if not selected:
            return

        # 1. Daten der markierten Matches sammeln und Startnummern laden
        matches_to_export = []
        for item in selected:
            match_id = int(self.tree.item(item, "values")[0])
            zip_path = os.path.join("savegames", "logs", f"MATCH{match_id:06d}.zip")
            if not os.path.exists(zip_path):
                continue
                
            # Neues Datenmodell direkt abfragen
            hs_entry = next((d for d in self.data if d.get('match_id') == match_id), {})
            
            p1_clean = hs_entry.get("spieler_links") or hs_entry.get("spieler", "Spieler 1").split(" / ")[0].strip()
            p2_clean = hs_entry.get("spieler_rechts") or hs_entry.get("spieler", "Spieler 2").split(" / ")[-1].strip()
            
            p1_sn = hs_entry.get("startnummer_links", "")
            if not p1_sn: p1_sn = str(match_id)
            
            p2_sn = hs_entry.get("startnummer_rechts", "")
            if not p2_sn: p2_sn = str(match_id + 1000)
            
            is_multi = (" / " in str(hs_entry.get("spieler", ""))) or bool(hs_entry.get("spieler_rechts")) and hs_entry.get("spieler_links") != hs_entry.get("spieler_rechts")
            
            matches_to_export.append({
                'match_id': match_id,
                'zip_path': zip_path,
                'is_multi': is_multi,
                'p1_clean': p1_clean, 'p1_sn': p1_sn,
                'p2_clean': p2_clean, 'p2_sn': p2_sn
            })
            
        if not matches_to_export:
            return

        # 2. Dialog für die Startnummern-Korrektur anzeigen
        dialog_ok = [False]
        dlg = tk.Toplevel(self.root)
        dlg.title("WM-Shot Export: Startnummern prüfen")
        dlg.attributes('-topmost', True)
        dlg.focus_force()
        
        # ---> DER FIX: Feste Button-Leiste GANZ UNTEN anpinnen! <---
        btn_frame = tk.Frame(dlg, bg="#ecf0f1", pady=10)
        btn_frame.pack(side=tk.BOTTOM, fill=tk.X)
        
        def on_export():
            for m, sv1, sv2 in entry_vars:
                m['p1_sn'] = sv1.get().strip()
                if sv2: m['p2_sn'] = sv2.get().strip()
            dialog_ok[0] = True
            dlg.destroy()
            
        def on_cancel():
            dlg.destroy()
            
        tk.Button(btn_frame, text="Export Starten", command=on_export, bg="#4CAF50", fg="white", font=('Arial', 10, 'bold')).pack(side=tk.LEFT, padx=30)
        tk.Button(btn_frame, text="Abbrechen", command=on_cancel, font=('Arial', 10)).pack(side=tk.RIGHT, padx=30)
        
        # Header oben
        header_frame = tk.Frame(dlg)
        header_frame.pack(side=tk.TOP, fill=tk.X, pady=(10, 5))
        tk.Label(header_frame, text="Bitte prüfe/ergänze die Startnummern für den Export:", font=('Arial', 11, 'bold')).pack()
        
        # Canvas in der Mitte (füllt den flexiblen Rest)
        canvas_frame = tk.Frame(dlg)
        canvas_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        canvas = tk.Canvas(canvas_frame, borderwidth=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas)

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas_window = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        
        def on_canvas_configure(e):
            canvas.itemconfig(canvas_window, width=e.width)
        canvas.bind('<Configure>', on_canvas_configure)
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # ---> DER FIX: Scrollrad nur aktivieren, wenn der Inhalt zu groß für das Fenster ist! <---
        def _on_mousewheel(event):
            if scrollable_frame.winfo_reqheight() > canvas.winfo_height():
                # Fix for Windows and Linux mouse wheel differences
                delta = getattr(event, 'delta', 0)
                if delta:
                    canvas.yview_scroll(int(-1*(delta/120)), "units")
                elif event.num == 4:
                    canvas.yview_scroll(-1, "units")
                elif event.num == 5:
                    canvas.yview_scroll(1, "units")
        
        canvas.bind("<MouseWheel>", _on_mousewheel)
        canvas.bind("<Button-4>", _on_mousewheel)
        canvas.bind("<Button-5>", _on_mousewheel)
        
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        entry_vars = []
        for m in matches_to_export:
            match_frame = tk.Frame(scrollable_frame, bd=1, relief=tk.SOLID, padx=5, pady=5)
            match_frame.pack(fill=tk.X, pady=5, padx=5)
            
            tk.Label(match_frame, text=f"Match {m['match_id']:06d}", font=('Arial', 10, 'bold'), fg="#2c3e50").pack(anchor="w", pady=(0,2))
            
            row1 = tk.Frame(match_frame)
            row1.pack(fill=tk.X, pady=2)
            lbl1 = "Links:" if m['is_multi'] else "Spieler:"
            tk.Label(row1, text=f"{lbl1} {m['p1_clean'][:20]}", width=20, anchor="w", font=('Arial', 10)).pack(side=tk.LEFT)
            tk.Label(row1, text="Startnr:", font=('Arial', 9)).pack(side=tk.LEFT)
            sv1 = tk.StringVar(value=m['p1_sn'])
            tk.Entry(row1, textvariable=sv1, width=8, font=('Arial', 10, 'bold'), justify=tk.CENTER).pack(side=tk.LEFT, padx=5)
            
            sv2 = None
            if m['is_multi']:
                row2 = tk.Frame(match_frame)
                row2.pack(fill=tk.X, pady=2)
                tk.Label(row2, text=f"Rechts: {m['p2_clean'][:20]}", width=20, anchor="w", font=('Arial', 10)).pack(side=tk.LEFT)
                tk.Label(row2, text="Startnr:", font=('Arial', 9)).pack(side=tk.LEFT)
                sv2 = tk.StringVar(value=m['p2_sn'])
                tk.Entry(row2, textvariable=sv2, width=8, font=('Arial', 10, 'bold'), justify=tk.CENTER).pack(side=tk.LEFT, padx=5)

            entry_vars.append((m, sv1, sv2))
            
        # Mausevents auch an die inneren Widgets vererben, damit das Scrollen überall klappt
        def bind_tree(widget):
            widget.bind("<MouseWheel>", _on_mousewheel)
            widget.bind("<Button-4>", _on_mousewheel)
            widget.bind("<Button-5>", _on_mousewheel)
            for child in widget.winfo_children():
                bind_tree(child)
        bind_tree(scrollable_frame)

        # GUI kurz zeichnen lassen, um die reale Höhe zu berechnen
        dlg.update_idletasks()
        req_h = scrollable_frame.winfo_reqheight() + 150 # Canvas-Inhalt + Header + Buttonleiste
        
        if req_h > 600:
            scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
            dlg.geometry(f"480x600")
        else:
            dlg.geometry(f"480x{req_h}")

        self.root.wait_window(dlg)
        
        if not dialog_ok[0]:
            return

        # 3. Den tatsächlichen Export durchführen
        export_dir = os.path.join("savegames", "wmshot_export")
        os.makedirs(export_dir, exist_ok=True)

        erfolgreich = 0
        fehler = 0

        for m in matches_to_export:
            match_id = m['match_id']
            zip_path = m['zip_path']
            
            try:
                with zipfile.ZipFile(zip_path, 'r') as zipf:
                    match_data = json.loads(zipf.read("match.json").decode('utf-8'))
                    meta = match_data.get("metadata", {})
                    
                    #timeline = match_data.get("timeline", [])
                    timeline = [h for h in match_data.get("timeline", []) if not h.get("is_historical", False)]
                    
                    config = AuditedConfigParser(log_callback=lambda msg: None)
                    config.optionxform = str
                    try:
                        config_str = zipf.read("config.ini").decode('utf-8')
                        config.read_string(config_str)
                    except KeyError:
                        pass
                        
                    ## Config auslesen
                    #px_x_l = config.getfloat('Kameras', 'px_pro_mm_x_links', fallback=5.0)
                    #px_y_l = config.getfloat('Kameras', 'px_pro_mm_y_links', fallback=5.0)
                    #px_x_r = config.getfloat('Kameras', 'px_pro_mm_x_rechts', fallback=5.0)
                    #px_y_r = config.getfloat('Kameras', 'px_pro_mm_y_rechts', fallback=5.0)
                    #
                    #korrektur_l = config.getfloat('Kameras', 'linsen_verzerrung_links', fallback=0.0)
                    #korr_r4_l = config.getfloat('Kameras', 'linsen_verzerrung_links_r4', fallback=0.0)
                    #korrektur_r = config.getfloat('Kameras', 'linsen_verzerrung_rechts', fallback=0.0)
                    #korr_r4_r = config.getfloat('Kameras', 'linsen_verzerrung_rechts_r4', fallback=0.0)
                    #
                    #def get_zip_frame_shape(side_name):
                    #    """Liest (h, w) blitzschnell aus dem Bild-Header im ZIP (Fallback: None)."""
                    #    candidates = [
                    #        f"debug_bilder/referenz_{side_name}.png",
                    #        f"debug_bilder/referenz_{side_name}.jpg",
                    #        f"debug_bilder/letzte_aufnahme_{side_name}.png",
                    #        f"debug_bilder/letzte_aufnahme_{side_name}.jpg",
                    #        f"debug_bilder/cumulative_orig_{side_name}.png",
                    #        f"debug_bilder/cumulative_orig_{side_name}.jpg",
                    #    ]
                    #    origs = sorted([
                    #        f for f in zipf.namelist()
                    #        if f.startswith("debug_bilder/Schuss_") and f.endswith("_orig.png") and f"_{side_name}_" in f
                    #    ])
                    #    if origs:
                    #        candidates.append(origs[-1])
                    #
                    #    for fname in candidates:
                    #        if fname in zipf.namelist():
                    #            try:
                    #                with Image.open(io.BytesIO(zipf.read(fname))) as im:
                    #                    return (im.height, im.width)  # WICHTIG: (h, w) wie bei OpenCV!
                    #            except Exception:
                    #                pass
                    #    return None
                    #
                    #lens_cx_l, lens_cy_l = Helfer.get_optical_center_from_frame(config, 'left', get_zip_frame_shape('left'))
                    #lens_cx_r, lens_cy_r = Helfer.get_optical_center_from_frame(config, 'right', get_zip_frame_shape('right'))
                    
                    disziplin = "0180"
                    aktive_scheibe = config.get('Zielscheibe', 'aktive_scheibe', fallback='Laufende_Scheibe_10m')
                    targets = {}
                    try:
                        targets = json.loads(zipf.read("zielscheiben.json").decode('utf-8'))
                    except KeyError:
                        try:
                            with open("zielscheiben.json", "r", encoding="utf-8") as tf:
                                targets = json.load(tf)
                        except Exception:
                            pass
                    if aktive_scheibe in targets:
                        disziplin = targets[aktive_scheibe].get('dsb_disziplin', "0180")

                    lens_cx_l, lens_cy_l, px_x_l, px_y_l, korrektur_l, korr_r4_l, r_limit_l = self._get_zip_optics(
                        zipf, config, 'left', targets, aktive_scheibe
                    )
                    lens_cx_r, lens_cy_r, px_x_r, px_y_r, korrektur_r, korr_r4_r, r_limit_r = self._get_zip_optics(
                        zipf, config, 'right', targets, aktive_scheibe
                    )
                    
                    center_l = meta.get('center_l', [0, 0])
                    center_r = meta.get('center_r', [0, 0])
                    
                    export_lines = []
                    export_lines.append("Startnummer;Name;Disziplin;Schuss_Nr;Ringe;Teiler;X_mm;Y_mm;Kamera")
                    
                    timeline.sort(key=lambda s: s.get('t', 0.0))
                    
                    import math
                    for i, hit in enumerate(timeline):
                        side = hit.get('s', 'l')
                        ringe = hit.get('score', 0.0)
                        x, y = hit.get('x', 0), hit.get('y', 0)
                        
                        if side == 'l':
                            cx, cy = center_l[0], center_l[1]
                            kamera_str = "Links"
                            # ---> NEU: Dynamischer Abruf der korrekten Spielerdaten für Links <---
                            startnummer = m['p1_sn']
                            spieler_name = m['p1_clean']
                            
                            true_shot_x, true_shot_y = Helfer.undistort_point_mm(
                                x, y, lens_cx_l, lens_cy_l, px_x_l, px_y_l, korrektur_l, korr_r4_l, r_limit_l)
                            true_null_x, true_null_y = Helfer.undistort_point_mm(
                                cx, cy, lens_cx_l, lens_cy_l, px_x_l, px_y_l, korrektur_l, korr_r4_l, r_limit_l)
                        else:
                            cx, cy = center_r[0], center_r[1]
                            kamera_str = "Rechts"
                            # ---> NEU: Dynamischer Abruf der korrekten Spielerdaten für Rechts <---
                            startnummer = m['p2_sn'] if m['is_multi'] else m['p1_sn']
                            spieler_name = m['p2_clean'] if m['is_multi'] else m['p1_clean']
                            
                            true_shot_x, true_shot_y = Helfer.undistort_point_mm(
                                x, y, lens_cx_r, lens_cy_r, px_x_r, px_y_r, korrektur_r, korr_r4_r, r_limit_r)
                            true_null_x, true_null_y = Helfer.undistort_point_mm(
                                cx, cy, lens_cx_r, lens_cy_r, px_x_r, px_y_r, korrektur_r, korr_r4_r, r_limit_r)
                            
                        x_mm = true_shot_x - true_null_x
                        y_mm = true_shot_y - true_null_y
                        
                        dist_mm = math.hypot(x_mm, y_mm)
                        teiler = round(dist_mm * 100.0, 1)
                        
                        def fmt(f): return f"{f:.2f}".replace('.', ',')
                        
                        line = f"{startnummer};{spieler_name};{disziplin};{i+1};{fmt(ringe)};{fmt(teiler)};{fmt(x_mm)};{fmt(y_mm)};{kamera_str}"
                        export_lines.append(line)
                        
                    export_file = os.path.join(export_dir, f"WMSHOT_{match_id:06d}.csv")
                    with open(export_file, "w", encoding="utf-8") as f:
                        f.write("\n".join(export_lines))
                        
                    erfolgreich += 1
            except Exception as e:
                import traceback
                traceback.print_exc()
                fehler += 1

        msg = f"WM-Shot Export abgeschlossen!\n\nErfolgreich: {erfolgreich}\nFehler: {fehler}\n\nDateien liegen im Ordner:\n{os.path.abspath(export_dir)}"
        messagebox.showinfo("TargetVision -> WM-Shot", msg)

    def delete_selected_entries(self):
        selected_items = self.tree.selection()
        if not selected_items: return
        
        antwort = messagebox.askyesno("Bestätigung", f"Möchtest du {len(selected_items)} Match(es) wirklich unwiderruflich löschen?")
        if not antwort: return
        
        for item in selected_items:
            values = self.tree.item(item, "values")
            match_id_to_delete = int(values[0])
            
            self.data = [entry for entry in self.data if entry.get("match_id") != match_id_to_delete]
            
            zip_path = os.path.join("savegames", "logs", f"MATCH{match_id_to_delete:06d}.zip")
            if os.path.exists(zip_path):
                try: os.remove(zip_path)
                except OSError: pass

        with open(self.file_path, "w", encoding="utf-8") as file:
            json.dump(self.data, file, indent=4)
            
        self.apply_filters()

    def show_hit_images(self):
        #print("HIT IMAGES")
        selected = self.tree.selection()
        if not selected: return
        
        match_id = int(self.tree.item(selected[0], "values")[0])
        zip_path = os.path.join("savegames", "logs", f"MATCH{match_id:06d}.zip")
        
        if not os.path.exists(zip_path):
            messagebox.showerror("Fehler", f"Die Datei {zip_path} existiert nicht mehr auf der Festplatte.")
            return
            
        MatchDetailWindow(self.root, match_id, zip_path)

    def show_text_log(self):
        selected = self.tree.selection()
        if not selected: return
        
        match_id = int(self.tree.item(selected[0], "values")[0])
        zip_path = os.path.join("savegames", "logs", f"MATCH{match_id:06d}.zip")
        
        if not os.path.exists(zip_path):
            messagebox.showerror("Fehler", f"Die Datei {zip_path} existiert nicht mehr.")
            return

        log_window = tk.Toplevel(self.root)
        log_window.title(f"Detail-Log & Config: MATCH {match_id:06d}")
        log_window.geometry("1150x800")
        
        info_lines = []
        try:
            with zipfile.ZipFile(zip_path, 'r') as zipf:
                # 1. Match JSON auslesen
                match_data = json.loads(zipf.read("match.json").decode('utf-8'))
                meta = match_data.get("metadata", match_data)
                
                # ---> NEU: Zentren auslesen <---
                center_l = meta.get('center_l', [0, 0])
                center_r = meta.get('center_r', [0, 0])
                
                # 2. Config laden
                # ---> DER FIX: Den Spion aktivieren (hier stumm, da wir im Report-Log keine UI-Prints brauchen) <---
                config = AuditedConfigParser(log_callback=lambda msg: info_lines.append(f"  {msg}"))
                try:
                    config_str = zipf.read("config.ini").decode('utf-8')
                    config.read_string(config_str)
                except KeyError:
                    pass
                
                aktive_scheibe = config.get('Zielscheibe', 'aktive_scheibe', fallback='Laufende_Scheibe_10m')
                try:
                    targets = json.loads(zipf.read("zielscheiben.json").decode('utf-8'))
                except KeyError:
                    targets = DateiManager().load_targets()

                # --- HEADER & ALLE METADATEN ---
                info_lines.append(f"=== DETAIL-REPORT FÜR MATCH {match_id:06d} ===")
                info_lines.append(f"Generiert von: {meta.get('programm_name', 'TargetVision')} (v{meta.get('version', 'Unbekannt')})\n")
                
                info_lines.append("METADATEN (match.json):")
                # Wir iterieren über das gesamte Dictionary und geben jeden Key-Value-Pair aus
                for key, value in meta.items():
                    # Damit es sauber aussieht, füllen wir den Key auf 25 Zeichen auf
                    info_lines.append(f"  {key:<25}: {value}")
                
                info_lines.append("-" * 85)
                info_lines.append("WICHTIGSTE ERKENNUNGS-PARAMETER (Aus Config-Snapshot):")
                
                if config.has_section('Zielscheibe'):
                    zs = config['Zielscheibe']
                    info_lines.append(f"Scheibe: {zs.get('aktive_scheibe', '?')} | Ringwertung: {zs.get('ringwertung_aktiv', '?')}")
                
                if config.has_section('Erkennung'):
                    erk = config['Erkennung']
                    
                    # ---> NEU: Smarte Anzeige für alte (px) und neue (mm) Matches <---
                    if erk.get('caliber_durchmesser'):
                        cal_str = f"Durchmesser: {erk.get('caliber_durchmesser')} mm"
                    else:
                        cal_str = f"Radius: {erk.get('caliber_radius', '?')} px"
                        
                    info_lines.extend([
                        f"Methode: {erk.get('erkennungs_methode', 'C')} | Hit-Tolerance: {erk.get('hit_tolerance', '?')} | Min-Area: {erk.get('min_hole_area', '?')} | Kaliber: {cal_str}",
                        f"Hybrid-Sicheln: < {erk.get('hybrid_sichel_faktor', '?')}x | Hybrid-Risse: > {erk.get('hybrid_riss_faktor', '?')}x | Discard: > {erk.get('discard_big_hits', '?')}x",
                        f"Hough-Min: {erk.get('hough_min_faktor', '?')}x | Hough-Max: {erk.get('hough_max_faktor', '?')}x",
                        f"Morph-Kernel: {erk.get('morph_kernel_size', '?')} | Max-Aspect-Ratio: {erk.get('max_aspect_ratio', '?')}"
                    ])
                else:
                    info_lines.append("Keine Erkennungs-Sektion gefunden.")
                
                info_lines.append("-" * 85)
                info_lines.append("")

                # --- TIMELINE AUFBEREITEN ---
                #timeline = match_data.get("timeline", [])
                timeline = [h for h in match_data.get("timeline", []) if not h.get("is_historical", False)]
                
                first_t = timeline[0].get('t', 0.0) if timeline else 0.0
                
                hits_l = [h for h in timeline if h.get('s') == 'l']
                hits_r = [h for h in timeline if h.get('s') == 'r']
                
                def build_side_table(hits, side_name):
                    if not hits: return

                    side_key = 'left' if side_name == "LINKS" else 'right'
                    center = (center_l if side_key == 'left' else center_r) or [0, 0]
                    cx, cy = center[0], center[1]

                    lens_cx, lens_cy, px_x, px_y, korr, korr_r4, r_limit = self._get_zip_optics(
                        zipf, config, side_key, targets, aktive_scheibe
                    )
                    true_null_x, true_null_y = Helfer.undistort_point_mm(
                        cx, cy, lens_cx, lens_cy, px_x, px_y, korr, korr_r4, r_limit
                    )

                    decimals = config.getint('Zielscheibe', 'ringwertung_nachkommastellen', fallback=1)

                    info_lines.append(f"TREFFER-TIMELINE: {side_name} (Zentrum X:{cx}/Y:{cy} | px/mm X:{px_x}/Y:{px_y})")
                    header = f"{'Nr':>4} | {'Zeit':>8} | {'Ringe':>6} | {'X-Pos':>7} | {'Y-Pos':>7} | {'X (mm)':>8} | {'Y (mm)':>8} | {'Fläche':>8}"
                    info_lines.append(header)
                    info_lines.append("-" * len(header))

                    summe = 0.0
                    for i, hit in enumerate(hits):
                        t_rel = hit.get('t', 0.0) - first_t
                        ringe = hit.get('score', 0.0)
                        x, y = hit.get('x', 0), hit.get('y', 0)
                        area = hit.get('a', hit.get('area', 0.0))
                        summe += ringe

                        true_shot_x, true_shot_y = Helfer.undistort_point_mm(
                            x, y, lens_cx, lens_cy, px_x, px_y, korr, korr_r4, r_limit
                        )
                        x_mm = true_shot_x - true_null_x
                        y_mm = true_null_y - true_shot_y  # Oben = positiv (wie bisher im Text-Log)

                        ring_str = f"{ringe:.{decimals}f}"
                        info_lines.append(f"{i+1:4d} | {t_rel:7.1f}s | {ring_str:>6} | {x:7.1f} | {y:7.1f} | {x_mm:8.2f} | {y_mm:8.2f} | {area:8.1f}")

                    info_lines.append("-" * len(header))
                    info_lines.append(f"GESAMTSUMME {side_name}: {summe:.{decimals}f} Ringe")
                    info_lines.append("\n" + "-" * 85 + "\n")

                build_side_table(hits_l, "LINKS")
                build_side_table(hits_r, "RECHTS")

                # --- ROH-LOG ---
                info_lines.append("SYSTEM-LOG FÜR DIESES MATCH (treffer_log.txt):")
                try:
                    raw_log = zipf.read("treffer_log.txt").decode('utf-8')
                    info_lines.append(raw_log)
                except KeyError:
                    info_lines.append("Keine treffer_log.txt im ZIP gefunden.")
                    
        except Exception as e:
            info_lines.append(f"\n[FEHLER BEIM LESEN DES ZIP-ARCHIVS: {e}]")
            
        full_text = "\n".join(info_lines)
        
        text_widget = tk.Text(log_window, wrap="none", width=125, height=35, font=("Consolas", 12), bg="#1e1e1e", fg="#00ff00")
        text_widget.insert("1.0", full_text)
        text_widget.configure(state="disabled")
        
        x_scroll = tk.Scrollbar(log_window, orient="horizontal", command=text_widget.xview)
        y_scroll = tk.Scrollbar(log_window, orient="vertical", command=text_widget.yview)
        text_widget.configure(xscrollcommand=x_scroll.set, yscrollcommand=y_scroll.set)
        
        text_widget.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        
        log_window.grid_rowconfigure(0, weight=1)
        log_window.grid_columnconfigure(0, weight=1)

if __name__ == "__main__":
    root = tk.Tk()
    app = HighscoreViewer(root)
    root.mainloop()