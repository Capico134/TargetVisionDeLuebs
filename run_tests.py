import os
import sys
import zipfile
import json
import cv2
import numpy as np
import configparser
import re
from datetime import datetime
import time
import math
import urllib.request

# Deine echte Engine importieren
from DetectionDeLuebs import TargetDetector
from AuditedConfig import AuditedConfigParser
from StateManagerDeLuebs import StateManager
from DateiManagerDeLuebs import DateiManager

# ==========================================
# MINIMALISTISCHE DUMMYS FÜR DEN TESTLAUF
# ==========================================
class DummyDateiManager:
    def __init__(self, dm_real):
        self.dm_real = dm_real
        self.debug_images = {}
        
    def save_debug_image(self, name, image): pass
    def write_log(self, msg): pass
    
    def load_targets(self):
        # Holt die echten Scheibendaten (Luftgewehr, Pistole etc.)
        return self.dm_real.load_targets()

# ==========================================
# DER INTELLIGENTE SPIONAGE-LOGGER
# ==========================================
class SmartTestLogger:
    def __init__(self, track_keywords):
        self.log_lines = []
        self.stats = {kw: 0 for kw in track_keywords}
        # Klar benannt: Zählt nur die Duelle!
        self.battle_royales = 0 

    def log_callback(self, side, msg, show_gui=False):
        self.log_lines.append(f"[{side.upper()}] {msg}")
        
        # Zähle die Battle-Royale-Entscheidungen
        if "BATTLE ROYALE SIEGER:" in msg:
            self.battle_royales += 1
            
        # Zähle alle registrierten Keywords (Gleichstand, Fehlalarm etc.)
        for keyword in self.stats:
            if keyword in msg:
                self.stats[keyword] += 1

# ==========================================
# AUTO-DOWNLOADER FÜR EXTERNE TESTCASES
# ==========================================
REMOTE_BASE_URL = "https://deluebs.com/tv_testcases/"

# Fallback-Liste, falls auf dem Webserver kein Directory-Listing (.htaccess: Options +Indexes) aktiv ist
FALLBACK_ZIPS = [
    "MATCH000031_verbessert.zip",
    "MATCH000046_verbessert.zip",
    "MATCH000051_verbessert.zip",
    "MATCH000055_verbessert.zip",
    "MATCH000056_verbessert.zip",
    "MATCH000069_verbessert.zip",
    "MATCH000092_verbessert.zip",
    "MATCH000163_ohneVersch.zip",
    "MATCH000164_mitVersch.zip",
    "MATCH000166_mehrfachversch.zip",
    
]

