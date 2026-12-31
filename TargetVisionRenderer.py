import cv2
import numpy as np
import time
import math
import os
from HelperDeLuebs import Helfer, OpticsProfile

class TargetVisionRenderer:
    def __init__(self, tracker):
        self.tracker = tracker
        
        # --- GUI State & Koordinaten ---
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.pad_x = 0
        self.pad_y = 0
        self.w_left_displayed = 0
        
        self.fps = 0.0
        self.prev_frame_time = time.time()
        
        self.msg_left = "System gestartet. Warte..."
        self.msg_right = "System gestartet. Warte..."
        
        # Button Koordinaten
        self.btn_left_coords = None
        self.btn_right_coords = None
        self.btn_edit_left_coords = None
        self.btn_edit_right_coords = None
        self.btn_center_left_coords = None
        self.btn_center_right_coords = None        
        self.btn_exit_coords = None
        self.btn_hilfe_coords = None
        self.btn_zip_coords = None
        self.btn_highscore_coords = None
        self.btn_save_coords = None
        self.btn_labor_coords = None
        self.btn_rings_coords = None
        
        self.btn_single_view_coords = None
        self.single_view_active = False
        
        self.show_all_rings = False
        self.zoom_animation = {'left': None, 'right': None}
        
        # Logo-Daten
        self.logo_rgb_pre = None
        self.logo_alpha = None
        self.logo_inv_alpha = None
        self.logo_h = 0
        self.logo_w = 0
        
        self.refresh_settings()
        self._init_logo()

    def refresh_settings(self):
        """Holt sich frische Anzeige-Parameter aus der Config"""
        config = self.tracker.config
        self.ringwertung_aktiv = config.getboolean('Zielscheibe', 'ringwertung_aktiv', fallback=False)
        self.serien_gruppierung = config.getint('Anzeige', 'serien_gruppierung', fallback=0)
        self.treffer_zoom = config.getfloat('Anzeige', 'treffer_zoom', fallback=3.0)
        self.treffer_anzeigedauer = config.getfloat('Anzeige', 'treffer_anzeigedauer', fallback=4.0)
        self.nachkommastellen = config.getint('Zielscheibe', 'ringwertung_nachkommastellen', fallback=1)

        dm = getattr(self.tracker, 'dm', None)
        targets = dm.load_targets() if dm else {}
        sm_shapes = getattr(getattr(self.tracker, 'sm', None), 'frame_shapes', {})

        self.optics = {
            side: OpticsProfile.from_config(
                config, side, targets=targets,
                frame_shape=sm_shapes.get(side),
                use_official_caliber=True
            )
            for side in ('left', 'right')
        }

    def _init_logo(self):
        """Lädt und skaliert das Logo einmalig beim Start"""
        logo_pfad = "logo.png"
        logo_skalierung = 0.45 
        if os.path.exists(logo_pfad):
            logo_img = cv2.imread(logo_pfad, cv2.IMREAD_UNCHANGED)
            if logo_img is not None and logo_img.shape[2] == 4:
                if logo_skalierung != 1.0:
                    new_w = int(logo_img.shape[1] * logo_skalierung)
                    new_h = int(logo_img.shape[0] * logo_skalierung)
                    logo_img = cv2.resize(logo_img, (new_w, new_h), interpolation=cv2.INTER_AREA)

                self.logo_h, self.logo_w = logo_img.shape[:2]
                alpha_kanal = (logo_img[:, :, 3] / 255.0).astype(np.float32)
                self.logo_alpha = np.dstack([alpha_kanal]*3)
                self.logo_inv_alpha = 1.0 - self.logo_alpha
                self.logo_rgb_pre = (logo_img[:, :, :3].astype(np.float32) * self.logo_alpha)
                self.tracker.log("SYSTEM", f"Logo ({self.logo_w}x{self.logo_h}) erfolgreich als Overlay geladen.")

    def trigger_zoom(self, side, frame):
        self.tracker.log("SYSTEM", f"🎬 ZOOM TRIGGER empfangen für {side.upper()}! (Config: {self.treffer_zoom}x)")
        if self.treffer_zoom <= 1.0:
            return
            
        side_shots = self.tracker.sm.get_shots_for_side(side)  # <--- BLEIBT SO
        if side_shots:
            new_shots = [s for s in side_shots if s.get('is_new', False)]
            candidates = new_shots if new_shots else [side_shots[-1]]
            best = max(candidates, key=lambda s: (s.get('raw_score', s.get('score', 0.0)), s.get('cv_score', 0.0)))
            self.zoom_animation[side] = {
                'start_time': time.time(),
                'target_x': best['pos'][0],
                'target_y': best['pos'][1],
                'duration': self.treffer_anzeigedauer,  # <--- BLEIBT SO
                'max_zoom': self.treffer_zoom,
                'frozen_frame': frame.copy() 
            }

    def set_message(self, side, text):
        if side == 'left' or side == 'SYSTEM':
            self.msg_left = text
        if side == 'right' or side == 'SYSTEM':
            self.msg_right = text

    #def enhance_color_for_display(self, frame):
    #    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.float32)
    #    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 1.5, 0, 255) 
    #    hsv[:, :, 2] = np.clip(hsv[:, :, 2] * 1.1, 0, 255) 
    #    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

