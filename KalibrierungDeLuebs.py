import tkinter as tk
from tkinter import filedialog, messagebox
import json
import math
import numpy as np
import os
import cv2
from DetectionDeLuebs import TargetDetector
from StateManagerDeLuebs import StateManager
from HelperDeLuebs import Helfer
from LaborContextDeLuebs import DummyDateiManager
from LaborUIDeLuebs import ToolTip
from HandbuchDeLuebs import PARAMETER_LEXIKON

class Kalibrator:
    def __init__(self, app):
        """Erhält das Zentralhirn (LaborApp) als Referenz"""
        self.app = app

    def start_calibration_assist(self):
        """Startet den Kalibrierungs-Assistenten ODER bricht ihn ab."""
        if not getattr(self.app, 'package_data', None):
            messagebox.showwarning("Fehler", "Bitte lade zuerst ein ZIP-Paket!")
            return
            
        if getattr(self.app, 'calib_mode_active', False):
            self.cancel_calibration()
            return
            
        # ---> LUXUS-FEATURE: Automatisch auf Rohbild (5) und Ringe EIN schalten <---
        self.app.view_mode_var.set(5)
        self.app.show_target_rings_var.set(True)
        self.app.renderer.update_image_display()
        
        self.coupled_calib_data = None
        d_config_check = self.app.package_data['config']
        is_coupled = (
            d_config_check.getboolean('Zielscheibe', 'kamera_kopplung', fallback=False)
            and bool(getattr(self.app, 'orig_files', None))
        )

        if is_coupled:
            source_mode = self._ask_calibration_source()
            if source_mode == "CANCEL":
                return
            if source_mode == "COUPLED":
                side = self.app.active_camera_var.get()
                self.app.print_log("KALIB", f"🤝 Ermittle gekoppelte Trefferpaare für Kamera {side.upper()}...", show_gui=True)
                self.app.root.update()
                pairs = self._collect_coupled_calib_points(side)
                if len(pairs) < 4:
                    messagebox.showwarning(
                        "Zu wenige Trefferpaare",
                        f"Es wurden nur {len(pairs)} beidseitig erkannte Treffer gefunden.\n"
                        "Für den gekoppelten Feinabgleich werden mindestens 4 Paare benötigt."
                    )
                    return
                self.coupled_calib_data = pairs
                self.app.coupled_calib_data = pairs
                self.app.calib_mode_active = True
                self.app.calib_points = [p['px'] for p in pairs]
                self.app.print_log("KALIB", f"✅ {len(pairs)} gekoppelte Trefferpaare geladen -> öffne Werkbank.", show_gui=True)
                self.finish_calibration()
                return
            load_existing = (source_mode == "JSON")
        else:
            load_existing = messagebox.askyesno(
                "Klicks importieren",
                "Möchtest du eine gespeicherte 20-Punkte-Liste laden, um das manuelle Klicken zu überspringen?"
            )
            
        if load_existing:
            filepath = filedialog.askopenfilename(title="Kalibrierung laden", filetypes=[("JSON", "*.json")])
            if filepath:
                try:
                    with open(filepath, "r") as f:
                        data = json.load(f)
                        
                    # Kompatibilität: Altes Array (16 Punkte) vs. neues Dictionary (20 Punkte + Params)
                    if isinstance(data, list):
                        pts = data
                        params = {}
                    else:
                        pts = data.get("points", [])
                        params = data.get("params", {})
                        
                    if len(pts) in [16, 20]:
                        # ---> NEU: Sicherheits-Prüfung der Zielscheibe! <---
                        d_config = self.app.package_data['config']
                        #targets = self.app.package_data['targets']
                        
                        aktuelle_scheibe = d_config.get('Zielscheibe', 'aktive_scheibe', fallback='Unbekannt')
                        gespeicherte_scheibe = params.get("zielscheibe", "Unbekannt")
                        
                        if gespeicherte_scheibe != "Unbekannt" and gespeicherte_scheibe != aktuelle_scheibe:
                            msg = (f"⚠️ PROFIL-KONFLIKT!\n\n"
                                   f"Diese Kalibrierung wurde für die Scheibe '{gespeicherte_scheibe}' erstellt.\n"
                                   f"Du nutzt aktuell jedoch '{aktuelle_scheibe}'.\n\n"
                                   f"• [Ja] = Zielscheibe automatisch auf '{gespeicherte_scheibe}' umstellen (Empfohlen)\n"
                                   f"• [Nein] = Trotzdem laden, aber '{aktuelle_scheibe}' behalten (Ringe werden evtl. falsch)\n"
                                   f"• [Abbrechen] = Ladevorgang abbrechen")
                            
                            wahl = messagebox.askyesnocancel("Profil-Konflikt", msg)
                            
                            if wahl is None:
                                return # Ladevorgang abbrechen (Cancel)
                                
                            elif wahl is True:
                                # Profil automatisch anpassen (Yes)
                                d_config.set('Zielscheibe', 'aktive_scheibe', gespeicherte_scheibe)
                                self.app.print_log("SYSTEM", f"🔄 Profil wurde aus dem Backup automatisch auf '{gespeicherte_scheibe}' umgestellt!", show_gui=True)
                                
                                # Versuchen, auch die Combobox im Laborfenster sanft visuell zu aktualisieren
                                try:
                                    if hasattr(self.app, 'ui_builder') and hasattr(self.app.ui_builder, 'target_combo'):
                                        self.app.ui_builder.target_combo.set(gespeicherte_scheibe)
                                except Exception:
                                    pass
                                
                        self.app.calib_mode_active = True
                        self.app.calib_points = pts
                        
                        # ---> NEU: Parameter aus der JSON in die Slider laden (mit r4-Abwärtskompatibilität) <---
                        if params:
                            if 'px_x' in params: self.app.calib_x_var.set(params['px_x'])
                            if 'px_y' in params: self.app.calib_y_var.set(params['px_y'])
                            if 'korr' in params: self.app.calib_linsen_verzerrung_var.set(params['korr'])
                            
                            # r4-Term auslesen (alte JSONs haben diesen Key noch nicht -> Fallback auf 0.0)
                            korr_r4_val = params.get('korr_r4', 0.0)
                            self.app.calib_linsen_verzerrung_r4_var.set(korr_r4_val)
                            
                            limit_val = params.get('limit', 0.0) # <--- NEU
                            self.app.calib_linsen_verzerrung_limit_var.set(limit_val) # <--- NEU
                            
                            if 'off_x' in params: self.app.calib_lens_offset_x_var.set(params['off_x'])
                            if 'off_y' in params: self.app.calib_lens_offset_y_var.set(params['off_y'])
                            
                            # ---> NEU: Gespeichertes Zentrum merken! <---
                            if 'cx' in params: self.loaded_cx = params['cx']
                            if 'cy' in params: self.loaded_cy = params['cy']
                            
                            # ---> NEU: Verhindert, dass Auto-Fit die Werte gleich wieder plattmacht <---
                            self.skip_initial_autofit = True
                            
                        self.finish_calibration() # Direkt in die Werkbank springen!
                        return
                    else:
                        messagebox.showerror("Fehler", f"Die Datei enthält {len(pts)} statt 16 oder 20 Punkte!")
                except Exception as e:
                    messagebox.showerror("Fehler", f"Konnte Datei nicht laden:\n{e}")
                    
        self.app.calib_mode_active = True
        self.app.calib_points = []
        self.app.show_context_actions([
          {"text": "⏭️ Punkt überspringen", "bg": "#3498db", "fg": "white", "command": self.skip_calibration_point},
          {"text": "↩️ Klick zurück", "bg": "#f39c12", "fg": "black", "command": self.undo_calibration_click},
          {"text": "🔴 Kalibrierung abbrechen", "bg": "#e74c3c", "fg": "white", "command": self.cancel_calibration},
        ])
        self.app.lbl_image.config(cursor="crosshair")
        
        d_config = self.app.package_data['config']
        #targets = self.app.package_data['targets']
        
        aktive_scheibe = d_config.get('Zielscheibe', 'aktive_scheibe', fallback='Luftpistole_10m')
        
        self.app.print_log("KALIB", "▼" * 70, show_gui=True)
        self.app.print_log("KALIB", f"🛑  !!! AKTIVES PROFIL: {aktive_scheibe.upper()} !!!  🛑", show_gui=True)
        self.app.print_log("KALIB", "▲" * 70, show_gui=True)
        
        if "Laufende" in aktive_scheibe:
            self.app.print_log("KALIB", "⚠️ Achtung: Es ist ein Profil für Laufende Scheiben aktiv!", show_gui=True)
            
        self.app.print_log("KALIB", "----------------------------------------------------------------------", show_gui=True)
        self.app.print_log("KALIB", "📐 BEDIENUNG DER KALIBRIERUNG:", show_gui=True)
        self.app.print_log("KALIB", "[Linksklick]         : Punkt setzen", show_gui=True)
        self.app.print_log("KALIB", "[Mausrad / Zoom-Box] : Nah heranzoomen für Subpixel-Präzision!", show_gui=True)
        self.app.print_log("KALIB", "[Rechtsklick]        : Zoom zurücksetzen (Bildausschnitt anpassen)", show_gui=True)
        self.app.print_log("KALIB", "[Backspace / ESC]    : Letzten Klick rückgängig machen", show_gui=True)
        self.app.print_log("KALIB", "----------------------------------------------------------------------\n", show_gui=True)
            
        self.update_calibration_instruction()

    def _ask_calibration_source(self):
        """Zeigt bei aktiver Kamera-Kopplung die 3-Wege-Auswahl (Manuell / JSON / Gekoppelt)."""
        choice = tk.StringVar(value="CANCEL")
        dlg = tk.Toplevel(self.app.root)
        dlg.title("Kalibrierungs-Quelle wählen")
        dlg.resizable(False, False)
        dlg.attributes('-topmost', True)
        dlg.grab_set()
        dlg.focus_force()

        tk.Label(
            dlg,
            text="Kamera-Kopplung ist aktiv.\nWelche Datenbasis möchtest du für die Werkbank nutzen?",
            font=("Arial", 10, "bold"),
            justify="center",
            padx=20, pady=15
        ).pack()

        def pick(val):
            choice.set(val)
            dlg.destroy()

        btn_cfg = {"font": ("Arial", 10, "bold"), "width": 40, "pady": 6}
        tk.Button(dlg, text="🤝 Gekoppelte Trefferpaare (L ↔ R) aus diesem Match", bg="#27ae60", fg="white",
                  command=lambda: pick("COUPLED"), **btn_cfg).pack(padx=20, pady=4)
        tk.Button(dlg, text="📂 Gespeicherte 20-Punkte-JSON laden", bg="#3498db", fg="white",
                  command=lambda: pick("JSON"), **btn_cfg).pack(padx=20, pady=4)
        tk.Button(dlg, text="🎯 Manuell klicken (20 Ring-Punkte)", bg="#8e44ad", fg="white",
                  command=lambda: pick("MANUAL"), **btn_cfg).pack(padx=20, pady=4)
        tk.Button(dlg, text="Abbrechen", font=("Arial", 9),
                  command=lambda: pick("CANCEL")).pack(pady=(8, 14))

        self.app.root.wait_window(dlg)
        return choice.get()

    def _collect_coupled_calib_points(self, target_side):
        """
        Spielt das geladene Match stumm durch die Engine und erzeugt für alle
        beidseitig erkannten Treffer (Staffelstab) gemittelte 2D-Sollkoordinaten in mm.
        """
        d_config = self.app.package_data['config']
        d_dm = DummyDateiManager(self.app)
        d_sm = StateManager(d_config, d_dm)
        detector = TargetDetector(d_config, d_dm, d_sm, lambda side, text, show_gui=False: None)

        if hasattr(self.app, 'labor_context') and self.app.labor_context:
            self.app.labor_context._inject_historical_data(d_sm, self.app.original_match_data)

        for s in ['left', 'right']:
            state = d_sm.state_left if s == 'left' else d_sm.state_right
            if not state:
                continue
            ref_name = next((f for f in self.app.all_files if f"referenz_{s}" in f), None)
            if ref_name:
                detector.set_reference_image(self.app.get_img(ref_name), s)
            startmask_name = next((f for f in self.app.all_files if f"cumulative_startmask_{s}" in f), None)
            if startmask_name:
                state.cumulative_mask = cv2.cvtColor(self.app.get_img(startmask_name), cv2.COLOR_BGR2GRAY)

        for orig_name in self.app.orig_files:
            s = 'left' if 'left' in orig_name else 'right'
            detector.detect_new_shot(self.app.get_img(orig_name), s)

        pairs = []
        for shot in d_sm.shots:
            if not shot.get('synced_pos'):
                continue
            side_a = shot['side']
            side_b = 'right' if side_a == 'left' else 'left'
            mm_a = d_sm.pixel_to_mm(side_a, shot['pos'][0], shot['pos'][1])
            mm_b = d_sm.pixel_to_mm(side_b, shot['synced_pos'][0], shot['synced_pos'][1])
            if not (mm_a and mm_b):
                continue

            soll_x = 0.5 * (mm_a[0] + mm_b[0])
            soll_y = 0.5 * (mm_a[1] + mm_b[1])
            if target_side == 'right' and d_sm.kamera_kopplung_rotation != 0.0:
                soll_x, soll_y = Helfer.rotate_2d(soll_x, soll_y, d_sm.kamera_kopplung_rotation)
            px_pt = shot['pos'] if side_a == target_side else shot['synced_pos']
            delta_mm = math.hypot(mm_a[0] - mm_b[0], mm_a[1] - mm_b[1])

            pairs.append({
                'nr': len(pairs) + 1,
                'px': (float(px_pt[0]), float(px_pt[1])),
                'soll_mm': (float(soll_x), float(soll_y)),
                'delta_mm': float(delta_mm),
            })

        return pairs
    
    def skip_calibration_point(self, event=None):
        """Überspringt den aktuellen Kalibrierungspunkt (speichert None als Platzhalter)."""
        if not getattr(self.app, 'calib_mode_active', False):
            return
            
        self.app.calib_points.append(None)
        schritt = len(self.app.calib_points)
        self.app.print_log("KALIB", f"⏭️ Punkt {schritt}/20 übersprungen (nicht im Bild).", show_gui=True)
        
        self.app.renderer.update_image_display()
        self.update_calibration_instruction()
    
    def undo_calibration_click(self, event=None):
        """Macht den letzten Klick im Assistenten rückgängig."""
        if not getattr(self.app, 'calib_mode_active', False) or not self.app.calib_points:
            return
            
        removed_pt = self.app.calib_points.pop()
        self.app.print_log("KALIB", f"Letzter Klick rückgängig gemacht (noch {len(self.app.calib_points)}/20 Punkte).", show_gui=True)
        
        self.app.renderer.update_image_display()
        self.update_calibration_instruction()  

    def cancel_calibration(self):
        """Bricht den Assistenten ab."""
        self.coupled_calib_data = None
        self.app.coupled_calib_data = None
        self.app.calib_mode_active = False
        self.app.calib_points = []
        #self.app.btn_calib_assist.config(bg="#8e44ad", text="📏 Kalibrierung")
        self.app.clear_context_actions()
        self.app.lbl_image.config(cursor="")
        self.app.print_log("KALIB", "Assistent manuell abgebrochen.", show_gui=True)
        self.app.renderer.update_image_display()

    def _get_calib_rings(self, target_data):
        """Ermittelt die Referenzringe inkl. lesbarer Ringnummern dynamisch aus zielscheiben.json."""
        ringe_mm = target_data.get('ringe_durchmesser_mm', {})
        spiegel_raw = float(target_data.get('spiegel_durchmesser_mm', 0.0) or 0.0)

        def find_ring_key(diam_mm):
            for k, v in ringe_mm.items():
                if abs(float(v) - diam_mm) < 0.15:
                    return str(k)
            return None

        # Äußerster Ring
        if '1' in ringe_mm:
            aussen_key, aussen_mm = '1', float(ringe_mm['1'])
        elif ringe_mm:
            aussen_key, aussen_mm = max(
                ((str(k), float(v)) for k, v in ringe_mm.items()),
                key=lambda item: item[1]
            )
        else:
            aussen_key, aussen_mm = '1', (spiegel_raw * 2.0 if spiegel_raw > 0 else 100.0)

        # Haupt-Referenzring (Schritte 1-8): Spiegel ODER automatisch gewählter Ring (~72% vom Außenring)
        if spiegel_raw > 0.0:
            anchor_mm = spiegel_raw
            ring_k = find_ring_key(anchor_mm)
            anchor_label = f"Schwarzer Spiegel ({ring_k}er-Ring)" if ring_k else "Schwarzer Spiegel"
            anchor_short = f"Spiegel ({ring_k}er)" if ring_k else "Spiegel"
            anchor_is_line = False
        elif ringe_mm:
            anchor_key, anchor_mm = min(
                ((str(k), float(v)) for k, v in ringe_mm.items()),
                key=lambda item: abs(item[1] - aussen_mm * 0.72)
            )
            anchor_label = f"{anchor_key}er-Ring"
            anchor_short = f"{anchor_key}er-Ring"
            anchor_is_line = True
        else:
            anchor_mm, anchor_label, anchor_short, anchor_is_line = 30.5, "Referenzring", "Referenz", True

        neun_mm = float(ringe_mm.get('9', anchor_mm * 0.5))
        sechs_mm = float(ringe_mm.get('6', anchor_mm * 1.5))

        return {
            'anchor_mm': anchor_mm,
            'anchor_label': anchor_label,
            'anchor_short': anchor_short,
            'anchor_is_line': anchor_is_line,
            'neun_mm': neun_mm,
            'sechs_mm': sechs_mm,
            'aussen_mm': aussen_mm,
            'aussen_label': f"{aussen_key}er-Ring",
        }

    def update_calibration_instruction(self):
        """Aktualisiert die Anweisungen für den Benutzer, je nachdem, wie viele Klicks schon erfolgt sind."""
        d_config = self.app.package_data['config']
        targets = self.app.package_data['targets']
        aktive_scheibe = d_config.get('Zielscheibe', 'aktive_scheibe', fallback='Luftpistole_10m')
        rings = self._get_calib_rings(targets.get(aktive_scheibe, {}))

        anchor = rings['anchor_label']
        aussen = rings['aussen_label']

        steps = [
            f"1/20: {anchor} -> LINKER Rand",
            f"2/20: {anchor} -> RECHTER Rand",
            f"3/20: {anchor} -> OBERER Rand",
            f"4/20: {anchor} -> UNTERER Rand",
            f"5/20: {anchor} -> DIAGONAL LINKS OBEN",
            f"6/20: {anchor} -> DIAGONAL RECHTS UNTEN",
            f"7/20: {anchor} -> DIAGONAL RECHTS OBEN",
            f"8/20: {anchor} -> DIAGONAL LINKS UNTEN",
            "9/20: 9er-Ring -> LINKER Rand",
            "10/20: 9er-Ring -> RECHTER Rand",
            "11/20: 9er-Ring -> OBERER Rand",
            "12/20: 9er-Ring -> UNTERER Rand",
            "13/20: 6er-Ring -> LINKER Rand",
            "14/20: 6er-Ring -> RECHTER Rand",
            "15/20: 6er-Ring -> OBERER Rand",
            "16/20: 6er-Ring -> UNTERER Rand",
            f"17/20: {aussen} (Außenring) -> LINKER Rand",
            f"18/20: {aussen} (Außenring) -> RECHTER Rand",
            f"19/20: {aussen} (Außenring) -> OBERER Rand",
            f"20/20: {aussen} (Außenring) -> UNTERER Rand",
        ]
        
        if len(self.app.calib_points) < len(steps):
            self.app.print_log("KALIBRIERUNG", steps[len(self.app.calib_points)], show_gui=True)
            self.app.lbl_coords.config(text=f"Aktion: {steps[len(self.app.calib_points)]}")
        else:
            valid_count = sum(1 for p in self.app.calib_points if p is not None)
            ok = messagebox.askyesno(
                "Kalibrierung abschließen",
                f"Alle 20 Schritte erfasst ({valid_count} gesetzte Punkte).\n\n"
                "Bist du mit allen Punkten zufrieden und möchtest die Werkbank öffnen?\n\n"
                "• [Ja] = Weiter zur Werkbank\n"
                "• [Nein] = Letzten Punkt rückgängig machen"
            )
            if ok:
                self.finish_calibration()
            else:
                self.undo_calibration_click()

    def handle_calibration_click(self, event):
        """Sammelt die Klicks des Benutzers und löst ein Neuzeichnen aus."""
        if getattr(self.app, 'base_combined_img', None) is None or not hasattr(self.app, 'current_scale'):
            return
            
        x, y = event.x, event.y
        img_h, img_w = self.app.base_combined_img.shape[:2]
        if x < 0 or y < 0 or x >= img_w or y >= img_h: return

        # ---> FIX: Viewport-Offset (vp_x/vp_y) auf die Event-Koordinaten addieren! <---
        abs_x = x + getattr(self.app, 'last_vp_x', 0)
        abs_y = y + getattr(self.app, 'last_vp_y', 0)

        is_left = (abs_x < self.app.current_img_w)
        raw_x = abs_x if is_left else (abs_x - self.app.current_img_w)
        
        real_x = round(raw_x / self.app.current_scale, 4)
        real_y = round(abs_y / self.app.current_scale, 4)
        
        self.app.calib_points.append((real_x, real_y))
        
        schritt = len(self.app.calib_points)
        self.app.print_log("KALIB", f"✓ Punkt {schritt}/20 gesetzt bei (X: {real_x}, Y: {real_y})", show_gui=True)
        
        self.app.renderer.update_image_display()
        self.update_calibration_instruction()

    def finish_calibration(self):
        """Berechnet aus den gesammelten Punkten die Empfehlungen inkl. Best-Fit Validierung."""
        self.app.calib_mode_active = False
        #self.app.btn_calib_assist.config(bg="#8e44ad", text="📏 Kalibrierung")
        self.app.clear_context_actions()
        self.app.lbl_image.config(cursor="")
        
        coupled_data = getattr(self, 'coupled_calib_data', None)

        if not coupled_data and len(self.app.calib_points) not in [16, 20]:
            self.app.print_log("KALIB", "Falsche Anzahl Punkte gesammelt. Abbruch.", show_gui=True)
            return

        d_config = self.app.package_data['config']
        targets = self.app.package_data['targets']
        aktive_scheibe = d_config.get('Zielscheibe', 'aktive_scheibe', fallback='Luftpistole_10m')

        if aktive_scheibe not in targets:
            messagebox.showerror("Fehler", f"Scheibe '{aktive_scheibe}' nicht in zielscheiben.json gefunden!")
            return

        target_data = targets[aktive_scheibe]
        side = self.app.active_camera_var.get()
        ctx = getattr(self.app, 'current_context', None)

        if coupled_data:
            spiegel_mm = neun_mm = sechs_mm = aussen_mm = 0.0
            anchor_short = ""
            anchor_offset = halbe_linie = 0.0
            spiegel_l = spiegel_r = spiegel_o = spiegel_u = None
            diag1_o = diag1_u = diag2_o = diag2_u = None
            neun_l = neun_r = neun_o = neun_u = None
            sechs_l = sechs_r = sechs_o = sechs_u = None
            aussen_l = aussen_r = aussen_o = aussen_u = None
            has_sechs = False

            meta = (getattr(self.app, 'original_match_data', None) or {}).get('metadata', {})
            c_meta = meta.get('center_l' if side == 'left' else 'center_r')
            if c_meta and len(c_meta) == 2:
                init_cx, init_cy = float(c_meta[0]), float(c_meta[1])
            elif ctx and ctx.nullpunkt:
                init_cx, init_cy = float(ctx.nullpunkt[0]), float(ctx.nullpunkt[1])
            else:
                init_cx = float(np.mean([p['px'][0] for p in coupled_data]))
                init_cy = float(np.mean([p['px'][1] for p in coupled_data]))
        else:
            try:
                rings = self._get_calib_rings(target_data)
                spiegel_mm = rings['anchor_mm']
                neun_mm = rings['neun_mm']
                sechs_mm = rings['sechs_mm']
                aussen_mm = rings['aussen_mm']
                anchor_short = rings['anchor_short']
                anchor_offset = float(target_data.get('linienstaerke_mm', 0.2)) / 2.0 if rings['anchor_is_line'] else 0.0
                halbe_linie = float(target_data.get('linienstaerke_mm', 0.2)) / 2.0
            except ValueError:
                messagebox.showerror("Fehler", "Ungültige Millimeter-Werte in der zielscheiben.json!")
                return

            pts = self.app.calib_points
            valid_pts = [p for p in pts if p is not None]
            if len(valid_pts) < 4:
                messagebox.showwarning("Zu wenige Punkte", "Bitte setze mindestens 4 gültige Kalibrierungspunkte!")
                self.app.calib_points = []
                self.app.renderer.update_image_display()
                return

            spiegel_l, spiegel_r, spiegel_o, spiegel_u = pts[0], pts[1], pts[2], pts[3]
            diag1_o, diag1_u, diag2_o, diag2_u = pts[4], pts[5], pts[6], pts[7]
            neun_l, neun_r, neun_o, neun_u = pts[8], pts[9], pts[10], pts[11]

            if len(pts) == 20:
                sechs_l, sechs_r, sechs_o, sechs_u = pts[12], pts[13], pts[14], pts[15]
                aussen_l, aussen_r, aussen_o, aussen_u = pts[16], pts[17], pts[18], pts[19]
            else:
                sechs_l, sechs_r, sechs_o, sechs_u = None, None, None, None
                aussen_l, aussen_r, aussen_o, aussen_u = pts[12], pts[13], pts[14], pts[15]

            has_sechs = any(p is not None for p in (sechs_l, sechs_r, sechs_o, sechs_u))

            x_pair_centers = [(p1[0] + p2[0]) / 2.0 for p1, p2 in [
                (neun_l, neun_r), (spiegel_l, spiegel_r), (sechs_l, sechs_r), (aussen_l, aussen_r)
            ] if p1 is not None and p2 is not None]
            y_pair_centers = [(p1[1] + p2[1]) / 2.0 for p1, p2 in [
                (neun_o, neun_u), (spiegel_o, spiegel_u), (sechs_o, sechs_u), (aussen_o, aussen_u)
            ] if p1 is not None and p2 is not None]

            init_cx = float(np.mean(x_pair_centers)) if x_pair_centers else float(np.mean([p[0] for p in valid_pts]))
            init_cy = float(np.mean(y_pair_centers)) if y_pair_centers else float(np.mean([p[1] for p in valid_pts]))
        
        ## WAHRE physikalische Wertungsgrenzen (Außenkante der Linie = Radius + halbe Linienstärke)
        #r_9 = (neun_mm / 2.0) + halbe_linie
        #r_s = (spiegel_mm / 2.0) # Der Spiegel ist eine Hell/Dunkel-Kante ohne dicke Linie
        #r_a = (aussen_mm / 2.0) + halbe_linie
        #if sechs_l is not None:
        #    r_6 = (sechs_mm / 2.0) + halbe_linie
        #
        #p_9_x = abs(neun_r[0] - neun_l[0]) / 2.0
        #p_s_x = abs(spiegel_r[0] - spiegel_l[0]) / 2.0
        #p_a_x = abs(aussen_r[0] - aussen_l[0]) / 2.0
        #p_9_y = abs(neun_u[1] - neun_o[1]) / 2.0
        #p_s_y = abs(spiegel_u[1] - spiegel_o[1]) / 2.0
        #p_a_y = abs(aussen_u[1] - aussen_o[1]) / 2.0
        #
        #y_data_x = np.array([p_9_x / r_9, p_s_x / r_s, p_a_x / r_a])
        #y_data_y = np.array([p_9_y / r_9, p_s_y / r_s, p_a_y / r_a])

        #side = self.app.active_camera_var.get()
        seite_str = "links" if side == 'left' else "rechts"
        crop_sec = "Crop_Links" if side == 'left' else "Crop_Rechts"

        #ctx = getattr(self.app, 'current_context', None)
        frame_shape = None
        if ctx and ctx.ref_img is not None:
            frame_shape = ctx.ref_img.shape[:2]
        elif ctx and ctx.live_img is not None:
            frame_shape = ctx.live_img.shape[:2]

        cam_w, cam_h = Helfer.get_base_resolution(d_config, side, frame_shape)
        cut_l = max(0, d_config.getint(crop_sec, 'cut_left', fallback=0))
        cut_t = max(0, d_config.getint(crop_sec, 'cut_top', fallback=0))
        
        info_win = tk.Toplevel(self.app.root)
        info_win.title("Interaktive Kalibrierungs-Werkbank")
        
        info_win.lift()
        info_win.focus_force()
        
        sf = self.app.root.winfo_fpixels('1i') / 96.0
        
        # Tatsächliche Bildschirmhöhe ermitteln
        screen_h = info_win.winfo_screenheight()
        
        # Wir berechnen eine sichere Höhe (entweder 750 Pixel oder max. 85% des Bildschirms)
        target_h = min(int(750 * sf), int(screen_h * 0.85))
        
        info_win.geometry(f"{int(750 * sf)}x{target_h}")
        
        tk.Label(info_win, text="Kalibrierungs-Werkbank", font=("Arial", 12, "bold")).pack(pady=(10, 5))
        
        control_frame = tk.Frame(info_win)
        control_frame.pack(fill=tk.X, padx=15, pady=5)
        
        if getattr(self, 'loaded_cx', None) is not None:
            var_cx = tk.DoubleVar(value=round(self.loaded_cx, 2))
            var_cy = tk.DoubleVar(value=round(self.loaded_cy, 2))
            self.loaded_cx = None
            self.loaded_cy = None
        else:
            var_cx = tk.DoubleVar(value=round(init_cx, 2))
            var_cy = tk.DoubleVar(value=round(init_cy, 2))
            
        var_px_x = tk.DoubleVar(value=self.app.calib_x_var.get())
        var_px_y = tk.DoubleVar(value=self.app.calib_y_var.get())
        var_korr = tk.DoubleVar(value=self.app.calib_linsen_verzerrung_var.get())
        var_r4 = tk.DoubleVar(value=self.app.calib_linsen_verzerrung_r4_var.get())
        var_limit = tk.DoubleVar(value=self.app.calib_linsen_verzerrung_limit_var.get()) # <--- NEU
        var_off_x = tk.IntVar(value=self.app.calib_lens_offset_x_var.get())
        var_off_y = tk.IntVar(value=self.app.calib_lens_offset_y_var.get())

        # ---> NEU: Lock-Variablen für die UI <---
        lock_cx = tk.BooleanVar(value=False)
        lock_cy = tk.BooleanVar(value=False)
        lock_px_x = tk.BooleanVar(value=False)
        lock_px_y = tk.BooleanVar(value=False)
        lock_korr = tk.BooleanVar(value=False)  # <--- DIESE ZEILE HAT GEFEHLT!
        lock_r4 = tk.BooleanVar(value=False)
        lock_limit = tk.BooleanVar(value=False) # <--- NEU
        lock_off_x = tk.BooleanVar(value=False)
        lock_off_y = tk.BooleanVar(value=False)
        
        def build_param_row(parent, label, tk_var, res, step, lock_var, tooltip_key=None, tooltip_text=None):
            row = tk.Frame(parent)
            row.pack(fill=tk.X, pady=2)
            
            def toggle_lock():
                lock_var.set(not lock_var.get())
                btn_lock.config(text="🔒" if lock_var.get() else "🔓")
                recalculate()
                
            btn_lock = tk.Button(row, text="🔒" if lock_var.get() else "🔓", command=toggle_lock, font=("Segoe UI Emoji", 8), width=3, relief=tk.FLAT)
            btn_lock.pack(side=tk.LEFT, padx=(0, 2))
            ToolTip(btn_lock, "Fixiert diesen Parameter (🔒), sodass der Auto-Fit ihn nicht verändert.")
            
            lbl = tk.Label(row, text=label, width=17, anchor="w")
            lbl.pack(side=tk.LEFT)

            tip = PARAMETER_LEXIKON.get(tooltip_key) if tooltip_key else tooltip_text
            if tip:
                ToolTip(lbl, tip)
            
            def nudge(amount):
                if isinstance(tk_var, tk.IntVar):
                    tk_var.set(int(tk_var.get() + amount))
                else:
                    tk_var.set(round(tk_var.get() + amount, 13))
                recalculate()
                
            tk.Button(row, text="◀", command=lambda: nudge(-step), font=("Arial", 8), padx=2, pady=0).pack(side=tk.LEFT)
            entry = tk.Entry(row, textvariable=tk_var, width=12, justify="center")
            entry.pack(side=tk.LEFT, padx=5)
            tk.Button(row, text="▶", command=lambda: nudge(step), font=("Arial", 8), padx=2, pady=0).pack(side=tk.LEFT)
            
            entry.bind("<Return>", lambda e: recalculate())
            entry.bind("<FocusOut>", lambda e: recalculate())

        # UI-Aufrufe mit zugeordnetem Lock & Tooltip (Single Source of Truth aus HandbuchDeLuebs)
        build_param_row(control_frame, "Zentrum X (cx):", var_cx, 0.1, 0.2, lock_cx,
                        tooltip_text="Horizontale X-Koordinate des Zielscheiben-Mittelpunkts (Nullpunkt) in Pixeln.")
        build_param_row(control_frame, "Zentrum Y (cy):", var_cy, 0.1, 0.2, lock_cy,
                        tooltip_text="Vertikale Y-Koordinate des Zielscheiben-Mittelpunkts (Nullpunkt) in Pixeln.")
        build_param_row(control_frame, "Pixel pro mm X:", var_px_x, 0.001, 0.01, lock_px_x, tooltip_key="px_pro_mm")
        build_param_row(control_frame, "Pixel pro mm Y:", var_px_y, 0.001, 0.01, lock_px_y, tooltip_key="px_pro_mm")
        build_param_row(control_frame, "Linsen-Verzerr. (r2):", var_korr, 0.00001, 0.0001, lock_korr, tooltip_key="linsen_verzerrung")
        build_param_row(control_frame, "Linsen-Verzerr. (r4):", var_r4, 0.0000001, 0.000001, lock_r4, tooltip_key="linsen_verzerrung_r4")
        build_param_row(control_frame, "Optisches Limit (mm):", var_limit, 0.5, 1.0, lock_limit, tooltip_key="linsen_verzerrung_limit")
        build_param_row(control_frame, "Linsen-Offset X:", var_off_x, 1, 5, lock_off_x, tooltip_key="lens_offset_x")
        build_param_row(control_frame, "Linsen-Offset Y:", var_off_y, 1, 5, lock_off_y, tooltip_key="lens_offset_y")

        # 1. Den Rahmen für das Protokoll erstellen
        txt_frame = tk.LabelFrame(info_win, text="Protokoll & Validierung")
        txt_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=(0, 5))
        
        # 2. Die Scrollbar GEHÖRT in den Rahmen
        scrollbar = tk.Scrollbar(txt_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # 3. Das Textfeld GEHÖRT JETZT EBENFALLS in den Rahmen (txt_frame) und kriegt die Scrollbar zugewiesen!
        txt_log = tk.Text(txt_frame, font=("Consolas", 9), bg="#1e1e1e", fg="#00ff00", height=10, yscrollcommand=scrollbar.set)
        txt_log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=txt_log.yview)

        final_values = {}

        def recalculate(*args):
            cx = var_cx.get()
            cy = var_cy.get()
            px_mm_x = var_px_x.get()
            px_mm_y = var_px_y.get()
            avg_korrektur = var_korr.get()
            korr_r4 = var_r4.get()
            off_x = var_off_x.get()
            off_y = var_off_y.get()

            # 1. Immer durch die Single Source of Truth schleusen:
            r_limit_mm = Helfer.get_r_limit(targets, aktive_scheibe, config_limit_mm=var_limit.get())
            # 2. Falls das UI-Feld vorher noch auf 0.0 stand, direkt mit dem ermittelten Anker-Wert füllen:
            if var_limit.get() <= 0.0:
                var_limit.set(r_limit_mm)

            lens_cx, lens_cy = Helfer.get_optical_center(cam_w, cam_h, cut_l, cut_t, off_x, off_y)

            # Echte physikalische Soll-Radien aus der zielscheiben.json (Außenkanten)
            r_s = spiegel_mm / 2.0
            r_9 = neun_mm / 2.0
            r_a = aussen_mm / 2.0
            r_6 = sechs_mm / 2.0 if sechs_l is not None else 0.0

            def lock_str(lock_var):
                return " 🔒 (Fixiert)" if lock_var.get() else ""

            log_lines = []
            log_lines.append("AKTUELLE WERKZEUG-PARAMETER:")
            log_lines.append(f"  Zentrum (X/Y) : {cx:.2f}{lock_str(lock_cx)} / {cy:.2f}{lock_str(lock_cy)}")
            log_lines.append(f"  px_pro_mm (X) : {px_mm_x:.4f}{lock_str(lock_px_x)}")
            log_lines.append(f"  px_pro_mm (Y) : {px_mm_y:.4f}{lock_str(lock_px_y)}")
            log_lines.append(f"  Verzerrung r2 : {avg_korrektur:.4e}{lock_str(lock_korr)}")
            log_lines.append(f"  Verzerrung r4 : {korr_r4:.4e}{lock_str(lock_r4)}")
            log_lines.append(f"  Linsen-Offset : X:{off_x}{lock_str(lock_off_x)} / Y:{off_y}{lock_str(lock_off_y)}\n")

            if coupled_data:
                log_lines.append(f"GEKOPPELTE VALIDIERUNG ({len(coupled_data)} Trefferpaare | Ziel = Mittelwert L/R in mm):")
                log_lines.append("  Legende im Bild: 🟡 Gelb = Ist-Treffer (diese Kamera) | 🔴 Rot = Soll-Ziel (L/R-Mittelwert)")
                log_lines.append(f"  {'Nr':>3} | {'Soll (X, Y) mm':<17} | {'Ist (X, Y) mm':<17} | {'dX mm':>6} | {'dY mm':>6} | {'Abw.':>7}")

                true_cx, true_cy = Helfer.undistort_point_mm(
                    cx, cy, lens_cx, lens_cy, px_mm_x, px_mm_y, avg_korrektur, korr_r4, r_limit_mm
                )
                errs_mm = []
                for item in coupled_data:
                    px_pt = item['px']
                    soll_x, soll_y = item['soll_mm']
                    tk_x, tk_y = Helfer.undistort_point_mm(
                        px_pt[0], px_pt[1], lens_cx, lens_cy, px_mm_x, px_mm_y, avg_korrektur, korr_r4, r_limit_mm
                    )
                    ist_x, ist_y = tk_x - true_cx, tk_y - true_cy
                    dx_m, dy_m = ist_x - soll_x, ist_y - soll_y
                    err_m = math.hypot(dx_m, dy_m)
                    errs_mm.append(err_m)
                    soll_s = f"{soll_x:+6.2f}, {soll_y:+6.2f}"
                    ist_s = f"{ist_x:+6.2f}, {ist_y:+6.2f}"
                    log_lines.append(f"  #{item['nr']:>2d} | {soll_s:<17} | {ist_s:<17} | {dx_m:+6.2f} | {dy_m:+6.2f} | {err_m:5.2f}mm")

                log_lines.append("\n" + "=" * 50)
                log_lines.append(f"Ø 2D-ABWEICHUNG ZUM L/R-MITTELWERT : {np.mean(errs_mm):.2f} mm")
                log_lines.append(f"MAX. 2D-ABWEICHUNG                 : {np.max(errs_mm):.2f} mm")
            else:
                log_lines.append("BEST-FIT VALIDIERUNG (Theorie vs. Klick):")
                log_lines.append("(Minus = Klick war näher am Zentrum als berechnet)")

                err_sum_9 = None
                err_sum_6 = None
                err_sum_a = None
                spiegel_errs = []

                def validate_target_point(pt, r_soll, index):
                    true_cx, true_cy = Helfer.undistort_point_mm(cx, cy, lens_cx, lens_cy, px_mm_x, px_mm_y, avg_korrektur, korr_r4, r_limit_mm)
                    true_klick_x, true_klick_y = Helfer.undistort_point_mm(pt[0], pt[1], lens_cx, lens_cy, px_mm_x, px_mm_y, avg_korrektur, korr_r4, r_limit_mm)

                    dist_klick_mm = math.hypot(true_klick_x - true_cx, true_klick_y - true_cy)
                    offset_mm = anchor_offset if index < 8 else halbe_linie
                    dist_red_mm = dist_klick_mm + offset_mm

                    err_mm = dist_red_mm - r_soll
                    err_px = err_mm * ((px_mm_x + px_mm_y) / 2.0)

                    r_lens_klick = math.hypot(true_klick_x, true_klick_y)
                    print(f"📐 [LOG-CHECK #{index:02d}] r_soll={r_soll:.2f}mm | dist_red={dist_red_mm:.2f}mm | "
                          f"err={err_mm:+.2f}mm ({err_px:+.1f}px) | Abstand_zur_Linse={r_lens_klick:.2f}mm (Limit={r_limit_mm}mm)")

                    return err_px, err_mm

                def add_validation(section_name, mm_real, r_soll_val, labels, points, start_index):
                    nonlocal err_sum_9, err_sum_6, err_sum_a, log_lines
                    log_lines.append(f"\n▶ {section_name} ({mm_real} mm):")
                    valid_errs = []
                    for idx, (lbl, pt) in enumerate(zip(labels, points)):
                        if pt is None:
                            log_lines.append(f"  {lbl:<12} -> ⏭️ übersprungen")
                            continue
                        actual_index = start_index + idx
                        err_px, err_mm = validate_target_point(pt, r_soll_val, actual_index)
                        valid_errs.append(abs(err_mm))
                        log_lines.append(f"  {lbl:<12} -> Abweichung: {err_px:>+5.1f} px  |  {err_mm:>+6.2f} mm")

                    if start_index in (0, 4):
                        spiegel_errs.extend(valid_errs)
                    elif valid_errs:
                        avg = sum(valid_errs) / len(valid_errs)
                        if section_name == "9er-Ring": err_sum_9 = avg
                        elif section_name == "6er-Ring": err_sum_6 = avg
                        elif section_name == "Außenring": err_sum_a = avg

                add_validation("9er-Ring", neun_mm, r_9, ["Links", "Rechts", "Oben", "Unten"], [neun_l, neun_r, neun_o, neun_u], 8)
                add_validation(f"{anchor_short} (Achsen)", spiegel_mm, r_s, ["Links", "Rechts", "Oben", "Unten"], [spiegel_l, spiegel_r, spiegel_o, spiegel_u], 0)
                add_validation(f"{anchor_short} (Diag)", spiegel_mm, r_s, ["Links-Oben", "Rechts-Unten", "Rechts-Oben", "Links-Unten"], [diag1_o, diag1_u, diag2_o, diag2_u], 4)
                err_sum_s = (sum(spiegel_errs) / len(spiegel_errs)) if spiegel_errs else None

                if has_sechs:
                    add_validation("6er-Ring", sechs_mm, r_6, ["Links", "Rechts", "Oben", "Unten"], [sechs_l, sechs_r, sechs_o, sechs_u], 12)

                add_validation("Außenring", aussen_mm, r_a, ["Links", "Rechts", "Oben", "Unten"], [aussen_l, aussen_r, aussen_o, aussen_u], 16)

                def fmt_err(val):
                    return f"± {val:.2f} mm" if val is not None else "— (übersprungen)"

                log_lines.append("\n" + "=" * 50)
                log_lines.append("Ø ABSOLUTE FEHLERABWEICHUNG:")
                log_lines.append(f"  9er-Ring  : {fmt_err(err_sum_9)}")
                log_lines.append(f"  {anchor_short:<10}: {fmt_err(err_sum_s)}")
                if has_sechs:
                    log_lines.append(f"  6er-Ring  : {fmt_err(err_sum_6)}")
                log_lines.append(f"  Außenring : {fmt_err(err_sum_a)}")

            txt_log.config(state=tk.NORMAL)
            txt_log.delete(1.0, tk.END)
            txt_log.insert(tk.END, "\n".join(log_lines))
            txt_log.config(state=tk.DISABLED)

            final_values['cx'] = cx
            final_values['cy'] = cy
            final_values['px_x'] = px_mm_x
            final_values['px_y'] = px_mm_y
            final_values['korr'] = avg_korrektur
            final_values['r4'] = korr_r4
            final_values['limit'] = r_limit_mm
            final_values['off_x'] = off_x
            final_values['off_y'] = off_y
            final_values['log'] = log_lines

            info_win.lift()
            info_win.focus_force()

        def do_auto_fit():
            cx_center = var_cx.get()
            cy_center = var_cy.get()

            r_s = spiegel_mm / 2.0
            r_9 = neun_mm / 2.0
            r_a = aussen_mm / 2.0
            r_6 = sechs_mm / 2.0 if sechs_l is not None else 0.0

            # 1. Immer durch die Single Source of Truth schleusen:
            r_limit_mm = Helfer.get_r_limit(targets, aktive_scheibe, config_limit_mm=var_limit.get())
            # 2. Falls das UI-Feld vorher noch auf 0.0 stand, direkt mit dem ermittelten Anker-Wert füllen:
            if var_limit.get() <= 0.0:
                var_limit.set(r_limit_mm)

            locks = [
                lock_cx.get(), lock_cy.get(),
                lock_px_x.get(), lock_px_y.get(),
                lock_korr.get(), lock_r4.get(),
                lock_off_x.get(), lock_off_y.get()
            ]

            # ---> FIX: Startwerte IMMER vom aktuellen UI-Zustand nehmen! <---
            params = [
                float(var_cx.get()), 
                float(var_cy.get()),
                float(var_px_x.get()),
                float(var_px_y.get()),
                float(var_korr.get()),
                float(var_r4.get()),
                float(var_off_x.get()),
                float(var_off_y.get())
            ]

            raw_targets = [
                (neun_l, r_9, 8), (neun_r, r_9, 9), (neun_o, r_9, 10), (neun_u, r_9, 11),
                (spiegel_l, r_s, 0), (spiegel_r, r_s, 1), (spiegel_o, r_s, 2), (spiegel_u, r_s, 3),
                (diag1_o, r_s, 4), (diag1_u, r_s, 5), (diag2_o, r_s, 6), (diag2_u, r_s, 7),
                (sechs_l, r_6, 12), (sechs_r, r_6, 13), (sechs_o, r_6, 14), (sechs_u, r_6, 15),
                (aussen_l, r_a, 16), (aussen_r, r_a, 17), (aussen_o, r_a, 18), (aussen_u, r_a, 19)
            ]
            calib_targets = [(pt, r_val, idx) for pt, r_val, idx in raw_targets if pt is not None]
            
            #if sechs_l is not None:
            #    calib_targets.extend([
            #        (sechs_l, r_6, 12), (sechs_r, r_6, 13), (sechs_o, r_6, 14), (sechs_u, r_6, 15)
            #    ])

            def cost_function(p):
                c_x, c_y, p_x, p_y, k2, k4, ox, oy = p
                
                # Weichere Physik-Schranke, die auf das dynamische r_limit_mm aufbaut
                r_lim_sq = r_limit_mm ** 2
                der_edge = 1.0 + 3.0 * k2 * r_lim_sq + 5.0 * k4 * (r_lim_sq ** 2)
                if der_edge < 0.05: return 1e9  # Verhindert, dass die Linse sich umkehrt
                
                #l_cx = (cam_w / 2.0) - cut_l + ox
                #l_cy = (cam_h / 2.0) - cut_t + oy
                l_cx, l_cy = Helfer.get_optical_center(cam_w, cam_h, cut_l, cut_t, ox, oy)
                true_cx, true_cy = Helfer.undistort_point_mm(c_x, c_y, l_cx, l_cy, p_x, p_y, k2, k4, r_limit_mm)
                
                total_loss = 0.0
                if coupled_data:
                    for item in coupled_data:
                        px_pt = item['px']
                        soll_x, soll_y = item['soll_mm']
                        tk_x, tk_y = Helfer.undistort_point_mm(
                            px_pt[0], px_pt[1], l_cx, l_cy, p_x, p_y, k2, k4, r_limit_mm
                        )
                        dx_m = (tk_x - true_cx) - soll_x
                        dy_m = (tk_y - true_cy) - soll_y
                        total_loss += (dx_m ** 2 + dy_m ** 2)
                else:
                    for pt, r_target, index in calib_targets:
                        true_klick_x, true_klick_y = Helfer.undistort_point_mm(pt[0], pt[1], l_cx, l_cy, p_x, p_y, k2, k4, r_limit_mm)
                        dist_klick_mm = math.hypot(true_klick_x - true_cx, true_klick_y - true_cy)

                        offset_mm = anchor_offset if index < 8 else halbe_linie
                        dist_red_mm = dist_klick_mm + offset_mm

                        err_mm = dist_red_mm - r_target
                        weight = 4.0 if 8 <= index <= 11 else (1.2 if 0 <= index <= 3 else (0.8 if 4 <= index <= 7 else 2.0))
                        total_loss += weight * (err_mm ** 2)
                
                total_loss += 0.0000005 * (ox**2 + oy**2)
                return total_loss

            # Dynamische Skalierung an r_limit_mm (funktioniert für 10m, 25m, 50m & 100m identisch)
            r_ref = max(10.0, float(r_limit_mm))
            step_r2 = 0.05 / (r_ref ** 2)   # Start-Schritt ≈ 5 % Randverzerrung
            step_r4 = 0.05 / (r_ref ** 4)   # Start-Schritt ≈ 5 % Randverzerrung
            max_r2  = 2.0  / (r_ref ** 2)   # Physikalische Obergrenze
            max_r4  = 2.0  / (r_ref ** 4)

            steps = [0.4, 0.4, 0.05, 0.05, step_r2, step_r4, 8.0, 8.0]
            best_loss = cost_function(params)
            
            print("\n" + "="*50)
            print(f"🚀 AUTO-FIT START | Init-Loss: {best_loss:.4f} | r_ref={r_ref:.1f}mm")
            print("="*50)

            for cascade in range(7):
                improved = True
                iters = 0
                while improved and iters < 80:
                    improved = False
                    iters += 1
                    
                    for i in range(len(params)):
                        if locks[i]: continue 
                        
                        orig_val = params[i]
                        step = steps[i]
                        
                        for direction in (-1.0, 1.0):
                            cand_val = orig_val + direction * step
                            
                            # Dynamische Verzerrungs-Schranken
                            if i == 4: cand_val = max(-max_r2, min(max_r2, cand_val))
                            elif i == 5: cand_val = max(-max_r4, min(max_r4, cand_val))
                            elif i in (6, 7): cand_val = max(-300.0, min(300.0, cand_val))
                            
                            params[i] = cand_val
                            loss = cost_function(params)
                            
                            if loss < best_loss - 1e-10:
                                best_loss = loss
                                orig_val = cand_val
                                improved = True
                                break
                            else:
                                params[i] = orig_val

                    for direction in (-1.0, 1.0):
                        old_p = params[:]
                        if not locks[2]: params[2] += direction * steps[2] * 0.5
                        if not locks[3]: params[3] += direction * steps[3] * 0.5
                        if not locks[4]: params[4] = max(-max_r2, min(max_r2, params[4] - direction * steps[4] * 0.8))
                        if not locks[5]: params[5] = max(-max_r4, min(max_r4, params[5] + direction * steps[5] * 0.8))
                        
                        loss = cost_function(params)
                        if loss < best_loss - 1e-10:
                            best_loss = loss
                            improved = True
                        else:
                            params = old_p

                print(f"🏁 Cascade {cascade+1}/7: Loss={best_loss:.4f} | px={params[2]:.4f} | r2={params[4]:.4e} | r4={params[5]:.4e}")
                steps = [s * 0.4 for s in steps]

            print("="*50 + "\n")

            var_cx.set(round(params[0], 2))
            var_cy.set(round(params[1], 2))
            var_px_x.set(round(params[2], 4))
            var_px_y.set(round(params[3], 4))
            var_korr.set(round(params[4], 10))
            var_r4.set(round(params[5], 13))
            var_off_x.set(int(round(params[6])))
            var_off_y.set(int(round(params[7])))
            
            recalculate()

        def apply_preview():
            # Wenn du den Cache erzwingen willst, lösche ihn kurz:
            if hasattr(self.app, 'cached_static_layer'):
                delattr(self.app, 'cached_static_layer')
            self.app._is_loading = True
            try:
                # ---> LUXUS-FEATURE: Ansicht erzwingen, damit man das Ergebnis sofort sieht <---
                #self.app.view_mode_var.set(5)
                #self.app.show_target_rings_var.set(True)
                
                self.app.calib_x_var.set(final_values['px_x'])
                self.app.calib_y_var.set(final_values['px_y'])
                self.app.calib_linsen_verzerrung_var.set(final_values['korr']) 
                self.app.calib_linsen_verzerrung_r4_var.set(final_values['r4']) 
                self.app.calib_lens_offset_x_var.set(final_values['off_x']) 
                self.app.calib_lens_offset_y_var.set(final_values['off_y']) 
                self.app.calib_linsen_verzerrung_limit_var.set(final_values['limit'])
                
                side = self.app.active_camera_var.get()
                seite_str = "links" if side == 'left' else "rechts"
                if hasattr(self.app, 'package_data') and self.app.package_data and 'config' in self.app.package_data:
                    d_config = self.app.package_data['config']
                    #targets = self.app.package_data['targets']
                    d_config.set('Kameras', f'px_pro_mm_x_{seite_str}', str(final_values['px_x']))
                    d_config.set('Kameras', f'px_pro_mm_y_{seite_str}', str(final_values['px_y']))
                    d_config.set('Kameras', f'linsen_verzerrung_{seite_str}', str(final_values['korr']))
                    d_config.set('Kameras', f'linsen_verzerrung_{seite_str}_r4', str(final_values['r4']))
                    d_config.set('Kameras', f'lens_offset_x_{seite_str}', str(final_values['off_x']))
                    d_config.set('Kameras', f'lens_offset_y_{seite_str}', str(final_values['off_y']))
                    d_config.set('Kameras', f'linsen_verzerrung_limit_{seite_str}', str(final_values['limit']))
            finally:
                self.app._is_loading = False
                
            center_key = 'center_l' if side == 'left' else 'center_r'
            if getattr(self.app, 'original_match_data', None) is None:
                self.app.original_match_data = {}
            if 'metadata' not in self.app.original_match_data:
                self.app.original_match_data['metadata'] = {}
                
            self.app.original_match_data['metadata'][center_key] = [final_values['cx'], final_values['cy']]
            
            if hasattr(self.app, 'package_data') and self.app.package_data and 'config' in self.app.package_data:
                d_config = self.app.package_data['config']
                #targets = self.app.package_data['targets']
                d_dm = DummyDateiManager(self.app)
                d_sm = StateManager(d_config, d_dm)
                d_sm.set_nullpunkt(side, final_values['cx'], final_values['cy'])
            
            
            if hasattr(self.app, 'labor_context') and self.app.labor_context:
                self.app.labor_context.original_match_data = self.app.original_match_data
                self.app.labor_context.reset()
            
            self.app.process_and_display()
            #self.app.renderer.update_image_display(full_rebuild=True, push_to_gui=True)
            
            info_win.lift()
            info_win.focus_force()

        def apply_and_close():
            self.coupled_calib_data = None
            self.app.coupled_calib_data = None
            self.app.calib_points = []
            apply_preview()
            self.app.print_log("SYSTEM", "✅ Kalibrierungswerte aus der Werkbank übernommen!", show_gui=True)
            info_win.destroy()
            
        def cancel_and_close():
            self.coupled_calib_data = None
            self.app.coupled_calib_data = None
            self.app.calib_points = []
            self.app.renderer.update_image_display()
            info_win.destroy()
            
        info_win.protocol("WM_DELETE_WINDOW", cancel_and_close)

        def copy_to_clipboard():
            self.app.root.clipboard_clear()
            self.app.root.clipboard_append("\n".join(final_values['log']))
            tk.messagebox.showinfo("Kopiert", "Das aktuelle Protokoll wurde in die Zwischenablage kopiert!", parent=info_win)
            
        def export_points():
            if coupled_data:
                messagebox.showinfo(
                    "Hinweis",
                    "Der JSON-Export ist für die 20-Punkte-Ringliste gedacht.\n"
                    "Die gekoppelten Trefferpaare werden immer frisch aus dem Match-ZIP berechnet.",
                    parent=info_win
                )
                return
            match_name = "MATCH_Unbekannt"
            if getattr(self.app, 'current_zip_path', None):
                match_name = os.path.basename(self.app.current_zip_path).replace('.zip', '')
                
            side = self.app.active_camera_var.get()
            seite_str = "Links" if side == 'left' else "Rechts"
            
            default_filename = f"kalibrierung_{match_name}_{seite_str}.json"

            filepath = filedialog.asksaveasfilename(
                title="Kalibrierung speichern", 
                defaultextension=".json", 
                initialfile=default_filename,
                filetypes=[("JSON", "*.json")]
            )
            if filepath:
                try:
                    d_config = self.app.package_data['config']
                    #targets = self.app.package_data['targets']
                    aktive_scheibe_str = d_config.get('Zielscheibe', 'aktive_scheibe', fallback='Unbekannt')
                    
                    export_data = {
                        "points": self.app.calib_points,
                        "params": {
                            "px_x": var_px_x.get(),
                            "px_y": var_px_y.get(),
                            "korr": var_korr.get(),
                            "korr_r4": var_r4.get(),
                            "limit": var_limit.get(),
                            "off_x": var_off_x.get(),
                            "off_y": var_off_y.get(),
                            "cx": var_cx.get(),               
                            "cy": var_cy.get(),               
                            "zielscheibe": aktive_scheibe_str
                        }
                    }
                    with open(filepath, "w") as f:
                        json.dump(export_data, f, indent=4)
                    tk.messagebox.showinfo("Erfolg", "Punkte und Parameter erfolgreich gespeichert!", parent=info_win)
                except Exception as e:
                    tk.messagebox.showerror("Fehler", f"Speichern fehlgeschlagen:\n{e}", parent=info_win)
        
        btn_frame_top = tk.Frame(control_frame)
        btn_frame_top.pack(fill=tk.X, pady=10)
        tk.Button(btn_frame_top, text="🤖 Auto-Fit (aus Klicks) ausführen", command=do_auto_fit, bg="#e67e22", fg="white", font=("Arial", 9, "bold")).pack(side=tk.LEFT)
        tk.Button(btn_frame_top, text="💾 Speichern / Exportieren", command=export_points, bg="#8e44ad", fg="white", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=10)
        
        pin_var = tk.BooleanVar(value=False)
        def toggle_pin():
            info_win.attributes('-topmost', pin_var.get())
            
        tk.Checkbutton(btn_frame_top, text="📌 Oben anpinnen", variable=pin_var, command=toggle_pin, font=("Arial", 9)).pack(side=tk.RIGHT, padx=10)
        
        btn_frame = tk.Frame(info_win)
        btn_frame.pack(pady=10)
        
        tk.Button(btn_frame, text="👁️ Übernehmen", command=apply_preview, bg="#3498db", fg="white", font=("Arial", 10, "bold")).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="✅ Schließen & Übernehmen", command=apply_and_close, bg="#27ae60", fg="white", font=("Arial", 10, "bold")).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="📋 Log kopieren", command=copy_to_clipboard, bg="#95a5a6", fg="white").pack(side=tk.LEFT, padx=5)
        
        if getattr(self, 'skip_initial_autofit', False):
            recalculate()
            self.skip_initial_autofit = False
        else:
            do_auto_fit()
            
        self.app.renderer.update_image_display()