def ensure_testcases(test_dir):
    """
    Prüft, ob die Testcase-ZIPs lokal in 'test_dir' liegen.
    Fehlende ZIPs werden automatisch von deluebs.com nachgeladen.
    """
    os.makedirs(test_dir, exist_ok=True)
    
    # 1. Versuche, alle .zip-Dateien dynamisch vom Server-Index zu lesen
    remote_zips = []
    try:
        req = urllib.request.Request(REMOTE_BASE_URL, headers={'User-Agent': 'TargetVision-TestRunner'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode('utf-8', errors='ignore')
            # Findet alle href="...zip" Links auf der Index-Seite
            found = re.findall(r'href=["\']([^"\']+\.zip)["\']', html, re.IGNORECASE)
            remote_zips = sorted(list(set(os.path.basename(f) for f in found)))
    except Exception:
        pass

    # 2. Wenn Directory-Listing aus ist (403 Forbidden), nutze die Fallback-Liste
    if not remote_zips:
        remote_zips = FALLBACK_ZIPS

    # 3. Nur die Dateien herunterladen, die lokal noch NICHT existieren!
    for zname in remote_zips:
        local_path = os.path.join(test_dir, zname)
        if not os.path.exists(local_path):
            url = REMOTE_BASE_URL + zname
            print(f"🌐 Lade fehlenden Testcase herunter: {zname} ...")
            try:
                req = urllib.request.Request(url, headers={'User-Agent': 'TargetVision-TestRunner'})
                with urllib.request.urlopen(req, timeout=120) as resp:
                    data = resp.read()
                with open(local_path, 'wb') as out_f:
                    out_f.write(data)
            except Exception as e:
                print(f"❌ KRITISCH: Konnte '{zname}' nicht von {url} laden: {e}")
                sys.exit(1)

# ==========================================
# HAUPT-TEST-LOGIK
# ==========================================
def run_all_tests():
    start_time_total = time.time() 
    test_dir = "testcases"
    report_file = "test_report.txt"
    treffer_log_file = "treffer_log.txt"
    
    # ---> NEU: Stellt sicher, dass der Ordner existiert und fehlende ZIPs geladen werden <---
    ensure_testcases(test_dir)
    
    # ---> NEU ELA: Stoppuhr für reine OpenCV/Engine-Zeit starten! <---
    start_time_engine = time.time()

    zip_files = sorted([f for f in os.listdir(test_dir) if f.endswith('.zip')])
    if not zip_files:
        print(f"⚠️ Keine ZIP-Dateien im Ordner '{test_dir}' gefunden.")
        sys.exit(1)

    # ANSI Color Codes für die Konsole
    C_GREEN = '\033[92m'
    C_RED = '\033[91m'
    C_YELLOW = '\033[93m'
    C_END = '\033[0m'
    
    report_lines = []

    # Welche Begriffe sollen global gezählt werden?
    suchbegriffe = [
        "⚖️ GLEICHSTAND",
        "🚫 Fehlalarm",
        "🔄 Sichel-Duell",
        "⚠️ Treffer ignoriert",          
        "✂️ Überzähliger Treffer",     
        "⚠️ Abrisskante gescheitert"
    ]
    smart_logger = SmartTestLogger(suchbegriffe)

    def log(msg):
        """Druckt in die Konsole und speichert eine saubere Version (ohne Farbcodes) für den Report."""
        print(msg)
        # Regex entfernt alle ANSI-Farbcodes für die Textdatei
        clean_msg = re.sub(r'\033\[[0-9;]*m', '', msg)
        report_lines.append(clean_msg)

    log("\n" + "="*70)
    log(f"🚀 STARTE AUTOMATISIERTE REGRESSION-TESTS ({datetime.now().strftime('%d.%m.%Y %H:%M:%S')})")
    log("="*70)

    passed_count = 0
    failed_count = 0
    # Unsere beiden globalen Zähler für die Statistik
    total_valid_hits = 0
    total_kandidaten_gesamt = 0

    for zip_file in zip_files:
        zip_path = os.path.join(test_dir, zip_file)
        
        smart_logger.log_lines.append("\n" + "="*80)
        smart_logger.log_lines.append(f"TESTLAUF FÜR: {zip_file}")
        smart_logger.log_lines.append("="*80 + "\n")
        
        try:
            with zipfile.ZipFile(zip_path, 'r') as zf:
                all_files = zf.namelist()
                orig_files = sorted([f for f in all_files if "_orig" in f])
                
                # 1. config.ini laden
                config_name = next((f for f in all_files if "config.ini" in f), None)
                if not config_name:
                    log(f"{C_YELLOW}⏭️ SKIPPED: {zip_file} (Keine config.ini gefunden){C_END}")
                    continue
                    
                # ---> DER FIX: Wir nutzen den Spion, leiten sein Log aber an den SmartLogger um! <---
                config = AuditedConfigParser(log_callback=log) 
                config.read_string(zf.read(config_name).decode('utf-8'))
                config.apply_legacy_mapping()
                
                # =======================================================  # <--- BLEIBT SO
                
                # =======================================================
                # WAS-WÄRE-WENN OVERRIDES
                # =======================================================
                GLOBAL_OVERRIDES = {
                    'Erkennung': {
                        # 'hit_tolerance': '35',
                        # 'morph_kernel_size': '8',
                        # 'gesamt_anteil_am_200score': '0.6',
                    }
                }
                for section, keys in GLOBAL_OVERRIDES.items():
                    if not config.has_section(section):
                        config.add_section(section)
                    for key, val in keys.items():
                        config.set(section, key, val)
                # =======================================================
                
                # =======================================================
                # ---> NEU: CHECK FÜR AKTIVEN DETAIL-EXPORT <---
                # =======================================================
                if config.getboolean('Erkennung', 'detail_export_aktiv', fallback=False):
                    log(f"{C_YELLOW}⚠️ WARNUNG:{C_END} 'detail_export_aktiv' ist in {zip_file} EINGESCHALTET!")


                # 2. Golden Master match.json laden
                match_json_name = next((f for f in all_files if "match.json" in f), None)
                if not match_json_name:
                    log(f"{C_YELLOW}⏭️ SKIPPED: {zip_file} (Keine match.json gefunden){C_END}")
                    continue
                original_match_data = json.loads(zf.read(match_json_name).decode('utf-8'))
                
                # 3. Echte Engine & ECHTEN StateManager aufbauen
                dm_real = DateiManager()
                d_dm = DummyDateiManager(dm_real)
                
                # Falls das ZIP eine eigene zielscheiben.json (Time-Capsule) enthält, diese nutzen!
                targets_json_name = next((f for f in all_files if "zielscheiben.json" in f), None)
                if targets_json_name:
                    zip_targets = json.loads(zf.read(targets_json_name).decode('utf-8'))
                    d_dm.load_targets = lambda: zip_targets
                
                d_sm = StateManager(config, d_dm)
                detector = TargetDetector(config, d_dm, d_sm, smart_logger.log_callback)
                
                # 4. ERST Referenzbilder und Startmasken laden
                for s in ['left', 'right']:
                    ref_name = next((f for f in all_files if f"referenz_{s}" in f), None)
                    if ref_name:
                        ref_img = cv2.imdecode(np.frombuffer(zf.read(ref_name), np.uint8), cv2.IMREAD_COLOR)
                        detector.set_reference_image(ref_img, s)
                    
                    startmask_name = next((f for f in all_files if f"cumulative_startmask_{s}" in f), None)
                    if startmask_name:
                        startmask_bgr = cv2.imdecode(np.frombuffer(zf.read(startmask_name), np.uint8), cv2.IMREAD_COLOR)
                        state = d_sm.state_left if s == 'left' else d_sm.state_right
                        state.cumulative_mask = cv2.cvtColor(startmask_bgr, cv2.IMREAD_COLOR if len(startmask_bgr.shape)==2 else cv2.COLOR_BGR2GRAY)

                # =========================================================================
                # ---> DER FIX: ERST NACH set_reference_image die echten Zentren der match.json
                # setzen, damit ninja_kalibrierungs_check sie nicht wieder überschreibt! <---
                # =========================================================================
                if "metadata" in original_match_data:
                    meta = original_match_data["metadata"]
                    if "center_l" in meta and meta["center_l"]:
                        d_sm.set_nullpunkt('left', meta["center_l"][0], meta["center_l"][1])
                    if "center_r" in meta and meta["center_r"]:
                        d_sm.set_nullpunkt('right', meta["center_r"][0], meta["center_r"][1])

                frame_counts = {'left': 0, 'right': 0}

                for orig_name in orig_files:
                    img = cv2.imdecode(np.frombuffer(zf.read(orig_name), np.uint8), cv2.IMREAD_COLOR)
                    s = 'left' if 'left' in orig_name else 'right'
                    
                    frame_counts[s] += 1
                    shots_before = len(d_sm.shots)
                    
                    detector.detect_new_shot(img, s)
                    
                    shots_after = len(d_sm.shots)
                    for j in range(shots_before, shots_after):
                        d_sm.shots[j]['labor_frame_num'] = frame_counts[s]

                # 5. ABWEICHUNG MESSEN (Mittelpunkt UND Ringwertung)
                match_passed = True
                error_messages = []
                
                tolerance_px = 2.0 
                # ---> NEU: Erlaubte Abweichung bei der Ringwertung <---
                tolerance_score = 0.05 
                
                for side, side_char in [('left', 'l'), ('right', 'r')]:
                    orig_shots = [s for s in original_match_data.get("timeline", []) if s.get('s') == side_char]
                    curr_shots = [s for s in d_sm.shots if s.get('side') == side]
                    
                    if len(orig_shots) != len(curr_shots):
                        match_passed = False
                        error_messages.append(f"[{side.upper()}] Schuss-Anzahl weicht ab: Original {len(orig_shots)} vs. Neu {len(curr_shots)}")
                        continue
                        
                    for idx, (orig, curr) in enumerate(zip(orig_shots, curr_shots)):
                        ox, oy = float(orig['x']), float(orig['y'])
                        cx, cy = float(curr['pos'][0]), float(curr['pos'][1])
                        dist = np.hypot(cx - ox, cy - oy)
                        
                        f_num = curr.get('labor_frame_num', '?')
                        
                        orig_score = float(orig.get('score', -1.0))
                        curr_score = float(curr.get('score', -1.0))
                        score_diff = abs(curr_score - orig_score)
                        
                        # 1. POSITIONS-CHECK (Endlich mit aussagekräftigem Log!)
                        if dist > tolerance_px:
                            match_passed = False
                            error_messages.append(
                                f"[{side.upper():<5}] Bild #{f_num:<3} | 📍 POSITION | "
                                f"Orig: {ox:>6.1f}, {oy:>6.1f} | Neu: {cx:>6.1f}, {cy:>6.1f} | Dist: {dist:>5.2f} px"
                            )
                            
                        # 2. SCORE-CHECK (Nur wenn beide valide Scores haben)
                        if orig_score != -1.0 and curr_score != -1.0 and score_diff > tolerance_score:
                            match_passed = False
                            error_messages.append(
                                f"[{side.upper():<5}] Bild #{f_num:<3} | 🎯 SCORE    | "
                                f"Orig: {orig_score:>5.1f}          | Neu: {curr_score:>5.1f}          | Diff: {score_diff:>5.2f} R "
                            )
                
                # 6. ERGEBNIS DRUCKEN & LOGGEN
                if match_passed:
                    log(f"{C_GREEN}✅ PASS:{C_END} {zip_file}")
                    passed_count += 1
                else:
                    log(f"{C_RED}❌ FAIL:{C_END} {zip_file}")
                    for err in error_messages:
                        log(f"      {C_RED}-> {err}{C_END}")
                    failed_count += 1
                
                total_valid_hits += len(d_sm.shots)
                    
        except Exception as e:
            log(f"{C_RED}⚠️ ERROR bei {zip_file}:{C_END} {str(e)}")
            failed_count += 1

        total_kandidaten_gesamt += detector.eval_counter

    # ZUSAMMENFASSUNG
    end_time = time.time()
    duration_total = end_time - start_time_total
    duration_engine = end_time - start_time_engine
    duration_download = duration_total - duration_engine
    
    log("\n" + "="*70)
    log("📊 TEST ZUSAMMENFASSUNG")
    log("="*70)
    log(f"Insgesamt ausgeführt: {passed_count + failed_count} Matches")
    log(f"⏱️ Zeitbedarf Gesamt: {duration_total:.2f} s")
    log(f"   -> davon Download: {duration_download:.2f} s")
    log(f"   -> davon Engine:   {duration_engine:.2f} s")
    if failed_count > 0:
        log(f"{C_RED}Fehlgeschlagen (FAIL): {failed_count}{C_END}")
    else:
        log(f"{C_GREEN}🎉 ALLE TESTS BESTANDEN! Dein Code ist bereit für die Produktion.{C_END}")
        
    log("-" * 70)
    
    avg_kandidaten = (total_kandidaten_gesamt / smart_logger.battle_royales) if smart_logger.battle_royales > 0 else 0
    
    log(f"📈 ENGINE STATISTIKEN:")
    log(f"   Ausgewertete Battle-Royales:   {smart_logger.battle_royales}")
    log(f"   Geprüfte Treffer-Kandidaten:   {total_kandidaten_gesamt} (Ø {avg_kandidaten:.1f} pro Battle-Royale)")
    log("   ------------------------------------------------------------------")
    
    for keyword, count in smart_logger.stats.items():
        rate = (count / smart_logger.battle_royales * 100) if smart_logger.battle_royales > 0 else 0
        log(f"   {keyword:<30} {count}x aufgetreten (Rate: {rate:.1f}%)")
    log("="*70 + "\n")

    # REPORTS IN DATEIEN SCHREIBEN
    try:
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write("\n".join(report_lines))
        print(f"💾 Ein detaillierter Bericht wurde in '{report_file}' gespeichert.")
    except Exception as e:
        print(f"⚠️ Konnte Report nicht speichern: {e}")

    try:
        with open(treffer_log_file, 'w', encoding='utf-8') as f:
            f.write("\n".join(smart_logger.log_lines))
        print(f"💾 Das gesammelte Erkennungs-Log liegt in '{treffer_log_file}'.\n")
    except Exception as e:
        print(f"⚠️ Konnte Treffer-Log nicht speichern: {e}")

    # =======================================================
    # EXIT-CODE AN DAS BETRIEBSSYSTEM / GITHUB ACTIONS MELDEN
    # =======================================================
    if failed_count > 0:
        sys.exit(1)
    else:
        sys.exit(0)

if __name__ == "__main__":
    run_all_tests()