#    def _draw_series_text(self, view, side, side_shots, start_x, frame_w, total_h):
#        if not self.ringwertung_aktiv or not side_shots:
#            return
#            
#        font = cv2.FONT_HERSHEY_SIMPLEX
#        font_scale = 0.6
#        thickness = 2
#        line_height = 25
#        margin_x = 15
#        
#        # Positionierung: Unten rechts über der Steuerungsleiste
#        # Wir berechnen dynamisch, wie hoch die Leiste darunter ist (wie beim FPS-Counter)
#        msg_for_bar = self.msg_left if side == 'left' else self.msg_right
#        (tw, _), _ = cv2.getTextSize(msg_for_bar, font, 0.5, 1)
#        bar_h = 65 if (tw > (frame_w - 340) and len(msg_for_bar) > 15) else 40
#        
#        start_y = total_h - bar_h - 15 
#        current_x = start_x + frame_w - margin_x
#        
#        if self.serien_gruppierung > 0:
#            # ---> Serien-Modus (z.B. in 3er Gruppen) <---
#            serien = []
#            aktuelle_serie = []
#            for shot in side_shots:
#                aktuelle_serie.append(shot.get('score', 0.0))
#                if len(aktuelle_serie) == self.serien_gruppierung:
#                    serien.append(sum(aktuelle_serie))
#                    aktuelle_serie = []
#            if aktuelle_serie:
#                serien.append(sum(aktuelle_serie))
#                
#            # Wir zeichnen die Serien von unten nach oben (neuste zuerst)
#            for idx, serie_sum in enumerate(reversed(serien)):
#                text = f"Serie {len(serien)-idx}: {serie_sum:.{self.nachkommastellen}f}"
#                (t_w, t_h), _ = cv2.getTextSize(text, font, font_scale, thickness)
#                
#                # Wenn wir oben ins Logo (oder den Rand) krachen -> Spalte wechseln
#                if start_y - (idx * line_height) < 80: 
#                    start_y = total_h - bar_h - 15 + (idx * line_height)
#                    current_x -= (t_w + 30)
#                    
#                draw_y = start_y - (idx * line_height)
#                draw_x = current_x - t_w
#                
#                # Kontur für perfekte Lesbarkeit
#                cv2.putText(view, text, (draw_x, draw_y), font, font_scale, (0,0,0), thickness+2, cv2.LINE_AA)
#                cv2.putText(view, text, (draw_x, draw_y), font, font_scale, (0,255,0), thickness, cv2.LINE_AA)
#        else:
#            # ---> Einzel-Schuss-Modus <---
#            for idx, shot in enumerate(reversed(side_shots)):
#                score = shot.get('score', 0.0)
#                text = f"S{len(side_shots)-idx}: {score:.{self.nachkommastellen}f}"
#                (t_w, t_h), _ = cv2.getTextSize(text, font, font_scale, thickness)
#                
#                if start_y - (idx * line_height) < 80: 
#                    start_y = total_h - bar_h - 15 + (idx * line_height)
#                    current_x -= (t_w + 20)
#                    
#                draw_y = start_y - (idx * line_height)
#                draw_x = current_x - t_w
#                
#                color = (0,255,0) if idx == 0 else (220,220,220)
#                cv2.putText(view, text, (draw_x, draw_y), font, font_scale, (0,0,0), thickness+2, cv2.LINE_AA)
#                cv2.putText(view, text, (draw_x, draw_y), font, font_scale, color, thickness, cv2.LINE_AA)

    def _draw_hud(self, combined_view, side, side_shots, orig_w, scaled_w_left, win_h, top_y=80):
        """Zeichnet die detaillierte Trefferliste (rechts) und die Serien-Balken (unten)"""
        if not self.ringwertung_aktiv or not side_shots:
            return
    
        # 1. Bestimme den Zeichenbereich für diese Kamera (oder 'all' bei Kopplung)
        if side == 'all':
            start_x = getattr(self, 'pad_x', 0)
            available_w = int(orig_w * self.scale_x)
            right_edge = start_x + available_w
        elif side == 'left':
            start_x = getattr(self, 'pad_x', 0)
            available_w = int(self.w_left_displayed * self.scale_x)
            right_edge = start_x + available_w
        else:
            start_x = getattr(self, 'pad_x', 0) + int(self.w_left_displayed * self.scale_x)
            available_w = int((orig_w - self.w_left_displayed) * self.scale_x)
            right_edge = start_x + available_w
    
        # ==========================================
        # TEIL 1: TREFFER-LISTE (HUD am Rand)
        # ==========================================
        font = cv2.FONT_HERSHEY_SIMPLEX
        start_y_hud = max(80, top_y)
        first_line_h = 46
        line_h = 25

        # Untere Schutzkante: lässt sicher Platz für 2-zeilige Leiste (65px) + blinkendes L/R (~45px) / Serien-Footer
        bottom_limit_y = win_h - 90
        avail_for_rest = bottom_limit_y - start_y_hud - first_line_h - 42
        max_items = max(1, 1 + (avail_for_rest // line_h))

        total_shots = len(side_shots)
        display_shots = side_shots[-max_items:] if total_shots > max_items else side_shots
        display_shots_rev = list(reversed(display_shots))

        # Dynamische Breite aus dem größten Treffer, der Summe und dem Titel berechnen
        titel = "Treffer (L+R)" if side == 'all' else ("Treffer (L)" if side == 'left' else "Treffer (R)")
        newest_num_txt = f"{total_shots}:"
        newest_score_txt = f"{display_shots_rev[0].get('score', 0.0):.{self.nachkommastellen}f}"
        gesamt = sum(s.get('score', 0.0) for s in side_shots)
        gesamt_val = f"{gesamt:.{self.nachkommastellen}f}"

        (w_titel, _), _ = cv2.getTextSize(titel, font, 0.5, 1)
        (w_n_num, _), _ = cv2.getTextSize(newest_num_txt, font, 0.95, 2)
        (w_n_score, _), _ = cv2.getTextSize(newest_score_txt, font, 1.3, 3)
        (w_ges_lbl, _), _ = cv2.getTextSize("Ges.:", font, 0.55, 1)
        (w_ges_val, _), _ = cv2.getTextSize(gesamt_val, font, 0.65, 2)

        score_col_offset = max(55, w_n_num + 14)
        content_w = max(w_titel, score_col_offset + w_n_score, w_ges_lbl + 10 + w_ges_val)
        box_w = content_w + 5

        #box_x = max(start_x + 10, right_edge - box_w - 10)
        
        ###BÜNDIG!!!###
        # ELA: Wenn rechts neben diesem Bild nur noch grauer Fensterrand liegt, bis zum Fensterrand ausweichen
        total_cam_right = getattr(self, 'pad_x', 0) + int(orig_w * self.scale_x)
        hud_right_edge = combined_view.shape[1] if right_edge >= total_cam_right - 2 else right_edge
        box_x = max(start_x + 10, hud_right_edge - box_w - 10)
        
        
        y_sum_line = start_y_hud + first_line_h + (len(display_shots_rev) - 1) * line_h + 10
        y_total = y_sum_line + 22

        # Transparente Box zeichnen
        x1, y1 = max(0, box_x - 10), max(0, start_y_hud - 25)
        x2, y2 = min(combined_view.shape[1], box_x + box_w), min(combined_view.shape[0], y_total + 10)
        if x2 > x1 and y2 > y1:
            roi = combined_view[y1:y2, x1:x2]
            dark_box = np.full(roi.shape, (20, 20, 20), dtype=np.uint8)
            cv2.addWeighted(roi, 0.6, dark_box, 0.4, 0, roi)

        cv2.putText(combined_view, titel, (box_x - 5, start_y_hud - 8), font, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.line(combined_view, (box_x - 5, start_y_hud - 2), (box_x + box_w - 5, start_y_hud - 2), (100, 100, 100), 1)

        for i, shot in enumerate(display_shots_rev):
            shot_num = total_shots - i
            score_val = shot.get('score', 0.0)
            text_color = (0, 255, 255) if score_val < 10.0 else (0, 255, 0)
            num_txt = f"{shot_num}:"
            score_str = f"{score_val:.{self.nachkommastellen}f}"

            if i == 0:
                y_pos = start_y_hud + 36
                cv2.putText(combined_view, num_txt, (box_x - 5, y_pos), font, 0.95, (255, 255, 255), 2, cv2.LINE_AA)
                cv2.putText(combined_view, score_str, (box_x - 5 + score_col_offset, y_pos), font, 1.3, text_color, 3, cv2.LINE_AA)
                if len(display_shots_rev) > 1:
                    cv2.line(combined_view, (box_x - 5, y_pos + 10), (box_x + box_w - 5, y_pos + 10), (70, 70, 70), 1)
            else:
                y_pos = start_y_hud + first_line_h + 20 + ((i - 1) * line_h)
                cv2.putText(combined_view, num_txt, (box_x - 5, y_pos), font, 0.5, (200, 200, 200), 1, cv2.LINE_AA)
                cv2.putText(combined_view, score_str, (box_x - 5 + score_col_offset, y_pos), font, 0.55, text_color, 1, cv2.LINE_AA)

        cv2.line(combined_view, (box_x - 5, y_sum_line), (box_x + box_w - 5, y_sum_line), (100, 100, 100), 1)
        cv2.putText(combined_view, "Ges.:", (box_x - 5, y_total), font, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(combined_view, gesamt_val, (box_x - 5 + w_ges_lbl + 10, y_total), font, 0.65, (50, 200, 255), 2, cv2.LINE_AA)
    
        # ==========================================
        # TEIL 2: SERIEN-BALKEN (Footer)
        # ==========================================
        if self.serien_gruppierung > 0:
            footer_y = combined_view.shape[0] - 65
            
            serien = [side_shots[i:i + self.serien_gruppierung] for i in range(0, len(side_shots), self.serien_gruppierung)]
            anzeige_serien = serien[-6:]
            
            block_w = 95 + (self.nachkommastellen * 15)
            total_blocks_w = len(anzeige_serien) * block_w
            cursor_x = start_x + (available_w - total_blocks_w) // 2
            
            # Transparenter Hintergrund für den Footer
            padding = 15
            box_x1 = max(0, cursor_x - padding)
            box_x2 = min(combined_view.shape[1], cursor_x + total_blocks_w - 20 + padding)
            box_y1 = max(0, footer_y - 25)
            box_y2 = min(combined_view.shape[0], footer_y + 10)
            
            if box_x2 > box_x1 and box_y2 > box_y1:
                roi = combined_view[box_y1:box_y2, box_x1:box_x2]
                dark_box = np.full(roi.shape, (20, 20, 20), dtype=np.uint8)
                cv2.addWeighted(roi, 0.6, dark_box, 0.4, 0, roi)
                
            for i, serie in enumerate(anzeige_serien):
                serien_index = len(serien) - len(anzeige_serien) + i + 1
                summe = sum(s.get('score', 0.0) for s in serie)
                
                is_active = (i == len(anzeige_serien) - 1) and (len(serie) < self.serien_gruppierung or len(side_shots) % self.serien_gruppierung == 0)
                
                color_label = (255, 255, 255) if is_active else (180, 180, 180)
                color_val = (50, 220, 255) if is_active else (220, 220, 220)
                
                cv2.putText(combined_view, f"S{serien_index}:", (cursor_x, footer_y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color_label, 1, cv2.LINE_AA)
                cv2.putText(combined_view, f"{summe:.{self.nachkommastellen}f}", (cursor_x + 35, footer_y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color_val, 2, cv2.LINE_AA)
                
                cursor_x += block_w
                
    def _get_single_view_side(self):
        """Bestimmt die aktive Kamera-Seite für die Großansicht (zuletzt gestarteter Zoom > active_view_side)."""
        anim_l = self.zoom_animation.get('left')
        anim_r = self.zoom_animation.get('right')
        if anim_l and anim_r:
            return 'left' if anim_l['start_time'] >= anim_r['start_time'] else 'right'
        if anim_l:
            return 'left'
        if anim_r:
            return 'right'
        view_side = getattr(self.tracker, 'active_view_side', 'left')
        return view_side if view_side in ('left', 'right') else 'left'

    def _needs_two_lines(self, msg, frame_w, show_single_btn=False):
        btn_reserve = 450 if show_single_btn else 340
        (tw, _), _ = cv2.getTextSize(msg, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        return tw > (frame_w - btn_reserve) and len(msg) > 15

    def draw_camera_overlay(self, view, side, start_x, frame_w, total_h, show_single_btn=False, bar_h=None):
        msg = self.msg_left if side == 'left' else self.msg_right
        
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.5
        thickness = 1
        btn_reserve = 450 if show_single_btn else 340
        max_text_w = frame_w - btn_reserve  # Platz für Reset, Edit, Zentrum (+ optional Einzel/Split)
        #max_text_w = frame_w - 340  # Platz lassen für Reset, Edit, Zentrum Buttons (~330px)
        
        (text_w, text_h), _ = cv2.getTextSize(msg, font, font_scale, thickness)
        
        line1 = msg
        line2 = ""
        is_two_lines = False
        
        if text_w > max_text_w and len(msg) > 15:
            words = msg.split(' ')
            l1, l2 = "", ""
            for word in words:
                test_l1 = (l1 + " " + word).strip()
                (tw, _), _ = cv2.getTextSize(test_l1, font, font_scale, thickness)
                if tw <= max_text_w:
                    l1 = test_l1
                else:
                    l2 = (l2 + " " + word).strip()
            if l2:
                line1 = l1
                line2 = l2
                is_two_lines = True
            else:
                mid = len(msg) // 2
                line1 = msg[:mid]
                line2 = msg[mid:]
                is_two_lines = True

        # Dynamische Leisten-Höhe: 40px (1 Zeile) oder 65px (2 Zeilen) -> Springt direkt ins Auge!
        if bar_h is None:
            bar_h = 65 if is_two_lines else 40
        cv2.rectangle(view, (start_x, total_h - bar_h), (start_x + frame_w, total_h), (30, 30, 30), -1)
        
        if is_two_lines:
            cv2.putText(view, line1, (start_x + 10, total_h - 38), font, font_scale, (220, 220, 220), thickness, cv2.LINE_AA)
            cv2.putText(view, line2, (start_x + 10, total_h - 15), font, font_scale, (220, 220, 220), thickness, cv2.LINE_AA)
        else:
            cv2.putText(view, line1, (start_x + 10, total_h - 15), font, font_scale, (220, 220, 220), thickness, cv2.LINE_AA)
        
        bx1, by1 = start_x + frame_w - 110, total_h - 35
        bx2, by2 = start_x + frame_w - 10, total_h - 5
        cv2.rectangle(view, (bx1, by1), (bx2, by2), (70, 70, 180), -1)
        cv2.rectangle(view, (bx1, by1), (bx2, by2), (255, 255, 255), 1)
        cv2.putText(view, "Reset", (bx1 + 25, by1 + 20), font, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        
        ex1, ey1 = start_x + frame_w - 220, total_h - 35
        ex2, ey2 = start_x + frame_w - 120, total_h - 5
        cv2.rectangle(view, (ex1, ey1), (ex2, ey2), (70, 150, 70), -1)
        cv2.rectangle(view, (ex1, ey1), (ex2, ey2), (255, 255, 255), 1)
        cv2.putText(view, "Edit", (ex1 + 35, ey1 + 20), font, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        
        cx1, cy1 = start_x + frame_w - 330, total_h - 35
        cx2, cy2 = start_x + frame_w - 230, total_h - 5
        cv2.rectangle(view, (cx1, cy1), (cx2, cy2), (180, 130, 70), -1) 
        cv2.rectangle(view, (cx1, cy1), (cx2, cy2), (255, 255, 255), 1)
        cv2.putText(view, "Zentrum", (cx1 + 15, cy1 + 20), font, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        
        if show_single_btn:
            sx1, sy1 = start_x + frame_w - 440, total_h - 35
            sx2, sy2 = start_x + frame_w - 340, total_h - 5
            s_color = (160, 90, 160) if self.single_view_active else (95, 95, 95)
            s_label = "Split" if self.single_view_active else "Einzel"
            cv2.rectangle(view, (sx1, sy1), (sx2, sy2), s_color, -1)
            cv2.rectangle(view, (sx1, sy1), (sx2, sy2), (255, 255, 255), 1)
            (sw, _), _ = cv2.getTextSize(s_label, font, 0.5, 1)
            cv2.putText(view, s_label, (sx1 + (100 - sw) // 2, sy1 + 20), font, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
            self.btn_single_view_coords = (sx1, sy1, sx2, sy2)
        
        if side == 'left':
            self.btn_left_coords = (bx1, by1, bx2, by2)
            self.btn_edit_left_coords = (ex1, ey1, ex2, ey2)
            self.btn_center_left_coords = (cx1, cy1, cx2, cy2)
        else:
            self.btn_right_coords = (bx1, by1, bx2, by2)
            self.btn_edit_right_coords = (ex1, ey1, ex2, ey2) 
            self.btn_center_right_coords = (cx1, cy1, cx2, cy2)

    #def update_gui(self, frame_l, frame_r, blink_state):
    #    def prepare_disp(f, use_cam):
    #        if not use_cam or f is None: return f
    #        #if self.darstellung_ohne_weissabgleich:
    #        #    return self.enhance_color_for_display(f)
    #        return f
    #
    #    disp_l_live = prepare_disp(frame_l, self.tracker.nutze_kamera_links)
    #    disp_r_live = prepare_disp(frame_r, self.tracker.nutze_kamera_rechts)
    #    
    #    anim_l = self.zoom_animation.get('left')
    #    disp_l_frozen = prepare_disp(anim_l['frozen_frame'], self.tracker.nutze_kamera_links) if (anim_l and anim_l.get('frozen_frame') is not None) else disp_l_live
    #        
    #    anim_r = self.zoom_animation.get('right')
    #    disp_r_frozen = prepare_disp(anim_r['frozen_frame'], self.tracker.nutze_kamera_rechts) if (anim_r and anim_r.get('frozen_frame') is not None) else disp_r_live
    
    def update_gui(self, frame_l, frame_r, blink_state):
        dual_cam = bool(self.tracker.nutze_kamera_links and self.tracker.nutze_kamera_rechts)
        coupled = bool(getattr(self.tracker.sm, 'kamera_kopplung', False) and dual_cam)

        show_left = self.tracker.nutze_kamera_links
        show_right = self.tracker.nutze_kamera_rechts
        if dual_cam and self.single_view_active:
            active_single = self._get_single_view_side()
            show_left = (active_single == 'left')
            show_right = (active_single == 'right')

        disp_l_live = frame_l if show_left else None
        disp_r_live = frame_r if show_right else None
        
        anim_l = self.zoom_animation.get('left')
        disp_l_frozen = anim_l['frozen_frame'] if (show_left and anim_l and anim_l.get('frozen_frame') is not None) else disp_l_live
            
        anim_r = self.zoom_animation.get('right')
        disp_r_frozen = anim_r['frozen_frame'] if (show_right and anim_r and anim_r.get('frozen_frame') is not None) else disp_r_live
        frames_to_stack = []
        
        ref_h, ref_w = 480, 640
        if disp_l_live is not None: ref_h, ref_w = disp_l_live.shape[:2]
        elif disp_r_live is not None: ref_h, ref_w = disp_r_live.shape[:2]

        def create_dummy_frame(side_name):
            dummy = np.zeros((ref_h, ref_w, 3), dtype=np.uint8)
            text = f"KAMERA GETRENNT ({side_name})"
            cv2.putText(dummy, text, (30, ref_h // 2), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 2, cv2.LINE_AA)
            return dummy

        zoom_params = {'left': (1.0, 0.0, 0.0), 'right': (1.0, 0.0, 0.0)}
        
        def apply_cinematic_zoom(side_str, disp_frozen, disp_live):
            anim = self.zoom_animation.get(side_str)
            if not anim or disp_frozen is None: return disp_live, 1.0, 0.0, 0.0
            
            elapsed = time.time() - anim['start_time']
            dur = anim['duration']
            
            if elapsed >= dur:
                #self.zoom_animation[side_str] = None
                return disp_live, 1.0, 0.0, 0.0
                
            t_pre_pause = 1.0 if dur >= 2.0 else dur * 0.05
            t_in = 1.5 if dur >= 2.0 else dur * 0.15
            t_out = 1.2 if dur >= 2.0 else dur * 0.15
            t_pause = 0.75 if dur >= 2.0 else dur * 0.1
            t_fade = 0.75 if dur >= 2.0 else dur * 0.1
            
            t_in_end = t_pre_pause + t_in
            t_hold_end = dur - t_out - t_pause - t_fade
            t_out_end = dur - t_pause - t_fade
            t_pause_end = dur - t_fade
            
            z = 1.0
            ease = 0.0
            alpha_frozen = 1.0 
            
            if elapsed <= t_pre_pause:
                ease = 0.0
            elif elapsed <= t_in_end:
                progress = (elapsed - t_pre_pause) / t_in
                ease = progress * progress * (3 - 2 * progress)
            elif elapsed <= t_hold_end:
                ease = 1.0
            elif elapsed <= t_out_end:
                progress = 1.0 - ((elapsed - t_hold_end) / t_out)
                ease = progress * progress * (3 - 2 * progress)
            elif elapsed <= t_pause_end:
                ease = 0.0
            else:
                ease = 0.0
                fade_progress = (elapsed - t_pause_end) / t_fade
                alpha_frozen = max(0.0, 1.0 - fade_progress)
                
            z = 1.0 + (anim['max_zoom'] - 1.0) * ease
            
            if z <= 1.001 and alpha_frozen == 1.0:
                return disp_frozen, 1.0, 0.0, 0.0
            elif alpha_frozen < 1.0:
                if disp_live is not None and disp_frozen.shape == disp_live.shape:
                    blended = cv2.addWeighted(disp_frozen, alpha_frozen, disp_live, 1.0 - alpha_frozen, 0)
                    return blended, 1.0, 0.0, 0.0
                return disp_live, 1.0, 0.0, 0.0
                
            h, w = disp_frozen.shape[:2]
            scx, scy = w / 2.0, h / 2.0
            ccx = scx + (anim['target_x'] - scx) * ease
            ccy = scy + (anim['target_y'] - scy) * ease
            ox = w / 2.0 - z * ccx
            oy = h / 2.0 - z * ccy
            
            M = np.float32([[z, 0, ox], [0, z, oy]])
            disp_img = cv2.warpAffine(disp_frozen, M, (w, h), flags=cv2.INTER_LINEAR)
                
            return disp_img, z, ox, oy

        #if self.tracker.nutze_kamera_links:
        #    disp_l, zl, oxl, oyl = apply_cinematic_zoom('left', disp_l_frozen, disp_l_live)
        #    zoom_params['left'] = (zl, oxl, oyl)
        #    frames_to_stack.append(disp_l if disp_l is not None else create_dummy_frame("LINKS"))
        #
        #if self.tracker.nutze_kamera_rechts:
        #    disp_r, zr, oxr, oyr = apply_cinematic_zoom('right', disp_r_frozen, disp_r_live)
        #    zoom_params['right'] = (zr, oxr, oyr)
        #    frames_to_stack.append(disp_r if disp_r is not None else create_dummy_frame("RECHTS"))
        
        if show_left:
            disp_l, zl, oxl, oyl = apply_cinematic_zoom('left', disp_l_frozen, disp_l_live)
            zoom_params['left'] = (zl, oxl, oyl)
            frames_to_stack.append(disp_l if disp_l is not None else create_dummy_frame("LINKS"))
        
        if show_right:
            disp_r, zr, oxr, oyr = apply_cinematic_zoom('right', disp_r_frozen, disp_r_live)
            zoom_params['right'] = (zr, oxr, oyr)
            frames_to_stack.append(disp_r if disp_r is not None else create_dummy_frame("RECHTS"))
        
        # Parameter für die Klick-Rückrechnung im Tracker speichern
        self.last_zoom_params = zoom_params


#        if self.tracker.nutze_kamera_links:
#            # Wir nehmen für den Test einfach direkt das nackte Live-Bild!
#            disp_l = disp_l_live 
#            frames_to_stack.append(disp_l if disp_l is not None else create_dummy_frame("LINKS"))
#        if self.tracker.nutze_kamera_rechts:
#            # Wir nehmen für den Test einfach direkt das nackte Live-Bild!
#            disp_r = disp_r_live
#            frames_to_stack.append(disp_r if disp_r is not None else create_dummy_frame("RECHTS"))




        if not frames_to_stack: return

        frame_sides = (['left'] if show_left else []) + (['right'] if show_right else [])
        max_h = max(f.shape[0] for f in frames_to_stack)
        self.side_norm_scales = {'left': 1.0, 'right': 1.0}
        normalized_frames = []
        for s_name, f in zip(frame_sides, frames_to_stack):
            h, w = f.shape[:2]
            if h != max_h and h > 0:
                norm_s = max_h / float(h)
                new_w_f = max(1, int(round(w * norm_s)))
                normalized_frames.append(cv2.resize(f, (new_w_f, max_h), interpolation=cv2.INTER_LINEAR))
                self.side_norm_scales[s_name] = norm_s
            else:
                normalized_frames.append(f)

        combined_view = np.hstack(normalized_frames)
        orig_h, orig_w = combined_view.shape[:2]

        self.w_left_displayed = normalized_frames[0].shape[1] if show_left else 0
        
        self.scale_x, self.scale_y = 1.0, 1.0
        try:
            rect = cv2.getWindowImageRect(self.tracker.window_name)
            if rect[2] > 0 and rect[3] > 0:
                win_w, win_h = rect[2], rect[3]
                # =========================================================================
                # ---> ELA FIX: Schutzzonen für UI (Oben & Unten) <---
                # =========================================================================    
                ui_margin_top = 0# Platz für die oberen Buttons
                ui_margin_bottom = 40# Platz für die Kamera-Steuerung und den Serien-Footer
                
                safe_h = max(10, win_h - ui_margin_top - ui_margin_bottom)
                # Skalierung wird nur noch für den sicheren, verbleibenden Platz berechnet
                scale = min(win_w / orig_w, safe_h / orig_h)
                
                new_w = int(orig_w * scale)
                new_h = int(orig_h * scale)
                
                resized_view = cv2.resize(combined_view, (new_w, new_h))
                # X wird normal zentriert
                x_offset = (win_w - new_w) // 2
                y_offset = ui_margin_top + (safe_h - new_h) // 2
                
                pad_bottom = win_h - new_h - y_offset
                pad_right = win_w - new_w - x_offset
                
                combined_view = cv2.copyMakeBorder(
                    resized_view, 
                    y_offset, pad_bottom, x_offset, pad_right, 
                    cv2.BORDER_CONSTANT, value=(35, 35, 35)
                )
                self.scale_x = scale
                self.scale_y = scale
                self.pad_x = x_offset 
                self.pad_y = y_offset
            else:
                win_w, win_h = orig_w, orig_h
                self.pad_x = 0
                self.pad_y = 0
        except Exception:
            win_w, win_h = orig_w, orig_h
            self.pad_x = 0
            self.pad_y = 0
            
        scaled_w_left = int(self.w_left_displayed * self.scale_x)
        new_h = int(orig_h * self.scale_y)
        
        camera_rois = {}
        
        if show_left:
            rx = self.pad_x
            rw = scaled_w_left
            camera_rois['left'] = combined_view[self.pad_y : self.pad_y + new_h, rx : rx + rw]
            
        if show_right:
            rx = self.pad_x + scaled_w_left if show_left else self.pad_x
            rw = int((orig_w - self.w_left_displayed) * self.scale_x)
            camera_rois['right'] = combined_view[self.pad_y : self.pad_y + new_h, rx : rx + rw]
        
        #if self.tracker.nutze_kamera_links:
        #    rx = self.pad_x
        #    rw = scaled_w_left
        #    camera_rois['left'] = combined_view[self.pad_y : self.pad_y + new_h, rx : rx + rw]
        #    
        #if self.tracker.nutze_kamera_rechts:
        #    rx = self.pad_x + scaled_w_left if self.tracker.nutze_kamera_links else self.pad_x
        #    rw = int((orig_w - self.w_left_displayed) * self.scale_x)
        #    camera_rois['right'] = combined_view[self.pad_y : self.pad_y + new_h, rx : rx + rw]
    
        current_time = time.time()
        
        for side in ['left', 'right']:
            if side not in camera_rois: continue 
            roi = camera_rois[side]
            
            aktive_scheibe = self.tracker.config.get('Zielscheibe', 'aktive_scheibe', fallback='Luftpistole_10m')
            targets = self.tracker.dm.load_targets()

            active_frame = frame_l if side == 'left' else frame_r
            if active_frame is not None:
                self.optics[side] = self.optics[side].with_frame_shape(
                    self.tracker.config, side, active_frame.shape[:2]
                )

            opt = self.optics[side]
            px_x, px_y = opt.px_x, opt.px_y
            korrektur, korr_r4 = opt.korr, opt.korr_r4
            lens_cx, lens_cy = opt.lens_cx, opt.lens_cy
            kaliber_mm, r_limit_mm = opt.kaliber_mm, opt.r_limit_mm
    
            #seite_str = "links" if side == 'left' else "rechts"
            #config_limit = self.tracker.config.getfloat('Kameras', f'linsen_verzerrung_limit_{seite_str}', fallback=0.0)
            #r_limit_mm = Helfer.get_r_limit(targets, aktive_scheibe, config_limit_mm=config_limit)
            ## ---> Daten blitzschnell aus dem RAM holen (NUR 1x PRO SEITE!) <---    
            #c_set = self.cam_settings[side]
            #active_frame = frame_l if side == 'left' else frame_r
            #if active_frame is not None and active_frame.shape[:2] != c_set.get('frame_shape'):
            #    new_lcx, new_lcy = Helfer.get_optical_center_from_frame(
            #        self.tracker.config, side, active_frame.shape[:2]
            #    )
            #    c_set['lens_cx'] = new_lcx
            #    c_set['lens_cy'] = new_lcy
            #    c_set['frame_shape'] = active_frame.shape[:2]
            #
            #px_x, px_y = c_set['px_x'], c_set['px_y']
            #korrektur, korr_r4 = c_set['korrektur'], c_set['korr_r4']
            #lens_cx, lens_cy = c_set['lens_cx'], c_set['lens_cy']
            
            z, ox, oy = zoom_params[side]
            ## ---> Dezent ein kleines gelbes Kreuz für die Linsen-Mitte einzeichnen (beim "Ringe" Modus) <---
            #if self.show_all_rings:
            #    lens_draw_cx = int(round((lens_cx * z + ox) * self.scale_x))
            #    lens_draw_cy = int(round((lens_cy * z + oy) * self.scale_y))
            #    cross_sz = 12
            #    cv2.line(roi, (lens_draw_cx - cross_sz, lens_draw_cy), (lens_draw_cx + cross_sz, lens_draw_cy), (0, 255, 255), 1, cv2.LINE_AA)
            #    cv2.line(roi, (lens_draw_cx, lens_draw_cy - cross_sz), (lens_draw_cx, lens_draw_cy + cross_sz), (0, 255, 255), 1, cv2.LINE_AA)
            
            norm_s = getattr(self, 'side_norm_scales', {}).get(side, 1.0)
            s_scale_x = self.scale_x * norm_s
            s_scale_y = self.scale_y * norm_s

            # ---> Dezent ein kleines gelbes Kreuz für die Linsen-Mitte einzeichnen (beim "Ringe" Modus) <---
            if self.show_all_rings:
                lens_draw_cx = int(round((lens_cx * z + ox) * s_scale_x))
                lens_draw_cy = int(round((lens_cy * z + oy) * s_scale_y))
                cross_sz = 12
                cv2.line(roi, (lens_draw_cx - cross_sz, lens_draw_cy), (lens_draw_cx + cross_sz, lens_draw_cy), (0, 255, 255), 1, cv2.LINE_AA)
                cv2.line(roi, (lens_draw_cx, lens_draw_cy - cross_sz), (lens_draw_cx, lens_draw_cy + cross_sz), (0, 255, 255), 1, cv2.LINE_AA)

            # 1. SHOTS (TREFFER) ZEICHNEN
            shots_to_draw = self.tracker.sm.shots if coupled else self.tracker.sm.get_shots_for_side(side)

            for idx, shot in enumerate(shots_to_draw):
                is_foreign = (shot['side'] != side)
                if is_foreign:
                    proj = self.tracker.sm.project_point(shot['side'], shot['pos'][0], shot['pos'][1], side)
                    if proj is None:
                        continue
                    x, y = proj
                    color = (255, 255, 0)  # Cyan gestrichelt = von Gegenseite projiziert
                else:
                    x, y = shot['pos']
                    color = (0, 0, 255) if (shot.get('is_new', False) and blink_state) else (255, 100, 0)

                id_str = None
                text_color = (0, 0, 0)
                if self.ringwertung_aktiv:
                    id_str = str(idx + 1)
                    text_color = (255, 255, 255) if not shot.get('is_new', False) else (200, 200, 255)

                Helfer.draw_smart_ellipse(
                    img=roi, center_x=x, center_y=y,
                    radius_mm=kaliber_mm / 2.0, color=color,
                    px_x=px_x, px_y=px_y, korrektur=korrektur, korr_r4=korr_r4,
                    lens_cx=lens_cx, lens_cy=lens_cy,
                    thickness=1 if is_foreign else 2, dashed=is_foreign,
                    text=id_str, text_color=text_color,
                    is_hit=True, zoom_params=zoom_params[side],
                    scale_x=s_scale_x, scale_y=s_scale_y, r_limit=r_limit_mm
                )
            # 2. CALIBRATION FEEDBACK (Zentrum-Justierung & Referenz-Check)
            feedback = self.tracker.calib_feedback_left if side == 'left' else self.tracker.calib_feedback_right
            calib_dur = getattr(self.tracker, 'CALIB_FEEDBACK_DURATION', 6.0)
            
            if feedback and (current_time - feedback['time'] < calib_dur):
                lens_draw_cx = int(round((lens_cx * z + ox) * s_scale_x))
                lens_draw_cy = int(round((lens_cy * z + oy) * s_scale_y))
                marker_color = (0, 255, 255)
                cv2.drawMarker(roi, (lens_draw_cx, lens_draw_cy), marker_color, markerType=cv2.MARKER_CROSS, markerSize=25, thickness=1, line_type=cv2.LINE_AA)
    
                draw_cx = int(round((feedback['cx'] * z + ox) * s_scale_x))
                draw_cy = int(round((feedback['cy'] * z + oy) * s_scale_y))
                
                if feedback.get('show_red', False) or feedback.get('show_red') == True:
                    draw_red_cx = int(round((feedback['red_cx'] * z + ox) * s_scale_x))
                    draw_red_cy = int(round((feedback['red_cy'] * z + oy) * s_scale_y))
                    fb_red_rx = int(round(feedback['red_rx'] * z * s_scale_x))
                    fb_red_ry = int(round(feedback['red_ry'] * z * s_scale_y))
                    
                    if fb_red_rx > 0 and fb_red_ry > 0:
                        for angle in range(0, 360, 6):
                            cv2.ellipse(roi, (draw_red_cx, draw_red_cy), (fb_red_rx, fb_red_ry), 0, angle, angle + 2, (0, 0, 255), 1, cv2.LINE_AA)
                
                if aktive_scheibe in targets:
                    target_data = targets[aktive_scheibe]
                    spiegel_mm = float(target_data.get('spiegel_durchmesser_mm', 0.0) or 0.0)
                    ringe = target_data.get('ringe_durchmesser_mm', {})

                    if spiegel_mm > 0.0:
                        Helfer.draw_smart_ellipse(
                            img=roi, center_x=feedback['cx'], center_y=feedback['cy'], 
                            radius_mm=spiegel_mm / 2.0, color=(0, 255, 0), 
                            px_x=px_x, px_y=px_y, korrektur=korrektur, korr_r4=korr_r4,
                            lens_cx=lens_cx, lens_cy=lens_cy, is_ring=True, 
                            thickness=1, dashed=True, is_hit=False, 
                            zoom_params=zoom_params[side], scale_x=s_scale_x, scale_y=s_scale_y, r_limit=r_limit_mm
                        )
                    elif '10' in ringe:
                        Helfer.draw_smart_ellipse(
                            img=roi, center_x=feedback['cx'], center_y=feedback['cy'], 
                            radius_mm=float(ringe['10']) / 2.0, color=(0, 255, 0), 
                            px_x=px_x, px_y=px_y, korrektur=korrektur, korr_r4=korr_r4,
                            lens_cx=lens_cx, lens_cy=lens_cy, is_ring=True, 
                            thickness=1, dashed=True, is_hit=False, 
                            zoom_params=zoom_params[side], scale_x=s_scale_x, scale_y=s_scale_y, r_limit=r_limit_mm
                        )
                    
                    if ringe:
                        alle_durchmesser = sorted([float(d) for d in ringe.values()], reverse=True)
                        for d_mm in alle_durchmesser[:2]: 
                            Helfer.draw_smart_ellipse(
                                img=roi, center_x=feedback['cx'], center_y=feedback['cy'], 
                                radius_mm=d_mm / 2.0, color=(0, 255, 0), 
                                px_x=px_x, px_y=px_y, korrektur=korrektur, korr_r4=korr_r4,
                                lens_cx=lens_cx, lens_cy=lens_cy, is_ring=True, 
                                thickness=1, dashed=True, is_hit=False, 
                                zoom_params=zoom_params[side], scale_x=s_scale_x, scale_y=s_scale_y, r_limit=r_limit_mm
                            )
                else:
                    fb_ideal_rx = int(round(feedback['ideal_rx'] * z * s_scale_x))
                    fb_ideal_ry = int(round(feedback['ideal_ry'] * z * s_scale_y))
                    if fb_ideal_rx > 0 and fb_ideal_ry > 0:
                        for angle in range(0, 360, 6):
                            cv2.ellipse(roi, (draw_cx, draw_cy), (fb_ideal_rx, fb_ideal_ry), 0, angle, angle + 2, (0, 255, 0), 1, cv2.LINE_AA)
    
                cross_size = 6
                cv2.line(roi, (draw_cx - cross_size, draw_cy), (draw_cx + cross_size, draw_cy), (0, 255, 0), 1, cv2.LINE_AA)
                cv2.line(roi, (draw_cx, draw_cy - cross_size), (draw_cx, draw_cy + cross_size), (0, 255, 0), 1, cv2.LINE_AA)
            # 3. DAUERHAFTE ZIELSCHEIBEN-RINGE
            if self.show_all_rings and feedback:
                if aktive_scheibe in targets:
                    target_data = targets[aktive_scheibe]
                    ringe = target_data.get('ringe_durchmesser_mm', {})
                    innenzehner = target_data.get('innenzehner_mm', 0.0)
                    
                    for ring_name, d_mm in ringe.items():
                        Helfer.draw_smart_ellipse(
                            img=roi, center_x=feedback['cx'], center_y=feedback['cy'], 
                            radius_mm=float(d_mm) / 2.0, color=(0, 255, 0), 
                            px_x=px_x, px_y=px_y, korrektur=korrektur, korr_r4=korr_r4,
                            lens_cx=lens_cx, lens_cy=lens_cy, is_ring=True, 
                            thickness=1, dashed=True, is_hit=False, 
                            zoom_params=zoom_params[side], scale_x=s_scale_x, scale_y=s_scale_y, r_limit=r_limit_mm
                        )
                        
                    if innenzehner > 0:
                        Helfer.draw_smart_ellipse(
                            img=roi, center_x=feedback['cx'], center_y=feedback['cy'], 
                            radius_mm=float(innenzehner) / 2.0, color=(0, 255, 0), 
                            px_x=px_x, px_y=px_y, korrektur=korrektur, korr_r4=korr_r4,
                            lens_cx=lens_cx, lens_cy=lens_cy, is_ring=True, 
                            thickness=1, dashed=True, is_hit=False, 
                            zoom_params=zoom_params[side], scale_x=s_scale_x, scale_y=s_scale_y, r_limit=r_limit_mm
                        )
                            
        coupled = bool(
            getattr(self.tracker.sm, 'kamera_kopplung', False)
            and self.tracker.nutze_kamera_links
            and self.tracker.nutze_kamera_rechts
        )

        cv_h, cv_w = combined_view.shape[:2]
        self.btn_single_view_coords = None
        if not show_left:
            self.btn_left_coords = self.btn_edit_left_coords = self.btn_center_left_coords = None
        if not show_right:
            self.btn_right_coords = self.btn_edit_right_coords = self.btn_center_right_coords = None

        scaled_w_right = int((orig_w - self.w_left_displayed) * self.scale_x)
        two_lines_l = show_left and self._needs_two_lines(self.msg_left, scaled_w_left, show_single_btn=dual_cam)
        two_lines_r = show_right and self._needs_two_lines(self.msg_right, scaled_w_right, show_single_btn=(dual_cam and not show_left))
        shared_bar_h = 65 if (two_lines_l or two_lines_r) else 40

        if show_left:
            self.draw_camera_overlay(
                combined_view, 'left', self.pad_x, scaled_w_left, cv_h,
                show_single_btn=dual_cam, bar_h=shared_bar_h
            )

        if show_right:
            self.draw_camera_overlay(
                combined_view, 'right', self.pad_x + scaled_w_left,
                scaled_w_right, cv_h,
                show_single_btn=(dual_cam and not show_left), bar_h=shared_bar_h
            )
            
        margin_x = 20
        margin_y = 20
        start_x = getattr(self, 'pad_x', 0) + margin_x
        start_y = getattr(self, 'pad_y', 0) + margin_y
        
        if getattr(self, 'logo_rgb_pre', None) is not None:
            c_h, c_w = combined_view.shape[:2]
            lh, lw = self.logo_h, self.logo_w
            end_x = start_x + lw
            end_y = start_y + lh
            
            if end_y <= c_h and end_x <= c_w and start_x >= 0 and start_y >= 0:
                roi = combined_view[start_y:end_y, start_x:end_x].astype(np.float32)
                blended = (roi * self.logo_inv_alpha) + self.logo_rgb_pre
                combined_view[start_y:end_y, start_x:end_x] = blended.astype(np.uint8)
    
        gap = 10     
        btn_h = 30
        
        safe_width_for_buttons = win_w - 10
        x_cursor = safe_width_for_buttons
        y_cursor = 10 
        
        lw = self.logo_w if getattr(self, 'logo_rgb_pre', None) is not None else 0
        wrap_limit_x = start_x + lw + 20 
        
        def draw_button(view, text, current_x, current_y, bg_color):
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.5
            thickness = 1
            (text_w, text_h), _ = cv2.getTextSize(text, font, font_scale, thickness)
            btn_w = text_w + 20
            
            if current_x - btn_w < wrap_limit_x:
                current_x = safe_width_for_buttons
                current_y += btn_h + gap
                
            x1 = current_x - btn_w
            y1 = current_y
            x2 = current_x
            y2 = current_y + btn_h
            
            cv2.rectangle(view, (x1, y1), (x2, y2), bg_color, -1)
            cv2.rectangle(view, (x1, y1), (x2, y2), (255, 255, 255), 1)
            
            text_x = x1 + (btn_w - text_w) // 2
            text_y = y1 + (btn_h + text_h) // 2
            cv2.putText(view, text, (text_x, text_y), font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)
            return (x1, y1, x2, y2), x1 - gap, current_y
    
        self.btn_exit_coords, x_cursor, y_cursor = draw_button(combined_view, "Beenden", x_cursor, y_cursor, (60, 60, 60))
        
        is_rec = getattr(self.tracker, 'is_recording', False)
        is_raw = getattr(self.tracker, 'record_raw_mode', False)
        is_paused = getattr(self.tracker, 'is_recording_paused', False)
        
        if is_rec:
            pause_text = "Weiter" if is_paused else "Pause"
            pause_color = (40, 180, 40) if is_paused else (220, 100, 20)
            self.btn_pause_coords, x_cursor, y_cursor = draw_button(combined_view, pause_text, x_cursor, y_cursor, pause_color)
    
            rec_text = "STOP: RAW" if is_raw else "STOP: GUI"
            rec_color = (180, 0, 180) if is_raw else (0, 0, 220)
            self.btn_record_coords, x_cursor, y_cursor = draw_button(combined_view, rec_text, x_cursor, y_cursor, rec_color)
        else:
            self.btn_pause_coords = None
            self.btn_record_coords, x_cursor, y_cursor = draw_button(combined_view, "Record (R:Raw)", x_cursor, y_cursor, (50, 50, 50))
            
        self.btn_hilfe_coords, x_cursor, y_cursor = draw_button(combined_view, "Handbuch", x_cursor, y_cursor, (30, 140, 255))
        #self.btn_zip_coords, x_cursor, y_cursor = draw_button(combined_view, "Bug ZIP", x_cursor, y_cursor, (40, 120, 40))
        self.btn_highscore_coords, x_cursor, y_cursor = draw_button(combined_view, "Highscore", x_cursor, y_cursor, (50, 150, 200))
        self.btn_save_coords, x_cursor, y_cursor = draw_button(combined_view, "Match Speichern", x_cursor, y_cursor, (180, 70, 70))
        self.btn_labor_coords, x_cursor, y_cursor = draw_button(combined_view, "Labor & Einstellungen", x_cursor, y_cursor, (150, 50, 150))
        
        rings_text = "Scheibe: An" if self.show_all_rings else "Scheibe: Aus"  # <--- BLEIBT SO
        rings_color = (40, 160, 40) if self.show_all_rings else (80, 80, 80)
        self.btn_rings_coords, x_cursor, y_cursor = draw_button(combined_view, rings_text, x_cursor, y_cursor, rings_color)

        # HUD dynamisch unterhalb der letzten Button-Reihe platzieren (10px Abstand zur Box-Oberkante)
        hud_start_y = max(80, y_cursor + btn_h + 35)
        if coupled:
            self._draw_hud(combined_view, 'all', self.tracker.sm.shots, orig_w, scaled_w_left, cv_h, top_y=hud_start_y)
        else:
            if show_left:
                self._draw_hud(combined_view, 'left', self.tracker.sm.get_shots_for_side('left'), orig_w, scaled_w_left, cv_h, top_y=hud_start_y)
            if show_right:
                self._draw_hud(combined_view, 'right', self.tracker.sm.get_shots_for_side('right'), orig_w, scaled_w_left, cv_h, top_y=hud_start_y)
        # =========================================================================
        # ---> FPS-Counter <---
        # =========================================================================
        current_time_fps = time.time()
        delta_t = current_time_fps - getattr(self, 'prev_frame_time', current_time_fps)
        self.prev_frame_time = current_time_fps
        
        if delta_t > 0:
            current_fps = 1.0 / delta_t
            self.fps = (self.fps * 0.9) + (current_fps * 0.1) 
            
        #msg_for_fps = self.msg_left if show_left else self.msg_right
        #width_for_fps = scaled_w_left if show_left else int((orig_w - self.w_left_displayed) * self.scale_x)
        ##fps_btn_reserve = 450 if coupled else 340
        #fps_btn_reserve = 450 if dual_cam else 340
        #
        #(tw, _), _ = cv2.getTextSize(msg_for_fps, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        #bar_h = 65 if (tw > (width_for_fps - fps_btn_reserve) and len(msg_for_fps) > 15) else 40
        #
        #fps_x = getattr(self, 'pad_x', 0) + 10
        #fps_y = cv_h - bar_h - 8 
        
        fps_x = getattr(self, 'pad_x', 0) + 10
        fps_y = cv_h - shared_bar_h - 8
        
        cv2.putText(combined_view, f"FPS: {int(self.fps)}", (fps_x, fps_y), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (130, 180, 255), 1, cv2.LINE_AA)
    
        
        # =========================================================================
        # ---> Seiten-Indikator (L / R) & 6s-Hinweis zur Zentrum-Feinjustierung <---
        # =========================================================================
        calib_dur = getattr(self.tracker, 'CALIB_FEEDBACK_DURATION', 6.0)
        font_ind = cv2.FONT_HERSHEY_SIMPLEX

        def _put_outlined_text(img, text, pos, scale, color, thick, r=2):
            x, y = pos
            for ox, oy in ((-r, 0), (r, 0), (0, -r), (0, r), (-r, -r), (r, -r), (-r, r), (r, r)):
                cv2.putText(img, text, (x + ox, y + oy), font_ind, scale, (0, 0, 0), thick, cv2.LINE_AA)
            cv2.putText(img, text, (x, y), font_ind, scale, color, thick, cv2.LINE_AA)

        for side in ('left', 'right'):
            if (side == 'left' and not show_left) or (side == 'right' and not show_right):
                continue

            fb = self.tracker.calib_feedback_left if side == 'left' else self.tracker.calib_feedback_right
            calib_active = bool(fb and (current_time - fb['time'] < calib_dur))
            in_single_dual = bool(dual_cam and self.single_view_active)

            if not (in_single_dual or calib_active):
                continue

            # Rechte Kante & Leisten-Höhe der jeweiligen Seite bestimmen
            #if side == 'left':
            #    side_right_x = getattr(self, 'pad_x', 0) + scaled_w_left
            #    side_w = scaled_w_left
            #    side_msg = self.msg_left
            #    side_btn_res = 450 if dual_cam else 340
            #else:
            #    side_right_x = getattr(self, 'pad_x', 0) + int(orig_w * self.scale_x)
            #    side_w = int((orig_w - self.w_left_displayed) * self.scale_x)
            #    side_msg = self.msg_right
            #    side_btn_res = 450 if (dual_cam and not show_left) else 340
            #
            #(mtw, _), _ = cv2.getTextSize(side_msg, font_ind, 0.5, 1)
            #side_bar_h = 65 if (mtw > (side_w - side_btn_res) and len(side_msg) > 15) else 40
            #ind_y = cv_h - side_bar_h - 12

            if side == 'left':
                side_right_x = getattr(self, 'pad_x', 0) + scaled_w_left
            else:
                side_right_x = getattr(self, 'pad_x', 0) + int(orig_w * self.scale_x)

            ind_y = cv_h - shared_bar_h - 12

            side_char = "L" if side == 'left' else "R"
            side_color = (255, 100, 0) if side == 'left' else (0, 0, 255)  # BGR: Blau (L) / Rot (R)
            (iw, _), _ = cv2.getTextSize(side_char, font_ind, 1.4, 3)
            ind_x = side_right_x - iw - 15

            # 1. Während der 6s-Feinjustierung: Ruhig lesbarer Tasten-Hinweis links vor dem L / R
            if calib_active:
                hint_txt = "Feinjustieren: WASD" if side == 'left' else "Feinjustieren: Pfeiltasten"
                (hw, _), _ = cv2.getTextSize(hint_txt, font_ind, 0.65, 2)
                hint_x = ind_x - hw - 14
                _put_outlined_text(combined_view, hint_txt, (hint_x, ind_y - 4), 0.65, side_color, 2, r=2)

            # 2. Farbsynchron blinkendes L / R
            show_indicator = (not blink_state) if side == 'left' else blink_state
            if show_indicator:
                _put_outlined_text(combined_view, side_char, (ind_x, ind_y), 1.4, side_color, 3, r=2)
        
        
        #=======================
        
        cv2.imshow(self.tracker.window_name, combined_view)
        
        return combined_view