import time
import math
import tkinter as tk
from tkinter import ttk 
import cv2
from PIL import Image, ImageTk

class LaborNavigationController:
    """
    INSEL A: DAS KAMERA-STATIV
    Zuständig für: Panning, Zoom (Mausrad & Box), Zentrierung und Viewport-Berechnung.
    """
    def __init__(self, app):
        self.app = app

    def on_zoom_box_start(self, event):
        """Startet den Rahmen-Zoom (Strg / Shift)"""
        self.app.root.focus_set() 
        if getattr(self.app, 'color_picker_active', False):
            return "break"
            
        self.app.is_zoom_box_active = True
        self.app.zoom_box_start_x = event.x
        self.app.zoom_box_start_y = event.y
        return "break"
        
    def on_zoom_box_motion(self, event):
        """Berechnet die Koordinaten und weist den Renderer an, den Rahmen zu zeichnen"""
        if getattr(self.app, 'is_zoom_box_active', False):
            if self.app.zoom_factor >= self.app.max_zoom_factor - 0.01:
                return "break"
                
            current_time = time.time()
            if current_time - getattr(self.app, 'last_zoombox_update_time', 0) < 0.040:
                return
            self.app.last_zoombox_update_time = current_time
            
            self.app.renderer.draw_zoom_box(
                self.app.zoom_box_start_x, self.app.zoom_box_start_y, 
                event.x, event.y, 
                getattr(self.app, 'viewport_place_x', getattr(self.app, 'pan_x', 0)), getattr(self.app, 'viewport_place_y', getattr(self.app, 'pan_y', 0))
            )
        return "break"

    def on_zoom_box_stop(self, event):
        """Führt den Box-Zoom aus"""
        if getattr(self.app, 'is_zoom_box_active', False):
            self.app.is_zoom_box_active = False
            self.app.renderer.hide_zoom_box()
            self.apply_zoom_box(self.app.zoom_box_start_x, self.app.zoom_box_start_y, event.x, event.y)
        return "break"

    def abort_zoom_box(self, event=None):
        """Bricht das Aufziehen des Zoom-Rahmens ab, wenn ESC gedrückt wird."""
        if getattr(self.app, 'is_zoom_box_active', False):
            self.app.is_zoom_box_active = False
            self.app.zoom_box_start_x = None
            self.app.zoom_box_start_y = None
            self.app.renderer.hide_zoom_box()
            self.app.print_log("SYSTEM", "Zoom-Rahmen abgebrochen.")

    def apply_zoom_box(self, x1, y1, x2, y2):
        """Berechnet aus dem gezogenen Rahmen den neuen Zoom und zentriert den Ausschnitt."""
        min_x, max_x = min(x1, x2), max(x1, x2)
        min_y, max_y = min(y1, y2), max(y1, y2)
        
        box_w = max_x - min_x
        box_h = max_y - min_y
        
        if box_w < 15 or box_h < 15:
            self.app.identify_shot_at_click(x2, y2, jump_to_frame=True)
            return
            
        if self.app.zoom_factor >= self.app.max_zoom_factor - 0.01:
            self.app.print_log("SYSTEM", f"Maximaler Zoom ({self.app.max_zoom_factor}x) erreicht. Rahmen-Zoom gesperrt.")
            return 
            
        self.app.root.update_idletasks()
        container_w = self.app.img_container.winfo_width()
        container_h = self.app.img_container.winfo_height()
        
        old_scale = getattr(self.app, 'current_scale', 1.0)
        
        zoom_multiplier = min(container_w / box_w, container_h / box_h)
        zoom_multiplier = max(1.01, min(zoom_multiplier, 15.0))
        
        self.app.zoom_factor = max(0.2, min(self.app.zoom_factor * zoom_multiplier, self.app.max_zoom_factor))
        
        if hasattr(self.app, 'current_context') and self.app.current_context and self.app.current_context.live_img is not None:
            h, w = self.app.current_context.live_img.shape[:2]
        else:
            h, w = 720, 1280
            
        new_scale = (550.0 / h) * self.app.zoom_factor
        
        center_x = (min_x + max_x) / 2.0
        center_y = (min_y + max_y) / 2.0
        
        abs_center_x = center_x + getattr(self.app, 'last_vp_x', 0)
        abs_center_y = center_y + getattr(self.app, 'last_vp_y', 0)
        
        self.app.pan_x = int((container_w / 2.0) - (abs_center_x / old_scale) * new_scale)
        self.app.pan_y = int((container_h / 2.0) - (abs_center_y / old_scale) * new_scale)
        
        self.app.renderer.update_image_display(push_to_gui=True)
        self.app.update_frame_title()

    def on_drag_start(self, event):
        """Normaler Linksklick (Verschieben, Kalibrieren, Pipette)"""
        self.app.root.focus_set() 
        
        if getattr(self.app, 'tk_image', None) is None or getattr(self.app, '_is_loading', False):
            self.app.drag_start_x = None
            self.app.drag_start_y = None
            return

        if getattr(self.app, 'calib_mode_active', False):
            if event.widget == self.app.lbl_image:
                 self.app.handle_calibration_click(event)
            return

        if getattr(self.app, 'color_picker_active', False):
            self.app.pick_color_from_event(event)
            #self.app.toggle_color_picker() #ABGESCHALTET, WEIL MAN SONST BEIM FENSTER NICHT MEHR PICKEN KÖNNTE.
            return

        self.app.drag_start_x = event.x_root
        self.app.drag_start_y = event.y_root
        self.app.start_pan_x = self.app.pan_x
        self.app.start_pan_y = self.app.pan_y

    def on_drag_motion(self, event):
        """Verschiebt das Bild normal mit FPS-Drossel"""
        if getattr(self.app, 'is_zoom_box_active', False):
            return self.on_zoom_box_motion(event)

        if getattr(self.app, 'tk_image', None) is None: return
        
        if self.app.drag_start_x is None or self.app.drag_start_y is None: 
            return
            
        current_time = time.time()
        if current_time - getattr(self.app, 'last_pan_update_time', 0) < 0.040:
            return
        self.app.last_pan_update_time = current_time
        
        dx = event.x_root - self.app.drag_start_x
        dy = event.y_root - self.app.drag_start_y
        
        self.app.pan_x = self.app.start_pan_x + dx
        self.app.pan_y = self.app.start_pan_y + dy
        
        if getattr(self.app, 'zoom_factor', 1.0) > 4.0:
            self.app.renderer.update_image_display(full_rebuild=False, push_to_gui=True)
        else:
            self.app.lbl_image.place(x=self.app.pan_x, y=self.app.pan_y)

    def on_drag_stop(self, event):
        """Normales Loslassen (Verschieben beenden oder Röntgen-Klick)"""
        start_x = self.app.drag_start_x
        start_y = self.app.drag_start_y
        self.app.drag_start_x = None
        self.app.drag_start_y = None

        if getattr(self.app, 'is_zoom_box_active', False):
            return self.on_zoom_box_stop(event)

        if getattr(self.app, 'color_picker_active', False): return
        if getattr(self.app, 'tk_image', None) is None: return
        
        if start_x is None or start_y is None: 
            return

        dx = event.x_root - start_x
        dy = event.y_root - start_y
        dist = (dx**2 + dy**2)**0.5

        if dist < 5:  
            self.app.identify_shot_at_click(event.x, event.y)
        else:
            if self.app.package_data and self.app.package_data.get('config'):
                if self.app.package_data['config'].getboolean('Erkennung', 'detail_export_aktiv', fallback=False):
                    self.app.renderer.update_image_display(full_rebuild=False, push_to_gui=True)

    def reset_view(self, event=None):
        """Setzt Zoom und Position zurück (Auto-Fit bei Rechtsklick)"""
        if getattr(self.app, 'current_zip_path', None):
            self.auto_zoom_and_center()
        else:
            self.app.zoom_factor = 1.0
            self.app.pan_x = 0
            self.app.pan_y = 0
            self.app.lbl_image.place(x=0, y=0)
            
        self.app.renderer.update_image_display()
        self.app.update_frame_title()

    def center_on_last_shot(self, event=None):
        """Zentriert den letzten Schuss des aktuellen Bildes in der angeklickten Bildhälfte."""
        if getattr(self.app, 'current_engine_shots', None) is None or not hasattr(self.app, 'current_scale'):
            return
            
        side = self.app.active_camera_var.get()
        current_frame_num = self.app.current_index
        
        valid_shots = [s for s in self.app.current_engine_shots if s.get('side') == side and s.get('labor_frame_num') == current_frame_num]
        
        if not valid_shots:
            self.app.print_log("SYSTEM", f"Mittelklick: Kein neuer Treffer in Bild #{current_frame_num} gefunden, auf den zentriert werden könnte.")
            return
            
        latest_shot = valid_shots[-1]
        hx, hy = latest_shot['pos']
        
        self.app.print_log("SYSTEM", f"Mittelklick: Zentriere auf Treffer (X:{hx:.1f}, Y:{hy:.1f}) in Bild #{current_frame_num}")
        
        self.app.root.update_idletasks()
        container_w = self.app.img_container.winfo_width()
        container_h = self.app.img_container.winfo_height()
        
        abs_x = event.x + getattr(self.app, 'last_vp_x', 0)
        is_left = (abs_x < getattr(self.app, 'current_img_w', 0))
        
        if is_left:
            shot_img_x = hx * self.app.current_scale
            target_container_x = (container_w / 4.0) * 2.0
        else:
            shot_img_x = (hx * self.app.current_scale) + self.app.current_img_w
            target_container_x = (container_w / 4.0) * 2.0
            
        shot_img_y = hy * self.app.current_scale
        target_container_y = container_h / 2.0
        
        self.app.pan_x = int(target_container_x - shot_img_x)
        self.app.pan_y = int(target_container_y - shot_img_y)
        
        if getattr(self.app, 'zoom_factor', 1.0) > 4.0:
            self.app.renderer.update_image_display(full_rebuild=False, push_to_gui=True)
        else:
            self.app.lbl_image.place(x=self.app.pan_x, y=self.app.pan_y)
        
        self.app.on_mouse_move(event)

    def auto_zoom_and_center(self):
        """Berechnet den optimalen Zoom, sodass das Doppel-Bild exakt in den sichtbaren Bereich passt."""
        side = self.app.active_camera_var.get()
        
        h, w = 720, 1280
        ref_name = next((f for f in getattr(self.app, 'all_files', []) if f"referenz_{side}" in f), None)
        if ref_name:
            ref_img = self.app.get_img(ref_name)
            if ref_img is not None:
                h, w = ref_img.shape[:2]
                
        self.app.root.update_idletasks() 
        container_h = self.app.img_container.winfo_height()
        container_w = self.app.img_container.winfo_width()
        
        if container_h < 100: container_h = 800
        if container_w < 100: container_w = 1200
        
        target_scale_w = (container_w * 1.00) / (w * 2.0)
        target_scale_h = (container_h * 1.00) / float(h)
        target_scale = min(target_scale_w, target_scale_h)
        
        self.app.zoom_factor = target_scale * (h / 550.0)
        self.app.zoom_factor = max(0.2, min(self.app.zoom_factor, self.app.max_zoom_factor))
        
        echte_scale = (550.0 / h) * self.app.zoom_factor
        
        self.app.pan_x = int((container_w - (w * 2.0 * echte_scale)) / 2.0)
        self.app.pan_y = int((container_h - (h * echte_scale)) / 2.0)
        
        self.app.lbl_image.place(x=self.app.pan_x, y=self.app.pan_y)
    
    def on_mouse_scroll(self, event):
        if not getattr(self.app, '_is_scrolling', False):
            self.app._is_scrolling = True
            self.app._scroll_start_zoom = self.app.zoom_factor
            self.app._scroll_mouse_x = event.x
            self.app._scroll_mouse_y = event.y
            
        if event.num == 4 or getattr(event, 'delta', 0) > 0:
            self.app.zoom_factor *= 1.15 
        elif event.num == 5 or getattr(event, 'delta', 0) < 0:
            self.app.zoom_factor *= 0.85 
            
        self.app.zoom_factor = max(0.2, min(self.app.zoom_factor, self.app.max_zoom_factor))
        self.app.update_frame_title()
        
        if hasattr(self.app, '_scroll_timer') and self.app._scroll_timer is not None:
            self.app.root.after_cancel(self.app._scroll_timer)
            
        # ---> ELA-FIX: Hier rufen wir direkt unsere eigene Methode auf <---
        self.app._scroll_timer = self.app.root.after(100, lambda e=event: self._apply_scroll(e))

    def _apply_scroll(self, event):
        """Führt das tatsächliche, schwere Rendern nach Abschluss der Mausrad-Bewegung aus."""
        self.app._scroll_timer = None
        self.app._is_scrolling = False 
        
        old_zoom = getattr(self.app, '_scroll_start_zoom', self.app.zoom_factor)
        
        if self.app.zoom_factor != old_zoom:
            scale_change = self.app.zoom_factor / old_zoom
            
            mx = self.app._scroll_mouse_x
            my = self.app._scroll_mouse_y
            
            abs_mx = mx - self.app.pan_x
            abs_my = my - self.app.pan_y
            
            new_abs_mx = abs_mx * scale_change
            new_abs_my = abs_my * scale_change
            
            self.app.pan_x = int(mx - new_abs_mx)
            self.app.pan_y = int(my - new_abs_my)
            
        self.app.renderer.update_image_display(push_to_gui=True)
        self.app.on_mouse_move(event)


