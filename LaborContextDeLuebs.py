import cv2
import numpy as np
import copy
import os
import io
import json
import shutil
from datetime import datetime
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
import time
import tkinter as tk
from tkinter import filedialog, ttk, messagebox

from DetectionDeLuebs import TargetDetector
from StateManagerDeLuebs import StateManager
from HelperDeLuebs import OpticsProfile

# =========================================================================
# ---> NEU HIER: Der Dummy-Manager ist ins Model umgezogen! <---
# =========================================================================
class DummyDateiManager:
    def __init__(self, app):
        self.app = app
        self.debug_images = {}
        self.export_folder = "labor_export"
        
    def get_current_version(self):
        return self.app.dm.get_current_version()
        
    def save_debug_image(self, name, image):
        self.debug_images[name] = image.copy()
        if self.app.export_images_var.get():
            import os
            import cv2
            if not os.path.exists(self.export_folder):
                os.makedirs(self.export_folder)
            path = os.path.join(self.export_folder, f"{name}.png")
            cv2.imwrite(path, image, [cv2.IMWRITE_PNG_COMPRESSION, 3])
            return True
        return False
            
    def load_targets(self):
        if getattr(self.app, 'package_data', None) and self.app.package_data.get('targets'):
            return self.app.package_data['targets']
        return self.app.dm.load_targets()
        
    def write_log(self, msg):
        pass


@dataclass
class FrameContext:
    frame_number: int
    shots: List[Dict[str, Any]]
    orig_img: np.ndarray
    ref_img: np.ndarray
    live_img: np.ndarray
    clean_live_img: np.ndarray
    history_mask: np.ndarray
    diff_image: np.ndarray
    diff_gesamt_image: np.ndarray
    masks_snapshot: Dict[str, Optional[np.ndarray]] = field(default_factory=dict)
    
    ##Nur Dummy Fallback-Werte:
    ## ---> NEU: Optische Parameter für den Renderer <---
    #px_x: float = 5.0
    #px_y: float = 5.0
    #korrektur: float = 0.0
    #korr_r4: float = 0.0
    #lens_cx: float = 640.0
    #lens_cy: float = 360.0
    #r_limit_mm: float = 25.0
    #kaliber_mm: float = 4.5
    
    optics: OpticsProfile = field(default_factory=OpticsProfile)
    
    # ---> NEU: Der Nullpunkt für diesen Frame <---
    nullpunkt: Optional[tuple] = None
    
    abrisskante: Optional[np.ndarray] = None
    raw_diff: Optional[np.ndarray] = None
    thresh_raw: Optional[np.ndarray] = None

    color_dist: Optional[np.ndarray] = None
    color_multiplier: Optional[np.ndarray] = None
    shift_vector: tuple = (0, 0)
    log_text: str = ""
    is_cached_run: bool = False

    def get_safe_history_mask(self):
        if self.history_mask is not None:
            return self.history_mask.copy()
        return np.zeros(self.orig_img.shape[:2], dtype=np.uint8)

