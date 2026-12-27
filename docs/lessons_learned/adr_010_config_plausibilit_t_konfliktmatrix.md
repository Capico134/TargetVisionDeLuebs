# ADR 010: Config-Plausibilität, Konfliktmatrix & Schutzmaßnahmen

* **Status:** Vorgeschlagen / Dokumentiert (Offen zur Umsetzung)
* **Datum:** 2026-12-27
* **Kontext:** TargetVision DeLübs (`config.ini`, `TargetVisionDeLuebs.py`, `StateManagerDeLuebs.py`, `DetectionDeLuebs.py`, `HelperDeLuebs.py`)

---

## 1. Kontext & Motivation

Durch das Wachstum der Funktionen (Kamera-Kopplung, Relais-Modus, Linsen-Entzerrung mit $r^2/r^4$, Farb-Bonus, Subpixel-Verschiebungskorrektur) entstehen in der `config.ini` Abhängigkeiten zwischen Parametern. Bestimmte „blöde“ oder widersprüchliche Kombinationen führen aktuell zu stillen Fehlfunktionen (z. B. unwirksame Kopplung, blinde Erkennung) oder im Extremfall zu Abstürzen (`ZeroDivisionError`).

Dieses Dokument hält die systematische Fall-Unterscheidung fest und definiert konkrete, minimale Schutzmaßnahmen nach dem **ELA-Prinzip** (Einfach, Lesbar, Allgemein).

---

## 2. Konfliktmatrix: Kameras, Kopplung, Quelle & Ringwertung

| `nutze_L` / `nutze_R` | `kamera_kopplung` | Gleiche Quelle (`L == R`) | `ringwertung_aktiv` | Tatsächliches Verhalten im Live-System | Bewertung / Risiko |
| :--- | :---: | :---: | :---: | :--- | :--- |
| **yes / yes** | **yes** | **yes** | **yes** | **Relais-Modus** (`is_shared_relay_source = True`). Eine Kamera-Instanz, Relais-Weiche per `phaseCorrelate`, Staffelstab + Score-Lock + Einzel/Split-Ansicht aktiv. | **Soll-Zustand** (Relais). |
| **yes / yes** | **yes** | **no** | **yes** | **Dual-Kamera-Kopplung.** Zwei getrennte Kameras, Staffelstab + Score-Lock + Einzel/Split-Ansicht aktiv. | **Soll-Zustand** (2 Kameras). |
| **yes / yes** | **yes** | egal | **no** | **Stille Falle:** Ohne `ringwertung_aktiv` sucht `set_reference_image()` keinen Nullpunkt (`nullpunkts` bleiben `None`). Dadurch liefert `project_point()` immer `None` → **Staffelstab & Projektion sind tot**, jeder Schuss wird auf beiden Seiten doppelt gezählt (greift erst nach manuellem *Zentrum*-Klick für L & R). | **Kritisch:** Kein Fehler, aber Kopplung wirkt ins Leere. |
| **yes / no** | **yes** | egal | egal | `is_shared_relay_source` und Renderer-`coupled` werden `False`. Läuft normal als 1-Kamera-System (Links). `StateManager.kamera_kopplung` bleibt intern `True`, findet aber keine Gegenseite. | **Harmlos** (leicht unsauber im State). |
| **no / yes** | **yes** | egal | **yes** | Wie oben, **Sonderfall:** Ist zusätzlich `kamera_kopplung_rotation != 0.0`, dreht `pixel_to_mm()` Kamera Rechts trotzdem um diesen Winkel. Für die Ringwertung (`hypot`) egal, für rohe mm-Koordinaten aber unerwartet. | **Kleinigkeit**, unlogisch ohne Kamera Links. |
| **no / no** | egal | egal | egal | `frames_to_stack` bleibt leer → `update_gui()` bricht vor `cv2.imshow()` ab. Das Fenster friert auf dem Splash-Screen ein, keine Buttons sichtbar (nur noch per Fenster-`X` schließbar). | **Blöde Eingabe** ohne Schutzmeldung. |
| **yes / yes** | **no** | **yes** | egal | `is_shared_relay_source` wird `False` → System öffnet **dieselbe Quelle zweimal parallel**. Bei USB-Kamera scheitert Kamera Rechts („KAMERA GETRENNT“); bei MP4/WINDOW/WIN32 doppelte CPU-Last und auseinanderlaufende Streams. | **Falle** bei falscher Config. |
| **yes / yes** | **yes** | **yes** | **yes** (+ `ausloeser = no`) | `process_relay_frame()` prüft **immer** `check_motion()` und ignoriert `ausloeser_durch_erschuetterung = no`. Ohne Bewegung/Relais-Umschaltung passiert nach der Initialisierung nichts. | **Unklar für User**, Schalter im Relais-Modus wirkungslos. |

---

## 3. Konfliktmatrix: Weitere kritische Parameter-Kombinationen