class LaborPlaybackController:
    """
    INSEL B: DER KASSETTENREKORDER
    Zuständig für: Vor, Zurück, Erster Schuss, Letzter Schuss, Direktsprung.
    """
    def __init__(self, app):
        self.app = app

    def prev_shot(self):
        if self.app.current_index > 0:
            self.app.current_index -= 1
            self.app.process_and_display()

    def next_shot(self):
        if self.app.current_index < len(self.app.get_current_side_origs()):
            self.app.current_index += 1
            self.app.process_and_display()

    def safe_prev_shot(self, event=None):
        # ELA-Schutz: Wenn wir in JEDWEDEM Textfeld/Dropdown sind, ignorieren wir die Pfeiltasten!
        if isinstance(self.app.root.focus_get(), (tk.Entry, ttk.Combobox)):
            return
        self.prev_shot()

    def safe_next_shot(self, event=None):
        if isinstance(self.app.root.focus_get(), (tk.Entry, ttk.Combobox)):
            return
        self.next_shot()

    def first_shot(self):
        if self.app.current_index > 0:
            self.app.current_index = 0
            self.app.process_and_display()

    def last_shot(self):
        max_idx = len(self.app.get_current_side_origs())
        if self.app.current_index < max_idx:
            self.app.current_index = max_idx
            self.app.process_and_display() 

    def jump_to_shot(self, event=None):
        max_idx = len(self.app.get_current_side_origs())
        try:
            target_shot = int(self.app.shot_jump_var.get().strip())
            target_shot = max(0, min(target_shot, max_idx))
            self.app.current_index = target_shot
            self.app.process_and_display()
        except ValueError:
            self.app.shot_jump_var.set(str(self.app.current_index))
            
