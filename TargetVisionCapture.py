import cv2
import threading
import time
import os
from datetime import datetime
from flask import Flask, Response, send_file, render_template_string

class TargetVisionCapture:
    def __init__(self, config, log_callback=None):
        self.config = config
        self.log = log_callback
        self.lock = threading.Lock()
        
        # --- Gemeinsamer Puffer für Stream & GUI-Recording ---
        self.current_gui_frame = None
        
        # --- Puffer für das RAW-Recording ---
        self.raw_frame_left = None
        self.raw_frame_right = None
        
        # =========================================================
        # 1. STREAMING MODUL (Flask)
        # =========================================================
        self.stream_active = config.getboolean('Anzeige', 'live_stream', fallback=False)
        if self.stream_active:
            self.stream_fps = config.getint('Anzeige', 'live_stream_fps', fallback=10)
            self.stream_port = config.getint('Anzeige', 'live_stream_port', fallback=8080)
            
            self.app = Flask(__name__)
            self._setup_routes()
            self.server_thread = threading.Thread(target=self._run_server, daemon=True)
            self.server_thread.start()
            
            if self.log:
                self.log("SYSTEM", f"🌐 Live-Stream gestartet auf Port {self.stream_port} ({self.stream_fps} FPS)")

        # =========================================================
        # 2. RECORDING MODUL (MP4)
        # =========================================================
        self.is_recording = False
        self.record_raw_mode = False
        self.is_recording_paused = False
        self.pause_start_time = 0.0
        self.recording_start_time = 0.0
        self.frames_written = 0
        self.recorded_fps = config.getint('Timing', 'fps_limit', fallback=30)
        if self.recorded_fps <= 0:
            self.recorded_fps = 30
            
        self.video_writer_gui = None
        self.video_writer_raw_l = None
        self.video_writer_raw_r = None
        self.last_recorded_files = []

    # =========================================================
    # DATEN EINSPEISEN (Wird jeden Frame vom Main-Loop gerufen)
    # =========================================================
    def update_frames(self, gui_frame, raw_left=None, raw_right=None):
        """
        Der einzige Flaschenhals: Nimmt alle Bilder entgegen und versorgt 
        sowohl den Stream als auch die MP4-Aufzeichnung.
        """
        with self.lock:
            if gui_frame is not None:
                self.current_gui_frame = gui_frame.copy()
            if raw_left is not None:
                self.raw_frame_left = raw_left.copy()
            if raw_right is not None:
                self.raw_frame_right = raw_right.copy()
                
        # Wenn wir aufnehmen und nicht pausiert sind, schreiben wir sofort!
        if self.is_recording and not self.is_recording_paused:
            self._process_recording()


    # =========================================================
    # RECORDING STEUERUNG
    # =========================================================
    def toggle_recording(self, rec_folder, raw_mode=False):
        if not self.is_recording:
            self.record_raw_mode = raw_mode
            os.makedirs(rec_folder, exist_ok=True)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            self.last_recorded_files = []
            
            with self.lock:
                if self.record_raw_mode:
                    # RAW-MODUS: Linke und Rechte Kamera getrennt
                    if self.raw_frame_left is not None:
                        h, w = self.raw_frame_left.shape[:2]
                        path_l = os.path.abspath(os.path.join(rec_folder, f"Raw_Left_{timestamp}.mp4"))
                        self.video_writer_raw_l = cv2.VideoWriter(path_l, fourcc, self.recorded_fps, (w, h))
                        self.last_recorded_files.append(path_l)
                        
                    if self.raw_frame_right is not None:
                        h, w = self.raw_frame_right.shape[:2]
                        path_r = os.path.abspath(os.path.join(rec_folder, f"Raw_Right_{timestamp}.mp4"))
                        self.video_writer_raw_r = cv2.VideoWriter(path_r, fourcc, self.recorded_fps, (w, h))
                        self.last_recorded_files.append(path_r)
                        
                    if self.log:
                        self.log("SYSTEM", "🔴 Rohdaten-Aufnahme (RAW) gestartet.", True)
                else:
                    # GUI-MODUS: Das fertige Fenster
                    if self.current_gui_frame is not None:
                        h, w = self.current_gui_frame.shape[:2]
                        self.record_dim = (w, h)
                        path_gui = os.path.abspath(os.path.join(rec_folder, f"Regie_Record_{timestamp}.mp4"))
                        self.video_writer_gui = cv2.VideoWriter(path_gui, fourcc, self.recorded_fps, (w, h))
                        self.last_recorded_files.append(path_gui)
                        
                        if self.log:
                            self.log("SYSTEM", f"🔴 GUI-Aufnahme gestartet: {os.path.basename(path_gui)}", True)
                    else:
                        if self.log:
                            self.log("SYSTEM", "⚠️ Aufnahme fehlgeschlagen: Kein Bild vorhanden!", True)
                        return

            self.is_recording = True
            self.recording_start_time = time.perf_counter()
            self.frames_written = 0
            return True
            
        else:
            self.is_recording = False
            self.record_raw_mode = False
            self.is_recording_paused = False
            
            if getattr(self, 'video_writer_gui', None):
                self.video_writer_gui.release()
                self.video_writer_gui = None
            if getattr(self, 'video_writer_raw_l', None):
                self.video_writer_raw_l.release()
                self.video_writer_raw_l = None
            if getattr(self, 'video_writer_raw_r', None):
                self.video_writer_raw_r.release()
                self.video_writer_raw_r = None
                
            if self.log:
                self.log("SYSTEM", "⏹️ Aufnahme beendet und gespeichert.", True)
                
            return False # Signalisiert das Ende der Aufnahme

    def toggle_pause(self):
        if self.is_recording:
            self.is_recording_paused = not self.is_recording_paused
            if self.is_recording_paused:
                self.pause_start_time = time.perf_counter()
                if self.log: self.log("SYSTEM", "⏸️ Aufnahme pausiert.", True)
            else:
                pause_duration = time.perf_counter() - self.pause_start_time
                self.recording_start_time += pause_duration
                if self.log: self.log("SYSTEM", "▶️ Aufnahme fortgesetzt.", True)
                
    def get_last_recorded_files(self):
        return self.last_recorded_files

    def _process_recording(self):
        """Berechnet, wie viele Frames seit dem Start geschrieben werden müssen."""
        elapsed_time = time.perf_counter() - self.recording_start_time
        expected_frames = int(elapsed_time * self.recorded_fps)
        
        with self.lock:
            while self.frames_written < expected_frames:
                if self.record_raw_mode:
                    if self.video_writer_raw_l and self.raw_frame_left is not None:
                        self.video_writer_raw_l.write(self.raw_frame_left)
                    if self.video_writer_raw_r and self.raw_frame_right is not None:
                        self.video_writer_raw_r.write(self.raw_frame_right)
                else:
                    if self.video_writer_gui and self.current_gui_frame is not None:
                        frame_to_record = self.current_gui_frame
                        current_h, current_w = frame_to_record.shape[:2]
                        if (current_w, current_h) != getattr(self, 'record_dim', (0,0)):
                            frame_to_record = cv2.resize(frame_to_record, self.record_dim)
                        self.video_writer_gui.write(frame_to_record)
                        
                self.frames_written += 1


    # =========================================================
    # INTERNE STREAMING FUNKTIONEN (Flask)
    # =========================================================
    def _generate_mjpeg(self):
        delay = 1.0 / self.stream_fps if self.stream_fps > 0 else 0.1
        
        while True:
            start_time = time.perf_counter()
            
            with self.lock:
                frame = self.current_gui_frame
                
            if frame is not None:
                ret, jpeg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if ret:
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
            
            elapsed = time.perf_counter() - start_time
            if elapsed < delay:
                time.sleep(delay - elapsed)

    def _setup_routes(self):
        @self.app.route('/stream')
        def video_feed():
            return Response(self._generate_mjpeg(), mimetype='multipart/x-mixed-replace; boundary=frame')
            
        @self.app.route('/icon.png')
        def icon():
            if os.path.exists("logo.png"):
                return send_file("logo.png", mimetype='image/png')
            return "", 404
            
        @self.app.route('/manifest.json')
        def manifest():
            manifest_json = '''{
                "name": "TargetVision Live",
                "short_name": "TargetVision",
                "start_url": "/",
                "display": "fullscreen",
                "background_color": "#111111",
                "theme_color": "#111111",
                "icons": [
                    {
                        "src": "/icon.png",
                        "sizes": "192x192 512x512",
                        "type": "image/png"
                    }
                ]
            }'''
            return Response(manifest_json, mimetype='application/json')
            
        @self.app.route('/')
        def index():
            html = """
            <!DOCTYPE html>
            <html>
                <head>
                    <title>TargetVision Live</title>
                    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
                    <link rel="manifest" href="/manifest.json">
                    <meta name="theme-color" content="#111111">
                    <meta name="mobile-web-app-capable" content="yes">
                    <meta name="apple-mobile-web-app-capable" content="yes">
                    <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
                    <style>
                        body { background-color: #111; color: white; margin: 0; padding: 0; text-align: center; overflow: hidden; display: flex; align-items: center; justify-content: center; height: 100vh; touch-action: manipulation; }
                        img { max-width: 100%; max-height: 100%; object-fit: contain; cursor: pointer; }
                    </style>
                </head>
                <body>
                    <img src="/stream" id="stream" onclick="toggleFullScreen()" title="Tippen für Vollbild" />
                    <script>
                        function toggleFullScreen() {
                            if (!document.fullscreenElement) {
                                document.documentElement.requestFullscreen().catch(err => {
                                    console.log(`Fehler: ${err.message}`);
                                });
                            } else {
                                if (document.exitFullscreen) {
                                    document.exitFullscreen();
                                }
                            }
                        }
                    </script>
                </body>
            </html>
            """
            return render_template_string(html)

    def _run_server(self):
        import logging
        logging.getLogger('werkzeug').setLevel(logging.ERROR)
        self.app.run(host='0.0.0.0', port=self.stream_port, debug=False, use_reloader=False)

    def cleanup(self):
        if getattr(self, 'video_writer_gui', None): self.video_writer_gui.release()
        if getattr(self, 'video_writer_raw_l', None): self.video_writer_raw_l.release()
        if getattr(self, 'video_writer_raw_r', None): self.video_writer_raw_r.release()