| Parameter-Kombination | Verhalten im Code | Risiko |
| :--- | :--- | :--- |
| **`farb_bonus_aktiv = yes` + `farb_bonus_limit = 0`** | In `calculate_raw_diff_mask()` fehlt die `> 0`-Absicherung → `color_dist / 0.0` erzeugt `inf`/`nan` und nullt die Diff-Maske. | **Bug / System blind** |
| **`farb_bonus_aktiv = yes` + `rgb_r = rgb_g = rgb_b = 0`** | Normierte Soll-Farbe ist `(0, 0, 0)` → jede reale Farbe hat maximale Farb-Distanz (~577–1000) → Multiplikator überall `0.0` → **keine Treffer mehr**. | **System blind** |
| **`px_pro_mm_x` oder `px_pro_mm_y <= 0`** | `undistort_point_mm()` fängt `0` ab, aber `draw_smart_ellipse()` teilt direkt durch `px_x` / `px_y` → **`ZeroDivisionError` (Crash)**. | **Crash** |
| **`hough_min_faktor > hough_max_faktor`** | `minRadius > maxRadius` in `cv2.HoughCircles()` → Hough findet nichts oder wirft je nach OpenCV-Build `cv2.error`. | **Fehlverhalten / Crash** |
| **`blur_kernel_size` gerade Zahl** (z. B. `2, 4, 6`) | `apply_blur()` prüft `k > 0 and k % 2 == 1` → bei manueller Eingabe in `config.ini` wird der Blur **lautlos komplett abgeschaltet**. | **Stille Falle** |
| **`aktive_scheibe` unbekannt + `ringwertung_aktiv = yes`** | `ninja_kalibrierungs_check()` liefert `None` (kein Nullpunkt), `calculate_score()` liefert `0.0`, aktive `kamera_kopplung` fällt still aus. | **Stille Falle** |
| **`still_stack_size > stillness_frames`** | Bei `ausloeser_durch_erschuetterung = yes` werden maximal `stillness_frames` gemittelt; bei `no` wartet nur der Startup-Check länger. | **Harmlos** |
| **`fps_limit < kamera_bildrate`** (z. B. `5` vs. `30`) | Hauptschleife bremst Frame-Auslesung → `stillness_frames` dauert in Echtzeit entsprechend länger. | **Versteckter Effekt** |
| **`clipping_factor_history >= 1.5`** | Sperr-Radius um alte Löcher wird größer als der komplette Lochdurchmesser → enge Gruppen / Loch-in-Loch werden weggedrückt. | **Erkennungsverlust** |
| **`linsen_verzerrung_limit = 999` + starkes `r2`/`r4`** | Tangenten-Korsett greift nicht mehr; Kennlinie kann außen umkippen (`slope_lim <= 0`), `undistort` verliert Eindeutigkeit. | **Mathe-Instabilität** |

---

## 4. Vorgeschlagene Maßnahmen (Minimal-Aufwand, maximaler Nutzen)

1. **Einmaliger Plausibilitäts-Check beim Start** (z. B. in `TargetTracker.__init__` oder `AuditedConfig`):
   * `nutze_kamera_links == False and nutze_kamera_rechts == False` → klare Warnung / sauberer Abbruch statt eingefrorenem Splash-Screen.
   * `kamera_kopplung == True and not ringwertung_aktiv` → Warnung ins Log/Popup (*„Kamera-Kopplung benötigt aktive Ringwertung oder manuell gesetzte Zentren (L+R)“*).
   * `kamera_kopplung == False` bei identischer Basis-Quelle für L & R → Warnung im Log (*„Gleiche Quelle für L+R ohne Kopplung gewählt“*).
   * Unbekannte `aktive_scheibe` bei `ringwertung_aktiv == True` → deutliche Warnung im Log.
2. **Effektive Kopplung im `StateManager` sauber binden:**
   * `self.kamera_kopplung` nur dann `True` setzen, wenn auch tatsächlich `use_left and use_right` aktiv sind. Damit greift u. a. `kamera_kopplung_rotation` niemals versehentlich im 1-Kamera-Betrieb.
3. **Kleine Guard-Zeilen gegen Abstürze & „Blindflug“:**
   * `DetectionDeLuebs.py` (`calculate_raw_diff_mask`): `farb_bonus_limit = max(1.0, self.farb_bonus_limit)` und bei `rgb_r == rgb_g == rgb_b == 0` Farb-Bonus warnen/überspringen.
   * `HelperDeLuebs.py` (`OpticsProfile.from_config`): `px_x = max(0.01, px_x)` und `px_y = max(0.01, px_y)` absichern.
   * `DetectionDeLuebs.py` (`HoughCircles`): `min_r` / `max_r` so klammern, dass `max_r >= min_r`.

---

## 5. Konsequenzen

* **Positiv:** Keine stillen Fehlkonfigurationen mehr im Live-Betrieb; Tippfehler in der `config.ini` führen nicht mehr zu Abstürzen oder blinder Erkennung.
* **Neutral:** Bestehende, valide `config.ini`-Dateien verhalten sich zu 100 % unverändert.