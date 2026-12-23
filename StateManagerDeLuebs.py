import cv2
import numpy as np
import os
import json
import time
import math
from datetime import datetime
import shutil
import hashlib
from HelperDeLuebs import Helfer

class HighscoreManager:
    """Adaptiert aus Shooting DeLübs: Verwaltet die highscore.json sicher."""
    def __init__(self, datei_manager):
        self.dm = datei_manager
        self.file_path = os.path.join("savegames", "highscore.json")
        os.makedirs("savegames", exist_ok=True)
        self.data = []
        self.readonly = False
        self.load_highscores()

    def save_highscore(self, highscore_entry):
        if self.readonly:
            self.dm.write_log("SYSTEM-FEHLER: Speichern blockiert! highscore.json ist defekt/schreibgeschützt.")
            print("❌ Speichern blockiert! (Siehe Log)")
            return

        self.data.append(highscore_entry)
        temp_file = self.file_path + ".tmp"
        
        try:
            with open(temp_file, "w", encoding="utf-8") as file:
                json.dump(self.data, file, indent=4)
            os.replace(temp_file, self.file_path)
            print("💾 Highscore sicher gespeichert.")
        except OSError as e:
            self.dm.write_log(f"KRITISCHER FEHLER beim Speichern: {e}")
            if os.path.exists(temp_file):
                try: os.remove(temp_file)
                except OSError: pass

    def load_highscores(self):
        try:
            with open(self.file_path, "r", encoding="utf-8") as file:
                self.data = json.load(file)
            self.readonly = False
        except FileNotFoundError:
            self.data = []
            self.readonly = False
        except json.JSONDecodeError:
            self.data = []
            self.readonly = True
            self.dm.write_log("FEHLER: highscore.json beschädigt! Starte im Readonly-Modus.")
        except OSError as e:
            self.data = []
            self.readonly = True
            self.dm.write_log(f"FEHLER: Kein Zugriff auf Highscore ({e}). Readonly-Modus aktiv.")


class CameraState:
    def __init__(self, side, config):
        self.side = side
        self.prev_gray = None
        self.is_moving = False
        self.still_counter = 0
        self.target_present = False
        self.is_initialized = False 
        self.is_fortsetzung = False
        self.last_scan_time = 0 
        self.cumulative_mask = None
        
        # ---> NEU: Wir rufen die Lade-Funktion direkt hier auf! <---
        self.refresh_settings_from_config(config)

    def refresh_settings_from_config(self, config):  # <--- BLEIBT SO
        """Aktualisiert alle Live-Parameter für die Bewegung und den Hintergrund."""
        self.motion_threshold = config.getint('Timing', 'motion_threshold', fallback=2000)
        self.motion_tolerance = config.getint('Timing', 'motion_tolerance', fallback=25)
        self.stillness_frames = config.getint('Timing', 'stillness_frames')  # <--- BLEIBT SO
        
        self.min_contrast_stddev = config.getfloat('Erkennung', 'min_contrast_stddev', fallback=5.0)
        
        bg_sec = 'Hintergrund_Links' if self.side == 'left' else 'Hintergrund_Rechts'

        r = config.getint(bg_sec, 'rgb_r')
        g = config.getint(bg_sec, 'rgb_g')
        b = config.getint(bg_sec, 'rgb_b')
        tol = config.getint(bg_sec, 'tolerance')
        
        self.min_area = config.getfloat(bg_sec, 'min_area_percent')
        self.lower_color = np.array([max(0, b-tol), max(0, g-tol), max(0, r-tol)])
        self.upper_color = np.array([min(255, b+tol), min(255, g+tol), min(255, r+tol)])

    def is_background_visible(self, frame):
        mask = cv2.inRange(frame, self.lower_color, self.upper_color)
        total_pixels = frame.shape[0] * frame.shape[1]
        matching_pixels = cv2.countNonZero(mask)
        percent = (matching_pixels / total_pixels) * 100
        return (percent >= self.min_area), percent

    #def check_motion(self, frame):
    #    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    #    gray = cv2.GaussianBlur(gray, (21, 21), 0)
    #    motion_detected = False
    #    if self.prev_gray is not None:
    #        diff = cv2.absdiff(self.prev_gray, gray)
    #        _, thresh = cv2.threshold(diff, self.motion_tolerance, 255, cv2.THRESH_BINARY)
    #        if cv2.countNonZero(thresh) > self.motion_threshold:
    #            motion_detected = True
    #    self.prev_gray = gray
    #    return motion_detected

    def is_signal_lost(self, frame):
        """
        Prüft im inneren Kernbereich (mittlere 60%), ob ein einfarbiges
        Standbild / Signalverlust (Grau, Blau, Schwarz) anliegt.
        """
        if frame is None or frame.size == 0:
            return True, 0.0

        h, w = frame.shape[:2]
        y1, y2 = int(h * 0.2), int(h * 0.8)
        x1, x2 = int(w * 0.2), int(w * 0.8)
        core = frame[y1:y2, x1:x2]
        if core.size == 0:
            core = frame

        gray = cv2.cvtColor(core, cv2.COLOR_BGR2GRAY)
        _, stddev = cv2.meanStdDev(gray)
        contrast = float(stddev[0][0])

        return (contrast < self.min_contrast_stddev), contrast

    def check_motion(self, frame):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (21, 21), 0)
        motion_detected = False
        if self.prev_gray is not None:
            # ---> NEU: Sicherheits-Check, falls sich die Bildgröße (z.B. durch Resize) ändert! <---
            if self.prev_gray.shape != gray.shape:
                self.prev_gray = gray
                print(f"FEHLER: BILDGRÖßE WURDE GEÄNDERT")
                return False
            diff = cv2.absdiff(self.prev_gray, gray)
            _, thresh = cv2.threshold(diff, self.motion_tolerance, 255, cv2.THRESH_BINARY)
            if cv2.countNonZero(thresh) > self.motion_threshold:
                motion_detected = True
        self.prev_gray = gray
        return motion_detected


