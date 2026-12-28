import platform
import cv2
import numpy as np
import time
import subprocess
import os
import sys
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import math

from DateiManagerDeLuebs import DateiManager
from StateManagerDeLuebs import StateManager
from DetectionDeLuebs import TargetDetector
from TargetVisionRenderer import TargetVisionRenderer
from CameraDeLuebs import AsyncCamera # <--- NEU!
from TargetVisionCapture import TargetVisionCapture  # <--- NEU: Unser Capture/Stream-Modul

class TargetTracker:
    CALIB_FEEDBACK_DURATION = 6.0  # Sekunden für Referenzbild + grüne Orientierungsringe beim Justieren
    @property
    def is_recording(self): return getattr(self, 'capture', None) and self.capture.is_recording
    @property
    def record_raw_mode(self): return getattr(self, 'capture', None) and self.capture.record_raw_mode
    @property
    def is_recording_paused(self): return getattr(self, 'capture', None) and self.capture.is_recording_paused

    def __init__(self, config, datei_manager, state_manager):
        self.config = config
        self.dm = datei_manager
        self.sm = state_manager
        
        self.version = self.dm.get_current_version()
        print(f"🎯 TargetVision DeLübs     [v{self.version}]")
        self.window_name = f"TargetVision DeLuebs - v{self.version}"
        
        self.is_windows = platform.system() == 'Windows'
        self.refresh_gui_settings_from_config()
        self.active_view_side = 'left' if self.nutze_kamera_links else 'right'

        print("\n--- START KAMERA INITIALISIERUNG (ASYNCHRON) ---")
        self.kameras_bereit = False
        self.cap_left = None
        self.cap_right = None
        
        #self.is_recording = False
        #self.record_raw_mode = False
        #self.is_recording_paused = False  # <--- NEU
        #self.pause_start_time = 0.0       # <--- NEU
        #self.video_writer = None
        #self.video_writer_r = None       # <--- NEU: Writer für Kamera Rechts
        #self.last_recorded_file = None
        #self.last_recorded_file_r = None # <--- NEU: Pfad-Merker für Kamera Rechts
        self.last_rendered_frame = None
        
        # 1. Den Hintergrundarbeiter losschicken
        init_thread = threading.Thread(target=self._background_camera_init, daemon=True)
        init_thread.start()
        
        # 2. Während der Arbeiter schwitzt, bespaßen wir den Nutzer
        self._play_splash_screen()
        
        self.log("SYSTEM", "------------------------------", True)
        
        self.detector = TargetDetector(config, datei_manager, state_manager, self.log)
        self.renderer = TargetVisionRenderer(self)

        # ---> NEU: Capture & Streamer Modul starten <---
        self.capture = TargetVisionCapture(self.config, log_callback=self.log)

        self.current_crops = {'left': (0,0,0,0), 'right': (0,0,0,0)}
        self.raw_dims = {'left': (1,1), 'right': (1,1)}
        self.last_frame_l = None
        self.last_frame_r = None
        self.last_raw_frame_l = None  # <--- NEU: Ungecropptes Original Links
        self.last_raw_frame_r = None  # <--- NEU: Ungecropptes Original Rechts
        
        #self.still_stack_size = 6
        self.still_buffers = {'left': [], 'right': []}
        
        self.calib_feedback_left = None
        self.calib_feedback_right = None
        
        self.trigger_reset_left = False
        self.trigger_reset_right = False
        self.trigger_edit_left = False
        self.trigger_edit_right = False
        self.trigger_exit = False
        self.active_picker = None 
        
        if hasattr(self.config, 'healed_parameters') and self.config.healed_parameters:
            self.show_config_alert()

    @staticmethod
    def _parse_cam_source(val_str):
        """ELA: Entfernt Anführungszeichen; Zahl -> int (USB), Text -> str (RTSP / Datei)."""
        s = str(val_str).strip().strip('\'"').strip()
        return int(s) if (s.isdigit() or (s.startswith('-') and s[1:].isdigit())) else s

    @staticmethod
    def _split_source_and_filters(val_str):
        """Trennt Basis-Quelle von optionalen @W,H, |T,B,L,R und >X,Y Zusätzen."""
        import re
        raw = str(val_str).strip().strip('\'"').strip()
        win_resize = None
        win_offsets = (0, 0, 0, 0)
        win_move = None
        for _ in range(3):
            m_r = re.search(r'@(\d+)\s*,\s*(\d+)$', raw)
            if m_r:
                win_resize = (int(m_r.group(1)), int(m_r.group(2)))
                raw = raw[:m_r.start()].strip()
            m_c = re.search(r'\|(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)$', raw)
            if m_c:
                win_offsets = tuple(int(m_c.group(i)) for i in range(1, 5))
                raw = raw[:m_c.start()].strip()
            m_m = re.search(r'>(-?\d+)\s*,\s*(-?\d+)$', raw)
            if m_m:
                win_move = (int(m_m.group(1)), int(m_m.group(2)))
                raw = raw[:m_m.start()].strip()
        base = TargetTracker._parse_cam_source(raw)
        return base, win_resize, win_offsets, win_move

    @staticmethod
    def _apply_source_filters(frame, win_resize, win_offsets):
        if frame is None:
            return None
        if win_resize is not None:
            frame = cv2.resize(frame, win_resize, interpolation=cv2.INTER_AREA)
        if win_offsets != (0, 0, 0, 0):
            h, w = frame.shape[:2]
            ot, ob, ol, or_ = win_offsets
            y1, y2 = max(0, ot), max(0, h - ob)
            x1, x2 = max(0, ol), max(0, w - or_)
            if y2 > y1 and x2 > x1:
                frame = frame[y1:y2, x1:x2]
        return frame

    def _ref_confidence(self, frame, ref_bgr):
        """Liefert die phaseCorrelate-Sicherheit (0.0 .. 1.0) gegen eine Referenz."""
        if frame is None or ref_bgr is None or frame.shape != ref_bgr.shape:
            return 0.0
        h, w = frame.shape[:2]
        y1, y2, x1, x2 = int(h * 0.2), int(h * 0.8), int(w * 0.2), int(w * 0.8)
        g_ref = cv2.cvtColor(ref_bgr[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY).astype(np.float32)
        g_cur = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY).astype(np.float32)
        hann = cv2.createHanningWindow((x2 - x1, y2 - y1), cv2.CV_32F)
        _, response = cv2.phaseCorrelate(g_ref, g_cur, window=hann)
        return float(response)

    def process_relay_frame(self, frame_l, frame_r):
        """Steuert Bewegung, 6-Frame-Stacking und Kamera-Weiche für einen geteilten Relais-Stream."""
        if frame_l is None or frame_r is None:
            return
        
        # Abgelaufene Zoom-Animationen sauber aufräumen
        now = time.time()
        for side in ('left', 'right'):
            anim = self.renderer.zoom_animation.get(side)
            if anim and (now - anim['start_time'] >= anim['duration']):
                self.renderer.zoom_animation[side] = None
        
        st_l, st_r = self.sm.state_left, self.sm.state_right

        # 1. Signalverlust abblocken
        signal_lost, _ = st_l.is_signal_lost(frame_l)
        if signal_lost:
            st_l.is_moving = True
            st_l.still_counter = 0
            self.still_buffers['left'].clear()
            self.still_buffers['right'].clear()
            return

        # 2. Bewegung & Ruhephase über den gemeinsamen Stream prüfen
        if st_l.check_motion(frame_l):
            if not st_l.is_moving:
                self.log("SYSTEM", "Bewegung / Relais-Umschaltung gestartet.")
            st_l.is_moving = True
            st_l.still_counter = 0
            self.still_buffers['left'].clear()
            self.still_buffers['right'].clear()
            return

        # Warten bis stabil (beim Start, nach Reset oder nach Bewegung)
        if not st_l.is_moving and st_l.is_initialized:
            return

        st_l.still_counter += 1
        self._collect_still_frame('left', frame_l, st_l.still_counter, st_l.stillness_frames)
        self._collect_still_frame('right', frame_r, st_l.still_counter, st_l.stillness_frames)
        if st_l.still_counter < st_l.stillness_frames:
            return

        st_l.is_moving = False
        clean_l = self._get_stacked_frame('left', frame_l)
        clean_r = self._get_stacked_frame('right', frame_r)

        # 3. WEICHE: Phase A (Ref Links) -> Phase B (Ref Rechts) -> Phase C (Normalbetrieb)
        CONF_MIN = 0.15

        forced = getattr(self, 'forced_relay_ref_side', None)
        if forced in ('left', 'right'):
            self.forced_relay_ref_side = None
            clean_f = clean_l if forced == 'left' else clean_r
            state_f = st_l if forced == 'left' else st_r
            fb = self.detector.set_reference_image(clean_f, forced)
            if fb:
                if forced == 'left': self.calib_feedback_left = fb
                else: self.calib_feedback_right = fb
            state_f.is_initialized = True
            state_f.target_present = True
            self.active_relay_side = forced
            self.active_view_side = forced
            self.log(forced, f"✅ NEUE REFERENZ AKTIV ({forced.upper()}): Manuell über Reset übernommen!", True)
            return

        if not st_l.is_initialized:  # <--- BLEIBT SO
            fb = self.detector.set_reference_image(clean_l, 'left')
            if fb: self.calib_feedback_left = fb
            st_l.is_initialized = True
            st_l.target_present = True
            self.active_relay_side = 'left'
            self.active_view_side = 'left'
            self.log("LEFT", "✅ NEUE REFERENZ AKTIV (LINKS): Bild gespeichert & Auswertung scharf!", True)
            return

        conf_l = self._ref_confidence(clean_l, self.detector.ref_left)

        if not st_r.is_initialized:
            if conf_l >= CONF_MIN:
                self.active_relay_side = 'left'
                shot_found, frame_valid = self.detector.check_background_and_evaluate(clean_l, st_l)
                if frame_valid:
                    self.active_view_side = 'left'
                if shot_found:
                    self.renderer.trigger_zoom('left', self._get_shifted_frame(clean_l, 'left'))
            else:
                fb = self.detector.set_reference_image(clean_r, 'right')
                if fb: self.calib_feedback_right = fb
                st_r.is_initialized = True
                st_r.target_present = True
                self.active_relay_side = 'right'
                self.active_view_side = 'right'
                self.log("RIGHT", f"✅ NEUE REFERENZ AKTIV (RECHTS): Relais erkannt (Ref-L {conf_l*100:.1f}%) – Auswertung scharf!", True)
            return  # <--- BLEIBT SO

        print(
            f"[RELAIS-WEICHE] Stabil nach {st_l.stillness_frames} Frames | "
            f"init(L:{st_l.is_initialized}, R:{st_r.is_initialized}) | "
            f"aktiv vorher: {(self.active_relay_side or 'NONE').upper()}"
        )
        conf_r = self._ref_confidence(clean_r, self.detector.ref_right)
        print(f"[RELAIS-CONF] L={conf_l*100:.1f}% | R={conf_r*100:.1f}% | Limit={CONF_MIN*100:.0f}%")
        if max(conf_l, conf_r) < CONF_MIN:
            self.active_relay_side = None
            self.log("SYSTEM", f"⚠️ Relais-Weiche unsicher (L:{conf_l*100:.1f}% | R:{conf_r*100:.1f}%) -> Ignoriere Frame.")
            return

        winner = 'left' if conf_l >= conf_r else 'right'
        self.active_relay_side = winner
        clean_win = clean_l if winner == 'left' else clean_r
        state_win = st_l if winner == 'left' else st_r

        self.log(winner, f"🔀 Relais-Weiche -> {winner.upper()} (L:{conf_l*100:.1f}% | R:{conf_r*100:.1f}%)")
        shot_found, frame_valid = self.detector.check_background_and_evaluate(clean_win, state_win)
        if frame_valid:
            self.active_view_side = winner
        if shot_found:
            self.renderer.trigger_zoom(winner, self._get_shifted_frame(clean_win, winner))
            self.flush_camera_buffers(2)
            

    def _background_camera_init(self):
        """Initialisiert die Kameras asynchron (USB-Index, RTSP-Stream oder Videodatei)."""
        width_l = self.config.getint('Kameras', 'cam_width_links', fallback=1280)
        height_l = self.config.getint('Kameras', 'cam_height_links', fallback=720)
        width_r = self.config.getint('Kameras', 'cam_width_rechts', fallback=1280)
        height_r = self.config.getint('Kameras', 'cam_height_rechts', fallback=720)

        backend_str = self.config.get('Kameras', 'kamera_backend', fallback='AUTO').upper()
        codec_str = self.config.get('Kameras', 'kamera_codec', fallback='MJPG').upper()
        init_modus = self.config.get('Kameras', 'kamera_init_modus', fallback='PRE').upper()

        raw_l_str = self.config.get('Kameras', 'cam_left_index', fallback='0')
        raw_r_str = self.config.get('Kameras', 'cam_right_index', fallback='1')
        base_l, res_l, off_l, move_l = self._split_source_and_filters(raw_l_str)
        base_r, res_r, off_r, move_r = self._split_source_and_filters(raw_r_str)

        #self.is_shared_relay_source = bool(
        #    self.nutze_kamera_links and self.nutze_kamera_rechts
        #    and getattr(self.sm, 'kamera_kopplung', False)
        #    and str(base_l).lower() == str(base_r).lower()
        #)
        self.is_shared_relay_source = bool(
            self.nutze_kamera_links and self.nutze_kamera_rechts
            and str(base_l).lower() == str(base_r).lower()
        )
        self.relay_filters = {'left': (res_l, off_l), 'right': (res_r, off_r)}
        self.active_relay_side = 'left'

        self.log("SYSTEM", "--- KAMERA HARDWARE STATUS ---", True)

        if self.is_shared_relay_source:
            self.log("SYSTEM", "🔀 Relais-Modus automatisch erkannt (identische Basis-Quelle für L+R).", True)
            move_pos = move_l or move_r
            relay_source = f"{base_l}>{move_pos[0]},{move_pos[1]}" if (move_pos and isinstance(base_l, str)) else base_l
            self.cap_left = AsyncCamera(relay_source, backend_str, width_l, height_l, self.kamera_bildrate, codec_str, init_modus, self.log, "RELAIS (L+R)")
            if self.cap_left.start():
                self.cap_left.set_exposure(self.config.get('Kameras', 'belichtung_links', fallback='Standard'), self.is_windows)
            self.cap_right = None
            self.kameras_bereit = True
            return

        cam_left_idx = self._parse_cam_source(raw_l_str)
        cam_right_idx = self._parse_cam_source(raw_r_str)
        ## ... ab hier wie gehabt (if self.nutze_kamera_links: ...)
        #width_l = self.config.getint('Kameras', 'cam_width_links', fallback=1280)
        #height_l = self.config.getint('Kameras', 'cam_height_links', fallback=720)
        #width_r = self.config.getint('Kameras', 'cam_width_rechts', fallback=1280)
        #height_r = self.config.getint('Kameras', 'cam_height_rechts', fallback=720)
        #
        ## ---> NEU: Dynamische Hardware-Settings <---
        #backend_str = self.config.get('Kameras', 'kamera_backend', fallback='AUTO').upper()
        #codec_str = self.config.get('Kameras', 'kamera_codec', fallback='MJPG').upper()
        #init_modus = self.config.get('Kameras', 'kamera_init_modus', fallback='PRE').upper()
        #
        #self.log("SYSTEM", "--- KAMERA HARDWARE STATUS ---", True)
        
        if self.nutze_kamera_links:
            self.cap_left = AsyncCamera(cam_left_idx, backend_str, width_l, height_l, self.kamera_bildrate, codec_str, init_modus, self.log, "LINKS")
            if self.cap_left.start():
                belichtung_l = self.config.get('Kameras', 'belichtung_links', fallback='Standard')
                self.cap_left.set_exposure(belichtung_l, self.is_windows)
                
        if self.nutze_kamera_rechts:
            self.cap_right = AsyncCamera(cam_right_idx, backend_str, width_r, height_r, self.kamera_bildrate, codec_str, init_modus, self.log, "RECHTS")
            if self.cap_right.start():
                belichtung_r = self.config.get('Kameras', 'belichtung_rechts', fallback='Standard')
                self.cap_right.set_exposure(belichtung_r, self.is_windows)
            
        self.kameras_bereit = True
        
    def read_frames(self):
        """Holt das Bild und die Info, ob OpenCV rechnen muss."""
        if getattr(self, 'is_shared_relay_source', False) and self.cap_left:
            raw, is_new = self.cap_left.read()
            if raw is None:
                return (None, False), (None, False)
            self.last_raw_frame_l = raw
            self.last_raw_frame_r = None
            fl = self.apply_crop(self._apply_source_filters(raw, *self.relay_filters['left']), 'left')
            fr = self.apply_crop(self._apply_source_filters(raw, *self.relay_filters['right']), 'right')
            return (fl, is_new), (fr, is_new)

        frame_l, frame_r = None, None
        new_l, new_r = False, False

        if self.nutze_kamera_links and self.cap_left:
            raw_l, new_l = self.cap_left.read()
            if raw_l is not None:
                self.last_raw_frame_l = raw_l
                frame_l = self.apply_crop(raw_l, 'left')

        if self.nutze_kamera_rechts and self.cap_right:
            raw_r, new_r = self.cap_right.read()
            if raw_r is not None:
                self.last_raw_frame_r = raw_r
                frame_r = self.apply_crop(raw_r, 'right')

        return (frame_l, new_l), (frame_r, new_r)

    def flush_camera_buffers(self, frames_to_drop=2):
        """Pausiert kurz, da die AsyncCamera automatisch weiterläuft und alte Bilder verwirft."""
        # Wir warten einfach kurz, während die Kamera im Hintergrund weiter neue Bilder in den Puffer schiebt.
        # Ein echtes Leeren des Hardware-Puffers (cap.grab()) ist beim asynchronen Ansatz nicht mehr nötig.
        time.sleep(0.05)

    def cleanup(self):
        if hasattr(self, 'capture'):
            self.capture.cleanup()
        self.dm.flush_image_queue()
        # ... Kameras stoppen bleibt gleich
        if self.nutze_kamera_links and getattr(self, 'cap_left', None): 
            self.cap_left.stop()
        if self.nutze_kamera_rechts and getattr(self, 'cap_right', None): 
            self.cap_right.stop()
        cv2.destroyAllWindows()
        cv2.waitKey(1)  # <--- Zwingt Windows, das Schließen-Event sofort abzuarbeiten

    def _play_splash_screen(self):
        """Zeichnet eine flüssige Animation (Pulsierend), bis die Kameras bereit sind."""
        cv2.namedWindow(self.window_name, cv2.WINDOW_NORMAL)
        if getattr(self, 'vollbild', False):
            cv2.setWindowProperty(self.window_name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        else:
            cv2.resizeWindow(self.window_name, 852, 480)
            
        # 1. Logo laden – 0.8 auf 480p entspricht exakt den 1.2 aus ALT.py auf 720p
        logo_img = None
        logo_alpha = None
        new_h, new_w = 0, 0
        
        logo_path = os.path.join(getattr(self.dm, 'BASE_DIR', ''), "logo.png")
        if os.path.exists(logo_path):
            raw_logo = cv2.imread(logo_path, cv2.IMREAD_UNCHANGED)
            if raw_logo is not None and raw_logo.shape[2] == 4:
                h, w = raw_logo.shape[:2]
                scale = 1.2  # Proportional identisch zu ALT.py (1.2 * 480 / 720)
                new_w, new_h = int(w * scale), int(h * scale)
                raw_logo = cv2.resize(raw_logo, (new_w, new_h), interpolation=cv2.INTER_AREA)
                
                logo_alpha = (raw_logo[:, :, 3] / 255.0).astype(np.float32)
                logo_img = raw_logo[:, :, :3].astype(np.float32)
                
        winkel = 0
        start_time = time.time()
        
        while not getattr(self, 'kameras_bereit', False):
            # Nativ auf 852x480 im reflexionsfreien Anthrazit-Dunkelgrau
            splash = np.full((480, 852, 3), (235, 35, 35), dtype=np.uint8)
            elapsed = time.time() - start_time
            
            # --- Logo pulsieren lassen ---
            if logo_img is not None:
                pulse_factor = 0.6 + (0.4 * math.sin(elapsed * 3.0))
                current_alpha = logo_alpha * pulse_factor
                inv_alpha = 1.0 - current_alpha
                
                c_y = (480 - new_h) // 2
                c_x = (852 - new_w) // 2
                
                roi = splash[c_y:c_y+new_h, c_x:c_x+new_w].astype(np.float32)
                blended = (roi * np.dstack([inv_alpha]*3)) + (logo_img * np.dstack([current_alpha]*3))
                splash[c_y:c_y+new_h, c_x:c_x+new_w] = blended.astype(np.uint8)
            else:
                cv2.putText(splash, "TargetVision DeLuebs", (250, 240), 
                            cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2, cv2.LINE_AA)
            
            # --- Text & Spinner rechts nebeneinander (exakt proportioniert auf 852x480) ---
            load_txt = "Lade Hardware..."
            cv2.putText(splash, load_txt, (625, 457), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, (200, 200, 200), 1, cv2.LINE_AA)
            cv2.ellipse(splash, (798, 451), (12, 12), winkel, 0, 280, (50, 200, 255), 2, cv2.LINE_AA)
            
            cv2.imshow(self.window_name, splash)
            cv2.waitKey(33)
            winkel = (winkel + 15) % 360


    def refresh_gui_settings_from_config(self):
        """Aktualisiert alle GUI-spezifischen Attribute live aus dem Config-Objekt im RAM."""
        self.nutze_kamera_links = self.config.getboolean('Kameras', 'nutze_kamera_links', fallback=True)
        self.nutze_kamera_rechts = self.config.getboolean('Kameras', 'nutze_kamera_rechts', fallback=False)
        self.ausloeser_durch_erschuetterung = self.config.getboolean('Erkennung', 'ausloeser_durch_erschuetterung', fallback=False)
        self.still_stack_size = max(1, self.config.getint('Timing', 'still_stack_size', fallback=6))
        
        self.fps_limit = self.config.getint('Timing', 'fps_limit', fallback=30)
        
        # ---> NEU: Hardware-Bildrate für die Kamera auslesen <---
        self.kamera_bildrate = self.config.getint('Timing', 'kamera_bildrate', fallback=30)
        
        self.vollbild = self.config.getboolean('Anzeige', 'vollbild', fallback=False)
        
        if hasattr(self, 'renderer'):
            self.renderer.refresh_settings()

    def show_config_alert(self):
        healed_list = self.config.healed_parameters
        count = len(healed_list)

        def _format_healed(p):
            p_str = str(p).strip()
            if "=" in p_str:
                return f"• {p_str}"
            if p_str.startswith("[") and "]" in p_str:
                sec, key = p_str[1:].split("]", 1)
                sec, key = sec.strip(), key.strip()
                if self.config.has_option(sec, key):
                    return f"• [{sec}] {key} = {self.config.get(sec, key)}"
            for sec in self.config.sections():
                if self.config.has_option(sec, p_str):
                    return f"• {p_str} = {self.config.get(sec, p_str)}"
            return f"• {p_str}"

        display_list = "\n".join([_format_healed(p) for p in healed_list[:10]])
        if count > 10:
            display_list += f"\n• ... und {count - 10} weitere."

        titel = "Neue Einstellungen verfügbar"
        text = (
            f"Es wurden {count} neue oder fehlende Konfigurations-Parameter entdeckt "
            "und vorübergehend mit folgenden sicheren Standardwerten ergänzt:\n\n"
            f"{display_list}\n\n"
            "Tipp: Öffne bei Gelegenheit das 'Labor & Einstellungen' "
            "und klicke dort auf 'Einstellungen speichern', um die neuen Werte "
            "dauerhaft in deine config.ini zu übernehmen."
        )

        temp_root = tk.Tk()
        temp_root.withdraw()
        temp_root.attributes('-topmost', True)
        messagebox.showinfo(titel, text, master=temp_root)
        temp_root.destroy()
        self.config.healed_parameters.clear()
            
    def log(self, side, text, show_gui=False):
        timestamp = datetime.now().strftime('%H:%M:%S.%f')[:-3]
        log_msg = f"[{timestamp}] [{side.upper()}] {text}"
        self.dm.write_log(log_msg)
        if show_gui:
            gui_text = "".join(c for c in text if ord(c) < 1000).strip()
            # Keine willkürliche 45-Zeichen-Kürzung mehr – der Renderer bricht jetzt bei Bedarf sauber um!
            # =========================================================================
            # ---> DER FIX: Wir prüfen, ob der Renderer (das HUD) überhaupt schon existiert!
            # =========================================================================
            if hasattr(self, 'renderer'):
                self.renderer.set_message(side, gui_text)

    def apply_crop(self, frame, side):
        if frame is None: return None
        h, w = frame.shape[:2]
        self.raw_dims[side] = (h, w)
        sec = 'Crop_Links' if side == 'left' else 'Crop_Rechts'
        top = self.config.getint(sec, 'cut_top')
        bottom = self.config.getint(sec, 'cut_bottom')
        left = self.config.getint(sec, 'cut_left')
        right = self.config.getint(sec, 'cut_right')
        self.current_crops[side] = (top, bottom, left, right)
        y1 = max(0, top)
        y2 = max(0, h - bottom)
        x1 = max(0, left)
        x2 = max(0, w - right)
        if y1 >= y2 or x1 >= x2:
            cropped = frame
        else:
            cropped = frame[y1:y2, x1:x2]

        if hasattr(self.sm, 'set_frame_shape') and self.sm.frame_shapes.get(side) != cropped.shape[:2]:
            self.sm.set_frame_shape(side, cropped.shape[:2])

        return cropped

    def _get_shifted_frame(self, frame, side):
        """ELA: Verschiebt das Kamera-Rohbild passend zum aktuell berechneten Shift."""
        if frame is None or not self.detector.verschiebungskorrektur:
            return frame
        dx, dy = self.detector.last_shift.get(side, (0, 0))
        if dx == 0 and dy == 0:
            return frame
        return self.detector._shift_image_exact(frame, dx, dy)
    
    def _collect_still_frame(self, side, frame, still_counter, stillness_frames):
        """Sammelt nur die letzten N Frames am Ende der Ruhephase (schont RAM & CPU)."""
        if still_counter > max(0, stillness_frames - self.still_stack_size):
            self.still_buffers[side].append(frame.copy())

    def _get_stacked_frame(self, side, fallback_frame):
        """Mittelt die gesammelten Ruhe-Frames (Temporal Averaging) gegen Rauschen & Flackern."""
        buf = self.still_buffers.get(side, [])
        valid = [f for f in buf if f.shape == fallback_frame.shape]
        buf.clear()
        if len(valid) <= 1:
            return fallback_frame

        acc = np.zeros_like(fallback_frame, dtype=np.float32)
        for f in valid:
            acc += f
        return np.clip((acc / len(valid)) + 0.5, 0, 255).astype(np.uint8)  # <--- BLEIBT SO
    
    def process_camera(self, frame, state):
        if frame is None: return

        # Zoom-Blocker prüft im Renderer
        anim = self.renderer.zoom_animation.get(state.side)  # <--- BLEIBT SO
        if anim:
            if time.time() - anim['start_time'] < anim['duration']:
                return  
            self.renderer.zoom_animation[state.side] = None
            if self.ausloeser_durch_erschuetterung:
                state.is_moving = True
                state.still_counter = 0
                self.still_buffers[state.side].clear()

        war_vorher_da = state.target_present

        # =====================================================================
        # ---> DER NEUE, STILLE & BEWEGUNGS-SICHERE STARTUP-CHECK <---
        # =====================================================================
        if not state.is_initialized:
            signal_lost, contrast = state.is_signal_lost(frame)
            if signal_lost:
                if not getattr(state, '_is_signal_lost_logged', False):
                    self.log(state.side, f"STARTUP-CHECK: Warte auf Signal (Kontrast-StdDev: {contrast:.1f} < {state.min_contrast_stddev:.1f}).")
                    state._is_signal_lost_logged = True
                return
            state._is_signal_lost_logged = False
                
            bg_visible, bg_percent = state.is_background_visible(frame)
            
            # --- Im Startup-Check (if not state.is_initialized:) ---
            if bg_visible:  # <--- BLEIBT SO
                self.still_buffers[state.side].clear()
                if not getattr(state, '_is_waiting', False):
                    self.log(state.side, f"STARTUP-CHECK: Hintergrund zu {bg_percent:.1f}% sichtbar.")
                    self.log(state.side, f"⏸️ RESET/START WARTET: Keine Scheibe im Bild (Wand {bg_percent:.1f}%) – warte auf Einfahren...", True)
                    state._is_waiting = True 
                state.target_present = False
                return  # <--- BLEIBT SO 
            else:
                # Startup-Check wartet IMMER auf Stillstand (auch bei ausloeser_durch_erschuetterung = no),
                # damit Handbewegungen oder einfahrende Scheiben keine unscharfe Referenz erzeugen.
                has_motion = state.check_motion(frame)
                if has_motion:
                    state.still_counter = 0
                    self.still_buffers[state.side].clear()
                    if not getattr(state, '_startup_moving', False):
                        self.log(state.side, "STARTUP-CHECK: Scheibe erkannt, bremst ab... Warte auf Stillstand.", True)
                        state._startup_moving = True
                    return
                else:
                    state.still_counter += 1
                    self._collect_still_frame(state.side, frame, state.still_counter, state.stillness_frames)
                    if state.still_counter < state.stillness_frames:
                        return
                    else:
                        state.still_counter += 1
                        self._collect_still_frame(state.side, frame, state.still_counter, state.stillness_frames)
                        if state.still_counter < state.stillness_frames:
                            return


                self.log(state.side, f"STARTUP-CHECK: Hintergrund zu {bg_percent:.1f}% sichtbar.")
                self.log(state.side, "Status: Scheibe stabil! Speichere Initial-Referenz.", True)
                state.target_present = True
                state._is_waiting = False 
                state._startup_moving = False
                
                clean_ref = self._get_stacked_frame(state.side, frame)  # <--- BLEIBT SO
                feedback = self.detector.set_reference_image(clean_ref, state.side)
                if feedback:
                    if state.side == 'left': 
                        self.calib_feedback_left = feedback
                    else: 
                        self.calib_feedback_right = feedback
                    # ---> ELA FIX: Sag dem StateManager sofort, was Sache ist! <---
                    self.sm.set_nullpunkt(state.side, feedback['cx'], feedback['cy'])
                
                self.log(state.side, f"✅ NEUE REFERENZ AKTIV ({state.side.upper()}): Gespeichert & Auswertung scharf!", True)
                self.log(state.side, "-" * 60)  # <--- BLEIBT SO
                state.is_initialized = True
                self.active_view_side = state.side
                return

        if self.ausloeser_durch_erschuetterung:
            has_motion = state.check_motion(frame)
            if has_motion:
                if not state.is_moving:
                    self.log(state.side, "Bewegung (Erschütterung/Fahrt) gestartet.", True)
                state.is_moving = True
                state.still_counter = 0
                self.still_buffers[state.side].clear()
            else:
                if state.is_moving:
                    state.still_counter += 1
                    self._collect_still_frame(state.side, frame, state.still_counter, state.stillness_frames)
                    if state.still_counter >= state.stillness_frames:
                        state.is_moving = False
                        self.log(state.side, "Bewegung beendet (Bild stabil).")
                        
                        clean_frame = self._get_stacked_frame(state.side, frame)
                        shot_found, frame_valid = self.detector.check_background_and_evaluate(clean_frame, state)
                        if frame_valid:
                            self.active_view_side = state.side
                        if shot_found:
                            #zoom_frame = self._get_shifted_frame(frame, state.side)
                            zoom_frame = self._get_shifted_frame(clean_frame, state.side)
                            if state.side == 'left': self.last_frame_l = zoom_frame
                            else: self.last_frame_r = zoom_frame
                            self.renderer.trigger_zoom(state.side, zoom_frame)
                            self.flush_camera_buffers(2)
                        self.log(state.side, "-" * 60)
        else:
            current_time = time.time()
            if current_time - state.last_scan_time > 1.5:
                state.last_scan_time = current_time
                
                shot_found, frame_valid = self.detector.check_background_and_evaluate(frame, state)
                if shot_found:
                    self.active_view_side = state.side
                elif frame_valid and self.active_view_side != state.side:
                    other_state = self.sm.state_left if state.side == 'right' else self.sm.state_right
                    if not (other_state and other_state.target_present):
                        self.active_view_side = state.side
                if shot_found:
                    zoom_frame = self._get_shifted_frame(frame, state.side)
                    if state.side == 'left': self.last_frame_l = zoom_frame
                    else: self.last_frame_r = zoom_frame
                    self.renderer.trigger_zoom(state.side, zoom_frame)
                    self.flush_camera_buffers(2)
                #if shot_found: 
                #    # ---> ELA FIX: Zoom-Bild ebenfalls verschieben! <---
                #    dx, dy = self.detector.last_shift.get(state.side, (0, 0))
                #    if dx != 0 or dy != 0:
                #        zoom_frame = self.detector._shift_image_exact(frame, dx, dy)
                #    else:
                #        zoom_frame = frame
                #    self.renderer.trigger_zoom(state.side, zoom_frame)
                #    self.flush_camera_buffers(2)

        ## ---> ELA FIX: Hat die Engine die Scheibe gerade in diesem Moment neu erkannt? <---
        #if state.target_present and not war_vorher_da:
        #    feedback = getattr(state, 'latest_feedback', None)
        #    if feedback:
        #        feedback['time'] = time.time()  # Startet die 15-Sekunden-Anzeige
        #        if state.side == 'left': 
        #            self.calib_feedback_left = feedback
        #        else: 
        #            self.calib_feedback_right = feedback
        #    state.latest_feedback = None

#    def read_frames(self):
#        frame_l, frame_r = None, None
#        
#        # SCHRITT 1: Beide Kameras fast zeitgleich anweisen, den Sensor "einzufrieren" (grab)
#        # Das geht blitzschnell und blockiert nicht die vollen 33ms!
#        if self.nutze_kamera_links and self.cap_left: 
#            self.cap_left.grab()
#        if self.nutze_kamera_rechts and self.cap_right: 
#            self.cap_right.grab()
#            
#        # SCHRITT 2: Die eingefrorenen Bilder nacheinander abholen und decodieren (retrieve)
#        if self.nutze_kamera_links and self.cap_left: 
#            ret_l, raw_l = self.cap_left.retrieve()
#            frame_l = self.apply_crop(raw_l, 'left') if ret_l else None
#            
#        if self.nutze_kamera_rechts and self.cap_right: 
#            ret_r, raw_r = self.cap_right.retrieve()
#            frame_r = self.apply_crop(raw_r, 'right') if ret_r else None
#            
#        return frame_l, frame_r
#
#    def flush_camera_buffers(self, frames_to_drop=5):
#        for _ in range(frames_to_drop):
#            if self.nutze_kamera_links and self.cap_left: self.cap_left.grab()
#            if self.nutze_kamera_rechts and self.cap_right: self.cap_right.grab()
#            # Hier brauchen wir retrieve() gar nicht, weil wir die Bilder ja eh wegwerfen!
#
    # def _smart_set(self, cap, prop, target_value): #BRAUCHEN WIR DIE HIER???
    #     """Setzt einen OpenCV-Parameter nur, wenn er abweicht, um irrelevante USB-Neustarts zu verhindern."""
    #     if cap.get(prop) != target_value:
    #         cap.set(prop, target_value)
    
#    def _set_camera_exposure(self, cap, belichtung_str):
#        """Erzwingt zuverlässig das Setzen der Belichtung (mit Smart-Check)."""
#        if not cap or not cap.isOpened() or belichtung_str == 'Standard':
#            return
#            
#        auto_mode_val = 1 if self.is_windows else 3
#        manual_mode_val = 0 if self.is_windows else 1
#            
#        if belichtung_str == 'Auto':
#            self._smart_set(cap, cv2.CAP_PROP_AUTO_EXPOSURE, auto_mode_val)
#        else:
#            try:
#                exp_val = int(belichtung_str)
#                # Nur in den manuellen Modus zwingen, falls sie noch auf Auto steht
#                if cap.get(cv2.CAP_PROP_AUTO_EXPOSURE) != manual_mode_val:
#                    cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, manual_mode_val)
#                    time.sleep(0.05)
#                
#                self._smart_set(cap, cv2.CAP_PROP_EXPOSURE, exp_val)
#            except ValueError:
#                pass

    def apply_handover(self, zip_path):
        package = self.dm.import_match_package(zip_path)
        if not package: return
        
        # 1. Wir laden den NEUEN Parser aus dem Labor-Paket
        new_config = package['config']
        
        # 2. Wir definieren alle "tiefen" Systemeinstellungen, die einen Neustart erzwingen
        reboot_required = False
        reboot_triggers = []
        
        check_keys = [
            ('Kameras', 'nutze_kamera_links'),
            ('Kameras', 'nutze_kamera_rechts'),
            ('Kameras', 'cam_left_index'),
            ('Kameras', 'cam_right_index'),
            ('Kameras', 'cam_width_links'),
            ('Kameras', 'cam_height_links'),
            ('Kameras', 'cam_width_rechts'),
            ('Kameras', 'cam_height_rechts'),
            ('Anzeige', 'vollbild'),
            ('Timing', 'fps_limit')
            #('Crop_Links', 'cut_top'), ('Crop_Links', 'cut_bottom'), ('Crop_Links', 'cut_left'), ('Crop_Links', 'cut_right'),
            #('Crop_Rechts', 'cut_top'), ('Crop_Rechts', 'cut_bottom'), ('Crop_Rechts', 'cut_left'), ('Crop_Rechts', 'cut_right')
        ]
        
        # 3. Wir vergleichen die NEUEN Werte mit den ALTEN Werten, die aktuell im System ticken
        for section, key in check_keys:
            # Sicherheitscheck: Falls eine Sektion in der alten Config fehlen sollte
            if not self.config.has_section(section):
                self.config.add_section(section)
            if not new_config.has_section(section):
                new_config.add_section(section)
                
            old_val = self.config.get(section, key, fallback=None)
            new_val = new_config.get(section, key, fallback=None)
            
            if str(old_val).strip() != str(new_val).strip():
                reboot_required = True
                reboot_triggers.append(f"[{section}] {key}")
        
        # 4. Wenn eine Kern-Einstellung geändert wurde -> Notbremse!
        if reboot_required:
            trigger_list = "\n".join([f"• {t}" for t in reboot_triggers])
            self.log("SYSTEM", f"⚠️ Tiefe System-Änderungen erkannt. Neustart erforderlich!", True)
            self.dm.flush_image_queue()
            
            msg = (
                "Du hast im Labor tiefe Systemeinstellungen geändert:\n\n"
                f"{trigger_list}\n\n"
                "Das System wird nun sicher beendet, um die Hardware-Verbindung "
                "und die Bild-Puffer sauber neu aufzubauen.\n"
                "Bitte starte TargetVision danach einfach neu!"
            )
            messagebox.showinfo("Neustart erforderlich", msg)
            self.trigger_exit = True
            return
            
        # 5. Ab hier: Es wurden nur weiche Parameter (Filter, Toleranzen) ODER Live-Hardware-Befehle geändert!
        # Wir laden die neue Config nun offiziell in das Hauptsystem.
        self.config.read(self.dm.CONFIG_FILE, encoding='utf-8')

        # =====================================================================
        # ---> Belichtung live auf die laufenden Kameras anwenden! <---
        # =====================================================================
        if self.nutze_kamera_links and self.cap_left:
            belichtung_l = self.config.get('Kameras', 'belichtung_links', fallback='Standard')
            self.cap_left.set_exposure(belichtung_l, self.is_windows)
                
        if self.nutze_kamera_rechts and self.cap_right:
            belichtung_r = self.config.get('Kameras', 'belichtung_rechts', fallback='Standard')
            self.cap_right.set_exposure(belichtung_r, self.is_windows)
        # =====================================================================
        
        # Weiche Variablen im laufenden Betrieb updaten
        self.refresh_gui_settings_from_config()
        self.detector.refresh_settings_from_config()

        if self.detector.ref_left is not None:
            self.calib_feedback_left = self.detector.ninja_kalibrierungs_check(self.detector.ref_left, 'left')
        if self.detector.ref_right is not None:
            self.calib_feedback_right = self.detector.ninja_kalibrierungs_check(self.detector.ref_right, 'right')

        for img_name, img_data in package['images'].items():
            base_name = os.path.basename(img_name)
            if base_name.startswith("ZZZ_Live_Snapshot"):
                continue
            clean_name = base_name.replace('.png', '').replace('.jpg', '')
            self.dm.save_debug_image(clean_name, img_data)
            
        if package['match_data']:
            self.sm.load_match_state(package['match_data'])
            
        for s in ['left', 'right']:
            state = self.sm.state_left if s == 'left' else self.sm.state_right
            if not state: continue
            
            state.prev_gray = None
            state.is_moving = False
            state.still_counter = 0
            
            mask_name = next((f for f in package['images'] if f"diff_gesamt_{s}" in f or f"cumulative_startmask_{s}" in f), None)
            if mask_name:
                mask_bgr = package['images'][mask_name]
                state.cumulative_mask = cv2.cvtColor(mask_bgr, cv2.COLOR_BGR2GRAY)
                self.dm.save_debug_image(f"cumulative_startmask_{s}", state.cumulative_mask)
                state.is_fortsetzung = True
    
    def execute_manual_reset(self, side, frame_l, frame_r):  # <--- BLEIBT SO
        """Leitet den Reset inkl. aktueller Bilder an den StateManager weiter."""
        if side in self.still_buffers:
            self.still_buffers[side].clear()
        if hasattr(self.dm, 'clear_debug_images'):
            self.dm.clear_debug_images(side)

        # A) Laufende Zoom-Fahrt sofort abbrechen (gibt auch process_camera sofort frei)
        if hasattr(self, 'renderer'):
            if side == 'all':
                self.renderer.zoom_animation['left'] = None
                self.renderer.zoom_animation['right'] = None
            elif side in self.renderer.zoom_animation:
                self.renderer.zoom_animation[side] = None

        # Den cleveren Reset (inkl. Auto-Park-Erkennung) im StateManager aufrufen
        self.sm.reset_match(side, frame_l, frame_r)

        # Freeze der resetteten Seite sofort aufheben -> zeigt direkt wieder Live-Bild
        if side in ('left', 'all'):
            self.last_frame_l = None
        if side in ('right', 'all'):
            self.last_frame_r = None

        # Im Relais-Modus steuert state_left die gemeinsame Ruhephase -> sauber neu anstoßen
        if getattr(self, 'is_shared_relay_source', False) and self.sm.state_left:
            if side in ('left', 'right'):
                self.forced_relay_ref_side = side
            self.sm.state_left.is_moving = True
            self.sm.state_left.still_counter = 0
            self.still_buffers['left'].clear()
            self.still_buffers['right'].clear()

        self.log(side, "🔄 MANUELLER RESET: Zoom beendet – warte auf stabiles Bild für neue Referenz...", True)
        self.log(side, "-" * 60)  # <--- BLEIBT SO

    #def process_resets(self, frame_l, frame_r):
    #    if self.trigger_reset_left:
    #        self.execute_manual_reset('left', frame_l)
    #        self.trigger_reset_left = False
    #    if self.trigger_reset_right:
    #        self.execute_manual_reset('right', frame_r)
    #        self.trigger_reset_right = False

    def show_pause_screen(self, message):
        pause_frame = np.full((720, 1280, 3), (35, 35, 35), dtype=np.uint8)
        font = cv2.FONT_HERSHEY_SIMPLEX
        
        (w1, h1), _ = cv2.getTextSize(message, font, 1.2, 2)
        cv2.putText(pause_frame, message, ((1280 - w1) // 2, 320), font, 1.2, (50, 200, 255), 2, cv2.LINE_AA)
        
        text2 = "Bitte schließe das andere Fenster, um hier fortzufahren."
        (w2, h2), _ = cv2.getTextSize(text2, font, 0.8, 1)
        cv2.putText(pause_frame, text2, ((1280 - w2) // 2, 400), font, 0.8, (180, 180, 180), 1, cv2.LINE_AA)
        
        if self.vollbild:
            cv2.setWindowProperty(self.window_name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_NORMAL)
            cv2.resizeWindow(self.window_name, 1280, 720)
        
        cv2.imshow(self.window_name, pause_frame)
        cv2.waitKey(100)

    def check_keys(self, frame_start_time):
        # OpenCV bekommt rigoros nur 1 Millisekunde, um das GUI zu updaten und Keys abzufangen!
        raw_key = cv2.waitKeyEx(1)
        key = raw_key & 0xFF
        
        # ---> NEU: Der sanfte FPS-Limiter (falls die Kamera unendlich schnell liefert)
        if self.fps_limit > 0:
            target_duration = 1.0 / self.fps_limit
            elapsed = time.perf_counter() - frame_start_time
            if elapsed < target_duration:
                # time.sleep verbrät keine CPU-Last, bremst aber virtuelle Kameras sauber ein
                time.sleep(target_duration - elapsed)
        
        if self.trigger_exit:
            return True

        # =========================================================================
        # ---> DER ZOMBIE-FIX: Prüfen, ob das Fenster über das 'X' geschlossen wurde!
        # =========================================================================
        try:
            if cv2.getWindowProperty(self.window_name, cv2.WND_PROP_VISIBLE) < 1:
                self.log("SYSTEM", "Fenster über 'X' geschlossen. Beende TargetVision...")
                return True
        except cv2.error:
            # Fallback, falls OpenCV beim Prüfen eines toten Fensters meckert
            return True

        if key == ord('q'): pass #return True
        elif key == ord('r'): pass
            #if self.nutze_kamera_links: self.trigger_reset_left = True
            #if self.nutze_kamera_rechts: self.trigger_reset_right = True
            
        elif key == 32:  # Leertaste (Space)
            is_file = False
            is_paused = False
            if self.nutze_kamera_links and getattr(self, 'cap_left', None) and self.cap_left.is_local_file:
                is_file = True
                is_paused = self.cap_left.toggle_pause()
            if self.nutze_kamera_rechts and getattr(self, 'cap_right', None) and self.cap_right.is_local_file:
                is_file = True
                is_paused = self.cap_right.toggle_pause()
                
            if is_file:
                if is_paused:
                    self.log("SYSTEM", "⏸️ Video-Wiedergabe pausiert (Leertaste).", True)
                else:
                    self.log("SYSTEM", "▶️ Video-Wiedergabe fortgesetzt (Leertaste).", True)
            return False # Key abfangen

        # Zentrum-Feinjustierung (IMMER aktiv): WASD = Links, Pfeiltasten = Rechts
        arrow_map = {
            2490368: (0.0, -0.2), 65362: (0.0, -0.2),  # Hoch (Win / Linux)
            2621440: (0.0,  0.2), 65364: (0.0,  0.2),  # Runter
            2424832: (-0.2, 0.0), 65361: (-0.2, 0.0),  # Links
            2555904: ( 0.2, 0.0), 65363: ( 0.2, 0.0),  # Rechts
        }
        wasd_map = {
            ord('w'): (0.0, -0.2), ord('W'): (0.0, -0.2),
            ord('s'): (0.0,  0.2), ord('S'): (0.0,  0.2),
            ord('a'): (-0.2, 0.0), ord('A'): (-0.2, 0.0),
            ord('d'): ( 0.2, 0.0), ord('D'): ( 0.2, 0.0),
        }

        active_side = None
        active_fb = None
        dx, dy = 0.0, 0.0

        if raw_key in arrow_map and self.nutze_kamera_rechts:
            active_side = 'right'
            active_fb = self.calib_feedback_right
            dx, dy = arrow_map[raw_key]
        elif key in wasd_map and self.nutze_kamera_links:
            active_side = 'left'
            active_fb = self.calib_feedback_left
            dx, dy = wasd_map[key]

        # Blindflug-Schutz: In der Einzel-Ansicht darf nur die gerade sichtbare Seite justiert werden
        if active_side and getattr(self.renderer, 'single_view_active', False) and self.nutze_kamera_links and self.nutze_kamera_rechts:
            visible_side = self.renderer._get_single_view_side()
            if active_side != visible_side:
                self.log("SYSTEM", f"ℹ️ Einzel-Ansicht zeigt {visible_side.upper()} – Justierung für {active_side.upper()} gesperrt.", True)
                return False

        if active_side and active_fb:
            new_x = round(active_fb['cx'] + dx, 3)
            new_y = round(active_fb['cy'] + dy, 3)

            self.sm.set_nullpunkt(active_side, new_x, new_y)

            active_fb['cx'] = new_x
            active_fb['cy'] = new_y
            active_fb['time'] = time.time()  # Weckt Referenzbild + grüne Ringe sofort wieder auf

            for shot in self.sm.shots:
                if shot['side'] == active_side:
                    new_score, raw_score = self.sm.calculate_score(active_side, shot['pos'][0], shot['pos'][1])
                    shot['score'] = new_score
                    shot['raw_score'] = raw_score

            self.log("SYSTEM", f"🎯 Zentrum {active_side.upper()} feinjustiert: X:{new_x:.3f} Y:{new_y:.3f}", True)

        return False

#    def cleanup(self):
#        self.dm.flush_image_queue()
#        if self.nutze_kamera_links: self.cap_left.release()
#        if self.nutze_kamera_rechts: self.cap_right.release()
#        cv2.destroyAllWindows()

    def on_mouse_click(self, event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            if getattr(self, 'active_picker', None) is not None:
                s = self.active_picker['side']
                mode = self.active_picker.get('mode', 'edit') 
                
                raw_x = (x - self.renderer.pad_x) / self.renderer.scale_x
                raw_y = (y - self.renderer.pad_y) / self.renderer.scale_y

                if self.renderer.w_left_displayed > 0 and raw_x <= self.renderer.w_left_displayed:
                    clicked_side = 'left'
                else:
                    clicked_side = 'right'
                    raw_x -= self.renderer.w_left_displayed

                # ---> ELA FIX: Klick durch das Zoom-Korsett (Cinematic Zoom) zurückrechnen! <---
                z_params = getattr(self.renderer, 'last_zoom_params', {}).get(clicked_side, (1.0, 0.0, 0.0))
                z_factor, z_ox, z_oy = z_params

                if z_factor > 1.0:
                    raw_x = (raw_x - z_ox) / z_factor
                    raw_y = (raw_y - z_oy) / z_factor

                if raw_x < 0:
                    self.log("SYSTEM", "⚠️ Klick war außerhalb des Bildes! Bitte nochmal.", True)
                    return

                picked_x, picked_y = int(raw_x), int(raw_y)
                coupled = bool(self.sm.kamera_kopplung and self.nutze_kamera_links and self.nutze_kamera_rechts)

                if clicked_side != s:
                    proj = self.sm.project_point(clicked_side, picked_x, picked_y, s) if (mode == 'edit' and coupled) else None
                    if proj is None:
                        self.log("SYSTEM", "⚠️ Klick war auf der falschen Seite! Bitte nochmal.", True)
                        return
                    picked_x, picked_y = round(proj[0], 1), round(proj[1], 1) 
                
                if mode == 'center':
                    self.sm.set_nullpunkt(s, picked_x, picked_y)
                    self.log("SYSTEM", f"🎯 Neues Zentrum {s.upper()} gesetzt: X:{picked_x} Y:{picked_y}", True)
                    
                    old_fb = self.calib_feedback_left if s == 'left' else self.calib_feedback_right
                    new_fb = {
                        'cx': picked_x, 'cy': picked_y,
                        'red_cx': picked_x, 'red_cy': picked_y,
                        'ideal_rx': old_fb['ideal_rx'] if old_fb else 150, 
                        'ideal_ry': old_fb['ideal_ry'] if old_fb else 150,
                        'red_rx': 0, 'red_ry': 0,
                        'show_red': False,
                        'time': time.time() 
                    }
                    if s == 'left': self.calib_feedback_left = new_fb
                    else: self.calib_feedback_right = new_fb
                        
                    for shot in self.sm.shots:
                        if shot['side'] == s:
                            new_score, raw_score = self.sm.calculate_score(s, shot['pos'][0], shot['pos'][1])
                            shot['score'] = new_score
                            shot['raw_score'] = raw_score
                            
                    self.active_picker = None 
                    return
                else:
                    self.picked_coords = (picked_x, picked_y) 
                    self.picked_coords_ready = True
                    self.log("SYSTEM", f"✅ Koordinaten für Treffer übernommen!", True)
                    return
                
        if event == cv2.EVENT_LBUTTONDOWN:
            if self.renderer.btn_exit_coords:
                ex1, ey1, ex2, ey2 = self.renderer.btn_exit_coords
                if ex1 <= x <= ex2 and ey1 <= y <= ey2:
                    self.trigger_exit = True
                    return
            
            # Innerhalb von: if event == cv2.EVENT_LBUTTONDOWN:
            if getattr(self.renderer, 'btn_record_coords', None):
                rx1, ry1, rx2, ry2 = self.renderer.btn_record_coords
                if rx1 <= x <= rx2 and ry1 <= y <= ry2:
                    is_stopped = not self.capture.toggle_recording(self.dm.REC_FOLDER, raw_mode=False)
                    if is_stopped: self._show_recording_saved_popup(self.capture.get_last_recorded_files())
                    return
            
            if getattr(self.renderer, 'btn_pause_coords', None):
                px1, py1, px2, py2 = self.renderer.btn_pause_coords
                if px1 <= x <= px2 and py1 <= y <= py2:
                    self.capture.toggle_pause()
                    return
            
            if getattr(self.renderer, 'btn_zip_coords', None):
                zx1, zy1, zx2, zy2 = self.renderer.btn_zip_coords
                if zx1 <= x <= zx2 and zy1 <= y <= zy2:
                    self.log("SYSTEM", "Generiere Debug-Paket... Bitte warten.", True)
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    zip_filepath = os.path.join(self.dm.ZIP_FOLDER, f"Debug_Paket_{timestamp}.zip")
                    self.dm.flush_image_queue()
                    success = self.dm.export_match_package(
                        filepath=zip_filepath,
                        source_folder=self.dm.DEBUG_FOLDER,
                        apply_diet_filter=False
                    )
                    if success:
                        self.log("SYSTEM", "Debug-ZIP wurde erfolgreich gespeichert!", True)
                    else:
                        self.log("SYSTEM", "Fehler beim Erstellen der Debug-ZIP!", True)
                    return
            
            if self.nutze_kamera_links and getattr(self.renderer, 'btn_left_coords', None):
                bx1, by1, bx2, by2 = self.renderer.btn_left_coords
                if bx1 <= x <= bx2 and by1 <= y <= by2:
                    self.trigger_reset_left = True
                    return
            
            if self.nutze_kamera_rechts and getattr(self.renderer, 'btn_right_coords', None):
                bx1, by1, bx2, by2 = self.renderer.btn_right_coords
                if bx1 <= x <= bx2 and by1 <= y <= by2:
                    self.trigger_reset_right = True
                    return
            
                
            
            if self.nutze_kamera_links and getattr(self.renderer, 'btn_edit_left_coords', None):
                ex1, ey1, ex2, ey2 = self.renderer.btn_edit_left_coords
                if ex1 <= x <= ex2 and ey1 <= y <= ey2:
                    self.trigger_edit_left = True
                    return
            
            if self.nutze_kamera_rechts and getattr(self.renderer, 'btn_edit_right_coords', None):
                ex1, ey1, ex2, ey2 = self.renderer.btn_edit_right_coords
                if ex1 <= x <= ex2 and ey1 <= y <= ey2:
                    self.trigger_edit_right = True
                    return
            
            if self.nutze_kamera_links and getattr(self.renderer, 'btn_center_left_coords', None):
                cx1, cy1, cx2, cy2 = self.renderer.btn_center_left_coords
                if cx1 <= x <= cx2 and cy1 <= y <= cy2:
                    self.active_picker = {'mode': 'center', 'side': 'left'}
                    self.log("SYSTEM", "🎯 Klicke ins LINKE Kamerabild, um das neue Zentrum zu setzen!", True)
                    return
            
            if self.nutze_kamera_rechts and getattr(self.renderer, 'btn_center_right_coords', None):
                cx1, cy1, cx2, cy2 = self.renderer.btn_center_right_coords
                if cx1 <= x <= cx2 and cy1 <= y <= cy2:
                    self.active_picker = {'mode': 'center', 'side': 'right'}
                    self.log("SYSTEM", "🎯 Klicke ins RECHTE Kamerabild, um das neue Zentrum zu setzen!", True)
                    return
            
            if getattr(self.renderer, 'btn_highscore_coords', None):
                hx1, hy1, hx2, hy2 = self.renderer.btn_highscore_coords
                if hx1 <= x <= hx2 and hy1 <= y <= hy2:
                    self.log("SYSTEM", "Öffne Highscore-Tabelle...", True)
                    
                    self.show_pause_screen("Highscore-Tabelle geöffnet")
                        
                    proc = subprocess.Popen(["python", "HighscoreViewDeLuebs.py"])
                    while proc.poll() is None:
                        cv2.waitKey(100)
                        
                    if self.vollbild:
                        cv2.setWindowProperty(self.window_name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
                        cv2.waitKey(50)
                    return
                    
            if getattr(self.renderer, 'btn_save_coords', None):
                sx1, sy1, sx2, sy2 = self.renderer.btn_save_coords
                if sx1 <= x <= sx2 and sy1 <= y <= sy2:
                    self.log("SYSTEM", "Frage nach Spielername...")
                    
                    player_counts = {}
                    latest_sn_map = {}
                    # Gehe die Highscore chronologisch durch (älteste bis neueste, um die LETZTE Startnummer zu behalten)
                    # Normalerweise ist data so sortiert, dass die neusten hinten angehängt werden.
                    for entry in self.sm.hm.data:
                        names = entry.get("spieler", "Unbekannt").split(" / ")
                        
                        p1 = names[0].strip()
                        player_counts[p1] = player_counts.get(p1, 0) + 1
                        if entry.get("startnummer_links"):
                            latest_sn_map[p1] = (entry.get("startnummer_links"), entry.get("timestamp"))
                            
                        if len(names) > 1:
                            p2 = names[1].strip()
                            player_counts[p2] = player_counts.get(p2, 0) + 1
                            if entry.get("startnummer_rechts"):
                                latest_sn_map[p2] = (entry.get("startnummer_rechts"), entry.get("timestamp"))
                    
                    sorted_players = sorted(player_counts.keys(), key=lambda x: player_counts[x], reverse=True)
                    if not sorted_players: sorted_players = ["Schütze 1"]
                        
                    default_name_l = getattr(self, 'last_player_name_l', sorted_players[0])
                    default_name_r = getattr(self, 'last_player_name_r', "")
                    default_sn_l = getattr(self, 'last_sn_l', "")
                    default_sn_r = getattr(self, 'last_sn_r', "")
                    
                    import datetime as dt
                    today = dt.date.today()
                    
                    def get_sn_and_warn(name, current_sn):
                        if not current_sn and name in latest_sn_map:
                            sn, timestamp_str = latest_sn_map[name]
                            warn_txt = ""
                            if timestamp_str:
                                try:
                                    last_date = dt.datetime.strptime(timestamp_str, "%d.%m.%y %H:%M:%S").date()
                                    if last_date < today:
                                        warn_txt = f"Letzter Start: {last_date.strftime('%d.%m.')} (Prüfen!)"
                                except Exception:
                                    pass
                            return sn, warn_txt
                        return current_sn, ""
                        
                    default_sn_l, warn_l = get_sn_and_warn(default_name_l, default_sn_l)
                    default_sn_r, warn_r = get_sn_and_warn(default_name_r, default_sn_r)
                    
                    root_dialog = tk.Tk()
                    root_dialog.withdraw()
                    
                    dialog = tk.Toplevel(root_dialog)
                    dialog.title("Match Speichern")
                    dialog.geometry("480x420")
                    dialog.attributes('-topmost', True)
                    
                    # Info-Text
                    tk.Label(dialog, text="Wer hat geschossen?", font=('Arial', 11, 'bold')).pack(pady=(10, 5))
                    tk.Label(dialog, text="(Bitte kein '/' im Namen verwenden!)", font=('Arial', 9), fg="#e74c3c").pack(pady=(0, 10))
                    
                    # Frame für Spieler 1
                    frame_p1 = tk.Frame(dialog)
                    frame_p1.pack(fill='x', padx=20, pady=5)
                    tk.Label(frame_p1, text="Spieler 1 (Links/Allein):", font=('Arial', 10, 'bold'), width=22, anchor='w').pack(side=tk.LEFT)
                    name_var_l = tk.StringVar(value=default_name_l)
                    combo_l = ttk.Combobox(frame_p1, textvariable=name_var_l, values=sorted_players, font=('Arial', 11), width=18)
                    combo_l.pack(side=tk.LEFT, padx=(0, 10))
                    combo_l.focus_set()
                    
                    # Info-Label für veraltete Startnummer Links
                    lbl_warn_l = tk.Label(frame_p1, text=warn_l, font=('Arial', 8), fg="#e67e22")
                    lbl_warn_l.pack(side=tk.LEFT)
                    
                    # Startnummer 1
                    frame_sn1 = tk.Frame(dialog)
                    frame_sn1.pack(fill='x', padx=20, pady=2)
                    tk.Label(frame_sn1, text="Startnummer 1:", font=('Arial', 10), width=22, anchor='w').pack(side=tk.LEFT)
                    sn_var_l = tk.StringVar(value=default_sn_l)
                    tk.Entry(frame_sn1, textvariable=sn_var_l, font=('Arial', 11), width=20).pack(side=tk.LEFT)
                    
                    tk.Frame(dialog, height=1, bg="#bdc3c7").pack(fill='x', padx=20, pady=10) # Trennlinie
                    
                    # Frame für Spieler 2
                    frame_p2 = tk.Frame(dialog)
                    frame_p2.pack(fill='x', padx=20, pady=5)
                    tk.Label(frame_p2, text="Spieler 2 (Rechts - Opt.):", font=('Arial', 10, 'bold'), width=22, anchor='w').pack(side=tk.LEFT)
                    name_var_r = tk.StringVar(value=default_name_r)
                    combo_r = ttk.Combobox(frame_p2, textvariable=name_var_r, values=[""] + sorted_players, font=('Arial', 11), width=18)
                    combo_r.pack(side=tk.LEFT, padx=(0, 10))
                    
                    # Info-Label für veraltete Startnummer Rechts
                    lbl_warn_r = tk.Label(frame_p2, text=warn_r, font=('Arial', 8), fg="#e67e22")
                    lbl_warn_r.pack(side=tk.LEFT)
                    
                    # Startnummer 2
                    frame_sn2 = tk.Frame(dialog)
                    frame_sn2.pack(fill='x', padx=20, pady=2)
                    tk.Label(frame_sn2, text="Startnummer 2:", font=('Arial', 10), width=22, anchor='w').pack(side=tk.LEFT)
                    sn_var_r = tk.StringVar(value=default_sn_r)
                    tk.Entry(frame_sn2, textvariable=sn_var_r, font=('Arial', 11), width=20).pack(side=tk.LEFT)
                    
                    # --- AUTO-FILL LOGIK ---
                    def on_name_selected(event, side):
                        name = event.widget.get().strip()
                        sn, warn_txt = get_sn_and_warn(name, "")
                        if side == 'l':
                            if sn: sn_var_l.set(sn)
                            lbl_warn_l.config(text=warn_txt)
                        else:
                            if sn: sn_var_r.set(sn)
                            lbl_warn_r.config(text=warn_txt)
                                    
                    combo_l.bind("<<ComboboxSelected>>", lambda e: on_name_selected(e, 'l'))
                    combo_r.bind("<<ComboboxSelected>>", lambda e: on_name_selected(e, 'r'))
                    
                    tk.Frame(dialog, height=1, bg="#bdc3c7").pack(fill='x', padx=20, pady=10) # Trennlinie
                    
                    # Kommentar
                    frame_kom = tk.Frame(dialog)
                    frame_kom.pack(fill='x', padx=20, pady=5)
                    tk.Label(frame_kom, text="Kommentar (Optional):", font=('Arial', 10, 'bold')).pack(anchor='w')
                    kom_var = tk.StringVar(value="")
                    tk.Entry(frame_kom, textvariable=kom_var, font=('Arial', 11)).pack(fill='x', pady=(5, 0))
                    
                    result = [None, None, None, None, None]
                    
                    def on_ok(e=None):
                        p1 = name_var_l.get().strip()
                        p2 = name_var_r.get().strip()
                        
                        if "/" in p1 or "/" in p2:
                            messagebox.showwarning("Ungültiges Zeichen", "Das Zeichen '/' darf im Namen nicht verwendet werden!", master=dialog)
                            return
                            
                        result[0] = p1
                        result[1] = p2
                        result[2] = sn_var_l.get().strip()
                        result[3] = sn_var_r.get().strip()
                        result[4] = kom_var.get().strip()
                        dialog.destroy()
                        
                    def on_cancel(e=None):
                        dialog.destroy()
                        
                    btn_frame = tk.Frame(dialog)
                    btn_frame.pack(pady=15)
                    tk.Button(btn_frame, text="Speichern", command=on_ok, font=('Arial', 11, 'bold'), bg='#4CAF50', fg='white', width=12).pack(side=tk.LEFT, padx=10)
                    tk.Button(btn_frame, text="Abbrechen", command=on_cancel, font=('Arial', 11), width=12).pack(side=tk.LEFT, padx=10)
                    
                    dialog.bind('<Return>', on_ok)
                    dialog.bind('<Escape>', on_cancel)
                    
                    root_dialog.wait_window(dialog)
                    player_name_l = result[0]
                    player_name_r = result[1]
                    sn_l = result[2]
                    sn_r = result[3]
                    kommentar = result[4]
                    root_dialog.destroy()
                    
                    if player_name_l is None:
                        return
                        
                    if player_name_l and not player_name_r:
                        player_name_r = player_name_l
                        sn_r = sn_l
                    
                    if player_name_l and player_name_r:
                        self.last_player_name_l = player_name_l
                        self.last_player_name_r = player_name_r if player_name_l != player_name_r else ""
                        self.last_sn_l = sn_l
                        self.last_sn_r = sn_r if player_name_l != player_name_r else ""
                        
                        log_msg = f"Speichere Match für {player_name_l} / {player_name_r}..." if player_name_l != player_name_r else f"Speichere Match für {player_name_l}..."
                        self.log("SYSTEM", log_msg, True)
                        
                        # =====================================================================
                        # ---> NEU: Das visuelle Lade-Fenster (Blockiert den Nutzer während dem Speichern)
                        # =====================================================================
                        wait_root = tk.Tk()
                        wait_root.withdraw()
                        wait_dialog = tk.Toplevel(wait_root)
                        wait_dialog.title("Speichern...")
                        wait_dialog.geometry("350x130")
                        wait_dialog.attributes('-topmost', True)
                        wait_dialog.resizable(False, False)
                        
                        screen_w, screen_h = wait_dialog.winfo_screenwidth(), wait_dialog.winfo_screenheight()
                        wait_dialog.geometry(f"+{(screen_w - 350) // 2}+{(screen_h - 130) // 2}")
                        
                        lbl_status = tk.Label(wait_dialog, text="⏳ Match wird gespeichert...\nBitte warten.", font=('Arial', 12, 'bold'))
                        lbl_status.pack(expand=True)
                        
                        # ---> ELA-MAGIC: Zwingt das OS, das Fenster JETZT zu zeichnen, bevor wir blockieren!
                        wait_dialog.update() 
                        # =====================================================================

                        backup_mask_l = self.sm.state_left.cumulative_mask.copy() if (self.nutze_kamera_links and self.sm.state_left and self.sm.state_left.cumulative_mask is not None) else None
                        backup_mask_r = self.sm.state_right.cumulative_mask.copy() if (self.nutze_kamera_rechts and self.sm.state_right and self.sm.state_right.cumulative_mask is not None) else None
                        
                        self.dm.flush_image_queue()
                        
                        path_l = os.path.join(self.dm.DEBUG_FOLDER, "letzte_aufnahme_left.png")
                        if not os.path.exists(path_l): path_l = os.path.join(self.dm.DEBUG_FOLDER, "referenz_left.png")
                        best_orig_l = cv2.imread(path_l) if os.path.exists(path_l) else None

                        path_r = os.path.join(self.dm.DEBUG_FOLDER, "letzte_aufnahme_right.png")
                        if not os.path.exists(path_r): path_r = os.path.join(self.dm.DEBUG_FOLDER, "referenz_right.png")
                        best_orig_r = cv2.imread(path_r) if os.path.exists(path_r) else None
                        
                        # Hier startet der harte, blockierende I/O-Vorgang...
                        if self.sm.save_current_match(player_name_l, player_name_r, sn_l, sn_r, kommentar):
                        #if self.sm.save_current_match(player_name_l, player_name_r):
                            self.log("SYSTEM", "Match erfolgreich gespeichert!", True)
                            
                            if self.nutze_kamera_links: self.dm.clear_debug_images('left', keep_startmask=True)
                            if self.nutze_kamera_rechts: self.dm.clear_debug_images('right', keep_startmask=True)
                            
                            if self.nutze_kamera_links and self.sm.state_left:
                                self.sm.state_left.cumulative_mask = backup_mask_l
                                if backup_mask_l is not None:
                                    self.dm.save_debug_image("cumulative_startmask_left", backup_mask_l)
                                    if best_orig_l is not None:
                                        self.dm.save_debug_image("cumulative_orig_left", best_orig_l)
                                    self.sm.state_left.is_fortsetzung = True 
                                    
                            if self.nutze_kamera_rechts and self.sm.state_right:
                                self.sm.state_right.cumulative_mask = backup_mask_r
                                if backup_mask_r is not None:
                                    self.dm.save_debug_image("cumulative_startmask_right", backup_mask_r)
                                    if best_orig_r is not None:
                                        self.dm.save_debug_image("cumulative_orig_right", best_orig_r)
                                    self.sm.state_right.is_fortsetzung = True
                            
                            self.log("SYSTEM", "Leere Kamera-Puffer nach Pause...")
                            for _ in range(10): 
                                #if self.nutze_kamera_links: self.cap_left.read()
                                #if self.nutze_kamera_rechts: self.cap_right.read()
                                if self.nutze_kamera_links and self.cap_left: self.cap_left.read()
                                if self.nutze_kamera_rechts and self.cap_right: self.cap_right.read()
                                
                            # =====================================================================
                            # ---> NEU: Das Lade-Fenster verwandelt sich in ein Erfolgs-Popup!
                            # =====================================================================
                            lbl_status.config(text="🏆 Match erfolgreich gespeichert!", fg='#2E7D32')
                            wait_dialog.title("Erfolg")
                            
                            def close_success(e=None):
                                wait_dialog.destroy()
                                wait_root.destroy()
                                
                            btn_ok = tk.Button(wait_dialog, text="OK", command=close_success, font=('Arial', 11, 'bold'), bg='#4CAF50', fg='white', width=12)
                            btn_ok.pack(pady=10)
                            
                            wait_dialog.bind('<Return>', close_success)
                            wait_dialog.bind('<Escape>', close_success)
                            wait_dialog.protocol("WM_DELETE_WINDOW", close_success)
                            
                            wait_dialog.focus_force()
                            wait_root.wait_window(wait_dialog)
                            # =====================================================================
                            
                        else:
                            self.log("SYSTEM", "Speichern abgebrochen (Keine Treffer).", True)
                            wait_dialog.destroy()
                            wait_root.destroy()
                            
                            err_root = tk.Tk()
                            err_root.withdraw()
                            err_root.attributes('-topmost', True)
                            messagebox.showinfo("Abbruch", "Speichern abgebrochen (Keine Treffer).", master=err_root)
                            err_root.destroy()
                    return

            if getattr(self.renderer, 'btn_labor_coords', None):
                lx1, ly1, lx2, ly2 = self.renderer.btn_labor_coords
                if lx1 <= x <= lx2 and ly1 <= y <= ly2:
                    
                    if getattr(self, 'labor_is_opening', False): 
                        return
                    self.labor_is_opening = True
                    
                    ref_l = self.sm.state_left and self.sm.state_left.is_initialized
                    ref_r = self.sm.state_right and self.sm.state_right.is_initialized
                    
                    if not ref_l and not ref_r:
                        self.log("SYSTEM", "Labor startet leer (Noch keine Scheibe erkannt).", True)
                        
                        self.show_pause_screen("Labor & Einstellungen geöffnet")
                            
                        proc = subprocess.Popen(["python", "LaborDeLuebs.py"])
                        while proc.poll() is None:
                            cv2.waitKey(100)
                            
                        if self.vollbild:
                            cv2.setWindowProperty(self.window_name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
                            
                        self.labor_is_opening = False
                        return
                    
                    self.log("SYSTEM", "Generiere Live-Snapshot und pausiere System...", True)
                    self.renderer.update_gui(self.last_frame_l, self.last_frame_r, True)
                    cv2.waitKey(50) 
                    
                    self.show_pause_screen("Labor & Einstellungen geöffnet")
                    
                    if self.nutze_kamera_links and self.last_frame_l is not None:
                        self.dm.save_debug_image("ZZZ_Live_Snapshot_left_orig", self.last_frame_l)
                    if self.nutze_kamera_rechts and self.last_frame_r is not None:
                        self.dm.save_debug_image("ZZZ_Live_Snapshot_right_orig", self.last_frame_r)
                    
                    self.dm.flush_image_queue()
                    match_data = self.sm.get_match_data("Live-Tuning", "Live-Tuning")
                    export_dir = "labor_export"
                    os.makedirs(export_dir, exist_ok=True)
                    zip_filepath = os.path.join(export_dir, "Live_Tuning_Bridge.zip")
                    
                    success = self.dm.export_match_package(
                        filepath=zip_filepath,
                        match_data=match_data,
                        source_folder=self.dm.DEBUG_FOLDER,
                        apply_diet_filter=False
                    )
                    
                    if success:
                        self.log("SYSTEM", f"Labor gestartet. TargetVision pausiert!", True)
                        
                        proc = subprocess.Popen(["python", "LaborDeLuebs.py", zip_filepath])
                        while proc.poll() is None:
                            cv2.waitKey(100) 
                            
                        if self.vollbild:
                            cv2.setWindowProperty(self.window_name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
                            cv2.waitKey(50)
                        
                        handover_path = os.path.join(export_dir, "Live_Tuning_Handover.zip")
                        if os.path.exists(handover_path):
                            self.log("SYSTEM", "Labor-Handover gefunden! Lade Parameter...", True)
                            self.apply_handover(handover_path)
                            os.remove(handover_path)
                            self.log("SYSTEM", "Live-System erfolgreich aktualisiert!", True)
                        else:
                            self.log("SYSTEM", "Labor ohne Übernahme geschlossen.", True)
                            
                        self.dm.flush_image_queue() 
                        try:
                            if hasattr(self.dm, 'DEBUG_FOLDER') and os.path.exists(self.dm.DEBUG_FOLDER):
                                for f in os.listdir(self.dm.DEBUG_FOLDER):
                                    if f.startswith("ZZZ_Live_Snapshot"):
                                        os.remove(os.path.join(self.dm.DEBUG_FOLDER, f))
                        except Exception:
                            pass
                            
                        for _ in range(10): 
                            #if self.nutze_kamera_links: self.cap_left.read()
                            #if self.nutze_kamera_rechts: self.cap_right.read()
                            if self.nutze_kamera_links and self.cap_left: self.cap_left.read()
                            if self.nutze_kamera_rechts and self.cap_right: self.cap_right.read()
                            
                    else:
                        self.log("SYSTEM", "Fehler beim ZIP-Export. Starte Labor leer.", True)
                        subprocess.Popen(["python", "LaborDeLuebs.py"])
                        
                    self.labor_is_opening = False
                    return
            
            if getattr(self.renderer, 'btn_hilfe_coords', None):
                hx1, hy1, hx2, hy2 = self.renderer.btn_hilfe_coords
                if hx1 <= x <= hx2 and hy1 <= y <= hy2:
                    self.log("SYSTEM", "Öffne Handbuch...", True)
                    
                    self.show_pause_screen("Handbuch geöffnet")
                    
                    proc = subprocess.Popen(["python", "HandbuchDeLuebs.py"]) 
                    
                    while proc.poll() is None:
                        cv2.waitKey(100)
                        
                    if self.vollbild:
                        cv2.setWindowProperty(self.window_name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
                        cv2.waitKey(50)
                        
                    return
                    
            if getattr(self.renderer, 'btn_rings_coords', None):
                rx1, ry1, rx2, ry2 = self.renderer.btn_rings_coords
                if rx1 <= x <= rx2 and ry1 <= y <= ry2:
                    self.renderer.show_all_rings = not self.renderer.show_all_rings
                    self.log("SYSTEM", f"Zielscheiben-Ringe dauerhaft {'aktiviert' if self.renderer.show_all_rings else 'deaktiviert'}.", True)
                    return
        
            if getattr(self.renderer, 'btn_single_view_coords', None):
                svx1, svy1, svx2, svy2 = self.renderer.btn_single_view_coords
                if svx1 <= x <= svx2 and svy1 <= y <= svy2:
                    self.renderer.single_view_active = not self.renderer.single_view_active
                    mode_txt = "Einzelbild (Großansicht)" if self.renderer.single_view_active else "Split-Ansicht (L+R)"
                    self.log("SYSTEM", f"🖥️ Ansicht umgeschaltet: {mode_txt}", True)
                    return
        
        elif event == cv2.EVENT_RBUTTONDOWN:
            if getattr(self.renderer, 'btn_record_coords', None):
                rx1, ry1, rx2, ry2 = self.renderer.btn_record_coords
                if rx1 <= x <= rx2 and ry1 <= y <= ry2:
                    is_stopped = not self.capture.toggle_recording(self.dm.REC_FOLDER, raw_mode=True)
                    if is_stopped: self._show_recording_saved_popup(self.capture.get_last_recorded_files())
                    return       

    def _show_recording_saved_popup(self, files_list):
        """Zeigt ein Popup mit Direkt-Button zum Öffnen des Speicherorts im Explorer."""
        if not files_list:
            return
            
        # Wir nehmen den Ordner der ersten Datei für den Explorer
        first_file = os.path.abspath(files_list[0])
        folder_path = os.path.dirname(first_file)
        
        # Text für das Popup dynamisch aus der Liste bauen
        if len(files_list) > 1:
            dateien_namen = "\n".join([os.path.basename(f) for f in files_list])
            file_text = f"Dateien:\n{dateien_namen}"
        else:
            file_text = f"Datei: {os.path.basename(first_file)}"

        # Erstelle ein frisches Root-Fenster, um "application has been destroyed" zu verhindern
        root_dialog = tk.Tk()
        root_dialog.withdraw()
        
        dialog = tk.Toplevel(root_dialog)
        dialog.title("Video erfolgreich gespeichert")
        dialog.geometry("480x250")
        dialog.attributes('-topmost', True)
        dialog.resizable(False, False)
        
        screen_w, screen_h = dialog.winfo_screenwidth(), dialog.winfo_screenheight()
        dialog.geometry(f"480x250+{(screen_w - 480) // 2}+{(screen_h - 250) // 2}")
        
        tk.Label(dialog, text="🎥 Aufnahme abgeschlossen!", font=('Arial', 13, 'bold'), fg='#2E7D32').pack(pady=(15, 5))
        tk.Label(dialog, text=file_text, font=('Arial', 10, 'bold')).pack(pady=(0, 5))
        tk.Label(dialog, text=f"Speicherort:\n{folder_path}", font=('Arial', 9), fg='#555555', wraplength=440, justify="center").pack(pady=(0, 15))
        
        def open_folder():
            try:
                if getattr(self, 'vollbild', False):
                    cv2.setWindowProperty(self.window_name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_NORMAL)
                    cv2.resizeWindow(self.window_name, 1280, 720)
                    cv2.waitKey(50)
                    
                if self.is_windows:
                    subprocess.Popen(['explorer', '/select,', first_file])
                elif platform.system() == 'Darwin':
                    subprocess.Popen(['open', '-R', first_file])
                else:
                    subprocess.Popen(['xdg-open', folder_path])
            except Exception as e:
                self.log("SYSTEM", f"Fehler beim Öffnen des Ordners: {e}")
            dialog.destroy()
            
        def close_dialog(e=None):
            dialog.destroy()
            
        btn_frame = tk.Frame(dialog)
        btn_frame.pack(pady=5)
        tk.Button(btn_frame, text="📂 Ordner im Explorer öffnen", command=open_folder, font=('Arial', 10, 'bold'), bg='#2196F3', fg='white', width=25, pady=5).pack(side=tk.LEFT, padx=10)
        tk.Button(btn_frame, text="OK", command=close_dialog, font=('Arial', 10), width=10, pady=5).pack(side=tk.LEFT, padx=10)
        
        dialog.bind('<Return>', lambda e: open_folder())
        dialog.bind('<Escape>', close_dialog)
        dialog.protocol("WM_DELETE_WINDOW", close_dialog)
        
        dialog.focus_force()
        root_dialog.wait_window(dialog)
        root_dialog.destroy()
        

    def process_edits(self):
        if self.trigger_edit_left:
            self.open_edit_dialog('left')
            self.trigger_edit_left = False
        if self.trigger_edit_right:
            self.open_edit_dialog('right')
            self.trigger_edit_right = False

    def open_edit_dialog(self, side):
        coupled = bool(self.sm.kamera_kopplung and self.nutze_kamera_links and self.nutze_kamera_rechts)
        side_shots = self.sm.shots if coupled else self.sm.get_shots_for_side(side)
        if not side_shots:
            self.log("SYSTEM", f"Keine Treffer auf {'links' if side=='left' else 'rechts'} zum Editieren.", True)
            return

        #self.show_pause_screen(f"Treffer bearbeiten - {'Links' if side=='left' else 'Rechts'}")

        root_dialog = tk.Tk()
        root_dialog.withdraw()
        dialog = tk.Toplevel(root_dialog)
        dialog.title(f"Treffer bearbeiten - {'Links' if side=='left' else 'Rechts'}")
        dialog.geometry("550x450")
        dialog.attributes('-topmost', True)  # <--- HIER FEHLTE DER FIX: Fenster nach vorne zwingen!
        
        dialog.focus_force()

        top_frame = tk.Frame(dialog)
        top_frame.pack(fill="x", padx=10, pady=5)
        
        select_all_var = tk.BooleanVar(value=False)
        check_vars = []
        entries = []  

        def toggle_all():
            state = select_all_var.get()
            for var in check_vars:
                var.set(state)

        tk.Checkbutton(top_frame, text="Alle markieren", variable=select_all_var, command=toggle_all).pack(side="left")

        canvas_frame = tk.Frame(dialog)
        canvas_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        canvas = tk.Canvas(canvas_frame)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas)

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        def _on_mousewheel(event):
            if canvas.yview() == (0.0, 1.0):
                return
            if event.num == 4 or getattr(event, 'delta', 0) > 0:
                canvas.yview_scroll(-1, "units")
            elif event.num == 5 or getattr(event, 'delta', 0) < 0:
                canvas.yview_scroll(1, "units")

        dialog.bind("<MouseWheel>", _on_mousewheel)
        dialog.bind("<Button-4>", _on_mousewheel)
        dialog.bind("<Button-5>", _on_mousewheel)

        header_frame = tk.Frame(scrollable_frame)
        header_frame.pack(fill="x", pady=(0, 5))
        tk.Label(header_frame, text="Löschen", width=7).grid(row=0, column=0)
        tk.Label(header_frame, text="Nr.", width=4).grid(row=0, column=1)
        tk.Label(header_frame, text="X (px)", width=10).grid(row=0, column=2)
        tk.Label(header_frame, text="Y (px)", width=10).grid(row=0, column=3)
        tk.Label(header_frame, text="Ringe", width=10).grid(row=0, column=4)
        tk.Label(header_frame, text="Pick", width=5).grid(row=0, column=5) 

        for i, shot in enumerate(side_shots):
            row_frame = tk.Frame(scrollable_frame)
            row_frame.pack(fill="x", pady=2)

            c_var = tk.BooleanVar(value=False)
            check_vars.append(c_var)
            tk.Checkbutton(row_frame, variable=c_var, width=5).grid(row=0, column=0)

            nr_txt = f"{i+1} ({'L' if shot['side']=='left' else 'R'})" if coupled else str(i+1)
            tk.Label(row_frame, text=nr_txt, width=7).grid(row=0, column=1)

            x_var = tk.StringVar(value=str(round(float(shot['pos'][0]), 1)))
            tk.Entry(row_frame, textvariable=x_var, width=10).grid(row=0, column=2, padx=5)

            y_var = tk.StringVar(value=str(round(float(shot['pos'][1]), 1)))
            tk.Entry(row_frame, textvariable=y_var, width=10).grid(row=0, column=3, padx=5)

            score_var = tk.StringVar(value=str(shot.get('score', 0.0)))
            tk.Entry(row_frame, textvariable=score_var, width=10).grid(row=0, column=4, padx=5)

            def make_pick_cmd(xv, yv, sv, s_name):
                def cmd():
                    self.active_picker = {'x_var': xv, 'y_var': yv, 'score_var': sv, 'side': s_name}
                    self.log("SYSTEM", f"🎯 Klicke nun in das {s_name.upper()} Kamerabild!", True)
                return cmd

            #tk.Button(row_frame, text="🎯", bg="#5bc0de", fg="black", command=make_pick_cmd(x_var, y_var, score_var, side)).grid(row=0, column=5, padx=2)
            tk.Button(row_frame, text="🎯", bg="#5bc0de", fg="black", command=make_pick_cmd(x_var, y_var, score_var, shot['side'])).grid(row=0, column=5, padx=2)
            entries.append((shot, x_var, y_var, score_var, c_var))

        btn_frame = tk.Frame(dialog)
        btn_frame.pack(fill="x", pady=10)

        def apply_changes():
            to_delete = []
            for item in entries:
                shot_ref, x_var, y_var, score_var, c_var = item
                if c_var.get():
                    to_delete.append(shot_ref)
                else:
                    try:
                        new_x = float(x_var.get())
                        new_y = float(y_var.get())
                        new_score = float(score_var.get())
                        self.sm.update_shot(shot_ref, new_x, new_y, new_score)
                    except ValueError:
                        self.log("SYSTEM", "Fehlerhafte Eingabe ignoriert.")

            if to_delete:
                self.sm.remove_shots(to_delete)

            if hasattr(dialog, 'poll_job'):
                dialog.after_cancel(dialog.poll_job)
            dialog.destroy()

        def cancel():
            if hasattr(dialog, 'poll_job'):
                dialog.after_cancel(dialog.poll_job)
            dialog.destroy()
            
        dialog.protocol("WM_DELETE_WINDOW", cancel)

        tk.Button(btn_frame, text="Übernehmen & Löschen", command=apply_changes, bg="#4CAF50", fg="white", font=('Arial', 10, 'bold')).pack(side="left", padx=20)
        tk.Button(btn_frame, text="Abbrechen", command=cancel, font=('Arial', 10)).pack(side="right", padx=20)

        def poll_picker():
            try:
                if not dialog.winfo_exists(): 
                    return
                    
                if getattr(self, 'picked_coords_ready', False) and getattr(self, 'active_picker', None):
                    px, py = self.picked_coords
                    side_name = self.active_picker['side']
                    
                    self.active_picker['x_var'].set(str(px))
                    self.active_picker['y_var'].set(str(py))
                    
                    #new_score = self.sm.calculate_score(side_name, px, py)
                    #self.active_picker['score_var'].set(str(new_score))
                    new_score, raw_score = self.sm.calculate_score(side_name, px, py)
                    self.active_picker['score_var'].set(str(round(new_score, 3)))
                    
                    self.picked_coords_ready = False
                    self.active_picker = None 
                    
                dialog.poll_job = dialog.after(100, poll_picker)
            except Exception:
                pass 
                
        poll_picker() 

        root_dialog.wait_window(dialog)
        root_dialog.destroy()
        
        if self.vollbild:
            cv2.setWindowProperty(self.window_name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
            cv2.waitKey(50)
        
        for _ in range(5): 
            #if self.nutze_kamera_links: self.cap_left.read()
            #if self.nutze_kamera_rechts: self.cap_right.read()
            if self.nutze_kamera_links and self.cap_left: self.cap_left.read()
            if self.nutze_kamera_rechts and self.cap_right: self.cap_right.read()

    def run(self):
        blink_timer = time.time()
        blink_state = True
        first_frame = True
        
        cv2.setMouseCallback(self.window_name, self.on_mouse_click)
        self.log("SYSTEM", "=== PROGRAMM GESTARTET ===", True)
    
        while True:
            frame_start_time = time.perf_counter() 
            
            # Jetzt bekommen wir die Info, ob die Kamera was geliefert hat
            (frame_l, new_l), (frame_r, new_r) = self.read_frames() 
            
            # 1. Reset ausführen
            if self.trigger_reset_left:
                self.execute_manual_reset('left', frame_l, frame_r)
                self.trigger_reset_left = False
            if self.trigger_reset_right:
                self.execute_manual_reset('right', frame_l, frame_r)
                self.trigger_reset_right = False
            
            self.process_edits()
            
            # 2. Auswertung (Relais-Weiche ODER zwei getrennte Kameras)
            if getattr(self, 'is_shared_relay_source', False):
                if new_l:
                    self.process_relay_frame(frame_l, frame_r)
                is_stable = not self.sm.state_left.is_moving
                if is_stable:
                    if self.active_relay_side == 'left':
                        self.last_frame_l = self._get_shifted_frame(frame_l, 'left')
                    elif self.active_relay_side == 'right':
                        self.last_frame_r = self._get_shifted_frame(frame_r, 'right')


                ##DEBUG START
                #debug_state = (self.active_relay_side, is_stable, self.last_frame_l is not None, self.last_frame_r is not None)
                #if getattr(self, '_last_relay_debug', None) != debug_state:
                #    self._last_relay_debug = debug_state
                #    print(
                #        f"[RELAIS-GUI] aktiv={self.active_relay_side.upper()} | "
                #        f"stabil={is_stable} | "
                #        f"freeze_buf(L:{self.last_frame_l is not None}, R:{self.last_frame_r is not None})"
                #    )
                ##DEBUG ENDE
                    
            else:
                if self.nutze_kamera_links and new_l:
                    self.process_camera(frame_l, self.sm.state_left)
                if self.nutze_kamera_rechts and new_r:
                    self.process_camera(frame_r, self.sm.state_right)

                # Zielscheiben-Puffer nur bei ruhiger, sichtbarer Scheibe (und außerhalb eines Zooms) aktualisieren
                st_l, st_r = self.sm.state_left, self.sm.state_right
                if frame_l is not None and (
                    not st_l or not st_l.is_initialized
                    or (st_l.target_present and not st_l.is_moving and not self.renderer.zoom_animation.get('left'))
                ):
                    self.last_frame_l = self._get_shifted_frame(frame_l, 'left')
                if frame_r is not None and (
                    not st_r or not st_r.is_initialized
                    or (st_r.target_present and not st_r.is_moving and not self.renderer.zoom_animation.get('right'))
                ):
                    self.last_frame_r = self._get_shifted_frame(frame_r, 'right')
            
            if time.time() - blink_timer > 0.5:
                blink_state = not blink_state
                blink_timer = time.time()
            
            if first_frame:
                if self.vollbild:
                    cv2.setWindowProperty(self.window_name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
                else:
                    cv2.resizeWindow(self.window_name, 1280, 720)
                first_frame = False
    
            # Die GUI rendert IMMER butterweich weiter!
            #self.last_rendered_frame = self.renderer.update_gui(frame_l, frame_r, blink_state)
            
            # NACHHER:
            if getattr(self, 'is_shared_relay_source', False):
                disp_l = self.last_frame_l if self.last_frame_l is not None else frame_l
                disp_r = self.last_frame_r if self.last_frame_r is not None else frame_r
            elif getattr(self.renderer, 'single_view_active', False):
                # Einzel-Ansicht (2 getrennte Kameras): immer auf der letzten ruhigen Scheibe einfrieren
                disp_l = self.last_frame_l if self.last_frame_l is not None else frame_l
                disp_r = self.last_frame_r if self.last_frame_r is not None else frame_r
            else:
                # Split-Ansicht (2 getrennte Kameras): volles Live-Bild inkl. Bewegung & Wand
                disp_l = self._get_shifted_frame(frame_l, 'left')
                disp_r = self._get_shifted_frame(frame_r, 'right')

            # =========================================================================
            # RELAIS-MODUS (2x gleiche Quelle) – Live-Vorschau im Split-View:
            # - Standard (True): Bei Fahrt bleibt die aktive Seite eingefroren, die
            #   wartende Gegenseite zeigt sofort live den Stream (ohne Freeze-Puffer zu überschreiben).
            # - Ruhig (False, wie Einzel-Ansicht): Beide Seiten bleiben eingefroren, bis
            #   die Relais-Weiche (phaseCorrelate) die neue Seite sicher erkannt hat.
            #   -> Zum Aktivieren einfach die folgende Zeile einkommentieren:
            # =========================================================================
            split_live_preview = True
            # split_live_preview = False  # <--- Einkommentieren: Split-View schaltet erst nach sicherer Erkennung um

            if (
                split_live_preview
                and getattr(self, 'is_shared_relay_source', False)
                and self.sm.state_left
                and self.sm.state_left.is_moving
                and not getattr(self.renderer, 'single_view_active', False)
            ):
                if self.active_relay_side == 'right' and frame_l is not None:
                    disp_l = frame_l
                elif self.active_relay_side == 'left' and frame_r is not None:
                    disp_r = frame_r

            # Variante B: Während Zentrum-Feinjustierung / Referenz-Check (CALIB_FEEDBACK_DURATION)
            # direkt das gespeicherte Referenzbild zeigen (ruhig & unabhängig von Scheibenfahrt/Shift).
            now_calib = time.time()
            if (
                self.calib_feedback_left
                and (now_calib - self.calib_feedback_left['time'] < self.CALIB_FEEDBACK_DURATION)
                and self.detector.ref_left is not None
                and not self.renderer.zoom_animation.get('left')
            ):
                disp_l = self.detector.ref_left
            if (
                self.calib_feedback_right
                and (now_calib - self.calib_feedback_right['time'] < self.CALIB_FEEDBACK_DURATION)
                and self.detector.ref_right is not None
                and not self.renderer.zoom_animation.get('right')
            ):
                disp_r = self.detector.ref_right

            self.last_rendered_frame = self.renderer.update_gui(disp_l, disp_r, blink_state)
            
            # ---> ELA: Stream und Video-Recorder mit einem einzigen Aufruf füttern <---
            self.capture.update_frames(
                gui_frame=self.last_rendered_frame, 
                raw_left=self.last_raw_frame_l, 
                raw_right=self.last_raw_frame_r
            )
            
            if self.check_keys(frame_start_time):
                break
    
        self.cleanup()



if __name__ == "__main__":
    dm = DateiManager(clear_on_start=True)
    config = dm.load_or_create_config()
    sm = StateManager(config, dm)
    
    tracker = TargetTracker(config, dm, sm)
    tracker.run()