class LaborContext:
    def __init__(self, config, datei_manager):
        self.config = config
        self.dm = datei_manager
        #self.frame_cache: Dict[str, Dict[int, FrameContext]] = {'left': {}, 'right': {}}
        self.frame_cache: Dict[str, Dict[int, FrameContext]] = {'left': {}, 'right': {}, 'coupled': {}}
        self.current_side: str = 'left'
        self.current_frame_idx: int = 0
        self.orig_files: List[str] = []
        self.original_match_data: Optional[Dict] = None

    def reset(self):
        #self.frame_cache = {'left': {}, 'right': {}}
        self.frame_cache: Dict[str, Dict[int, FrameContext]] = {'left': {}, 'right': {}, 'coupled': {}}

    def _inject_historical_data(self, d_sm, match_data):
        """ELA: Füttert einen frischen StateManager mit Nullpunkten UND historischen Schüssen aus dem ZIP."""
        if not match_data: return
        
        # 1. Nullpunkte setzen
        meta = match_data.get('metadata', {})
        for s in ['left', 'right']:
            c_key = 'center_l' if s == 'left' else 'center_r'
            if meta.get(c_key):
                d_sm.set_nullpunkt(s, meta[c_key][0], meta[c_key][1])
                
        # 2. Historische Schüsse (Zeitkapsel-Anker) rekonstruieren
        d_sm.historical_shots = []
        for h in match_data.get('timeline', []):
            if h.get('is_historical', False):
                s_str = 'left' if h['s'] == 'l' else 'right'
                bp = h.get('base_pos', [h['x'], h['y']])
                ep = h.get('end_pos', [h['x'], h['y']])
                d_sm.historical_shots.append({
                    'side': s_str,
                    'pos': (h['x'], h['y']),
                    'base_pos': (bp[0], bp[1]),
                    'end_pos': (ep[0], ep[1]),
                    'area': h.get('a', 0.0),
                    'score': h.get('score', 0.0),
                    'cv_score': h.get('cv_score', 0.0),
                    'shift_x': h.get('shift_x', 0),
                    'shift_y': h.get('shift_y', 0),
                    'is_historical': True
                })
    
    def get_current_context(self) -> Optional[FrameContext]:
        return self.frame_cache.get(self.current_side, {}).get(self.current_frame_idx)
        
    def _safe_copy(self, img_obj):
        return img_obj.copy() if img_obj is not None else None
        
    def _build_reference_context(self, app, side, all_files, get_img_func, d_dm, d_sm, detector):
        """Erstellt ein dediziertes Seiden-Muster-Paket ausschließlich für Bild 0 (die rohe Pappe)."""
        ref_name = next((f for f in all_files if f"referenz_{side}" in f), None)
        if not ref_name:
            return None
            
        ref_img = get_img_func(ref_name)
        h, w = ref_img.shape[:2]
        
        # 1. Hole die Maske aus der Datei, falls vorhanden (Fortsetzung eines Matches)
        mask_name = next((f for f in all_files if f"cumulative_startmask_{side}" in f), None)
        mask_img = get_img_func(mask_name) if mask_name else np.zeros((h, w), dtype=np.uint8)
        if len(mask_img.shape) == 3: 
            mask_img = cv2.cvtColor(mask_img, cv2.COLOR_BGR2GRAY)
            
        # 2. Hole das rohe Originalbild (mit echten Einschusslöchern)
        cum_orig_name = next((f for f in all_files if f"cumulative_orig_{side}" in f), None)
        cum_orig_img = get_img_func(cum_orig_name) if cum_orig_name else ref_img.copy()
        
        # 3. Den offiziellen historischen Nullpunkt auslesen (aus StateManager)
        temp_state_ref = d_sm.state_left if side == 'left' else d_sm.state_right
        #np_ref = temp_state_ref.nullpunkt_px if temp_state_ref and hasattr(temp_state_ref, 'nullpunkt_px') else None
        np_ref = d_sm.nullpunkts.get(side)
        
        #print(f"🛑 DEBUG CONTEXT [Bild 0]: Hole Nullpunkt aus StateManager -> {np_ref}") # <--- NEU
        
        # 4. Optische Parameter des Detectors auslesen
        #lc = detector.lens_cache.get(side, {})
        
        # 4. Optische Parameter des Detectors auslesen
        opt = detector.optics.get(side, OpticsProfile())

        # ---> DER FIX: Wir trennen die Ansichten für Frame 0! <---
        # orig_img = Was im Labor auf der rechten Seite (Modus 5) gezeigt wird (mit alten Löchern)
        # live_img = Was in der Übersicht links gezeigt wird (die saubere Referenz)
        
        sicht_mit_loechern = cum_orig_img.copy() if cum_orig_img is not None else ref_img.copy()

        return FrameContext(
            frame_number=0,
            shots=[],
            orig_img=sicht_mit_loechern.copy(),  # <--- Geht nach Rechts in Modus 5
            ref_img=ref_img.copy(),
            live_img=ref_img.copy(),             # <--- Geht nach Links in die Übersicht
            clean_live_img=sicht_mit_loechern.copy(),
            history_mask=np.zeros((h, w), dtype=np.uint8),
            diff_image=np.zeros_like(ref_img),
            diff_gesamt_image=mask_img.copy() if mask_img is not None else np.zeros((h, w), dtype=np.uint8),
            abrisskante=None,
            
            # ---> OPTISCHE DATEN FÜR BILD 0 INS PAKET LEGEN <---
            #px_x=lc.get('px_x', 5.0),
            #px_y=lc.get('px_y', 5.0),
            #korrektur=lc.get('korr', 0.0),
            #korr_r4=lc.get('korr_r4', 0.0),
            #lens_cx=lc.get('lens_cx', 640.0),
            #lens_cy=lc.get('lens_cy', 360.0),
            #r_limit_mm=lc.get('r_limit_mm', 25.0),
            #kaliber_mm=detector.caliber_durchmesser,
            
            optics=opt,
            
            nullpunkt=np_ref,
            
            shift_vector=(0, 0),
            log_text=app.log_text.get("1.0", tk.END),
            is_cached_run=True,
            
            raw_diff=np.zeros((h, w), dtype=np.uint8),
            thresh_raw=np.zeros((h, w), dtype=np.uint8)
        )

    def process_frames(self, app, target_idx, side, side_origs, all_files, get_img_func):
        """
        Der Motor des Labors! Kapselt die gesamte Bildverarbeitung.
        - Nimmt rohe Bildpfade und Settings entgegen.
        - Baut sich eine lautlose Dummy-Umgebung (d_dm), um die Festplatte zu schonen.
        - Zieht die Bilder durch die Detection-Engine.
        - Liefert am Ende ein hermetisch abgeriegeltes FrameContext-Paket (das Seiden-Muster).
        """
        d_dm = DummyDateiManager(app)
        d_sm = StateManager(self.config, d_dm)
        detector = TargetDetector(self.config, d_dm, d_sm, app.print_log)

        coupled = self.config.getboolean('Zielscheibe', 'kamera_kopplung', fallback=False)
        active_sides = ['left', 'right'] if coupled else [side]
        cache_bucket = self.frame_cache['coupled' if coupled else side]

        # 1. Referenzen für alle aktiven Seiten laden
        ref_imgs = {}
        for s in active_sides:
            r_name = next((f for f in all_files if f"referenz_{s}" in f), None)
            if r_name:
                ref_imgs[s] = get_img_func(r_name)
                detector.set_reference_image(ref_imgs[s], s)

        active_state = d_sm.state_left if side == 'left' else d_sm.state_right
        if side not in ref_imgs or active_state is None:
            return None

        # 2. Historische Daten & Nullpunkte aus dem Match injizieren
        if self.original_match_data:
            self._inject_historical_data(d_sm, self.original_match_data)
            for s in active_sides:
                np_s = d_sm.nullpunkts.get(s)
                if np_s and (np_s[0] or np_s[1]):
                    app.print_log("SYSTEM", f"🎯 Aktiver Nullpunkt {s.upper()} (aus Match-Daten): X:{np_s[0]:.2f} Y:{np_s[1]:.2f}")

        # ==========================================================
        # ---> SONDERFALL: INDEX 0 (REFERENZBILD) <---
        # ==========================================================
        if target_idx == -1:
            modus_txt = " (Gekoppelt)" if coupled else ""
            app.print_log("SYSTEM", f"Zeige initialen Zustand für Kamera {side.upper()}{modus_txt}.\n")
            return self._build_reference_context(app, side, all_files, get_img_func, d_dm, d_sm, detector)

        # ==========================================================
        # ---> NORMALE BILDER (INDEX > 0) <---
        # ==========================================================
        # 3. Startmasken (Fortsetzung) für alle aktiven Seiten laden
        for s in active_sides:
            sm_name = next((f for f in all_files if f"cumulative_startmask_{s}" in f), None)
            state_s = d_sm.state_left if s == 'left' else d_sm.state_right
            if sm_name and state_s is not None:
                state_s.cumulative_mask = cv2.cvtColor(get_img_func(sm_name), cv2.COLOR_BGR2GRAY)
                app.print_log(None, f"[SYSTEM] Fortsetzung erkannt! Start-Maske für {s} geladen.")

        # 4. Zeitleiste & Ziel-Index bestimmen (einzeln vs. global chronologisch)
        if coupled:
            target_file = side_origs[target_idx]
            if target_file not in app.orig_files:
                return None
            timeline_files = app.orig_files
            run_target_idx = timeline_files.index(target_file)
        else:
            timeline_files = side_origs
            run_target_idx = target_idx

        # Pro-Seite Frame-Nummer & Vorgänger-Index vorab zuordnen (deterministisch auch nach Cache-Sprüngen)
        side_counts = {'left': 0, 'right': 0}
        last_side_idx = {'left': -1, 'right': -1}
        timeline_meta = []
        for idx, fname in enumerate(timeline_files):
            f_side = ('left' if 'left' in fname else 'right') if coupled else side
            side_counts[f_side] += 1
            timeline_meta.append((fname, f_side, side_counts[f_side], last_side_idx[f_side]))
            last_side_idx[f_side] = idx

        # =========================================================================
        # ---> DIE ZEITMASCHINE (LAZY CACHE SEARCH) <---
        # Wir suchen rückwärts nach dem nächsten bekannten Bild im Cache.
        # Finden wir Bild 45 (und wollen zu 50), sparen wir uns die Berechnung der 
        # Bilder 1 bis 44 und setzen die Engine nahtlos bei Bild 46 fort.
        # HINWEIS: Wenn der Detail-Export an ist, stoppen wir absichtlich ein Bild früher 
        # (target_idx - 1), um das Zielbild zwingend FRISCH mit allen Subpixeln zu rendern!
        # =========================================================================  
        # 5. Zeitmaschine (Lazy-Cache-Suche)
        detail_export = self.config.getboolean('Erkennung', 'detail_export_aktiv', fallback=False)
        start_search_idx = run_target_idx - 1 if detail_export else run_target_idx

        best_cached_idx = -1
        for i in range(start_search_idx, -1, -1):
            if i in cache_bucket:
                best_cached_idx = i
                break

        start_idx = 0
        if best_cached_idx >= 0:
            cached_ctx = cache_bucket[best_cached_idx]
            d_sm.shots = copy.deepcopy(cached_ctx.shots)
            for s in d_sm.shots:
                s.pop('projected_pos', None)
                s.pop('is_new_projected', None)

            for s in active_sides:
                state_s = d_sm.state_left if s == 'left' else d_sm.state_right
                if state_s is not None and s in cached_ctx.masks_snapshot:
                    state_s.cumulative_mask = self._safe_copy(cached_ctx.masks_snapshot[s])

            start_idx = best_cached_idx + 1
            if start_idx <= run_target_idx:
                app.print_log("SYSTEM", f"⚡ Lazy-Cache: Überspringe die ersten {start_idx} Bilder, setze Zeitreise bei Bild #{start_idx + 1} fort...")

        frames_zu_rechnen = (run_target_idx + 1) - start_idx
        if frames_zu_rechnen >= 10:
            app.update_frame_title(f"⏳ [Zeitreise] Berechne größere Distanz ({frames_zu_rechnen} Frames)... Bitte warten.")
        app.root.update()

        # 6. Gemeinsame Replay-Schleife
        for i in range(start_idx, run_target_idx + 1):
            fname, f_side, f_num, prev_same_side_idx = timeline_meta[i]
            temp_state = d_sm.state_left if f_side == 'left' else d_sm.state_right
            if f_side not in ref_imgs or temp_state is None:
                continue

            is_target = (i == run_target_idx)
            img = get_img_func(fname)
            ref_img = ref_imgs[f_side]

            d_dm.debug_images.pop(f"diff_letzter_treffer_{f_side}", None)
            d_dm.debug_images.pop(f"diff_letzte_verworfene_auswertung_{f_side}", None)
            #d_dm.debug_images.pop(f"letzte_abrisskante_{f_side}", None)

            # =========================================================================
            # ---> DER ZEITMASCHINEN-FIX (DAS MASKEN-PARADOXON) <---
            # Die 'history_mask' (das Bild VOR dem neuen Schuss) muss ZWINGEND hier oben
            # kopiert werden, BEVOR detect_new_shot() aufgerufen wird! 
            # Macht man das danach, ist das neue Loch schon in der Maske, und der Renderer 
            # würde den gerade gemachten Schuss in Ansicht 4 aus Versehen wegradieren.
            # =========================================================================

            history_mask = (
                temp_state.cumulative_mask.copy()
                if temp_state.cumulative_mask is not None
                else np.zeros(img.shape[:2], dtype=np.uint8)
            )

            if is_target:
                app.print_log(None, "\n" + "▼" * 70)
                tag = f"[GEKOPPELT] ({f_side.upper()} #{f_num})" if coupled else f"({f_num})"
                app.print_log(None, f"███  START DER LIVE-ANALYSE FÜR BILD-AUFNAHME {tag}  ███")
                app.print_log(None, "▼" * 70)
                detector.detail_export_aktiv = detail_export
            else:
                prefix = f"[GEKOPPELT] {f_side.upper()} #{f_num} ({os.path.basename(fname)})" if coupled else f"BILD #{f_num}"
                app.print_log(None, f"\n--- {prefix} ".ljust(65, "-"))
                detector.detail_export_aktiv = False

            shots_before = len(d_sm.shots)
            detector.detect_new_shot(img, f_side)
            shots_after = len(d_sm.shots)

            for j in range(shots_before, shots_after):
                d_sm.shots[j]['labor_frame_num'] = f_num
                d_sm.shots[j]['labor_global_idx'] = i

            dx, dy = detector.last_shift.get(f_side, (0, 0))
            live_img = detector._shift_image_exact(img, dx, dy) if (dx != 0 or dy != 0) else img.copy()
            clean_live_img = live_img.copy()

            # =========================================================================
            # ---> DIE RAM-DIÄT (SMART CACHING) <---
            # Subpixel-Daten (für den Battle-Royale Röntgenblick) fressen extrem viel Arbeitsspeicher.
            # Bei Frames, über die wir beim Fast-Forward nur unsichtbar drüberspulen (i != target_idx), 
            # schneiden wir diesen Daten-Ballast rigoros ab.
            # NUR das aktuell sichtbare Ziel-Bild behält seine VIP-Detaildaten.
            # =========================================================================   
            # RAM-Diät + ggf. Projektion fremder Treffer für diesen Frame
            cache_shots = copy.deepcopy(d_sm.shots)
            if not is_target:
                for s in cache_shots:
                    s.pop('score_export_details', None)
            if coupled:
                for s in cache_shots:
                    if s.get('side') != f_side:
                        proj = d_sm.project_point(s['side'], s['pos'][0], s['pos'][1], f_side)
                        if proj is not None:
                            s['projected_pos'] = proj
                            s['is_new_projected'] = (s.get('labor_global_idx', -1) > prev_same_side_idx)

            raw_diff = thresh_raw = color_dist = color_multiplier = None
            
            # =========================================================================
            # ---> LAZY EVALUATION (MODUS 4 / RAW-DIFF) <---
            # Wir nutzen die offizielle Engine-Methode (keine Redundanz!), fordern aber 
            # mit return_details=True die internen Matrizen (raw_diff, color) an!
            # =========================================================================
            if is_target and len(ref_img.shape) == 3:
                thresh_raw, raw_diff, color_dist, color_multiplier = detector.get_diff_details(
                    img, f_side, known_shift=(dx, dy)
                )

            masks_snap = {}
            for s in active_sides:
                state_s = d_sm.state_left if s == 'left' else d_sm.state_right
                if state_s is not None:
                    masks_snap[s] = self._safe_copy(state_s.cumulative_mask)

            #lc = detector.lens_cache.get(f_side, {})
            opt = detector.optics.get(f_side, OpticsProfile())
            cache_bucket[i] = FrameContext(
                frame_number=f_num - 1,
                shots=cache_shots,
                orig_img=img.copy(),
                ref_img=ref_img.copy(),
                live_img=live_img,
                clean_live_img=clean_live_img,
                history_mask=self._safe_copy(history_mask),
                diff_image=self._safe_copy(d_dm.debug_images.get(f"diff_letzter_treffer_{f_side}")),
                diff_gesamt_image=self._safe_copy(temp_state.cumulative_mask),
                masks_snapshot=masks_snap,
                #px_x=lc.get('px_x', 5.0),
                #px_y=lc.get('px_y', 5.0),
                #korrektur=lc.get('korr', 0.0),
                #korr_r4=lc.get('korr_r4', 0.0),
                #lens_cx=lc.get('lens_cx', 640.0),
                #lens_cy=lc.get('lens_cy', 360.0),
                #r_limit_mm=lc.get('r_limit_mm', 25.0),
                #kaliber_mm=detector.caliber_durchmesser,
                
                optics=opt,
                
                nullpunkt=d_sm.nullpunkts.get(f_side),
                #abrisskante=self._safe_copy(d_dm.debug_images.get(f"letzte_abrisskante_{f_side}")),
                abrisskante=self._safe_copy(detector.last_abrisskante.get(f_side)),
                raw_diff=self._safe_copy(raw_diff),
                thresh_raw=self._safe_copy(thresh_raw),
                color_dist=self._safe_copy(color_dist),
                color_multiplier=self._safe_copy(color_multiplier),
                shift_vector=(dx, dy),
                log_text=app.log_text.get("1.0", tk.END),
                is_cached_run=False
            )

        # =========================================================================
        # ---> DER FALLBACK REPARATUR-TRUPP (0-ms CACHE RESTORE) <---
        # Dieser Block greift, wenn wir in der Historie RÜCKWÄRTS springen und das Bild 
        # bereits fix und fertig im Cache liegt.
        # WICHTIG: Da wir die schweren 'raw_diff'-Daten oben beim schnellen Vorwärtsspulen 
        # aus Performance-Gründen übersprungen hatten (sie sind None), müssen wir sie 
        # jetzt in Millisekunden NACHBERECHNEN, weil der User genau dieses Bild ansteuert!
        # =========================================================================
        # 7. 0-ms Cache-Restore (inkl. Lazy-Nachberechnung von Ansicht 4)
        if start_idx > run_target_idx:
            ctx = cache_bucket[run_target_idx]
            if ctx.raw_diff is None and len(ctx.ref_img.shape) == 3:
                ctx.thresh_raw, ctx.raw_diff, ctx.color_dist, ctx.color_multiplier = detector.get_diff_details(
                    ctx.orig_img, side, known_shift=ctx.shift_vector
                )
            if ctx.log_text:
                app.log_text.insert(tk.END, ctx.log_text.rstrip('\n') + '\n')
            app.print_log(None, "\n" + "▼" * 70)
            app.print_log(None, f"███  BILD #{target_idx + 1} DIREKT AUS DEM CACHE GELADEN (0 ms)  ███")
            app.print_log(None, "▼" * 70)

        return cache_bucket[run_target_idx]



    # =========================================================================
    # ---> DIE AUSGELAGERTEN GIGANTEN <---
    # =========================================================================
    def align_shots(self, orig_shots, curr_shots, threshold):
        aligned = []
        used_curr = set()
        
        for i, orig in enumerate(orig_shots):
            ox, oy = orig['x'], orig['y']
            best_j = None
            best_dist = float('inf')
            
            start_j = max(0, i - 15)
            end_j = min(len(curr_shots), i + 15)
            
            for j in range(start_j, end_j):
                if j in used_curr: continue
                cx, cy = int(curr_shots[j]['pos'][0]), int(curr_shots[j]['pos'][1])
                dist = np.hypot(cx - ox, cy - oy)
                if dist < threshold and dist < best_dist:
                    best_dist = dist
                    best_j = j
                    
            if best_j is not None:
                used_curr.add(best_j)
                aligned.append((i, best_j, best_dist))
            else:
                aligned.append((i, None, None))
                
        for j in range(len(curr_shots)):
            if j not in used_curr:
                aligned.append((None, j, None))
                
        def sort_key(item):
            o_idx, c_idx, d = item
            if o_idx is not None: return o_idx * 1000
            if c_idx is not None: return (c_idx * 1000) + 500
            return 999999
            
        aligned.sort(key=sort_key)
        return aligned

    def show_comparison(self, app):
        if not app.current_zip_path or not getattr(app, 'original_match_data', None) or not app.orig_files:
            return

        comp_win = tk.Toplevel(app.root)
        comp_win.title("📊 Integrations-Check: Live-Parameter vs. Original-Match")
        
        sf = app.root.winfo_fpixels('1i') / 96.0
        w, h = int(1600 * sf), int(750 * sf) 
        comp_win.geometry(f"{w}x{h}")
        comp_win.lift()
        comp_win.focus_force()

        btn_frame = tk.Frame(comp_win)
        btn_frame.pack(fill=tk.X, padx=10, pady=5)
        
        def copy_to_clipboard():
            full_log = txt.get("1.0", tk.END)
            app.root.clipboard_clear()
            app.root.clipboard_append(full_log)
            messagebox.showinfo("Kopiert", "Das komplette Protokoll wurde in die Zwischenablage kopiert!", parent=comp_win)
            
        tk.Button(btn_frame, text="📋 In Zwischenablage kopieren", command=copy_to_clipboard, bg="#3498db", fg="white", font=("Arial", 10, "bold")).pack(side=tk.LEFT)

        txt_frame = tk.Frame(comp_win)
        txt_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        
        scrollbar = tk.Scrollbar(txt_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        txt = tk.Text(txt_frame, font=("Consolas", 12), bg="#1e1e1e", fg="#00ff00", padx=10, pady=10, yscrollcommand=scrollbar.set)
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=txt.yview)

        txt.insert(tk.END, "Führe komplette Neuberechnung aller Schüsse durch... Bitte warten...\n")
        comp_win.update()

        d_config = app.package_data['config']
        d_dm = DummyDateiManager(app)
        d_sm = StateManager(d_config, d_dm)
        detector = TargetDetector(d_config, d_dm, d_sm, lambda side, text, show_gui=False: None) 


        self._inject_historical_data(d_sm, app.original_match_data)

        for s in ['left', 'right']:
            state = d_sm.state_left if s == 'left' else d_sm.state_right
            if not state:
                continue

            ref_name = next((f for f in app.all_files if f"referenz_{s}" in f), None)
            if ref_name:
                detector.set_reference_image(app.get_img(ref_name), s)

            startmask_name = next((f for f in app.all_files if f"cumulative_startmask_{s}" in f), None)
            if startmask_name:
                startmask_bgr = app.get_img(startmask_name)
                state.cumulative_mask = cv2.cvtColor(startmask_bgr, cv2.COLOR_BGR2GRAY)
                #state = d_sm.state_left if s == 'left' else d_sm.state_right
                #state.cumulative_mask = startmask_gray

        frame_counts = {'left': 0, 'right': 0}
        for orig_name in app.orig_files:
            img = app.get_img(orig_name)
            s = 'left' if 'left' in orig_name else 'right'
            frame_counts[s] += 1
            curr_frame_num = frame_counts[s]
            
            shots_before = len(d_sm.shots)
            detector.detect_new_shot(img, s)
            shots_after = len(d_sm.shots)
            
            for idx in range(shots_before, shots_after):
                d_sm.shots[idx]['frame_num'] = curr_frame_num
                d_sm.shots[idx]['global_num'] = idx + 1

        txt.delete(1.0, tk.END)
        txt.insert(tk.END, f"VERGLEICH: KOMPLETTES MATCH (Aktuelle Slider-Werte vs. Original-JSON)\n")
        txt.insert(tk.END, "="*85 + "\n")

        decimals = d_config.getint('Zielscheibe', 'ringwertung_nachkommastellen', fallback=1)
        
        coupled_now = d_config.getboolean('Zielscheibe', 'kamera_kopplung', fallback=False)
        coupled_orig = bool(app.original_match_data.get('metadata', {}).get('kamera_kopplung', False))
        orig_global_num = {}
        g_nr = 0
        for s in app.original_match_data.get("timeline", []):
            if not s.get('is_historical', False):
                g_nr += 1
                orig_global_num[id(s)] = g_nr

        def build_side_comparison(side_name, side_char):
            cal_r = detector.get_caliber_radius(side_name) 
            all_orig = [s for s in app.original_match_data.get("timeline", []) if s.get('s') == side_char]
            orig_shots = [s for s in all_orig if not s.get('is_historical', False)]
            hist_shots = [s for s in all_orig if s.get('is_historical', False)]
            curr_shots = [s for s in d_sm.shots if s['side'] == side_name]
            
            if not orig_shots and not curr_shots and not hist_shots: return 
            
            txt.insert(tk.END, f"\n--- KAMERA {side_name.upper()} ---\n")
            hist_info = f" | Historisch (Anker): {len(hist_shots)}" if hist_shots else ""
            txt.insert(tk.END, f"Original Treffer: {len(orig_shots)} | Neu berechnet: {len(curr_shots)}{hist_info}\n")
            
            
            #txt.insert(tk.END, f"Original Treffer: {len(orig_shots)} | Neu berechnet: {len(curr_shots)}\n")
            txt.insert(tk.END, "Legende: 'E' = Manuell editiert | '*' = Methode hat sich zum Original geändert\n")
            
            header = f"{'Nr':>3} | {'Bild':>4} | {'Orig-Methode':<25} | {'Neu-Methode':<25} | {'Orig (X,Y, Ring)':<27} | {'Neu (X,Y, Ring)':<27} | {'Dist':>6} | {'O-CV':>6} | {'N-CV':>6} | {'% Kal':<10}\n"
            txt.insert(tk.END, header)
            txt.insert(tk.END, "-"*165 + "\n")
            
            threshold = cal_r * 2.5  
            aligned = self.align_shots(orig_shots, curr_shots, threshold)
                    
            total_dist = 0.0
            match_count = 0
            
            for idx, (orig_idx, curr_idx, dist) in enumerate(aligned):
                if orig_idx is not None and curr_idx is not None:
                    orig = orig_shots[orig_idx]
                    curr = curr_shots[curr_idx]
                    
                    ox, oy = float(orig['x']), float(orig['y'])
                    cx, cy = float(curr['pos'][0]), float(curr['pos'][1])
                    
                    orig_score = float(orig.get('score', 0.0))
                    curr_score = float(curr.get('score', 0.0))
                    
                    dx, dy = cx - ox, cy - oy
                    dist = np.hypot(dx, dy)
                    
                    cal_d = cal_r * 2
                    pct = (dist / cal_d) * 100 if cal_d else 0
                    
                    total_dist += dist
                    match_count += 1
                    
                    warn = "⚠️" if pct > 25.0 else ""
                    edit_marker = "E" if orig.get('edited', False) else " "
                    
                    o_score_str = f"{orig_score:.4f}".rstrip('0')
                    if o_score_str.endswith('.'): o_score_str += "0" 
                    
                    #orig_str = f"O:{orig_idx+1:02d}{edit_marker} {ox:>5.1f},{oy:>5.1f} ({o_score_str})"
                    #curr_str = f"N:{curr_idx+1:02d}  {cx:>5.1f},{cy:>5.1f} ({curr_score:.{decimals}f})"
                    o_nr = orig_global_num.get(id(orig), orig_idx + 1) if coupled_orig else (orig_idx + 1)
                    c_nr = curr.get('global_num', curr_idx + 1) if coupled_now else (curr_idx + 1)
                    orig_str = f"O:{o_nr:02d}{edit_marker} {ox:>5.1f},{oy:>5.1f} ({o_score_str})"
                    curr_str = f"N:{c_nr:02d}  {cx:>5.1f},{cy:>5.1f} ({curr_score:.{decimals}f})"
                    
                    f_num = curr.get('frame_num', 0)
                    curr_method = curr.get('winner_method', 'Std')
                    orig_method = orig.get('winner_method', 'Unbekannt')
                    
                    display_curr_method = f"{curr_method}*" if orig_method != 'Unbekannt' and orig_method != curr_method else curr_method
                    
                    orig_cv, curr_cv = orig.get('cv_score', 0.0), curr.get('cv_score', 0.0)
                    pct_str = f"{pct:.1f}% {warn}"
                    
                    txt.insert(tk.END, f"{idx+1:3d} | #{f_num:<3} | {orig_method:<25} | {display_curr_method:<25} | {orig_str:<27} | {curr_str:<27} | {dist:6.1f}p | {orig_cv:6.1f} | {curr_cv:6.1f} | {pct_str:<10}\n")
                    
                elif orig_idx is not None:
                    orig = orig_shots[orig_idx]
                    edit_marker = "E" if orig.get('edited', False) else " "
                    ox, oy = float(orig['x']), float(orig['y'])
                    orig_score = float(orig.get('score', 0.0))
                    
                    o_score_str = f"{orig_score:.4f}".rstrip('0')
                    if o_score_str.endswith('.'): o_score_str += "0"
                        
                    #orig_str = f"O:{orig_idx+1:02d}{edit_marker} {ox:>5.1f},{oy:>5.1f} ({o_score_str})"
                    
                    o_nr = orig_global_num.get(id(orig), orig_idx + 1) if coupled_orig else (orig_idx + 1)
                    #c_nr = curr.get('global_num', curr_idx + 1) if coupled_now else (curr_idx + 1)
                    orig_str = f"O:{o_nr:02d}{edit_marker} {ox:>5.1f},{oy:>5.1f} ({o_score_str})"
                    #curr_str = f"N:{c_nr:02d}  {cx:>5.1f},{cy:>5.1f} ({curr_score:.{decimals}f})"
                    
                    
                    orig_cv = orig.get('cv_score', 0.0)
                    orig_method = orig.get('winner_method', 'Unbekannt')
                    
                    txt.insert(tk.END, f"{idx+1:3d} | {'--':>4} | {orig_method:<25} | {'--- FEHLT ---':<25} | {orig_str:<27} | {'--- FEHLT ---':<27} | {'--':>6} | {orig_cv:6.1f} | {'--':>6} | {'-- ❌':<10}\n")
                    
                elif curr_idx is not None:
                    curr = curr_shots[curr_idx]
                    cx, cy = float(curr['pos'][0]), float(curr['pos'][1])
                    curr_score = float(curr.get('score', 0.0))
                    #curr_str = f"N:{curr_idx+1:02d}  {cx:>5.1f},{cy:>5.1f} ({curr_score:.{decimals}f})"
                    
                    c_nr = curr.get('global_num', curr_idx + 1) if coupled_now else (curr_idx + 1)
                    curr_str = f"N:{c_nr:02d}  {cx:>5.1f},{cy:>5.1f} ({curr_score:.{decimals}f})"
                    
                    curr_cv = curr.get('cv_score', 0.0)
                    f_num = curr.get('frame_num', 0)
                    curr_method = curr.get('winner_method', 'Std')
                    
                    txt.insert(tk.END, f"{idx+1:3d} | #{f_num:<3} | {'--- FEHLT ---':<25} | {curr_method:<25} | {'--- FEHLT ---':<27} | {curr_str:<27} | {'--':>6} | {'--':>6} | {curr_cv:6.1f} | {'-- 🆕':<10}\n")

            if match_count > 0:
                avg_dist = total_dist / match_count
                txt.insert(tk.END, "-"*165 + "\n")
                txt.insert(tk.END, f"Ø Abweichung {side_name.upper()} (nur gematchte Treffer): {avg_dist:.2f} Pixel\n")
            
            if hist_shots:
                txt.insert(tk.END, f"\n📌 Historische Anker-Treffer {side_name.upper()} (Vor-Match, nicht neu bewertet: {len(hist_shots)}):\n")
                for h_idx, h in enumerate(hist_shots):
                    hx, hy = float(h['x']), float(h['y'])
                    h_score = float(h.get('score', 0.0))
                    h_cv = h.get('cv_score', 0.0)
                    h_method = h.get('winner_method', 'Unbekannt')
                    txt.insert(tk.END, f"  H:{h_idx+1:02d} | {h_method:<25} | {hx:>6.1f},{hy:>6.1f} ({h_score:.{decimals}f}) | O-CV: {h_cv:6.1f}\n")
            
        build_side_comparison('left', 'l')
        build_side_comparison('right', 'r')
        
        # =========================================================================
        # ---> KAMERA-KOPPLUNG: ROTATION & NULLPUNKT-ABGLEICH (L vs. R) <---
        # =========================================================================
        if d_config.getboolean('Zielscheibe', 'kamera_kopplung', fallback=False):
            pairs_l, pairs_r = [], []
            for s in d_sm.shots:
                if not s.get('synced_pos'):
                    continue
                side_a = s['side']
                side_b = 'right' if side_a == 'left' else 'left'
                mm_a = d_sm.pixel_to_mm(side_a, s['pos'][0], s['pos'][1])
                mm_b = d_sm.pixel_to_mm(side_b, s['synced_pos'][0], s['synced_pos'][1])
                if mm_a and mm_b:
                    if side_a == 'left':
                        pairs_l.append(mm_a)
                        pairs_r.append(mm_b)
                    else:
                        pairs_l.append(mm_b)
                        pairs_r.append(mm_a)

            txt.insert(tk.END, "\n" + "=" * 85 + "\n")
            txt.insert(tk.END, f"📐 KAMERA-KOPPLUNG DIAGNOSE (L vs. R)  |  Basis: {len(pairs_l)} Trefferpaare\n")
            txt.insert(tk.END, "-" * 85 + "\n")

            if len(pairs_l) < 3:
                txt.insert(tk.END, "ℹ️ Mindestens 3 beidseitig erkannte Treffer für eine stabile Winkelberechnung nötig.\n")
            else:
                pts_l = np.array(pairs_l, dtype=np.float64)
                pts_r = np.array(pairs_r, dtype=np.float64)

                # 1. Roher Fehler (so wie das System aktuell projiziert)
                raw_errs = np.linalg.norm(pts_r - pts_l, axis=1)

                # 2. Systematischer Nullpunkt-Versatz (Schwerpunkt-Differenz in mm)
                mean_l = np.mean(pts_l, axis=0)
                mean_r = np.mean(pts_r, axis=0)
                offset_mm = mean_r - mean_l

                # 3. Exakte 2D-Rotation (Kabsch/Procrustes) der zentrierten Punktwolken
                c_l = pts_l - mean_l
                c_r = pts_r - mean_r
                dot_sum = float(np.sum(c_l[:, 0] * c_r[:, 0] + c_l[:, 1] * c_r[:, 1]))
                cross_sum = float(np.sum(c_l[:, 0] * c_r[:, 1] - c_l[:, 1] * c_r[:, 0]))
                angle_rad = np.arctan2(cross_sum, dot_sum)
                angle_deg = float(np.degrees(angle_rad))

                # 4. Restfehler NACH rechnerischem Ausgleich von Rotation + Versatz
                cos_a, sin_a = np.cos(angle_rad), np.sin(angle_rad)
                rot_l = np.column_stack([
                    c_l[:, 0] * cos_a - c_l[:, 1] * sin_a,
                    c_l[:, 0] * sin_a + c_l[:, 1] * cos_a,
                ])
                res_errs = np.linalg.norm(c_r - rot_l, axis=1)

                richtung = "im Uhrzeigersinn" if angle_deg > 0 else "gegen den Uhrzeigersinn"
                txt.insert(tk.END, f"  Relative Verdrehung (R ggü. L) : {angle_deg:+.2f}° (RECHTS hängt {abs(angle_deg):.2f}° {richtung})\n")
                txt.insert(tk.END, f"  System. Nullpunkt-Versatz (R-L): X {offset_mm[0]:+.2f} mm | Y {offset_mm[1]:+.2f} mm\n")
                txt.insert(tk.END, f"  Ø Abweichung AKTUELL           : {np.mean(raw_errs):.2f} mm (Max: {np.max(raw_errs):.2f} mm)\n")
                txt.insert(tk.END, f"  Ø Restfehler ohne Drehung/Offs.: {np.mean(res_errs):.2f} mm (Max: {np.max(res_errs):.2f} mm)\n")
        
        txt.config(state=tk.DISABLED)

    def export_test_case(self, app):
        if not getattr(app, 'current_zip_path', None) or not getattr(app, 'original_match_data', None) or not app.orig_files:
            messagebox.showwarning("Fehler", "Es ist kein Match geladen, das exportiert werden könnte!")
            return
    
        export_dir = os.path.join(os.getcwd(), "testcases")
        os.makedirs(export_dir, exist_ok=True)
        
        base_name = os.path.basename(app.current_zip_path)
        default_name = base_name.replace(".zip", "_verbessert.zip")
        
        save_path = filedialog.asksaveasfilename(
            initialdir=export_dir,
            initialfile=default_name,
            title="Golden Master Test-Case speichern",
            defaultextension=".zip",
            filetypes=[("ZIP Archive", "*.zip")]
        )
        
        if not save_path:
            return 
            
        d_config = app.package_data['config']
        if d_config.getboolean('Erkennung', 'detail_export_aktiv', fallback=False):
            disable_export = messagebox.askyesno(
                "Performance Warnung",
                "⚠️ Der Parameter 'detail_export_aktiv' ist aktuell EINGESCHALTET.\n\n"
                "Dies verlangsamt die Live-Engine und bläht den Testcase unnötig auf. "
                "Für einen regulären Golden Master sollte dieser Wert 'no' sein.\n\n"
                "Möchtest du den Parameter für diesen Export automatisch deaktivieren?"
            )
            if disable_export:
                d_config.set('Erkennung', 'detail_export_aktiv', 'no')
                try:
                    for key, tk_var in app.registered_sliders.items():
                        if key == 'detail_export_aktiv':
                            tk_var.set(False)
                except Exception:
                    pass
                app.print_log("SYSTEM", "ℹ️ 'detail_export_aktiv' wurde für den Export deaktiviert.")
            
        try:
            d_config = app.package_data['config']
            d_dm = DummyDateiManager(app)
            d_sm = StateManager(d_config, d_dm)
            detector = TargetDetector(d_config, d_dm, d_sm, lambda side, text, show_gui=False: None) 

            self._inject_historical_data(d_sm, app.original_match_data) # <--- Einfach hier aufrufen!
            
            for s in ['left', 'right']:
                state = d_sm.state_left if s == 'left' else d_sm.state_right
                if not state: continue 
                    
                ref_name = next((f for f in app.all_files if f"referenz_{s}" in f), None)
                if ref_name:
                    detector.set_reference_image(app.get_img(ref_name), s)
                    if getattr(app, 'original_match_data', None):
                        meta = app.original_match_data.get('metadata', {})
                        center_key = 'center_l' if s == 'left' else 'center_r'
                        if meta.get(center_key):
                            d_sm.set_nullpunkt(s, meta[center_key][0], meta[center_key][1])
                
                startmask_name = next((f for f in app.all_files if f"cumulative_startmask_{s}" in f), None)
                if startmask_name:
                    startmask_gray = cv2.cvtColor(app.get_img(startmask_name), cv2.COLOR_BGR2GRAY)
                    state.cumulative_mask = startmask_gray

            for orig_name in app.orig_files:
                img = app.get_img(orig_name)
                s = 'left' if 'left' in orig_name else 'right'
                detector.detect_new_shot(img, s)
            
            player_l = app.original_match_data.get("metadata", {}).get("spieler", "Schütze 1").split(" / ")[0].strip()
            player_r = app.original_match_data.get("metadata", {}).get("spieler", "Schütze 2").split(" / ")[-1].strip()
            
            new_match_data = d_sm.get_match_data(player_l, player_r)
            
            for i, s in enumerate(new_match_data["timeline"]):
                s["t"] = float(i + 1.0)
                s["edited"] = False

            config_ram = app.package_data.get('config')
            if config_ram:
                string_io = io.StringIO()
                config_ram.write(string_io)
                new_ini_str = string_io.getvalue()
            else:
                new_ini_str = None
                
            is_overwrite = (os.path.abspath(save_path) == os.path.abspath(app.current_zip_path))
                
            success = self.dm.export_match_package(
                filepath=save_path,
                match_data=new_match_data,
                config_string=new_ini_str,
                source_zip=app.current_zip_path,
                apply_diet_filter=True
            )
            
            if success:
                if is_overwrite:
                    app.original_match_data = copy.deepcopy(new_match_data)
                messagebox.showinfo("Erfolg", f"Test-Case erfolgreich gespeichert:\n{os.path.basename(save_path)}")
            else:
                messagebox.showerror("Fehler", "Beim Exportieren ist ein Fehler aufgetreten.")
            
        except Exception as e:
            messagebox.showerror("Fehler", f"Beim Exportieren ist ein Fehler aufgetreten:\n{str(e)}")

    # =========================================================================
    # ---> ZENTRALE ELA-HELFER: CONFIG-DIFF & CHECKBOX-AUSWAHL <---
    # =========================================================================
    @staticmethod
    def _values_differ(val_a, val_b):
        """Vergleicht zwei Config-Werte tolerant gegenüber Bool-Schreibweisen und Float-Format."""
        a_str = str(val_a).strip().strip('\'"').strip()
        b_str = str(val_b).strip().strip('\'"').strip()
        a_low, b_low = a_str.lower(), b_str.lower()

        bool_true = ('1', 'true', 'yes', 'on')
        bool_false = ('0', 'false', 'no', 'off')
        if (a_low in bool_true or a_low in bool_false) and (b_low in bool_true or b_low in bool_false):
            return (a_low in bool_true) != (b_low in bool_true)

        try:
            return abs(float(a_str) - float(b_str)) > 1e-15
        except ValueError:
            return a_str != b_str

    @classmethod
    def _diff_configs(cls, source_cfg, target_cfg):
        """Liefert alle (section, key, target_val, source_val), die sich in source_cfg von target_cfg unterscheiden."""
        diffs = []
        for sec in source_cfg.sections():
            for key, src_raw in source_cfg.items(sec):
                src_val = str(src_raw).strip()
                tgt_val = str(target_cfg.get(sec, key)).strip() if target_cfg.has_option(sec, key) else None
                if tgt_val is None or cls._values_differ(tgt_val, src_val):
                    diffs.append((sec, key, tgt_val, src_val))
        return diffs

    def _show_config_diff_dialog(self, app, title, intro_text, groups,
                                 confirm_label="Übernehmen", confirm_bg="#27ae60",
                                 missing_color="#1f618d"):
        """
        Einheitlicher Checkbox-Dialog für Smart-Save und Config-Import.
        groups: Liste aus (gruppen_titel, items, default_checked, header_color)
        Rückgabe: Liste der angehakten (sec, key, old_val, new_val) oder None bei Abbruch.
        """
        dlg = tk.Toplevel(app.root)
        dlg.title(title)
        sf = app.root.winfo_fpixels('1i') / 96.0
        dlg.geometry(f"{int(800 * sf)}x{int(700 * sf)}")
        dlg.transient(app.root)
        dlg.grab_set()
        dlg.focus_force()

        selected_result = [None]
        item_vars = []  # [(tk.BooleanVar, item_tuple), ...]

        tk.Label(dlg, text=intro_text, justify=tk.LEFT, anchor="w", font=("Arial", 10), padx=12, pady=8).pack(fill=tk.X)

        # Scrollbarer Bereich für Gruppen & Tickbuttons
        list_outer = tk.Frame(dlg, bd=1, relief=tk.SUNKEN)
        list_outer.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 8))

        canvas = tk.Canvas(list_outer, bg="#fafafa", highlightthickness=0)
        scrollbar = ttk.Scrollbar(list_outer, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg="#fafafa")

        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=e.width))
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        btn_frame = tk.Frame(dlg, pady=10, bg="#f0f0f0")
        btn_frame.pack(side=tk.BOTTOM, fill=tk.X)

        btn_confirm = tk.Button(btn_frame, text=confirm_label, bg=confirm_bg, fg="white", font=("Arial", 10, "bold"), padx=12)
        btn_confirm.pack(side=tk.LEFT, padx=15)

        def update_confirm_count(*args):
            cnt = sum(1 for var, _ in item_vars if var.get())
            btn_confirm.config(
                text=f"{confirm_label} ({cnt})",
                state=(tk.NORMAL if cnt > 0 else tk.DISABLED)
            )

        for grp_title, items, default_checked, header_color in groups:
            if not items:
                continue

            grp_var = tk.BooleanVar(value=default_checked)
            grp_child_vars = []

            def make_toggle_group(gv, children):
                def _toggle():
                    state = gv.get()
                    for cv in children:
                        cv.set(state)
                    update_confirm_count()
                return _toggle

            grp_chk = tk.Checkbutton(
                inner,
                text=f"{grp_title} ({len(items)})",
                variable=grp_var,
                command=make_toggle_group(grp_var, grp_child_vars),
                bg="#eaeaea", fg=header_color, anchor="w",
                font=("Arial", 10, "bold"), padx=6, pady=4
            )
            grp_chk.pack(fill=tk.X, pady=(6, 2), padx=4)

            sorted_items = sorted(items, key=lambda x: 0 if x[2] is None else 1)
            for item in sorted_items:
                sec, key, old_val, new_val = item
                is_missing = (old_val is None)
                old_txt = "(fehlt)" if is_missing else old_val
                label = f"[{sec}] {key}:  {old_txt}  ➔  {new_val}"

                var = tk.BooleanVar(value=default_checked)
                var.trace_add("write", update_confirm_count)
                grp_child_vars.append(var)
                item_vars.append((var, item))

                tk.Checkbutton(
                    inner, text=label, variable=var,
                    bg="#fafafa",
                    fg=(missing_color if is_missing else "black"),
                    anchor="w",
                    font=("Consolas", 9, "bold" if is_missing else "normal"),
                    padx=18
                ).pack(fill=tk.X, pady=1)

        def on_confirm():
            selected_result[0] = [item for var, item in item_vars if var.get()]
            dlg.destroy()

        def on_cancel():
            selected_result[0] = None
            dlg.destroy()

        btn_confirm.config(command=on_confirm)
        tk.Button(btn_frame, text="Abbrechen", font=("Arial", 10), command=on_cancel, padx=12).pack(side=tk.RIGHT, padx=15)

        def _on_wheel(event):
            if event.num == 4 or getattr(event, 'delta', 0) > 0:
                canvas.yview_scroll(-1, "units")
            elif event.num == 5 or getattr(event, 'delta', 0) < 0:
                canvas.yview_scroll(1, "units")

        dlg.bind("<MouseWheel>", _on_wheel)
        dlg.bind("<Button-4>", _on_wheel)
        dlg.bind("<Button-5>", _on_wheel)
        dlg.bind("<Escape>", lambda e: on_cancel())
        dlg.protocol("WM_DELETE_WINDOW", on_cancel)

        update_confirm_count()
        app.root.wait_window(dlg)
        return selected_result[0]

    def save_config_ini_as(self, app):
        """Speichert den aktuellen Labor-Config-Stand 1:1 als eigenständige .ini-Datei."""
        if not getattr(app, 'package_data', None) or not app.package_data.get('config'):
            messagebox.showwarning("Fehler", "Es ist keine Konfiguration geladen!")
            return

        config_dir = os.path.join(os.getcwd(), "savegames", "configs")
        os.makedirs(config_dir, exist_ok=True)

        save_path = filedialog.asksaveasfilename(
            title="Config-Datei sichern unter (.ini)",
            initialdir=config_dir,
            initialfile="config_sicherung.ini",
            defaultextension=".ini",
            filetypes=[("INI-Dateien", "*.ini"), ("Alle Dateien", "*.*")]
        )
        if not save_path:
            return

        # Quelle kompakt zusammenbauen (analog zum Fenstertitel)
        zip_path = getattr(app, 'current_zip_path', None)
        if zip_path:
            src_parts = [os.path.basename(zip_path)]
            meta_orig = (getattr(app, 'original_match_data', None) or {}).get('metadata', {})
            if meta_orig.get('version'):
                src_parts.append(f"v{meta_orig['version']}")
            zeit = meta_orig.get('timestamp', meta_orig.get('start_zeit', ''))
            if zeit:
                src_parts.append(zeit[:-3] if len(zeit) > 10 else zeit)
            if meta_orig.get('spieler'):
                src_parts.append(meta_orig['spieler'])
            quelle_str = " | ".join(src_parts)
        else:
            quelle_str = "Lokale config.ini (Stand-Alone)"

        export_meta = {
            "Gespeichert am": datetime.now().strftime("%d.%m.%Y %H:%M"),
            "App-Version": f"v{self.dm.get_current_version()}",
            "Quelle": quelle_str,
        }

        try:
            #self.dm.export_config_ini(save_path, app.package_data['config'], metadata=export_meta)
            self.dm.export_config_ini(
                save_path,
                app.package_data['config'],
                metadata=export_meta,
                base_template_str=app.package_data.get('config_raw')
            )
            app.print_log("SYSTEM", f"💾 Config-Datei gesichert (inkl. Kommentare & Metadaten): {os.path.basename(save_path)}")
            messagebox.showinfo("Gesichert", f"Konfiguration vollständig gesichert unter:\n{save_path}")
        except Exception as e:
            messagebox.showerror("Fehler", f"Konnte Config-Datei nicht speichern:\n{e}")

    def load_config_ini(self, app, filepath=None):
        """Lädt Parameter aus einer .ini-Datei mit Checkbox-Auswahl ins Labor (ohne lokale config.ini zu überschreiben)."""
        if not getattr(app, 'package_data', None) or not app.package_data.get('config'):
            messagebox.showwarning("Fehler", "Es ist keine Basis-Konfiguration geladen!")
            return

        if not filepath:
            config_dir = os.path.abspath(self.dm.CONFIGS_FOLDER)
            initial_dir = config_dir if os.path.isdir(config_dir) else os.getcwd()
            filepath = filedialog.askopenfilename(
                title="Config-Datei laden (.ini)",
                initialdir=initial_dir,
                filetypes=[("INI-Dateien", "*.ini"), ("Alle Dateien", "*.*")]
            )
            if not filepath:
                return
        elif not os.path.exists(filepath):
            messagebox.showerror("Fehler", f"Datei wurde nicht gefunden:\n{filepath}")
            return

        try:
            loaded_cfg = self.dm.read_config_readonly(filepath, apply_legacy=True)
            if not loaded_cfg.sections():
                messagebox.showerror("Fehler", "Die Datei enthält keine gültigen INI-Sektionen.")
                return
        except Exception as e:
            messagebox.showerror("Fehler", f"Konnte INI-Datei nicht lesen:\n{e}")
            return

        config_ram = app.package_data['config']
        diffs = self._diff_configs(loaded_cfg, config_ram)
        missing_in_file = [
            f"[{sec}] {key}"
            for sec in config_ram.sections()
            for key in config_ram.options(sec)
            if not loaded_cfg.has_option(sec, key)
        ]

        if not diffs:
            if missing_in_file:
                preview = "\n".join(f"• {m}" for m in missing_in_file[:15])
                if len(missing_in_file) > 15:
                    preview += f"\n• … und {len(missing_in_file) - 15} weitere."
                messagebox.showinfo(
                    "Keine Abweichungen (Datei unvollständig)",
                    "Alle in dieser Datei enthaltenen Parameter stimmen bereits mit dem Labor überein.\n\n"
                    f"⚠️ {len(missing_in_file)} neuere Parameter fehlen in dieser Datei und bleiben im Labor unverändert:\n"
                    f"{preview}\n\n"
                    "Tipp: Über 'Config-Datei sichern unter' kannst du die Datei bei Bedarf auf den aktuellen Stand bringen."
                )
            else:
                messagebox.showinfo("Keine Unterschiede", "Die gewählte Datei ist bereits zu 100 % identisch mit dem aktuellen Stand im Labor.")
            return

        file_meta = self.dm.read_config_metadata(filepath)
        curr_ver = f"v{self.dm.get_current_version()}"

        if file_meta:
            meta_info = (
                f"📄 Gespeichert am: {file_meta.get('Gespeichert am', 'unbekannt')}  |  Quelle: {file_meta.get('Quelle', 'unbekannt')}\n"
                f"🏷️ Version: Datei {file_meta.get('App-Version', 'unbekannt')}  ↔  Aktuell {curr_ver}\n\n"
            )
        else:
            meta_info = f"📄 Ältere / manuelle Datei (keine Export-Metadaten)  |  Aktuelle Version: {curr_ver}\n\n"

        missing_info = ""
        if missing_in_file:
            shown = ", ".join(missing_in_file[:8])
            extra = f" (+{len(missing_in_file) - 8} weitere)" if len(missing_in_file) > 8 else ""
            missing_info = (
                f"⚠️ {len(missing_in_file)} Parameter fehlen in dieser Datei (bleiben im Labor unverändert):\n"
                f"    {shown}{extra}\n\n"
            )

        selected = self._show_config_diff_dialog(
            app,
            title=f"Config-Datei laden – {os.path.basename(filepath)}",
            intro_text=(
                f"{meta_info}"
                f"{missing_info}"
                f"Wähle aus, welche Parameter aus '{os.path.basename(filepath)}' ins Labor geladen werden sollen.\n"
                "Hinweis: Deine aktive config.ini wird erst beim Klick auf 'Einstellungen speichern' überschrieben."
            ),
            groups=[(f"📂 Abweichende Parameter aus {os.path.basename(filepath)}", diffs, True, "#2980b9")],
            confirm_label="Ins Labor laden",
            confirm_bg="#2980b9",
            missing_color="#c0392b"
        )
        
        #selected = self._show_config_diff_dialog(
        #    app,
        #    title=f"Config-Datei laden – {os.path.basename(filepath)}",
        #    intro_text=(
        #        f"Wähle aus, welche Parameter aus '{os.path.basename(filepath)}' ins Labor geladen werden sollen.\n"
        #        "Hinweis: Deine aktive config.ini wird erst beim Klick auf 'Einstellungen speichern' überschrieben."
        #    ),
        #    groups=[(f"📂 Abweichende Parameter aus {os.path.basename(filepath)}", diffs, True, "#2980b9")],
        #    confirm_label="Ins Labor laden",
        #    confirm_bg="#2980b9",
        #    missing_color="#c0392b"
        #)
        if not selected:
            return

        for sec, key, _, new_val in selected:
            if not config_ram.has_section(sec):
                config_ram.add_section(sec)
            config_ram.set(sec, key, str(new_val))

        app._is_loading = True
        try:
            app.apply_config_to_ui(config_ram, keep_baseline=True)
        finally:
            app._is_loading = False

        if getattr(app, 'current_zip_path', None):
            app.on_param_change(force=True)

        app.print_log("SYSTEM", f"📂 {len(selected)} Parameter aus '{os.path.basename(filepath)}' ins Labor übernommen (rot markiert).")

    def apply_to_live(self, app):
        if not getattr(app, 'package_data', None) or not app.package_data.get('config'):
            messagebox.showwarning("Fehler", "Es ist keine Konfiguration geladen!")
            return

        d_config = app.package_data['config']
        if d_config.getboolean('Erkennung', 'detail_export_aktiv', fallback=False):
            if messagebox.askyesno(
                "Performance Warnung",
                "⚠️ Der Parameter 'detail_export_aktiv' ist aktuell EINGESCHALTET.\n\n"
                "Dies verlangsamt die Maschine am echten Schießstand erheblich!\n\n"
                "Möchtest du den Parameter vor dem Speichern automatisch deaktivieren?"
            ):
                d_config.set('Erkennung', 'detail_export_aktiv', 'no')
                if 'detail_export_aktiv' in app.registered_sliders:
                    app.registered_sliders['detail_export_aktiv'].set(False)
                app.print_log("SYSTEM", "ℹ️ 'detail_export_aktiv' wurde für das Live-System deaktiviert.")

        current_path = getattr(app, 'current_zip_path', '')
        is_live_bridge = bool(current_path and os.path.basename(current_path) == "Live_Tuning_Bridge.zip")
        disk_config = self.dm.read_config_readonly()

        # Zwei-Ebenen-Abgleich: Aktiv im Labor geändert vs. weitere Unterschiede zur lokalen config.ini
        labor_changed_items = []
        other_disk_diffs = []
        for sec, key, disk_val, curr_val in self._diff_configs(d_config, disk_config):
            orig_val = app.get_orig_config_value(sec, key, fallback=None)
            changed_in_labor = (orig_val is None) or app.is_config_value_changed(sec, key, curr_val)
            if changed_in_labor:
                labor_changed_items.append((sec, key, disk_val, curr_val))
            else:
                other_disk_diffs.append((sec, key, disk_val, curr_val))

        if not labor_changed_items and not other_disk_diffs:
            if not messagebox.askyesno(
                "Keine Unterschiede erkannt",
                "Die Konfiguration im Labor ist bereits zu 100 % identisch mit deiner lokalen config.ini.\n\n"
                "Möchtest du sie trotzdem erneut speichern?"
            ):
                return
            selected_items = [
                (sec, key, None, str(val).strip())
                for sec in d_config.sections()
                for key, val in d_config.items(sec)
            ]
        else:
            if is_live_bridge:
                titel = "Live-System aktualisieren"
                intro = "Wähle aus, welche Änderungen an das laufende System am Schießstand gesendet werden sollen.\nDas Labor wird danach geschlossen."
            elif not current_path:
                titel = "Globale Einstellungen speichern"
                intro = "Wähle aus, welche Werte in deine lokale config.ini geschrieben werden sollen.\nDas Labor wird danach geschlossen."
            else:
                titel = "Intelligentes Speichern (Smart-Save)"
                intro = "Du betrachtest ein historisches Match-Paket. Hake an, welche Werte in deine lokale config.ini übernommen werden sollen:"

            # Bei historischem ZIP sind fremde Abweichungen standardmäßig abgewählt (außer im Labor wurde nichts geändert)
            other_default = (not labor_changed_items) or is_live_bridge or (not current_path)
            groups = [
                ("🔴 Im Labor geändert", labor_changed_items, True, "#c0392b"),
                ("🟠 Weitere Abweichungen zur lokalen config.ini", other_disk_diffs, other_default, "#d35400"),
            ]
            selected_items = self._show_config_diff_dialog(
                app, title=titel, intro_text=intro, groups=groups,
                confirm_label="In config.ini speichern", confirm_bg="#27ae60"
            )
            if not selected_items:
                return

        try:
            export_dir = os.path.join(os.getcwd(), "labor_export")
            os.makedirs(export_dir, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_basename = os.path.basename(current_path).replace(".zip", "") if current_path else "Backup"

            if current_path and os.path.exists(current_path):
                backup_vorher_path = os.path.join(export_dir, f"{safe_basename}_Vorher_{timestamp}.zip")
                shutil.copy2(current_path, backup_vorher_path)

            updates = {}
            for sec, key, _, new_val in selected_items:
                updates.setdefault(sec, {})[key] = str(new_val)
            self.dm.update_ini_file_bulk(updates)

            if is_live_bridge:
                # Frisch gespeicherte Config ziehen, damit abgewählte Punkte auch im Handover ignoriert bleiben
                live_cfg = self.dm.load_or_create_config()
                d_dm = DummyDateiManager(app)
                d_sm = StateManager(live_cfg, d_dm)
                detector = TargetDetector(live_cfg, d_dm, d_sm, lambda side, text, show_gui=False: None)

                self._inject_historical_data(d_sm, app.original_match_data)

                for s in ['left', 'right']:
                    state = d_sm.state_left if s == 'left' else d_sm.state_right
                    if not state:
                        continue

                    ref_name = next((f for f in app.all_files if f"referenz_{s}" in f), None)
                    if ref_name:
                        detector.set_reference_image(app.get_img(ref_name), s)
                        if getattr(app, 'original_match_data', None):
                            meta = app.original_match_data.get('metadata', {})
                            center_key = 'center_l' if s == 'left' else 'center_r'
                            if meta.get(center_key):
                                d_sm.set_nullpunkt(s, meta[center_key][0], meta[center_key][1])

                    startmask_name = next((f for f in app.all_files if f"cumulative_startmask_{s}" in f), None)
                    if startmask_name:
                        state.cumulative_mask = cv2.cvtColor(app.get_img(startmask_name), cv2.COLOR_BGR2GRAY)

                for orig_name in app.orig_files:
                    s = 'left' if 'left' in orig_name else 'right'
                    if (d_sm.state_left if s == 'left' else d_sm.state_right) is None:
                        continue
                    detector.detect_new_shot(app.get_img(orig_name), s)

                for img_name, img_data in d_dm.debug_images.items():
                    self.dm.save_debug_image(img_name, img_data)

                if hasattr(self.dm, 'flush_image_queue'):
                    self.dm.flush_image_queue()

                new_match_data = {
                    "metadata": app.original_match_data.get("metadata", {}).copy(),
                    "timeline": []
                }
                shots_l = [s for s in d_sm.shots if s['side'] == 'left']
                shots_r = [s for s in d_sm.shots if s['side'] == 'right']
                new_match_data["metadata"]["treffer_links"] = len(shots_l)
                new_match_data["metadata"]["treffer_rechts"] = len(shots_r)
                new_match_data["metadata"]["gesamtpunkte"] = len(d_sm.shots)

                all_shots_to_export = [dict(s, is_historical=False) for s in d_sm.shots]
                all_shots_to_export += [dict(s, is_historical=True) for s in getattr(d_sm, 'historical_shots', [])]

                for s in all_shots_to_export:
                    new_match_data["timeline"].append({
                        "t": float(len(new_match_data["timeline"]) + 1.0),
                        "s": "l" if s['side'] == 'left' else "r",
                        "x": round(float(s['pos'][0]), 4),
                        "y": round(float(s['pos'][1]), 4),
                        "a": round(float(s.get('area', 0.0)), 1),
                        "score": float(s.get('score', 0.0)),
                        "cv_score": round(float(s.get('cv_score', 0.0)), 1),
                        "winner_method": str(s.get('winner_method', 'Unbekannt')),
                        "shift_x": int(s.get('shift_x', 0)),
                        "shift_y": int(s.get('shift_y', 0)),
                        "edited": False,
                        "is_historical": bool(s.get('is_historical', False))
                    })

                backup_nachher_path = os.path.join(export_dir, f"{safe_basename}_Nachher_{timestamp}.zip")
                self.dm.export_match_package(
                    filepath=backup_nachher_path, match_data=new_match_data,
                    source_folder=self.dm.DEBUG_FOLDER, apply_diet_filter=False
                )
                handover_path = os.path.join(export_dir, "Live_Tuning_Handover.zip")
                self.dm.export_match_package(
                    filepath=handover_path, match_data=new_match_data,
                    source_folder=self.dm.DEBUG_FOLDER, apply_diet_filter=False
                )
                app.print_log("SYSTEM", "Handover-Paket und Backups erstellt.")

            app.print_log("SYSTEM", "Schließe Labor...")
            app.root.destroy()

        except Exception as e:
            import traceback
            traceback.print_exc()
            messagebox.showerror("Kritischer Fehler", f"Fehler beim Übernehmen:\n{str(e)}")