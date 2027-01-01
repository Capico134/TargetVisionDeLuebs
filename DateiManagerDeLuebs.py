import glob
import os
import cv2
import configparser
import subprocess
import zipfile
import json  
from datetime import datetime
from AuditedConfig import AuditedConfigParser
import numpy as np
import io
import threading #Für die Warteschlange
import queue     #Für die Warteschlange

class DateiManager:
    def __init__(self, clear_on_start=False):
        self.CONFIG_FILE = 'config.ini'
        self.DEBUG_FOLDER = 'debug_bilder'
        self.LOG_FILE = 'treffer_log.txt'
        self.ZIP_FOLDER = 'debug_pakete'
        self.REC_FOLDER = os.path.join('savegames', 'rec') # <--- NEU: Ordner für Aufnahmen
        self.CONFIGS_FOLDER = os.path.join('savegames', 'configs')
        
        # ---> NEU: Unser RAM-Log-Puffer statt permanenter Festplatten-I/O <---
        self.log_buffer = []
        
        self._init_system(clear_on_start)
        
        # Multithreading für verzögerungsfreies Speichern der Bilder
        self.image_queue = queue.Queue()
        self.save_thread = threading.Thread(target=self._image_writer_worker, daemon=True)
        self.save_thread.start()
        
        self.targets_cache = None

    def _init_system(self, clear_on_start):
        """Erstellt Ordner und initialisiert das RAM-Log (ohne Festplatten-Zugriff)."""
        if not os.path.exists(self.DEBUG_FOLDER):
            os.makedirs(self.DEBUG_FOLDER)
        if not os.path.exists(self.REC_FOLDER):
            os.makedirs(self.REC_FOLDER)
        elif clear_on_start:
            alte_dateien = glob.glob(os.path.join(self.DEBUG_FOLDER, "*"))
            for f in alte_dateien:
                try:
                    if os.path.isfile(f):
                        os.remove(f)
                except Exception:
                    pass
            
        if not os.path.exists(self.ZIP_FOLDER):
            os.makedirs(self.ZIP_FOLDER)    

        # Start-Eintrag direkt in den RAM-Puffer schreiben
        header_msg = f"=== DIGITALE TREFFERANZEIGE LOG - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ==="
        self.log_buffer.append(header_msg)

    def read_config_readonly(self, filepath=None, apply_legacy=False):
        """Liest eine .ini-Datei rein lesend über AuditedConfigParser (ohne Datei-Änderungen)."""
        target = filepath if filepath else self.CONFIG_FILE
        config = AuditedConfigParser(log_callback=None)
        config.optionxform = str
        if target and os.path.exists(target):
            config.read(target, encoding='utf-8')
            if apply_legacy:
                config.apply_legacy_mapping()
        return config

    def write_log(self, log_msg):
        """Schreibt eine Nachricht in die Konsole und puffert sie im RAM (0% Festplatten-Last)."""
        # 1. Sofortige Ausgabe in der CMD-Konsole für Live-Feedback
        print(log_msg) 
        
        # 2. Speicherung im RAM-Buffer (begrenzt auf die letzten 5000 Zeilen zum Schutz des RAMs)
        self.log_buffer.append(log_msg)
        if len(self.log_buffer) > 50000:
            self.log_buffer.pop(0)

    def _image_writer_worker(self):
        """Der Koch: Läuft unsichtbar im Hintergrund und speichert Bilder als lupenreine PNGs."""
        while True:
            task = self.image_queue.get()
            if task is None: 
                break
                
            filepath, image_data = task
            # ---> DER FIX: Wir zwingen OpenCV, das PNG mit Kompressionsstufe 3 (perfekter Mittelweg aus
            # Platzbedarf und absoluter 100% Verlustfreiheit) zu speichern.
            cv2.imwrite(filepath, image_data, [cv2.IMWRITE_PNG_COMPRESSION, 3])
            self.image_queue.task_done()


    def get_current_version(self):
        """Holt die Version aus Git oder gibt einen Fallback zurück."""
        try:
            raw_git = subprocess.check_output(
                ["git", "describe", "--tags", "--always", "--dirty"], 
                stderr=subprocess.DEVNULL
            ).strip().decode("utf-8")
            return raw_git.lstrip('v') 
        except Exception:
            return "1.1.0-dev"

    #def write_log(self, log_msg):
    #    """Schreibt eine fertige Nachricht in die Textdatei UND in die Konsole."""
    #    # 1. Sofortige Ausgabe in der CMD-Konsole
    #    print(log_msg) 
    #    # 2. Archivierung in der Textdatei
    #    with open(self.LOG_FILE, "a", encoding="utf-8") as f:
    #        f.write(log_msg + "\n")

    #def save_debug_image(self, name, image):
    #    """Speichert Debug-Bilder intelligent als JPG (Fotos) oder PNG (Masken)."""
    #    # ---> NEU: "mask" hinzugefügt <---
    #    ext = ".png" if "diff" in name.lower() or "mask" in name.lower() else ".jpg"
    #    path = os.path.join(self.DEBUG_FOLDER, f"{name}{ext}")
    #    cv2.imwrite(path, image)

    def save_debug_image(self, name, image):
        """Wirft das Bild in die Warteschlange (als Kopie!), um TargetVision nicht zu blockieren."""
        path = os.path.join(self.DEBUG_FOLDER, f"{name}.png")
        
        # WICHTIG: image.copy(), damit der Main-Thread das Array nicht nachträglich verändert!
        self.image_queue.put((path, image.copy()))
        
        # ---> NEU: Meldet der Engine zurück, dass der Speichervorgang in die Wege geleitet wurde
        return True

    def flush_image_queue(self):
        """Blockiert den Main-Thread, bis die Warteschlange komplett leer gearbeitet ist."""
        if hasattr(self, 'image_queue'):
            if not self.image_queue.empty():
                self.write_log("SYSTEM: ⏳ Schreibe restliche Bilder aus dem Puffer auf Festplatte...")
            # Hier wartet Python automatisch, bis für jedes 'put' ein 'task_done' vom Koch gemeldet wurde!
            self.image_queue.join()


    def update_ini_value(self, target_section, target_key, new_value):
        """Aktualisiert oder fügt einen Wert in der config.ini hinzu (Ninja-Patch)."""
        if not os.path.exists(self.CONFIG_FILE):
            return

        with open(self.CONFIG_FILE, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        in_target_section = False
        section_found = False
        key_found = False
        insert_idx = -1

        for i, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith('[') and stripped.endswith(']'):
                if stripped == f"[{target_section}]":
                    in_target_section = True
                    section_found = True
                    insert_idx = i + 1
                else:
                    if in_target_section:
                        in_target_section = False
                        insert_idx = i
            elif in_target_section and not stripped.startswith('#') and '=' in stripped:
                k, _ = line.split('=', 1)
                if k.strip() == target_key:
                    lines[i] = f"{target_key} = {new_value}\n"
                    key_found = True
                    break
                insert_idx = i + 1

        if section_found and not key_found:
            if insert_idx == -1: insert_idx = len(lines)
            lines.insert(insert_idx, f"{target_key} = {new_value}\n")
        elif not section_found:
            if lines and not lines[-1].endswith('\n'):
                lines.append('\n')
            lines.append(f"\n[{target_section}]\n{target_key} = {new_value}\n")

        with open(self.CONFIG_FILE, 'w', encoding='utf-8') as f:
            f.writelines(lines)
        self.write_log(f"SYSTEM: 💾 config.ini Update: [{target_section}] {target_key} = {new_value}")


    def update_ini_file_bulk(self, updates_dict, target_file=None, make_backup=True):
        """
        Aktualisiert eine physische .ini-Datei aus einem Dictionary,
        erhält alle Kommentare und erstellt optional ein Backup.
        """
        ini_path = target_file if target_file else self.CONFIG_FILE
        if not os.path.exists(ini_path):
            return False

        if make_backup:
            import shutil
            backup_file = ini_path.replace('.ini', '_backup.ini')
            shutil.copy2(ini_path, backup_file)

        with open(ini_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        for section, keys_orig in updates_dict.items():
            keys = dict(keys_orig)
            in_target_section = False
            section_found = False
            insert_idx = -1
            
            for i, line in enumerate(lines):
                stripped = line.strip()
                if stripped.startswith('[') and stripped.endswith(']'):
                    if stripped == f"[{section}]":
                        in_target_section = True
                        section_found = True
                        insert_idx = i + 1 # Fallback, falls Sektion komplett leer ist
                    else:
                        if in_target_section:
                            in_target_section = False
                            insert_idx = i # Wir haben das Ende der Sektion erreicht!
                            
                elif in_target_section and not stripped.startswith('#') and '=' in stripped:
                    k, _ = line.split('=', 1)
                    key_clean = k.strip()
                    insert_idx = i + 1 # Wir merken uns stets die Zeile NACH dem letzten Parameter
                    if key_clean in keys:
                        # Wert austauschen, aber Zeilenumbruch behalten
                        lines[i] = f"{key_clean} = {keys[key_clean]}\n"
                        # Aus dem dict entfernen, damit wir wissen, was übrig ist
                        del keys[key_clean] 
            
            # ---> DER FIX: Fehlende Keys clever einfügen <---
            if keys:
                if section_found:
                    # Sektion existiert, wir schieben die fehlenden Keys einfach unten in die Sektion rein
                    if insert_idx == -1: insert_idx = len(lines)
                    new_lines = [f"{k} = {v}\n" for k, v in keys.items()]
                    lines[insert_idx:insert_idx] = new_lines
                else:
                    # Sektion existiert GAR NICHT im Dokument -> Komplett neu am Ende anhängen
                    if lines and not lines[-1].endswith('\n'):
                        lines.append('\n')
                    lines.append(f"\n[{section}]\n")
                    for k, v in keys.items():
                        lines.append(f"{k} = {v}\n")

        with open(ini_path, 'w', encoding='utf-8') as f:
            f.writelines(lines)

        self.write_log(f"SYSTEM: 💾 {os.path.basename(ini_path)} (Bulk-Update) erfolgreich gespeichert.")
        return True

    CONFIG_META_START = "# --- TargetVision Config-Sicherung ---"
    CONFIG_META_END = "# -------------------------------------"

    def export_config_ini(self, filepath, config_ram, metadata=None, base_template_str=None):
        """Sichert config_ram als vollwertige .ini-Datei inkl. Kommentare und optionalem Metadaten-Kopf."""
        import shutil
        same_as_active = (
            os.path.exists(self.CONFIG_FILE)
            and os.path.abspath(filepath) == os.path.abspath(self.CONFIG_FILE)
        )
        if not same_as_active:
            if base_template_str is not None:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(base_template_str.replace('\r\n', '\n'))
            else:
                if not os.path.exists(self.CONFIG_FILE):
                    self.load_or_create_config()
                shutil.copy2(self.CONFIG_FILE, filepath)

        updates = {
            sec: {k: str(v).strip() for k, v in config_ram.items(sec)}
            for sec in config_ram.sections()
        }
        ok = self.update_ini_file_bulk(updates, target_file=filepath, make_backup=same_as_active)

        if ok and metadata and not same_as_active:
            with open(filepath, 'r', encoding='utf-8') as f:
                lines = f.readlines()

            # Evtl. vorhandenen alten Metadaten-Kopf sauber entfernen (keine Duplikate)
            if lines and lines[0].strip() == self.CONFIG_META_START:
                for idx, line in enumerate(lines):
                    if line.strip() == self.CONFIG_META_END:
                        lines = lines[idx + 1:]
                        if lines and lines[0].strip() == "":
                            lines = lines[1:]
                        break

            header = [f"{self.CONFIG_META_START}\n"]
            for k, v in metadata.items():
                header.append(f"# {k}: {v}\n")
            header.append(f"{self.CONFIG_META_END}\n\n")

            with open(filepath, 'w', encoding='utf-8') as f:
                f.writelines(header + lines)

        return ok

    def read_config_metadata(self, filepath):
        """Liest den optionalen Kommentar-Metadaten-Kopf einer gesicherten .ini-Datei aus."""
        meta = {}
        if not filepath or not os.path.exists(filepath):
            return meta

        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                first_line = f.readline()
                if first_line.strip() != self.CONFIG_META_START:
                    return meta
                for line in f:
                    stripped = line.strip()
                    if stripped == self.CONFIG_META_END:
                        break
                    if stripped.startswith("#") and ":" in stripped:
                        k, v = stripped.lstrip("#").split(":", 1)
                        meta[k.strip()] = v.strip()
        except Exception:
            pass
        return meta

    def load_or_create_config(self):
        """Lädt die Konfiguration, erstellt sie neu oder führt Patches aus."""
        if not os.path.exists(self.CONFIG_FILE):
            # ---> HIER das kleine 'r' einfügen! <---
            with open(self.CONFIG_FILE, 'w', encoding='utf-8') as f:
                f.write(r"""[Zielscheibe]
# Die aktive Zielscheibe (muss exakt dem Namen in der zielscheiben.json entsprechen)
aktive_scheibe = Luftgewehr_10m             
# Schaltet die 10.9 Zehntel-Ringwertung und die Nullpunkt-Zentrierung ein (yes) oder aus (no)
ringwertung_aktiv = no
ringwertung_nachkommastellen = 1
kamera_kopplung = no
kamera_kopplung_toleranz = 1.0
kamera_kopplung_rotation = 0.0
                
[Kameras]
# Aktiviert oder deaktiviert die jeweilige Kameraansicht
nutze_kamera_links = yes
nutze_kamera_rechts = yes
# Kamera-Indizes im System (0 ist meist die Standard-Webcam/OBS Virtual Cam)
cam_left_index = 0
cam_right_index = 1
cam_width_links = 1280
cam_height_links = 720
cam_width_rechts = 1280
cam_height_rechts = 720
px_pro_mm_x_links = 9.5
px_pro_mm_y_links = 9.5
px_pro_mm_x_rechts = 9.5
px_pro_mm_y_rechts = 9.5
# Belichtungseinstellung (Standard, Auto oder manuelle Werte von -1 bis -10)
belichtung_links = Standard
belichtung_rechts = Standard
linsen_verzerrung_links = -0.0000
linsen_verzerrung_rechts = -0.0000
linsen_verzerrung_links_r4 = 0.0
linsen_verzerrung_rechts_r4 = 0.0
lens_offset_x_links = 0
lens_offset_y_links = 0
lens_offset_x_rechts = 0
lens_offset_y_rechts = 0
linsen_verzerrung_limit_links = 0.0
linsen_verzerrung_limit_rechts = 0.0
kamera_backend = AUTO
kamera_codec = MJPG
kamera_init_modus = PRE

[Erkennung]
max_aspect_ratio = 3.5
morph_kernel_size = 5
# Auslöser für die Auswertung:
# yes = Auslösen erst durch Bewegungen im Kamerabild (Z.B. durch Bewegung der laufenden Scheibe, sehr ressourcenschonend)
# no = Dauerhaftes Scannen (Für statische Scheiben, Webcams, Lasertraining)
ausloeser_durch_erschuetterung = no
# Auswertungsmethode für die Form des Schusslochs:
# A = Umschließender Kreis (Standard, gut für leicht ausgefranste Löcher)
# B = Schwerpunkt (Zieht bei unsauberen Rissen oft zum Papierschnipsel hin)
# C = Komplexe Analyse (Empfohlen!)
erkennungs_methode = C
discard_big_hits = 3.0
# Für Methode C: Begrenzungen für den Hough-Algorithmus (Faktor bezogen auf caliber_radius)
hough_min_faktor = 0.85
hough_max_faktor = 1.15
hough_param1 = 25
hough_param2 = 4
# Mindestfläche in Pixeln, die eine Farb/Helligkeitsänderung haben muss, um als Loch zu gelten.
min_hole_area = 28
# Empfindlichkeit für Löcher (Referenz vs. Live).
hit_tolerance = 20
# 200-Punkte-Score-Ratio
gesamt_anteil_am_200score = 0.667
caliber_durchmesser = 4.5
abriss_max_edge_percent = 0.75
abriss_base_bonus = 15.0
# early_exit_min_score = 145.0
# early_exit_perfect_score = 196.0
min_score_valid = 30.0
clipping_factor_history = 0.15
clipping_factor_current = 0.95
# 0 = alle Treffer; alle anderen Zahlenwerte = nur die ersten x Treffer mit der größten Fläche werden gewertet
max_treffer_je_frame = 0
randaufschlag_cumulative = 0
farb_bonus_aktiv = no
farb_bonus_limit = 150.0
farb_bonus_kurve = 2.0
grenzwert_hough = 7.0
grenzwert_abriss = 2.4
abriss_min_hebel = 0.0
blur_kernel_size = 7
detail_export_aktiv = no
verschiebungskorrektur = no
min_contrast_stddev = 5.0

[Timing]
# Bildwiederholrate/Haupttakt in Millisekunden (33 ms entspricht ca. 30 FPS).
# poll_ms = 33
# Maximale Bildwiederholrate (Limitiert die CPU-Last bei sehr schnellen Quellen wie OBS).
# Bei echten Webcams gibt die Hardware ohnehin den echten Takt (z.B. 30 FPS) vor.
fps_limit = 30
kamera_bildrate = 30
# Wie viele Frames am Stück absolute Ruhe herrschen muss, damit das Bild als "stabil" gilt.
stillness_frames = 20
# Anzahl veränderter Pixel im Bild, ab der eine Bewegung (Vibration/Fahrt) erkannt wird.
motion_threshold = 2000
# Farb/Helligkeits-Toleranz für die Bewegungserkennung.
motion_tolerance = 40
# Notbremse gegen Standbild/Ruckler in Prozent.
max_image_change_percent = 5.0
# Anzahl der letzten Ruhe-Frames für die Rausch-Mittelung (1 = aus, max. stillness_frames).
still_stack_size = 6

[Hintergrund_Links]
rgb_r = 0
rgb_g = 0
rgb_b = 0
tolerance = 30
min_area_percent = 40

[Hintergrund_Rechts]
rgb_r = 0
rgb_g = 0
rgb_b = 0
tolerance = 30
min_area_percent = 40

[Crop_Links]
cut_top = 0
cut_bottom = 0
cut_left = 0
cut_right = 0

[Crop_Rechts]
cut_top = 0
cut_bottom = 0
cut_left = 0
cut_right = 0

[Anzeige]
# Skalierungsfaktor für das Hauptfenster der Anzeige.
# fenster_skalierung = 1.0
# Kiosk-Modus für den Schießstand (yes/no)
vollbild = no
# Fasst die Ringwertung im Live-Bild in Serien zusammen (z.B. 3 für 3er-Serien). 
# Bei 0 ist das Feature deaktiviert.
serien_gruppierung = 3
# Zoomfaktor bei Treffererkennung (3 = 3x-facher Zoom)
treffer_zoom = 3
# Anzeigedauer wie viele Sekunden reingezoomt wird
treffer_anzeigedauer = 8
# Web-Stream für Zuschauer (Smartphones/Tablets)
live_stream = no
# Port für den Web-Browser (Aufruf per http://IP:8080)
live_stream_port = 8080
data_pin = 98765
# Bildwiederholrate für den Stream. 0 = Ausgeschaltet.
live_stream_fps = 10

[WM_Shot]
# Pfad zum Übergabe-Ordner (lokal oder Netzlaufwerk, z.B. \\VereinsServer\WMShot\Import)
export_pfad = savegames/wmshot_export
""")
            self.write_log("SYSTEM: 🆕 Standard config.ini erstellt.")

        # ---> NEU: Initialisierung des Spions (AuditedConfigParser) <---
        config = AuditedConfigParser(log_callback=self.write_log)
        config.read(self.CONFIG_FILE, encoding='utf-8')
    
        # 1. Sofort das Legacy-Mapping im RAM anwenden!
        config.apply_legacy_mapping()
        # 2. Wenn etwas übersetzt wurde, updaten wir die physische config.ini direkt (Erhält Kommentare!)  # <--- BLEIBT SO
        if config.migrated_parameters:  # <--- BLEIBT SO
            updates = {}
            for old_sec, old_k, new_sec, new_k, val in config.migrated_parameters:
                if new_sec not in updates: updates[new_sec] = {}
                updates[new_sec][new_k] = val
                self.remove_ini_value(old_sec, old_k) # Alten Key physisch löschen
            self.update_ini_file_bulk(updates) # Neuen Key physisch schreiben
            # Neu einlesen, damit alles zu 100% synchron ist
            config.read(self.CONFIG_FILE, encoding='utf-8')  # <--- BLEIBT SO

        # --- AUTO-PATCH / MIGRATION ---
        needs_reload = False

# ALTE BEISPIELE:
#        if not config.has_option('Erkennung', 'ausloeser_durch_erschuetterung'):
#            print("🔧 Führe Auto-Patch aus: Füge 'ausloeser_durch_erschuetterung = yes' hinzu...")
#            self.update_ini_value('Erkennung', 'ausloeser_durch_erschuetterung', 'yes')
#            needs_reload = True
#        
#        if not config.has_option('Erkennung', 'hybrid_riss_faktor'):
#            print("🔧 Führe Auto-Patch aus: Füge 'hybrid_riss_faktor = 1.175' hinzu...")
#            self.update_ini_value('Erkennung', 'hybrid_riss_faktor', '1.175')
#            needs_reload = True
#            
#        if config.has_option('Erkennung', 'min_hole_area'):
#            try:
#                current_area = config.getint('Erkennung', 'min_hole_area')
#                if current_area < 28:
#                    print(f"🔧 Führe Auto-Patch aus: Erhöhe 'min_hole_area' von {current_area} auf 28...")
#                    self.update_ini_value('Erkennung', 'min_hole_area', '28')
#                    needs_reload = True
#            except ValueError:
#                pass 
#
#        if not config.has_section('Zielscheibe'):
#            print("🔧 Führe Auto-Patch aus: Füge Sektion '[Zielscheibe]' hinzu...")
#            config.add_section('Zielscheibe')
#            self.update_ini_value('Zielscheibe', 'aktive_scheibe', 'Luftgewehr_10m')
#            needs_reload = True
#            
#        if not config.has_option('Zielscheibe', 'ringwertung_aktiv'):
#            print("🔧 Führe Auto-Patch aus: Füge 'ringwertung_aktiv = no' hinzu...")
#            self.update_ini_value('Zielscheibe', 'ringwertung_aktiv', 'no')
#            needs_reload = True
#            
#        for seite in ['links', 'rechts']:
#            for achse in ['x', 'y']:
#                key = f'px_pro_mm_{achse}_{seite}'
#                if not config.has_option('Kameras', key):
#                    print(f"🔧 Führe Auto-Patch aus: Füge '{key} = 5.0' hinzu...")
#                    self.update_ini_value('Kameras', key, '5.0')
#                    needs_reload = True    
#        
#        if config.has_option('Anzeige', 'darstellung_ohne_weissabgleich'):
#            try:
#                current_value = config.get('Anzeige', 'darstellung_ohne_weissabgleich')
#                # Wir prüfen auf 'yes', 'true' etc., falls es jemand manuell eingetragen hat
#                if current_value.strip().lower() in ['yes', 'true', '1']:
#                    print(f"🔧 Führe Auto-Patch aus: Ändere 'darstellung_ohne_weissabgleich' von '{current_value}' auf 'no'...")
#                    self.update_ini_value('Anzeige', 'darstellung_ohne_weissabgleich', 'no')
#                    needs_reload = True
#            except ValueError:
#                pass 
#        
#   
#
#        if config.has_option('Erkennung', 'caliber_radius'):
#            try:
#                current_value = config.getint('Erkennung', 'caliber_radius')
#                if current_value != 10.5:
#                    print(f"🔧 Führe Auto-Patch aus: Setze 'caliber_radius' von {current_value} auf 10.5...")
#                    self.update_ini_value('Erkennung', 'caliber_radius', '10.5')
#                    needs_reload = True
#            except ValueError:
#                pass    
#        
#        # --- AUTO-PATCH: Veraltete Parameter aufräumen ---
#        if config.has_option('Anzeige', 'fenster_skalierung'):
#            print("🔧 Führe Auto-Patch aus: Entferne obsoleten Parameter 'fenster_skalierung'...")
#            self.remove_ini_value('Anzeige', 'fenster_skalierung')
#            needs_reload = True
#
#        # --- AUTO-PATCH: Veraltete Parameter aufräumen ---
#        if config.has_option('Erkennung', 'caliber_radius'):
#            print("🔧 Führe Auto-Patch aus: Entferne obsoleten Parameter 'caliber_radius'...")
#            self.remove_ini_value('Erkennung', 'caliber_radius')
#            needs_reload = True        
#            
#            
#        if not config.has_option('Erkennung', 'caliber_durchmesser'):
#            print("🔧 Führe Auto-Patch aus: Füge 'caliber_durchmesser = 4.50' hinzu...")
#            self.update_ini_value('Erkennung', 'caliber_durchmesser', '4.50')
#            needs_reload = True            
#        
#        if not config.has_option('Kameras', 'cam_width_links'):
#            print("🔧 Führe Auto-Patch aus: Füge Kamera-Auflösungen hinzu...")
#            self.update_ini_value('Kameras', 'cam_width_links', '1280')
#            self.update_ini_value('Kameras', 'cam_height_links', '720')
#            self.update_ini_value('Kameras', 'cam_width_rechts', '1280')
#            self.update_ini_value('Kameras', 'cam_height_rechts', '720')
#            needs_reload = True
#
#        # --- AUTO-PATCH: 720p Migration für Skalierung & Kaliber ---
#        for seite in ['links', 'rechts']:
#            for achse in ['x', 'y']:
#                key = f'px_pro_mm_{achse}_{seite}'
#                if config.has_option('Kameras', key):
#                    try:
#                        current_val = config.getfloat('Kameras', key)
#                        if current_val < 6.0:  # Fängt alte 480p-Werte (z.B. 5.0) ab
#                            print(f"🔧 Führe Auto-Patch aus: Aktualisiere '{key}' von {current_val} auf 9.5 (720p-Anpassung)...")
#                            self.update_ini_value('Kameras', key, '9.5')
#                            needs_reload = True
#                    except ValueError:
#                        pass
#
        #if config.has_option('Erkennung', 'caliber_radius'):
        #    try:
        #        current_radius = config.getfloat('Erkennung', 'caliber_radius')
        #        if current_radius < 13.0:  # Fängt alte 480p-Werte (10.0 / 10.5) ab, lässt 720p-Werte in Ruhe
        #            print(f"🔧 Führe Auto-Patch aus: Aktualisiere 'caliber_radius' von {current_radius} auf 20.0 (720p-Anpassung)...")
        #            self.update_ini_value('Erkennung', 'caliber_radius', '20.0')
        #            needs_reload = True
        #    except ValueError:
        #        pass


        # # --- AUTO-PATCH: Magic Numbers (v1.5.3) in die Config migrieren ---
        # neue_parameter = {
        #     'abriss_max_edge_percent': '0.75',
        #     'abriss_base_bonus': '17.0',
        #     'early_exit_min_score': '145.0',
        #     'early_exit_perfect_score': '196.0',
        #     'min_score_valid': '70.0',
        #     'clipping_factor_history': '0.15',
        #     'clipping_factor_current': '0.95'
        # }
        # for key, default_val in neue_parameter.items():
        #     if not config.has_option('Erkennung', key):
        #         print(f"🔧 Führe Auto-Patch aus: Füge '{key} = {default_val}' hinzu...")
        #         self.update_ini_value('Erkennung', key, default_val)
        #         needs_reload = True
        #
        #if config.has_option('Erkennung', 'abriss_base_bonus'):
        #    try:
        #        current_value = config.getfloat('Erkennung', 'abriss_base_bonus')
        #        if current_value < 11.0:  
        #            print(f"🔧 Führe Auto-Patch aus: Aktualisiere 'abriss_base_bonus' von {current_value} auf 15.0...")
        #            self.update_ini_value('Erkennung', 'abriss_base_bonus', '15.0')
        #            needs_reload = True
        #    except ValueError:
        #        pass
        #
        #if config.has_option('Erkennung', 'abriss_base_bonus'):
        #    try:
        #        current_value = config.getfloat('Erkennung', 'abriss_base_bonus')
        #        if current_value > 16.0:  
        #            print(f"🔧 Führe Auto-Patch aus: Aktualisiere 'abriss_base_bonus' von {current_value} auf 15.0...")
        #            self.update_ini_value('Erkennung', 'abriss_base_bonus', '15.0')
        #            needs_reload = True
        #    except ValueError:
        #        pass
        #
        #if not config.has_option('Erkennung', 'max_treffer_je_frame'):
        #    print("🔧 Führe Auto-Patch aus: Füge 'max_treffer_je_frame = 0' hinzu...")
        #    self.update_ini_value('Erkennung', 'max_treffer_je_frame', '0')
        #    needs_reload = True
        #
        #if not config.has_option('Erkennung', 'randaufschlag_cumulative'):
        #    print("🔧 Führe Auto-Patch aus: Füge 'randaufschlag_cumulative = 0' hinzu...")
        #    self.update_ini_value('Erkennung', 'randaufschlag_cumulative', '0')
        #    needs_reload = True
        #
        ## --- AUTO-PATCH: Kahlschlag! Early-Exit Parameter restlos entfernen ---
        #for key in ['hybrid_sichel_faktor', 'hybrid_riss_faktor', 'early_exit_min_score', 'early_exit_perfect_score']:
        #    if config.has_option('Erkennung', key):
        #        print(f"🔧 Führe Auto-Patch aus: Entferne obsoleten Parameter '{key}'...")
        #        self.remove_ini_value('Erkennung', key)
        #        needs_reload = True
        #
        if not config.has_option('Anzeige', 'serien_gruppierung'):
            print("🔧 Führe Auto-Patch aus: Füge 'serien_gruppierung = 3' hinzu...")
            self.update_ini_value('Anzeige', 'serien_gruppierung', '3')
            needs_reload = True  
            
        if not config.has_option('Anzeige', 'treffer_zoom'):
            print("🔧 Führe Auto-Patch aus: Füge 'treffer_zoom = 3' hinzu...")
            self.update_ini_value('Anzeige', 'treffer_zoom', '3')
            needs_reload = True   

        if not config.has_option('Anzeige', 'treffer_anzeigedauer'):
            print("🔧 Führe Auto-Patch aus: Füge 'treffer_anzeigedauer = 5' hinzu...")
            self.update_ini_value('Anzeige', 'treffer_anzeigedauer', '5')
            needs_reload = True  

        if not config.has_option('Zielscheibe', 'ringwertung_nachkommastellen'):
            print("🔧 Führe Auto-Patch aus: Füge 'ringwertung_nachkommastellen = 3' hinzu...")
            self.update_ini_value('Zielscheibe', 'ringwertung_nachkommastellen', '3')
            needs_reload = True  

        if config.has_option('Erkennung', 'debug_alle_bilder_speichern'):
            print("🔧 Führe Auto-Patch aus: Entferne obsoleten Parameter 'debug_alle_bilder_speichern'...")
            self.remove_ini_value('Erkennung', 'debug_alle_bilder_speichern')
            needs_reload = True
            
        # --- AUTO-PATCH: Neue Kamera-Belichtungsparameter (ab v1.9.5) ---
        if not config.has_option('Kameras', 'belichtung_links'):
            print("🔧 Führe Auto-Patch aus: Füge 'belichtung_links = Standard' hinzu...")
            self.update_ini_value('Kameras', 'belichtung_links', 'Standard')
            needs_reload = True
        if not config.has_option('Kameras', 'belichtung_rechts'):
            print("🔧 Führe Auto-Patch aus: Füge 'belichtung_rechts = Standard' hinzu...")
            self.update_ini_value('Kameras', 'belichtung_rechts', 'Standard')
            needs_reload = True   
            
        #fps_limit verwenden!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
        if not config.has_option('Timing', 'fps_limit'):
            print("🔧 Führe Auto-Patch aus: Füge 'fps_limit = 30' hinzu...")
            self.update_ini_value('Timing', 'fps_limit', '30')
            needs_reload = True  
        if config.has_option('Timing', 'poll_ms'):
            print("🔧 Führe Auto-Patch aus: Entferne obsoleten Parameter 'poll_ms'...")
            self.remove_ini_value('Timing', 'poll_ms')
            needs_reload = True
            
        if not config.has_option('Timing', 'kamera_bildrate'):
            print("🔧 Führe Auto-Patch aus: Füge 'kamera_bildrate = 9' hinzu...")
            self.update_ini_value('Timing', 'kamera_bildrate', '9')
            needs_reload = True  

        # --- AUTO-PATCH: Linsen-Kurve (Legacy) restlos entfernen und r4 einführen ---
        for seite in ['links', 'rechts']:
            alte_kurve = f'linsen_kurve_{seite}'
            neue_r4 = f'linsen_verzerrung_{seite}_r4'
            
            if config.has_option('Kameras', alte_kurve):
                print(f"🔧 Führe Auto-Patch aus: Entferne obsoleten Parameter '{alte_kurve}'...")
                self.remove_ini_value('Kameras', alte_kurve)
                needs_reload = True
                
            if not config.has_option('Kameras', neue_r4):
                print(f"🔧 Führe Auto-Patch aus: Füge '{neue_r4} = 0.0' hinzu...")
                self.update_ini_value('Kameras', neue_r4, '0.0')
                needs_reload = True


        #if config.has_option('Erkennung', 'farb_bonus_aktiv'):
        #    # Prüfen, ob der Farbbonus aktuell aktiv ist (yes/true/1)
        #    if config.getboolean('Erkennung', 'farb_bonus_aktiv', fallback=True):
        #        print("🔧 Führe Auto-Patch aus: Setze 'farb_bonus_aktiv' auf 'no'...")
        #        self.update_ini_value('Erkennung', 'farb_bonus_aktiv', 'no')
        #        needs_reload = True

        # --- AUTO-PATCH: Live-Stream Parameter ---
        if not config.has_option('Anzeige', 'live_stream'):
            print("🔧 Führe Auto-Patch aus: Füge 'live_stream = no' hinzu...")
            self.update_ini_value('Anzeige', 'live_stream', 'no')
            needs_reload = True
            
        if not config.has_option('Anzeige', 'live_stream_port'):
            print("🔧 Führe Auto-Patch aus: Füge 'live_stream_port = 8080' hinzu...")
            self.update_ini_value('Anzeige', 'live_stream_port', '8080')
            needs_reload = True
            
        if not config.has_option('Anzeige', 'live_stream_fps'):
            print("🔧 Führe Auto-Patch aus: Füge 'live_stream_fps = 10' hinzu...")
            self.update_ini_value('Anzeige', 'live_stream_fps', '10')
            needs_reload = True
            
        if not config.has_option('Anzeige', 'data_pin'):
            print("🔧 Führe Auto-Patch aus: Füge 'data_pin = 98765' hinzu...")
            self.update_ini_value('Anzeige', 'data_pin', '98765')
            needs_reload = True    

        
        if config.has_option('Anzeige', 'darstellung_ohne_weissabgleich'):
            print("🔧 Führe Auto-Patch aus: Entferne obsoleten Parameter 'darstellung_ohne_weissabgleich'...")
            self.remove_ini_value('Anzeige', 'darstellung_ohne_weissabgleich')
            needs_reload = True
            
        if not config.has_option('Zielscheibe', 'kamera_kopplung_rotation'):
            print("🔧 Führe Auto-Patch aus: Füge 'kamera_kopplung_rotation = 0.0' hinzu...")
            self.update_ini_value('Zielscheibe', 'kamera_kopplung_rotation', '0.0')
            needs_reload = True    

        #if not config.has_option('Kameras', 'kamera_backend'):
        #    print("🔧 Führe Auto-Patch aus: Füge 'kamera_backend = DSHOW' hinzu...")
        #    self.update_ini_value('Kameras', 'kamera_backend', 'DSHOW')
        #    needs_reload = True
        #    
        #if not config.has_option('Kameras', 'kamera_codec'):
        #    print("🔧 Führe Auto-Patch aus: Füge 'kamera_codec = MJPG' hinzu...")
        #    self.update_ini_value('Kameras', 'kamera_codec', 'MJPG')
        #    needs_reload = True
        #    
        #if not config.has_option('Kameras', 'kamera_init_modus'):
        #    print("🔧 Führe Auto-Patch aus: Füge 'kamera_init_modus = PRE' hinzu...")
        #    self.update_ini_value('Kameras', 'kamera_init_modus', 'PRE')
        #    needs_reload = True


        
        if needs_reload:
            config.read(self.CONFIG_FILE, encoding='utf-8')

        return config


    def clear_debug_images(self, side, keep_startmask=False):
        """
        Löscht alte Debug-Bilder einer spezifischen Kamera.
        Wenn keep_startmask=True, werden cumulative_startmask und referenz_bilder behalten.
        """
        try:
            ordner = self.DEBUG_FOLDER

            if side == 'all':
                suchmuster = ["*"]
            elif side == 'left':
                suchmuster = ["*left*", "*links*", "*_l.*", "*_l_*"]
            elif side == 'right':
                suchmuster = ["*right*", "*rechts*", "*_r.*", "*_r_*"]
            else:
                suchmuster = [f"*{side}*"]
                
            alte_bilder = []
            for muster in suchmuster:
                alte_bilder.extend(glob.glob(os.path.join(ordner, muster)))
            
            for bild in set(alte_bilder):
                if os.path.isfile(bild):
                    basename = os.path.basename(bild)
                    
                    # ---> NEU: cumulative_orig vor dem Löschen schützen! <---
                    if keep_startmask:
                        if basename.startswith("cumulative_startmask_") or basename.startswith("cumulative_orig_") or basename.startswith("referenz_"):
                            continue # Überspringen, nicht löschen!
                            
                    try:
                        os.remove(bild)
                    except Exception:
                        pass
        except Exception as e:
            print(f"Fehler beim Aufräumen des Debug-Ordners: {e}")


    def import_match_package(self, filepath):
        """
        Liest ein ZIP-Paket und entpackt alle relevanten Daten direkt in den RAM.
        Gibt ein Dictionary zurück: {'match_data': dict, 'config': ConfigParser, 'images': dict}
        """
        result = {
            'match_data': None,
            'config': None, # <--- ELA: Hier wohnt jetzt ein fertiges Objekt!
            'images': {}
        }
        
        try:
            with zipfile.ZipFile(filepath, 'r') as zf:
                for item in zf.infolist():
                    filename = item.filename
                    
                    if filename == "match.json":
                        result['match_data'] = json.loads(zf.read(filename).decode('utf-8'))
                    elif filename == "zielscheiben.json":
                        # ---> NEU: Eingefrorene Historien-Daten auslesen <---
                        result['targets'] = json.loads(zf.read(filename).decode('utf-8'))
                    elif filename == "config.ini":
                        # Den String sofort in einen fertigen Parser umwandeln
                        config_str = zf.read(filename).decode('utf-8')
                        parser = AuditedConfigParser(log_callback=self.write_log) # <--- Der smarte Spion!
                        parser.optionxform = str
                        parser.read_file(io.StringIO(config_str))
                        parser.apply_legacy_mapping()# ---> NEU: RAM-Übersetzung für alte ZIPs (Dateien bleiben unangetastet!) <---
                        result['config'] = parser
                        result['config_raw'] = config_str
                    elif filename.lower().endswith(('.png', '.jpg', '.jpeg')):
                        file_bytes = np.frombuffer(zf.read(filename), np.uint8)
                        result['images'][filename] = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
                        
            self.write_log(f"SYSTEM: 📦 Paket erfolgreich in den RAM geladen: {os.path.basename(filepath)}")
            return result
        except Exception as e:
            self.write_log(f"SYSTEM: ❌ Fehler beim Importieren von {filepath}: {e}")
            return None

    def export_match_package(self, filepath, match_data=None, config_string=None, source_folder=None, source_zip=None, apply_diet_filter=False):
        """
        Erstellt ein ZIP-Paket atomar über eine .tmp-Datei.
        """
        temp_filepath = filepath + ".tmp"
        try:
            with zipfile.ZipFile(temp_filepath, 'w', zipfile.ZIP_STORED) as zf_out:
                
                # 1. Frische JSON (überschreibt alte Versionen)
                if match_data is not None:
                    zf_out.writestr("match.json", json.dumps(match_data, indent=4))
                    
                # 2. Config.ini (Entweder aus übergebenem String ODER von der Festplatte)
                if config_string is not None:
                    zf_out.writestr("config.ini", config_string)
                elif os.path.exists(self.CONFIG_FILE):
                    zf_out.write(self.CONFIG_FILE, os.path.basename(self.CONFIG_FILE))

                # 3. Log-Datei direkt aus dem RAM-Puffer ins ZIP schreiben (kein Festplatten-I/O!)
                if not apply_diet_filter and self.log_buffer:
                    log_content = "\n".join(self.log_buffer) + "\n"
                    zf_out.writestr(os.path.basename(self.LOG_FILE), log_content)
                    
                # =========================================================================
                # ---> NEU: Die Time-Capsule Logik für die zielscheiben.json <---
                # Wir überschreiben die alte JSON im ZIP NICHT aus Versehen mit der lokalen!
                # =========================================================================
                # Hilfsfunktion für den Diät-Filter
                def should_skip(fname):
                    if not apply_diet_filter: return False
                    name_lower = fname.lower()
                    if "treffer_log.txt" in name_lower: return True
                    if "_diff" in name_lower: return True
                    if "letzte_aufnahme" in name_lower: return True
                    if "verworfene" in name_lower: return True
                    return False

                target_file = "zielscheiben.json"
                
                # 4A. Bilder (und historische JSON) aus einem existierenden ZIP kopieren
                if source_zip and os.path.exists(source_zip):
                    with zipfile.ZipFile(source_zip, 'r') as zf_in:
                        for item in zf_in.infolist():
                            fname = item.filename
                            # Wir überspringen config und json, weil die oben frisch geschrieben wurden!
                            # WICHTIG: "zielscheiben.json" wird NICHT mehr übersprungen, sondern kopiert!
                            if fname in ["match.json", "config.ini"] or should_skip(fname): 
                                continue
                            zf_out.writestr(item, zf_in.read(fname))
                            
                # 4B. Live-Betrieb: Bilder (und lokale JSON) von der Festplatte holen
                elif source_folder and os.path.exists(source_folder):
                    # Wenn wir frisch vom Stand speichern, nehmen wir die aktuelle lokale JSON mit!
                    if os.path.exists(target_file):
                        zf_out.write(target_file, target_file)
                        
                    for fname in os.listdir(source_folder):
                        if should_skip(fname): 
                            continue
                        full_path = os.path.join(source_folder, fname)
                        if os.path.isfile(full_path):
                            # ---> DER FIX: Wir zwingen die Bilder wieder in den debug_bilder Ordner! <---
                            zip_internal_path = os.path.join(self.DEBUG_FOLDER, fname)
                            zf_out.write(full_path, zip_internal_path)
                            
            # Erst wenn das ZIP zu 100 % fehlerfrei geschlossen wurde, ersetzen wir das Ziel atomar:
            os.replace(temp_filepath, filepath)
            self.write_log(f"SYSTEM: 📦 ELA-Paket erfolgreich exportiert -> {filepath}")
            return True
        except Exception as e:
            self.write_log(f"SYSTEM: ❌ Fehler beim Exportieren von {filepath}: {e}")
            if os.path.exists(temp_filepath):
                try:
                    os.remove(temp_filepath)
                except OSError:
                    pass
            return False
       

            
    def load_targets(self):
        """Lädt die zielscheiben.json (gecacht im RAM für maximale Performance)."""
        # ELA-Optimierung: Wenn schon geladen, sofort aus dem RAM antworten!
        if self.targets_cache is not None:
            return self.targets_cache
            
        target_file = "zielscheiben.json"
        try:
            with open(target_file, "r", encoding="utf-8") as f:
                self.targets_cache = json.load(f)
                return self.targets_cache
        except Exception as e:
            print(f"❌ Fehler beim Lesen der {target_file}: {e}")
            self.write_log(f"SYSTEM: ❌ Fehler beim Lesen der zielscheiben.json -> {e}")
            return {}
            
            
    def remove_ini_value(self, target_section, target_key):
        """Entfernt einen veralteten Parameter restlos aus der config.ini."""
        if not os.path.exists(self.CONFIG_FILE):
            return

        with open(self.CONFIG_FILE, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        new_lines = []
        in_target_section = False
        removed = False

        for line in lines:
            stripped = line.strip()
            if stripped.startswith('[') and stripped.endswith(']'):
                in_target_section = (stripped == f"[{target_section}]")
                new_lines.append(line)
            elif in_target_section and not stripped.startswith('#') and '=' in stripped:
                k, _ = line.split('=', 1)
                if k.strip() == target_key:
                    removed = True
                    continue  # Zeile gnadenlos überspringen (löschen)
                new_lines.append(line)
            else:
                new_lines.append(line)

        if removed:
            with open(self.CONFIG_FILE, 'w', encoding='utf-8') as f:
                f.writelines(new_lines)
            self.write_log(f"SYSTEM: 🧹 config.ini aufgeräumt: [{target_section}] {target_key} wurde entfernt.")