class LaborToolController:
    """
    INSEL C: DER WERKZEUGKASTEN
    Zuständig für: Fadenkreuz (Radar), Röntgen-Klick, Battle-Royale VAR und Farbpipette.
    """
    def __init__(self, app):
        self.app = app

    def on_mouse_move(self, event):
        """Das Radar: Aktualisiert Koordinaten, liest Pixel-Werte und zeichnet das Fadenkreuz."""
        if getattr(self.app, 'base_combined_img', None) is None or not hasattr(self.app, 'current_scale'):
            return

        if self.app.is_interacting:
            return

        if getattr(self.app, '_is_rendering_crosshair', False):
            return 
            
        current_time = time.time()
        if current_time - getattr(self.app, 'last_mouse_update_time', 0) < 0.025:
            return
            
        self.app.last_mouse_update_time = current_time
        self.app._is_rendering_crosshair = True 
        
        try:
            self.app.last_mouse_x = event.x
            self.app.last_mouse_y = event.y
            
            x, y = event.x, event.y
            img_h, img_w = self.app.base_combined_img.shape[:2]
            
            if x < 0 or y < 0 or x >= img_w or y >= img_h:
                self.on_mouse_leave(event)
                return
                
            abs_x = x + getattr(self.app, 'last_vp_x', 0)
            abs_y = y + getattr(self.app, 'last_vp_y', 0)
            
            is_left = (abs_x < self.app.current_img_w)
            raw_x = abs_x if is_left else (abs_x - self.app.current_img_w)
            real_x = int(raw_x / self.app.current_scale)
            real_y = int(abs_y / self.app.current_scale)
            
            # ---> SEIDEN-MUSTER: Die Daten direkt aus dem perfekten Kontext-Paket holen! <---
            ctx = getattr(self.app, 'current_context', None)
            if ctx and ctx.live_img is not None:
                orig_h, orig_w = ctx.live_img.shape[:2]
                real_x = max(0, min(real_x, orig_w - 1))
                real_y = max(0, min(real_y, orig_h - 1))

            diff_val = ctx.raw_diff[real_y, real_x] if ctx and ctx.raw_diff is not None else 0
            
            if ctx and ctx.color_multiplier is not None:
                factor = ctx.color_multiplier[real_y, real_x]
                dist_c = ctx.color_dist[real_y, real_x] if ctx.color_dist is not None else 0
                bonus_str = f" | Dist: {dist_c:.0f} | F: {factor:.2f}"
            else:
                bonus_str = " | Filter Aus"
                
            side_name = "Live" if is_left else "Rechts"
            self.app.lbl_coords.config(text=f"{side_name} X:{real_x:04d} Y:{real_y:04d} | D:{diff_val:03d}{bonus_str}")
            
            if self.app.zoom_factor >= 5.0:
                if getattr(self.app, '_crosshair_active', False):
                    self.on_mouse_leave(event)
                    self.app._crosshair_active = False
                return 
                
            self.app._crosshair_active = True
            self.app.renderer.draw_crosshair(x, y)
            
        finally:
            self.app._is_rendering_crosshair = False

    def on_mouse_leave(self, event):
        """Putzt das Fadenkreuz weg, wenn die Maus das Bild verlässt."""
        if self.app.is_interacting:
            return
            
        self.app.lbl_coords.config(text="Maus nicht im Bild")
        self.app.last_mouse_x = None
        self.app.last_mouse_y = None
        
        if getattr(self.app, 'base_combined_img_rgb', None) is not None:
            img_pil = Image.fromarray(self.app.base_combined_img_rgb)
            self.app.tk_image = ImageTk.PhotoImage(img_pil)
            self.app.lbl_image.config(image=self.app.tk_image)
 
    def toggle_color_picker(self):
        """Öffnet oder schließt das nicht-modale Farbauswahl-Fenster inkl. Dauer-Pipette."""
        if getattr(self.app, 'color_picker_active', False):
            # Falls Fenster offen ist -> sauber schließen (bricht ab & räumt auf)
            win = getattr(self.app, '_color_picker_win', None)
            if win and win.winfo_exists():
                win.cancel()
            else:
                self._deactivate_color_picker()
            return

        # Aktuelle Wandfarbe aus der RAM-Config lesen
        r, g, b = 0, 0, 0
        side = getattr(self.app, 'current_side', self.app.active_camera_var.get())
        side_str = "Hintergrund_Links" if side == 'left' else "Hintergrund_Rechts"
        if getattr(self.app, 'package_data', None) and self.app.package_data.get('config'):
            cfg = self.app.package_data['config']
            r = cfg.getint(side_str, 'rgb_r', fallback=0)
            g = cfg.getint(side_str, 'rgb_g', fallback=0)
            b = cfg.getint(side_str, 'rgb_b', fallback=0)

        self.app.color_picker_active = True
        self.app.btn_pick_color.config(bg="#e74c3c", text="🔴 Pipette aktiv...")
        self.app.lbl_image.config(cursor="crosshair")

        self.app._color_picker_win = ColorPickerWindow(
            parent=self.app.root,
            initial_rgb=(r, g, b),
            side_label=side_str,
            on_change=self._apply_picked_rgb,
            on_close=self._deactivate_color_picker,
            on_auto_from_shots=self._calc_auto_rgb_from_shots
        )

    def _deactivate_color_picker(self):
        """Setzt Button, Cursor und Status sauber zurück."""
        self.app.color_picker_active = False
        self.app._color_picker_win = None
        self.app.btn_pick_color.config(bg="#8e44ad", text="⚙️ Werkzeuge")
        self.app.lbl_image.config(cursor="")
    
    def _calc_auto_rgb_from_shots(self):
        """Berechnet den Median der Ist-RGB-Werte (2-Stufen-Filter gegen Fehlauslöser)."""
        import statistics
        side = getattr(self.app, 'current_side', self.app.active_camera_var.get())
        shots = [
            s for s in (getattr(self.app, 'current_engine_shots', []) or [])
            if s.get('side') == side and s.get('ist_rgb') is not None
        ]
        if not shots:
            self.app.print_log(
                "SYSTEM",
                f"⚠️ Auto-Farbe ({side.upper()}): Keine Treffer mit Ist-RGB vorhanden (ggf. zuerst zum letzten Bild springen)."
            )
            return None

        # Stufe 1: Start-Anker aus den stärksten Treffern (nach cv_score)
        if len(shots) >= 4:
            ranked = sorted(shots, key=lambda s: s.get('cv_score', 0.0), reverse=True)
            seed_rgbs = [s['ist_rgb'] for s in ranked[:max(3, len(ranked) // 2)]]
        else:
            seed_rgbs = [s['ist_rgb'] for s in shots]

        r0 = statistics.median(c[0] for c in seed_rgbs)
        g0 = statistics.median(c[1] for c in seed_rgbs)
        b0 = statistics.median(c[2] for c in seed_rgbs)

        # Stufe 2: Alle Treffer im Farb-Cluster (RGB-Distanz <= 60) behalten
        inliers = [
            s['ist_rgb'] for s in shots
            if math.sqrt((s['ist_rgb'][0] - r0) ** 2 + (s['ist_rgb'][1] - g0) ** 2 + (s['ist_rgb'][2] - b0) ** 2) <= 60.0
        ]
        used = inliers if inliers else seed_rgbs

        r_med = int(round(statistics.median(c[0] for c in used)))
        g_med = int(round(statistics.median(c[1] for c in used)))
        b_med = int(round(statistics.median(c[2] for c in used)))

        ignored = len(shots) - len(used)
        self.app.print_log(
            "SYSTEM",
            f"🎯 Auto-Farbe ({side.upper()}): {len(used)} von {len(shots)} Treffer(n) genutzt "
            f"({ignored} Ausreißer ignoriert) -> RGB({r_med}, {g_med}, {b_med})"
        )
        return (r_med, g_med, b_med)

    def _apply_picked_rgb(self, r_val, g_val, b_val, log_prefix="🎨 WANDFARBE"):
        """Schreibt RGB-Werte in die RAM-Config und aktualisiert das Labor-Bild."""
        if getattr(self.app, 'package_data', None) and self.app.package_data.get('config'):
            config_ram = self.app.package_data['config']
            side = getattr(self.app, 'current_side', self.app.active_camera_var.get())
            side_str = "Hintergrund_Links" if side == 'left' else "Hintergrund_Rechts"

            if not config_ram.has_section(side_str):
                config_ram.add_section(side_str)

            config_ram.set(side_str, 'rgb_r', str(int(r_val)))
            config_ram.set(side_str, 'rgb_g', str(int(g_val)))
            config_ram.set(side_str, 'rgb_b', str(int(b_val)))

            if log_prefix:
                self.app.print_log("SYSTEM", f"{log_prefix} ({side_str}): RGB({int(r_val)}, {int(g_val)}, {int(b_val)})")
            self.app.on_param_change(force=True)

    def pick_color_from_event(self, event):
        """Holt den Farbwert unter der Maus und übergibt ihn an das offene ColorPicker-Fenster."""
        if getattr(self.app, 'base_combined_img', None) is None or not hasattr(self.app, 'current_scale'):
            return

        x, y = event.x, event.y
        img_h, img_w = self.app.base_combined_img.shape[:2]
        if x < 0 or y < 0 or x >= img_w or y >= img_h:
            return

        abs_x = x + getattr(self.app, 'last_vp_x', 0)
        abs_y = y + getattr(self.app, 'last_vp_y', 0)

        is_left = (abs_x < self.app.current_img_w)
        raw_x = abs_x if is_left else (abs_x - self.app.current_img_w)
        real_x = int(raw_x / self.app.current_scale)
        real_y = int(abs_y / self.app.current_scale)

        ctx = getattr(self.app, 'current_context', None)
        if ctx and ctx.live_img is not None:
            orig_h, orig_w = ctx.live_img.shape[:2]
            real_x = max(0, min(real_x, orig_w - 1))
            real_y = max(0, min(real_y, orig_h - 1))

            b_val, g_val, r_val = [int(v) for v in ctx.live_img[real_y, real_x]]
            win = getattr(self.app, '_color_picker_win', None)
            if win and win.winfo_exists():
                win.set_rgb(r_val, g_val, b_val, trigger_live=True)
            else:
                self._apply_picked_rgb(r_val, g_val, b_val, log_prefix=f"🎨 WANDFARBE GEPICKT (X:{real_x}, Y:{real_y})")

    def identify_shot_at_click(self, x, y, jump_to_frame=False):
        """Sucht den Treffer unter der Maus und blendet die Frame-Info ein"""
        if getattr(self.app, 'base_combined_img', None) is None: return
            
        abs_x = x + getattr(self.app, 'last_vp_x', 0)
        abs_y = y + getattr(self.app, 'last_vp_y', 0)
        is_left = (abs_x < self.app.current_img_w)
        raw_x = abs_x if is_left else (abs_x - self.app.current_img_w)
        real_x = int(raw_x / self.app.current_scale)
        real_y = int(abs_y / self.app.current_scale)

        #radius = getattr(self.app, 'current_radius_px', 15)
        radius = getattr(self.app, 'official_radius_px', 15)
        best_shot = None
        best_dist = float('inf')

        for shot in getattr(self.app, 'current_engine_shots', []):
            sx, sy = shot['pos']
            d = ((sx - real_x)**2 + (sy - real_y)**2)**0.5
            if d <= radius and d < best_dist:
                best_shot = shot
                best_dist = d

        if best_shot:
            f_num = best_shot.get('labor_frame_num', '?')
            decimals = 1
            if getattr(self.app, 'package_data', None) and self.app.package_data.get('config'):
                decimals = self.app.package_data['config'].getint('Zielscheibe', 'ringwertung_nachkommastellen', fallback=1)
                
            self.app.print_log("SYSTEM", f"🎯 RÖNTGEN-SCAN: Dieser Treffer entstand in BILD #{f_num} (Score: {best_shot.get('score', 0.0):.{decimals}f})")
            
            self.app.highlighted_shot = {
                'pos': best_shot['pos'], 
                'frame': f_num, 
                'cal_radius': best_shot.get('cal_radius', radius), 
                'time': time.time()
            }
            
            if jump_to_frame and isinstance(f_num, int):
                self.app.print_log("SYSTEM", f"🚀 ZEITREISE: Springe direkt zu Bild #{f_num}...")
                self.app.current_index = f_num
                self.app.process_and_display()
            else:
                self.app.renderer.update_image_display(full_rebuild=False)
            
            if hasattr(self.app, '_highlight_timer') and self.app._highlight_timer is not None:
                self.app.root.after_cancel(self.app._highlight_timer)
            self.app._highlight_timer = self.app.root.after(5000, self.clear_highlight)

    def clear_highlight(self):
        """Löscht das orangene/lila Highlight nach Ablauf des Timers"""
        self.app.highlighted_shot = None
        self.app._highlight_timer = None 
        self.app.renderer.update_image_display(full_rebuild=False)
  
    def toggle_var_mode(self, step, event=None):
        """Aktiviert das Battle Royale VAR für ALLE neuen Schüsse im aktuellen Bild."""
        if isinstance(self.app.root.focus_get(), (tk.Entry, ttk.Combobox)): return
        if self.app.current_index == 0: return 
        
        side = getattr(self.app, 'current_side', self.app.active_camera_var.get())
        current_frame_num = self.app.current_index
        
        self.app.var_shots = []
        for s in getattr(self.app, 'current_engine_shots', []):
            if s.get('side') == side and s.get('labor_frame_num') == current_frame_num and s.get('is_new', False):
                details = s.get('score_export_details', {})
                if details and 'all_candidates' in details and details['all_candidates']:
                    self.app.var_shots.append(s)
                    
        if not self.app.var_shots:
            self.app.print_log("SYSTEM", "Keine Kandidaten-Daten im aktuellen Bild gefunden (Wurden ohne Subpixel-Export generiert).")
            return
            
        was_active = getattr(self.app, 'candidate_view_active', False)
        self.app.candidate_view_active = True
        
        max_candidates = len(self.app.var_shots[0]['score_export_details']['all_candidates'])
        
        if not was_active:
            self.app.candidate_idx = 0 if step > 0 else max_candidates - 1
        else:
            current_idx = getattr(self.app, 'candidate_idx', 0)
            self.app.candidate_idx = (current_idx + step) % max_candidates
        
        if hasattr(self.app, '_var_timer') and self.app._var_timer is not None:
            self.app.root.after_cancel(self.app._var_timer)
            self.app._var_timer = None                                      
        
        self.app.renderer.update_image_display(full_rebuild=False)

    def clear_var_mode(self, event=None):
        """Beendet den VAR-Modus und räumt auf."""
        if getattr(self.app, 'candidate_view_active', False):
            self.app.candidate_view_active = False
            self.app.candidate_idx = 0
            self.app.var_shots = []
            if hasattr(self.app, '_var_timer') and self.app._var_timer is not None:
                self.app.root.after_cancel(self.app._var_timer)
                self.app._var_timer = None
            self.app.renderer.update_image_display(full_rebuild=False)            
            
            
class ColorPickerWindow(tk.Toplevel):
    """Nicht-modales Farbauswahl-Fenster mit Live-Vorschau und Dauer-Pipette."""
    def __init__(self, parent, initial_rgb, side_label, on_change, on_close, on_auto_from_shots=None):
        super().__init__(parent)
        self.title(f"Wandfarbe wählen – {side_label}")
        self.attributes("-topmost", True)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.cancel)

        self.initial_rgb = tuple(int(v) for v in initial_rgb)
        self.on_change = on_change
        self.on_close = on_close
        self.on_auto_from_shots = on_auto_from_shots
        self._debounce_job = None
        self._updating_ui = False

        self.r_var = tk.IntVar(value=self.initial_rgb[0])
        self.g_var = tk.IntVar(value=self.initial_rgb[1])
        self.b_var = tk.IntVar(value=self.initial_rgb[2])
        self.live_var = tk.BooleanVar(value=True)

        # Hinweis
        tk.Label(
            self,
            text="💡 Klicke beliebig oft ins Bild (Pipette) oder justiere per Regler:",
            font=("Arial", 9),
            fg="#555555"
        ).pack(padx=12, pady=(10, 6), anchor="w")

        # Vorher / Nachher Vorschau
        preview_frame = tk.Frame(self)
        preview_frame.pack(fill="x", padx=12, pady=(0, 8))

        old_hex = self._rgb_to_hex(*self.initial_rgb)
        tk.Label(preview_frame, text="Alt:", font=("Arial", 9)).pack(side="left")
        self.lbl_old = tk.Label(preview_frame, bg=old_hex, width=10, height=2, relief="solid", bd=1)
        self.lbl_old.pack(side="left", padx=(4, 14))

        tk.Label(preview_frame, text="Neu:", font=("Arial", 9, "bold")).pack(side="left")
        self.lbl_new = tk.Label(preview_frame, bg=old_hex, width=10, height=2, relief="solid", bd=1)
        self.lbl_new.pack(side="left", padx=(4, 10))

        self.lbl_hex = tk.Label(preview_frame, text=old_hex.upper(), font=("Consolas", 10, "bold"))
        self.lbl_hex.pack(side="left")

        # RGB-Regler + Spinboxen
        sliders_frame = tk.Frame(self)
        sliders_frame.pack(fill="x", padx=12, pady=4)

        for row, (label, var, color) in enumerate([
            ("Rot (R):", self.r_var, "#c0392b"),
            ("Grün (G):", self.g_var, "#27ae60"),
            ("Blau (B):", self.b_var, "#2980b9"),
        ]):
            tk.Label(sliders_frame, text=label, fg=color, font=("Arial", 9, "bold"), width=8, anchor="w").grid(row=row, column=0, pady=3)
            scale = tk.Scale(
                sliders_frame, from_=0, to=255, orient="horizontal",
                variable=var, showvalue=False, length=200,
                command=lambda _v: self._on_ui_changed()
            )
            scale.grid(row=row, column=1, padx=6, pady=3)

            spin = ttk.Spinbox(
                sliders_frame, from_=0, to=255, textvariable=var, width=5,
                command=self._on_ui_changed
            )
            spin.grid(row=row, column=2, pady=3)
            spin.bind("<Return>", lambda _e: self._on_ui_changed())
            spin.bind("<FocusOut>", lambda _e: self._on_ui_changed())

        # Live-Vorschau Checkbox
        tk.Checkbutton(
            self, text="Live-Vorschau im Labor-Bild", variable=self.live_var
        ).pack(padx=12, pady=(4, 8), anchor="w")
        if self.on_auto_from_shots:
            tk.Button(
                self, text="🎯 Auto aus Treffern (Median)", command=self._apply_auto_from_shots,
                bg="#3498db", fg="white", font=("Arial", 9, "bold")
            ).pack(fill="x", padx=12, pady=(0, 8))
        
        # Buttons
        btn_frame = tk.Frame(self)
        btn_frame.pack(fill="x", padx=12, pady=(0, 12))

        tk.Button(
            btn_frame, text="✅ Übernehmen", command=self.confirm,
            bg="#2ecc71", fg="white", font=("Arial", 10, "bold"), width=14
        ).pack(side="left", padx=(0, 8))

        tk.Button(
            btn_frame, text="Abbrechen", command=self.cancel,
            font=("Arial", 10), width=12
        ).pack(side="right")

        self.bind("<Escape>", lambda _e: self.cancel())

    @staticmethod
    def _rgb_to_hex(r, g, b):
        return f"#{max(0, min(255, int(r))):02x}{max(0, min(255, int(g))):02x}{max(0, min(255, int(b))):02x}"

    def _get_current_rgb(self):
        try:
            r = max(0, min(255, int(self.r_var.get())))
            g = max(0, min(255, int(self.g_var.get())))
            b = max(0, min(255, int(self.b_var.get())))
            return r, g, b
        except (tk.TclError, ValueError):
            return self.initial_rgb

    def set_rgb(self, r, g, b, trigger_live=True):
        """Wird von der Pipette aufgerufen, um das Fenster sofort auf den geklickten Pixel zu setzen."""
        self._updating_ui = True
        self.r_var.set(int(r))
        self.g_var.set(int(g))
        self.b_var.set(int(b))
        self._updating_ui = False
        self._refresh_preview()
        if trigger_live and self.live_var.get():
            self.on_change(r, g, b, log_prefix="🎨 WANDFARBE GEPICKT")

    def _refresh_preview(self):
        r, g, b = self._get_current_rgb()
        hex_col = self._rgb_to_hex(r, g, b)
        self.lbl_new.config(bg=hex_col)
        self.lbl_hex.config(text=hex_col.upper())

    def _on_ui_changed(self):
        if self._updating_ui:
            return
        self._refresh_preview()
        if not self.live_var.get():
            return
        if self._debounce_job is not None:
            self.after_cancel(self._debounce_job)
        self._debounce_job = self.after(80, self._push_live_update)

    def _push_live_update(self):
        self._debounce_job = None
        r, g, b = self._get_current_rgb()
        self.on_change(r, g, b, log_prefix=None)

    def _apply_auto_from_shots(self):
        if not self.on_auto_from_shots:
            return
        rgb = self.on_auto_from_shots()
        if rgb is not None:
            self.set_rgb(*rgb, trigger_live=True)

    def confirm(self):
        if self._debounce_job is not None:
            self.after_cancel(self._debounce_job)
        r, g, b = self._get_current_rgb()
        self.on_change(r, g, b, log_prefix="✅ WANDFARBE ÜBERNOMMEN")
        self.on_close()
        self.destroy()

    def cancel(self):
        if self._debounce_job is not None:
            self.after_cancel(self._debounce_job)
        if self._get_current_rgb() != self.initial_rgb:
            self.on_change(*self.initial_rgb, log_prefix="↩️ WANDFARBE ZURÜCKGESETZT")
        self.on_close()
        self.destroy()            