class StateManager:
    def __init__(self, config, datei_manager):
        self.config = config
        self.dm = datei_manager
        self.hm = HighscoreManager(self.dm)
        
        use_left = config.getboolean('Kameras', 'nutze_kamera_links')
        use_right = config.getboolean('Kameras', 'nutze_kamera_rechts')
        
        self.state_left = CameraState('left', config) if use_left else None
        self.state_right = CameraState('right', config) if use_right else None
        
        self.match_start_mono = time.monotonic()
        self.current_match_id = self.get_next_match_id()
        self.shots = []
        # ---> NEU: Physische Löcher auf der Scheibe, die nicht mehr zum aktuellen Match gehören
        self.historical_shots = []
        # ---> NEU: Speicher für die Nullpunkte beider Kameras
        self.nullpunkts = {'left': None, 'right': None}
        self.frame_shapes = {'left': None, 'right': None}
        # --- NEU ---
        self.ringwertung_aktiv = config.getboolean('Zielscheibe', 'ringwertung_aktiv', fallback=False)
        self.nachkommastellen = config.getint('Zielscheibe', 'ringwertung_nachkommastellen', fallback=1) # <--- NEU HINZUFÜGEN
        self.kamera_kopplung = self.config.getboolean('Zielscheibe', 'kamera_kopplung', fallback=False)
        
        #self.dm.write_log(f"SYSTEM: 🔄 Neues Match initialisiert (ID: {self.get_formatted_match_id()})")
        self.dm.write_log("\n" + "="*80)
        self.dm.write_log(f"SYSTEM: 🔄 Neues Match initialisiert (ID: {self.get_formatted_match_id()})")
        self.dm.write_log("="*80 + "\n")

    def refresh_settings_from_config(self):
        """ELA: Zieht die neusten Werte aus der config.ini live in den StateManager."""
        self.ringwertung_aktiv = self.config.getboolean('Zielscheibe', 'ringwertung_aktiv', fallback=False)
        self.nachkommastellen = self.config.getint('Zielscheibe', 'ringwertung_nachkommastellen', fallback=1)
        self.kamera_kopplung = self.config.getboolean('Zielscheibe', 'kamera_kopplung', fallback=False)
        if self.state_left:
            self.state_left.refresh_settings_from_config(self.config)
        if self.state_right:
            self.state_right.refresh_settings_from_config(self.config)

    def get_next_match_id(self):
        highest_id = 0
        log_dir = os.path.join("savegames", "logs")
        os.makedirs(log_dir, exist_ok=True) 
        
        for filename in os.listdir(log_dir): 
            if filename.startswith("MATCH") and filename.endswith(".zip"):
                try: 
                    number = int(filename[5:-4])
                    if number > highest_id: highest_id = number
                except ValueError: pass 
        
        if self.hm.data:
            highest_json_id = max([int(eintrag.get("match_id", 0) or 0) for eintrag in self.hm.data])
            if highest_json_id > highest_id: highest_id = highest_json_id
                
        return highest_id + 1

    def get_formatted_match_id(self):
        return f"{self.current_match_id:06d}"

    def set_nullpunkt(self, side, cx, cy):
        """Speichert den exakten weißen Punkt aus der Kalibrierung."""
        self.nullpunkts[side] = (cx, cy)

    #def _get_lens_center(self, side):
    #    """ELA: Berechnet den physikalischen Linsenmittelpunkt inkl. manueller Justierung."""
    #    seite_str = "links" if side == 'left' else "rechts"
    #    crop_sec = "Crop_Links" if side == 'left' else "Crop_Rechts"
    #    cam_w = self.config.getint('Kameras', f'cam_width_{seite_str}', fallback=1280)
    #    cam_h = self.config.getint('Kameras', f'cam_height_{seite_str}', fallback=720)
    #    cut_l = self.config.getint(crop_sec, 'cut_left', fallback=0)
    #    cut_t = self.config.getint(crop_sec, 'cut_top', fallback=0)
    #    offset_x = self.config.getint('Kameras', f'lens_offset_x_{seite_str}', fallback=0)
    #    offset_y = self.config.getint('Kameras', f'lens_offset_y_{seite_str}', fallback=0)
    #    
    #    return Helfer.get_optical_center(cam_w, cam_h, cut_l, cut_t, offset_x, offset_y)

    def set_frame_shape(self, side, shape):
        """Speichert die reale (gecroppte) Bildgröße (h, w) für die Linsenmittelpunkt-Berechnung."""
        if shape is not None and len(shape) >= 2:
            self.frame_shapes[side] = (int(shape[0]), int(shape[1]))

    def _get_lens_center(self, side):
        """ELA: Berechnet den physikalischen Linsenmittelpunkt aus der realen Bildgröße + Crop + Offset."""
        return Helfer.get_optical_center_from_frame(self.config, side, self.frame_shapes.get(side))

    def _get_optics(self, side):
        """ELA: Liefert alle Optik-Parameter einer Seite als Tupel."""
        seite_str = "links" if side == 'left' else "rechts"
        px_x = self.config.getfloat('Kameras', f'px_pro_mm_x_{seite_str}', fallback=5.0)
        px_y = self.config.getfloat('Kameras', f'px_pro_mm_y_{seite_str}', fallback=5.0)
        korrektur = self.config.getfloat('Kameras', f'linsen_verzerrung_{seite_str}', fallback=0.0)
        korr_r4 = self.config.getfloat('Kameras', f'linsen_verzerrung_{seite_str}_r4', fallback=0.0)
        cx_linse, cy_linse = self._get_lens_center(side)

        aktive_scheibe_id = self.config.get('Zielscheibe', 'aktive_scheibe', fallback='Luftpistole_10m')
        targets = self.dm.load_targets()
        config_limit = self.config.getfloat('Kameras', f'linsen_verzerrung_limit_{seite_str}', fallback=0.0)
        r_limit_mm = Helfer.get_r_limit(targets, aktive_scheibe_id, config_limit_mm=config_limit)

        return cx_linse, cy_linse, px_x, px_y, korrektur, korr_r4, r_limit_mm

    def pixel_to_mm(self, side, cx, cy):
        """Rechnet Pixel-Koordinaten einer Kamera live in reale mm relativ zum Nullpunkt um."""
        nullpunkt = self.nullpunkts.get(side)
        if not nullpunkt:
            return None

        cx_linse, cy_linse, px_x, px_y, korr, korr_r4, r_limit = self._get_optics(side)
        true_shot_x, true_shot_y = Helfer.undistort_point_mm(
            cx, cy, cx_linse, cy_linse, px_x, px_y, korr, korr_r4, r_limit
        )
        true_null_x, true_null_y = Helfer.undistort_point_mm(
            nullpunkt[0], nullpunkt[1], cx_linse, cy_linse, px_x, px_y, korr, korr_r4, r_limit
        )
        return true_shot_x - true_null_x, true_shot_y - true_null_y

    def mm_to_pixel(self, side, x_mm, y_mm):
        """Projiziert reale mm (relativ zum Nullpunkt) live in die Pixel der Ziel-Kamera."""
        nullpunkt = self.nullpunkts.get(side)
        if not nullpunkt:
            return None

        cx_linse, cy_linse, px_x, px_y, korr, korr_r4, r_limit = self._get_optics(side)
        true_null_x, true_null_y = Helfer.undistort_point_mm(
            nullpunkt[0], nullpunkt[1], cx_linse, cy_linse, px_x, px_y, korr, korr_r4, r_limit
        )
        return Helfer.distort_point_px(
            true_null_x + x_mm, true_null_y + y_mm,
            cx_linse, cy_linse, px_x, px_y, korr, korr_r4, r_limit=r_limit
        )

    def project_point(self, from_side, cx, cy, to_side):
        """Brücke zwischen zwei Kameras: Pixel (from_side) -> mm -> Pixel (to_side)."""
        if from_side == to_side:
            return float(cx), float(cy)
        pos_mm = self.pixel_to_mm(from_side, cx, cy)
        if pos_mm is None:
            return None
        return self.mm_to_pixel(to_side, pos_mm[0], pos_mm[1])

    def calculate_score(self, side, cx, cy):
        """Berechnet den Ringwert für gegebene Koordinaten (Nutzt nun die zentrale Helper-Mathematik)."""
        score = 0.0
        raw_score = 0.0

        pos_mm = self.pixel_to_mm(side, cx, cy) if self.ringwertung_aktiv else None
        if pos_mm is not None:
            dist_mm = math.hypot(pos_mm[0], pos_mm[1])

            aktive_scheibe_id = self.config.get('Zielscheibe', 'aktive_scheibe', fallback='Luftpistole_10m')
            targets = self.dm.load_targets()

            if aktive_scheibe_id in targets:
                target_data = targets[aktive_scheibe_id]
                d_10 = target_data['ringe_durchmesser_mm']['10']
                d_9 = target_data['ringe_durchmesser_mm']['9']
                
                offizielles_kaliber_mm = float(target_data.get('kaliber_mm', 4.5))
                ring_abstand_radius_mm = (d_9 - d_10) / 2.0
                radius_10_score = (d_10 + offizielles_kaliber_mm) / 2.0
                
                if dist_mm <= radius_10_score:
                    prozent_zur_mitte = (radius_10_score - dist_mm) / radius_10_score
                    raw_score = 10.0 + (prozent_zur_mitte * 0.999)
                else:
                    raw_score = 10.0 + ((radius_10_score - dist_mm) / ring_abstand_radius_mm)
                
                decimals = self.nachkommastellen
                faktor = 10 ** decimals
                score = math.floor(raw_score * faktor) / faktor
                max_score = 11.0 - (1.0 / faktor)
                
                if score > max_score: score = max_score
                if score < 1.0: score = 0.0
                
        return score, raw_score

    def add_shot(self, side, cx, cy, cv_data=None):
        """Speichert einen neuen Schuss und berechnet die Ring-Zehntelwertung!"""
        score, raw_score = self.calculate_score(side, cx, cy)
        
        shot_data = {
            'side': side,
            'pos': (cx, cy),
            'score': score,
            'raw_score': raw_score,
            'timestamp': time.time(),
            't_mono': time.monotonic() - getattr(self, 'match_start_mono', time.monotonic()), 
            'is_new': True
        }
        
        # ELA: Wir hängen alle Computer-Vision-Metadaten (Fläche, Methode, Vektoren) 
        # dynamisch und allgemein an den Schuss an, ohne sie einzeln benennen zu müssen!
        if cv_data:
            # Benennt 'score' aus CV um, um Kollisionen mit dem Ring-Score zu vermeiden
            if 'score' in cv_data:
                cv_data['cv_score'] = cv_data.pop('score')
            shot_data.update(cv_data)
            
        self.shots.append(shot_data)
        return shot_data

    def get_shots_for_side(self, side):
        return [s for s in self.shots if s['side'] == side]

    def get_historical_shots_for_side(self, side):
        return [s for s in getattr(self, 'historical_shots', []) if s['side'] == side]

    def reset_match(self, side, frame_l=None, frame_r=None):
        """ELA: Setzt das Match zurück und prüft (bei manuellem Reset) die Zielscheiben."""
        # 1. Alte Schüsse und Masken löschen
        if side == 'all':
            self.shots = []
            if self.state_left: self.state_left.cumulative_mask = None
            if self.state_right: self.state_right.cumulative_mask = None
            
            # ---> KORREKTUR: HIER WERDEN DIE NULLPUNKTE NICHT GELÖSCHT! <---
            # Beim "Match Speichern" bleibt die physikalische Scheibe im System. 
            # Die Engine rechnet nahtlos als "Fortsetzung" auf denselben Koordinaten weiter.
            
        else:
            self.shots = [s for s in self.shots if s['side'] != side]
            # ---> NEU: Hardware-Reset löscht natürlich auch die alte Historie dieser Kamera!
            self.historical_shots = [s for s in getattr(self, 'historical_shots', []) if s['side'] != side]
            
            state = self.state_left if side == 'left' else self.state_right
            if state: state.cumulative_mask = None
            
            # ---> HIER BLEIBT ES: Manueller Hardware-Reset einer bestimmten Kamera! <---
            self.nullpunkts[side] = None
            
        # 2. Match-ID hochzählen, wenn alles leer ist
        if not self.shots:
            self.current_match_id = self.get_next_match_id()
            self.match_start_mono = time.monotonic()
            self.dm.write_log("\n" + "="*80)
            self.dm.write_log(f"SYSTEM: 🔄 Komplett neues Match gestartet (ID: {self.get_formatted_match_id()})")
            self.dm.write_log("="*80 + "\n")

        # =====================================================================
        # ---> NEU: Das intelligente Auto-Park-System (NUR BEI HARD-RESET) <---
        # =====================================================================
        # Wir prüfen den Hardware-Status NUR, wenn auch Bilder übergeben wurden 
        # (Klick auf den Reset-Button). Beim normalen Speichern bleibt die 
        # Kamera scharfgeschaltet, damit "Fortsetzung" perfekt funktioniert!
        if frame_l is not None or frame_r is not None:
            sides_to_check = ['left', 'right'] if side == 'all' else [side]
            
            for s in sides_to_check:
                state = self.state_left if s == 'left' else self.state_right
                frame = frame_l if s == 'left' else frame_r
                
                if state and frame is not None:
                    state.is_fortsetzung = False
                    
                    # Echter Hardware-Check: Sehen wir die Wand oder die Scheibe?
                    bg_visible, bg_percent = state.is_background_visible(frame)
                    
                    if bg_visible:
                        # Scheibe ist geparkt (weg) -> Kamera geht in den Lauer-Modus
                        state.is_initialized = False
                        state.target_present = False
                        self.dm.write_log(f"SYSTEM: ⏸️ {s.upper()} ist geparkt (Wand sichtbar: {bg_percent:.1f}%). Warte auf Zielscheibe...")
                    else:
                        # Scheibe ist direkt da -> Wir tun so, als ob sie gerade eingefahren wäre
                        state.is_initialized = False
                        state.target_present = False
                        
                        # ---> DER FIX: Erzwungene Stabilisierungsphase nach manuellem Reset!
                        state.still_counter = 0 
                        state.prev_gray = None # Zwingt check_motion zu einem sauberen Neustart
                        
                        self.dm.write_log(f"SYSTEM: ▶️ {s.upper()} ist bereit. Warte auf Stabilisierung für neue Kalibrierung.")

    def save_current_match(self, player_name_l="Schütze 1", player_name_r="Schütze 2", sn_l="", sn_r="", kommentar=""):
        """Erstellt die Match-JSON, packt sie ins ZIP und setzt das Match zurück."""
        if not self.shots:
            self.dm.write_log("SYSTEM: Speichern abgebrochen - Keine Treffer vorhanden.")
            return False

        # 1. Daten für das Match generieren
        match_data = self.get_match_data(player_name_l, player_name_r, sn_l, sn_r, kommentar)

        os.makedirs(os.path.join("savegames", "logs"), exist_ok=True)
        zip_filepath = os.path.join("savegames", "logs", f"MATCH{self.get_formatted_match_id()}.zip")
        
        # 2. ZUERST das ZIP-Paket physisch erstellen
        self.dm.export_match_package(
            filepath=zip_filepath, 
            match_data=match_data,
            source_folder=self.dm.DEBUG_FOLDER,
            apply_diet_filter=False
        )

        # 3. DANACH Prüfsumme der fertigen ZIP berechnen und für highscore.json ergänzen

        if os.path.exists(zip_filepath):
            with open(zip_filepath, "rb") as f:
                match_data["metadata"]["zip_sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
        else:
            match_data["metadata"]["zip_sha256"] = None

        # 4. In highscore.json speichern
        self.hm.save_highscore(match_data["metadata"])
        
        ringe_str = match_data["metadata"]["gesamt_ringe_anzeige"]
        self.dm.write_log(f"SYSTEM: 🏆 Match {self.get_formatted_match_id()} gespeichert (Ringe: {ringe_str})!")
        
        # ---> ELA FIX: Physische Treffer für Verschiebungskorrektur und Anti-Doppelzählung archivieren!
        self.historical_shots.extend(self.shots)
        
        self.reset_match('all')
        return True
        
    def get_match_data(self, player_name_l="Schütze 1", player_name_r="Schütze 2", sn_l="", sn_r="", kommentar=""):
        """Zentrale ELA-Funktion: Generiert das komplette JSON-Datenpaket für ein Match."""
        cam_l = self.config.getboolean('Kameras', 'nutze_kamera_links')
        cam_r = self.config.getboolean('Kameras', 'nutze_kamera_rechts')
        
        # ---> NEU: Dynamische Formatierung holen <---
        decimals = self.config.getint('Zielscheibe', 'ringwertung_nachkommastellen', fallback=1)
        
        coupled = bool(self.kamera_kopplung and cam_l and cam_r)

        if coupled:
            cam_str = "Gekoppelt (L+R)"
        elif cam_l and cam_r:
            cam_str = "Links & Rechts"
        elif cam_l:
            cam_str = "Nur Links"
        elif cam_r:
            cam_str = "Nur Rechts"
        else:
            cam_str = "Keine"

        shots_l = self.get_shots_for_side('left')
        shots_r = self.get_shots_for_side('right')

        gesamt_l = round(sum(s.get('score', 0.0) for s in shots_l), decimals)
        gesamt_r = round(sum(s.get('score', 0.0) for s in shots_r), decimals)
        gesamt_all = round(gesamt_l + gesamt_r, decimals)

        if coupled:
            spieler_str = player_name_l
            sn_anzeige = sn_l
            ringe_str = f"{gesamt_all:.{decimals}f}"
            schuesse_str = str(len(self.shots))
        elif cam_l and cam_r and player_name_l != player_name_r:
            spieler_str = f"{player_name_l} / {player_name_r}"
            sn_anzeige = f"{sn_l} / {sn_r}" if sn_l or sn_r else ""
            ringe_str = f"{gesamt_l:.{decimals}f} / {gesamt_r:.{decimals}f}"
            schuesse_str = f"{len(shots_l)} / {len(shots_r)}"
        else:
            spieler_str = player_name_l if cam_l else player_name_r
            sn_anzeige = sn_l if cam_l else sn_r
            if cam_l and cam_r:
                ringe_str = f"{gesamt_l:.{decimals}f} / {gesamt_r:.{decimals}f}"
                schuesse_str = f"{len(shots_l)} / {len(shots_r)}"
            elif cam_l:
                ringe_str = f"{gesamt_l:.{decimals}f}"
                schuesse_str = str(len(shots_l))
            else:
                ringe_str = f"{gesamt_r:.{decimals}f}"
                schuesse_str = str(len(shots_r))

        center_l_raw = self.nullpunkts.get('left')
        center_r_raw = self.nullpunkts.get('right')

        dauer_sekunden = time.monotonic() - getattr(self, 'match_start_mono', time.monotonic())
        start_zeit_timestamp = time.time() - dauer_sekunden
        start_zeit_str = datetime.fromtimestamp(start_zeit_timestamp).strftime("%d.%m.%y %H:%M:%S")

        try:
            usage = shutil.disk_usage(os.getcwd())
            free_space_gb = round(usage.free / (1024 ** 3), 2)
        except Exception:
            free_space_gb = -1.0 

        metadata = {
            "spieler": spieler_str,
            "spieler_links": player_name_l,
            "spieler_rechts": player_name_r,
            "startnummer_anzeige": sn_anzeige,
            "startnummer_links": sn_l,
            "startnummer_rechts": sn_r,
            "kommentar": kommentar,  
            "programm_name": "TargetVision",
            "kameras": cam_str,
            "kamera_kopplung": coupled,
            "treffer_links": int(len(shots_l)),
            "treffer_rechts": int(len(shots_r)),
            "gesamtpunkte": int(len(self.shots)),
            "gesamtpunkte_anzeige": schuesse_str, 
            "gesamt_ringe_anzeige": ringe_str,    
            "gesamt_ringe": float(gesamt_l + gesamt_r),  
            "erkennungs_methode": str(self.config.get('Erkennung', 'erkennungs_methode')),
            "match_id": int(self.current_match_id),
            "version": str(self.dm.get_current_version()),
            "festplattenspeicher_gb": free_space_gb,
            "start_zeit": start_zeit_str,
            "timestamp": datetime.now().strftime("%d.%m.%y %H:%M:%S"),
            "center_l": [round(float(center_l_raw[0]), 4), round(float(center_l_raw[1]), 4)] if (cam_l and center_l_raw) else None,
            "center_r": [round(float(center_r_raw[0]), 4), round(float(center_r_raw[1]), 4)] if (cam_r and center_r_raw) else None,
            "fortsetzung_links": bool(self.state_left.is_fortsetzung) if (cam_l and self.state_left) else False,
            "fortsetzung_rechts": bool(self.state_right.is_fortsetzung) if (cam_r and self.state_right) else False
        }

        timeline = []
        
        # ---> DER FIX: Wir werfen aktuelle UND historische Treffer in denselben Topf! <---
        # Wir müssen sie nur mit einem Flag versehen, damit wir später wissen, wer wer ist.
        all_shots_to_export = []
        
        # 1. Die echten, aktuellen Schüsse (gehören zur Wertung)
        for s in self.shots:
            s_copy = dict(s) # Flache Kopie, um das Original nicht zu verändern
            s_copy['is_historical'] = False
            all_shots_to_export.append(s_copy)
            
        # 2. Die historischen Schüsse (nur noch Ankerpunkte für die Engine)
        if hasattr(self, 'historical_shots'):
            for s in self.historical_shots:
                s_copy = dict(s)
                s_copy['is_historical'] = True
                all_shots_to_export.append(s_copy)

        for s in all_shots_to_export:
            timeline.append({
                "t": round(float(s.get('t_mono', 0.0)), 3),
                "s": "l" if s['side'] == 'left' else "r",
                "x": round(float(s['pos'][0]), 4),
                "y": round(float(s['pos'][1]), 4),
                "a": round(float(s['area']), 1),
                "score": round(float(s.get('score', 0.0)), decimals),
                "cv_score": round(float(s.get('cv_score', 0.0)), 1),
                "winner_method": str(s.get('winner_method', 'Unbekannt')),
                "shift_x": int(s.get('shift_x', 0)),
                "shift_y": int(s.get('shift_y', 0)),
                "edited": bool(s.get('is_edited', False)),
                "is_historical": bool(s.get('is_historical', False)) # <--- Unser Marker für die Zeitmaschine!
            })

        return {"metadata": metadata, "timeline": timeline}

    def load_match_state(self, match_data):
        """ELA: Überschreibt den aktuellen Live-Status mit Daten aus einer JSON."""
        self.shots = []
        # ---> WICHTIG: Die Historie vor dem Laden immer leer fegen! <---
        self.historical_shots = [] 
        
        meta = match_data.get('metadata', {})
        self.current_match_id = meta.get('match_id', self.current_match_id)
        
        # Nullpunkte wiederherstellen
        cl = meta.get('center_l')
        cr = meta.get('center_r')
        if cl: self.nullpunkts['left'] = tuple(cl)
        if cr: self.nullpunkts['right'] = tuple(cr)
        
        # Timeline wiederherstellen
        for h in match_data.get('timeline', []):
            side_str = 'left' if h['s'] == 'l' else 'right'
            bp = h.get('base_pos', [h['x'], h['y']])
            ep = h.get('end_pos', [h['x'], h['y']])
            
            shot_dict = {
                'side': side_str,
                'pos': (h['x'], h['y']),
                'base_pos': (bp[0], bp[1]),
                'end_pos': (ep[0], ep[1]),          
                'area': h.get('a', 0.0),
                'score': h.get('score', 0.0),
                'cv_score': h.get('cv_score', 0.0),
                't_mono': h.get('t', 0.0),
                'timestamp': time.time(),
                'is_new': False,
                'is_edited': h.get('edited', False),
                # Die Metadaten für die Verschiebungskorrektur wieder mitnehmen
                'shift_x': h.get('shift_x', 0),
                'shift_y': h.get('shift_y', 0)
            }
            
            # ---> DER SORTIER-HUT <---
            # Gehört der Schuss zur aktuellen Wertung oder ist er nur noch ein alter Anker?
            if h.get('is_historical', False):
                self.historical_shots.append(shot_dict)
            else:
                self.shots.append(shot_dict)
                
        self.dm.write_log(f"SYSTEM: 🔄 Status aus Handover wiederhergestellt (Aktuell: {len(self.shots)} | Historie: {len(self.historical_shots)} Treffer).")

    def update_shot(self, shot_ref, new_x, new_y, new_score):
        """Aktualisiert die Koordinaten und den Score eines existierenden Schusses."""
        if shot_ref in self.shots:
            old_x, old_y = shot_ref['pos']
            old_score = shot_ref.get('score', 0.0)
            decimals = self.nachkommastellen  # <--- NEU
            
            # Wir prüfen nun beim Score auf die konfigurierten Nachkommastellen!
            if (round(float(old_x), 1) != round(new_x, 1) or 
                round(float(old_y), 1) != round(new_y, 1) or 
                round(float(old_score), decimals) != round(new_score, decimals)): # <--- HIER ANGEPASST
                
                shot_ref['pos'] = (new_x, new_y)
                shot_ref['score'] = new_score
                shot_ref['is_edited'] = True
                
                shot_idx = self.shots.index(shot_ref) + 1
                side_str = shot_ref.get('side', '?').upper()
                self.dm.write_log(
                    f"SYSTEM: ✏️ Treffer #{shot_idx} ({side_str}) manuell bearbeitet: "
                    f"Pos ({float(old_x):.1f}, {float(old_y):.1f}) -> ({new_x:.1f}, {new_y:.1f}) | "
                    f"Ringe {float(old_score):.{decimals}f} -> {new_score:.{decimals}f}"
                )

    def remove_shots(self, shots_to_remove):
        """Löscht eine Liste von Schüssen sicher aus dem State."""
        count = 0
        for s in shots_to_remove:
            if s in self.shots:
                self.shots.remove(s)
                count += 1
        if count > 0:
            self.dm.write_log(f"SYSTEM: {count} Treffer manuell gelöscht.")    