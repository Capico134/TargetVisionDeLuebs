# 🏗️ ADR 008: Konfigurationsfluss, zentrales `OpticsProfile` & ELA-Standortbestimmung

* **Status:** Aktiv / Ist-Stand-Dokumentation (nach v1.12.7 & ADR-005-Umsetzung)
* **Kontext:** TargetVision DeLübs (Live-System, Labor, Kalibrierung, Highscore-Ansicht)
* **Leitprinzip:** **ELA** – Einfach, Lesbar, Allgemein (*Seidenmuster*)

---

## 1. Ziel dieses Dokuments

Dieses ADR geht bewusst über ein klassisches, knappes Architekturentscheidungs-Protokoll hinaus. Es dokumentiert den **vollständigen architektonischen Ist-Stand** nach der projektweiten Einführung von `OpticsProfile`, beleuchtet auf einer Ebene darüber den gesamten **Konfigurations- und Datenfluss** zwischen Live-System, Labor und ZIP-Match-Paketen, kartiert die **Attributnamen** quer durch alle Klassen und ordnet ein, wo TargetVision DeLübs aktuell in Bezug auf das **ELA-Prinzip** steht.

---

## 2. Ist-Stand: Das zentrale `OpticsProfile` (Umsetzung von ADR 005)

Mit dem Abschluss des Refactorings gibt es für die gesamte Kamera-Geometrie und Linsen-Mathematik nur noch eine einzige **Single Source of Truth**: die unveränderliche (`@dataclass(frozen=True)`) Klasse `OpticsProfile` in `HelperDeLuebs.py`.

### 2.1 Was `OpticsProfile` kapselt
Eine Instanz von `OpticsProfile` bündelt alle Parameter, die nötig sind, um Sensor-Pixel in wahre physikalische Millimeter auf der Zielscheibe (und zurück) umzurechnen:
* `px_x`, `px_y`: Skalierung in Pixel pro Millimeter
* `korr`, `korr_r4`: Radiale Linsenverzerrung ($r^2$ und $r^4$)
* `lens_cx`, `lens_cy`: Optischer Linsenmittelpunkt in Pixeln (inkl. Crop & Offset)
* `r_limit_mm`: Tangenten-Korsett gegen nicht-monotone Randverzerrung
* `kaliber_mm`: Maßgeblicher Geschossdurchmesser (Erkennung oder offizielles Scheibenkaliber)
* `frame_shape`: Reale Bildgröße `(h, w)`, auf deren Basis `lens_cx`/`lens_cy` berechnet wurden

### 2.2 Zentrale Methoden
* `OpticsProfile.from_config(config, side, targets, frame_shape, use_official_caliber)`: Einzige Stelle, an der optische Werte aus der `config.ini` gelesen werden.
* `with_frame_shape(config, side, frame_shape)`: Liefert bei Bildgrößenwechsel (z. B. Crop-Änderung oder erster realer Frame) eine aktualisierte, unveränderliche Kopie.
* `undistort_mm(px_x, px_y)` & `distort_px(true_x_mm, true_y_mm)`: Entzerrung und Verzerrung ohne 8-Parameter-Ketten.
* `project_to(x, y, src_center, dst_optics, dst_center)`: Einheitliche Projektion zwischen linker und rechter Kamera bei aktiver `kamera_kopplung`.

### 2.3 Effekt nach dem Seidenmuster
Alle konsumierenden Module (`DetectionDeLuebs`, `StateManagerDeLuebs`, `LaborContextDeLuebs`, `LaborRendererDeLuebs`, `TargetVisionRenderer`, `HighscoreViewDeLuebs`) nutzen nun exakt dieselbe Rechen- und Konfigurationsbasis. Künftige Änderungen an der Optik-Mathematik (z. B. ein neuer Korrekturterm oder eine Verfeinerung der Projektion) betreffen nur noch **eine einzige Datei (`HelperDeLuebs.py`)**.

---

## 3. Eine Ebene höher: Der Konfigurations- und Datenfluss

Betrachtet man das Gesamtsystem von oben, existieren **vier Konfigurations-Zustände**, die sauber voneinander getrennt sein müssen, damit Labor-Experimente niemals unkontrolliert das Live-System oder historische Matches verfälschen.

### 3.1 Die vier Konfigurations-Ebenen

| Ebene | Ort / Speicher | Beschreibung |
| :--- | :--- | :--- |
| **1. Lokale `config.ini` (Festplatte)** | `config.ini` im Projektpfad | Der globale Standard für das Live-System. Wird über `DateiManager` gelesen (`AuditedConfigParser`) und über `update_ini_file_bulk()` geschrieben. |
| **2. ZIP-Snapshot (Historisch)** | `config.ini` im `MATCH*.zip` | Eingefrorener Originalzustand eines aufgenommenen Matches. Dient im Labor als Referenz („Was war damals eingestellt?“), um Änderungen rot zu markieren (`get_orig_config_value()`). |
| **3. Labor-RAM-Config (Aktiv)** | `app.package_data['config']` | Lebendige Arbeitskopie im Arbeitsspeicher des Labors. Jeder Slider und jeder Wert in „Erweiterte Einstellungen“ schreibt direkt hier hinein. |
| **4. Live-RAM-Attribute (Performance)** | Objekt-Attribute in `TargetDetector`, `StateManager`, `TargetVisionRenderer`, `TargetTracker` | Aus der `config.ini` einmalig in schnelle Python-Attribute bzw. `OpticsProfile`-Objekte geladene Werte (per `refresh_settings_from_config()` / `refresh_settings()`), damit im 30–60 FPS Live-Loop keine Parser-Zugriffe stattfinden. |

### 3.2 Datenfluss: Live-System ➔ Labor ➔ Live-System (`apply_to_live`)

**Frage:** *Ist die Übergabe bei „Anwenden / Speichern“ (`apply_to_live()`) im Labor wirklich so allgemein, dass sie **alle** Parameter betrifft – oder ist es nur eine stiefmütterlich gepflegte Auswahl?*

**Befund aus dem Code (`LaborContextDeLuebs.py`):**
Die Übergabe ist **zu 100 % allgemein** umgesetzt. Es gibt dort **keine** manuelle Parameter-Whitelist:
1. `apply_to_live()` liest die lokale `config.ini` rein lesend als `disk_config` ein (`self.dm.read_config_readonly()`).
2. Es iteriert vollständig generisch über **alle Sektionen und alle Keys** der aktiven Labor-Config:
   ```python
   for section in config_ram.sections():
       for key, curr_val_raw in config_ram.items(section):
   ```
3. Dabei unterscheidet der Zwei-Ebenen-Abgleich automatisch zwischen:
   * `labor_changed_items`: Parameter, die im Labor aktiv gegenüber dem ZIP-Snapshot verstellt wurden (`Nur Geänderte`).
   * `other_disk_diffs`: Parameter, die im ZIP anders waren als in der lokalen `config.ini` (`Alles Überschreiben`).
4. Das gebündelte Dictionary `updates` wird komplett generisch per `self.dm.update_ini_file_bulk(updates)` in die lokale `config.ini` geschrieben.
5. Kommt das Labor aus dem Live-System (`Live_Tuning_Bridge.zip`), rechnet es das laufende Match mit der neuen RAM-Config frisch durch und übergibt den neuen Zustand per `Live_Tuning_Handover.zip` zurück an `TargetVisionDeLuebs.py`.

**Wichtige Einschränkung (technisch bedingt, kein Designfehler):**
* Alle **Erkennungs-, Optik-, Wertungs-, Hintergrund- und Anzeige-Parameter** werden im Live-System nach dem Handover sofort über `refresh_settings_from_config()` / `refresh_settings()` wirksam.
* Reine **Hardware-Initialisierungs-Parameter** (z. B. `cam_left_index`, `kamera_backend`, `kamera_codec`, `cam_width_*`), die nur beim Öffnen des Kamerastreams ausgewertet werden, stehen zwar ebenfalls sauber in der `config.ini`, greifen aber naturgemäß erst beim nächsten Kamera-Start.

---

## 4. Attribut-Landkarte: Wo liegt was und wie heißt es?

Da ein gewachsenes Projekt schnell unübersichtlich wird, wenn dieselbe Idee in jeder Klasse anders heißt, dokumentiert diese Tabelle den aktuellen Namensstand:

| Modul / Klasse | Config-Referenz | Optik-Attribut | Zielscheiben-Zugriff | Besonderheit |
| :--- | :--- | :--- | :--- | :--- |
| **`HelperDeLuebs.py`**<br>`OpticsProfile` | *(wird übergeben)* | `px_x`, `px_y`, `korr`, `korr_r4`, `lens_cx`, `lens_cy`, `r_limit_mm`, `kaliber_mm`, `frame_shape` | `targets[aktive_scheibe]['kaliber_mm']` + `get_r_limit()` | Unveränderliche (`frozen=True`) Single Source of Truth. |
| **`DetectionDeLuebs.py`**<br>`TargetDetector` | `self.config` | `self.optics['left'\|'right']` (`OpticsProfile`) | `self.dm.load_targets()` | Cached zusätzlich ~30 CV-Parameter als flache Attribute (`self.hit_tolerance`, `self.min_hole_area`, …) für maximale Loop-Geschwindigkeit. |
| **`StateManagerDeLuebs.py`**<br>`StateManager` | `self.config` | `_get_optics(side)` ➔ `OpticsProfile`<br>`self.frame_shapes[side]`<br>`self.nullpunkts[side]` | `self.dm.load_targets()` | Hält den Match-Zustand (`self.shots`, `self.historical_shots`, `self.kamera_kopplung`). |
| **`StateManagerDeLuebs.py`**<br>`CameraState` | *(übergeben in `refresh_*`)* | *(keine Optik)* | *(keine)* | Hält Bewegungs-, Signalverlust- und Hintergrund-Parameter (`lower_color`, `upper_color`, `min_area`, `cumulative_mask`). |
| **`LaborContextDeLuebs.py`**<br>`FrameContext` | *(keine)* | `ctx.optics` (`OpticsProfile`)<br>`ctx.nullpunkt` | *(keine)* | **Seidenmuster-Paket** für einen einzelnen Frame (Bilder, Masken, Schüsse, Optik, Shift). |
| **`LaborContextDeLuebs.py`**<br>`LaborContext` | `self.config` | *(erzeugt `FrameContext` aus `detector.optics`)* | `app.package_data['targets']` | Hält `frame_cache` (`'left'`, `'right'`, `'coupled'`) und `original_match_data`. |
| **`LaborDeLuebs.py`**<br>`LaborApp` | `self.package_data['config']`<br>*(Snapshot: `get_orig_config_value`)* | `self.current_context.optics` | `self.package_data['targets']` | Hält die Tkinter-UI-Variablen (`calib_x_var`, `registered_sliders`, …) als Brücke zwischen UI und `package_data['config']`. |
| **`LaborRendererDeLuebs.py`**<br>`LaborRenderer` | `self.app.package_data['config']` | `ctx.optics` (in `update_image_display`)<br>`OpticsProfile.from_config(...)` (in `draw_crosshair`) | `self.app.package_data['targets']` | Rein lesender Renderer auf Basis von `FrameContext`. |
| **`TargetVisionRenderer.py`**<br>`TargetVisionRenderer` | `self.tracker.config` | `self.optics['left'\|'right']` (`OpticsProfile`) | `self.tracker.dm.load_targets()` | Aktualisiert `self.optics[side]` bei Bildgrößenwechsel via `with_frame_shape()`. |
| **`HighscoreViewDeLuebs.py`**<br>`MatchDetailWindow` | `self.match_config` | `self.optics['l'\|'r']` (`OpticsProfile`)<br>`self.centers['l'\|'r']` | aus ZIP (`zielscheiben.json`) | Nutzt `src_opt.project_to(...)` für gekoppelte Trefferprojektion. |
| **`HighscoreViewDeLuebs.py`**<br>`HighscoreViewer` | lokal pro ZIP (`config`) | `_get_zip_optics(...)` ➔ `OpticsProfile` | aus ZIP (`zielscheiben.json`) | Nutzt `opt.undistort_mm(...)` für WM-Shot-Export und Text-Log. |
| **`KalibrierungDeLuebs.py`**<br>`Kalibrator` | `self.app.package_data['config']` | Temporäre UI-Variablen (`var_px_x`, `var_korr`, …) | `self.app.package_data['targets']` via `_get_calib_rings()` | Bewusster Sonderfall: In `cost_function(p)` bleiben flache Floats aus Performance-Gründen (tausende Iterationen im Auto-Fit). |

---

## 5. Bestandsaufnahme: Zugriffe auf `zielscheiben.json` (Einordnung ohne Umbau)

Nach dem `OpticsProfile`-Refactoring ist die `zielscheiben.json` der einzige verbleibende Datenblock, der noch in mehreren Modulen direkt als Dictionary gelesen wird:

1. **`HelperDeLuebs.py`:** `get_r_limit()` (`ringe_durchmesser_mm`) und `OpticsProfile.from_config()` (`kaliber_mm`).
2. **`DetectionDeLuebs.py`:** `_find_center_by_rings()` (`ringe_durchmesser_mm`) und `ninja_kalibrierungs_check()` (`spiegel_durchmesser_mm`).
3. **`StateManagerDeLuebs.py`:** `calculate_score()` (`ringe_durchmesser_mm['10']`, `['9']`, `kaliber_mm`).
4. **`KalibrierungDeLuebs.py`:** `_get_calib_rings()` (`spiegel_durchmesser_mm`, `ringe_durchmesser_mm`, `linienstaerke_mm`).
5. **`LaborRendererDeLuebs.py`:** `update_image_display()` (`ringe_durchmesser_mm`, `innenzehner_mm`, `linienstaerke_mm`, `spiegel_durchmesser_mm`).
6. **`TargetVisionRenderer.py`:** `update_gui()` (`spiegel_durchmesser_mm`, `ringe_durchmesser_mm`, `innenzehner_mm`).
7. **`HighscoreViewDeLuebs.py`:** `export_to_wmshot()` (`dsb_disziplin`).

### Architekturelle Einordnung
* **Kein akuter Handlungsbedarf:** Die Struktur von `zielscheiben.json` ist extrem stabil (DSB/ISSF-Normmaße ändern sich nicht), und die Zugriffe sind überwiegend einfache, lesende Dictionary-Lookups ohne komplexe Rechenlogik.
* **Zukunfts-Option (`TargetProfile`):** Erst wenn neue Scheibentypen mit abweichender Logik dazukommen (z. B. ovale Wildscheiben, mehrere Spiegel auf einem Blatt oder unterschiedliche Wertungsregeln), lohnt sich eine analoge Dataclass `TargetProfile` in `HelperDeLuebs.py`. Bis dahin gilt: **Nicht auf Vorrat abstrahieren.**

---

## 6. ELA-Reflexion: Standortbestimmung & Arbeitsweise

### 6.1 Warum sich das `OpticsProfile`-Refactoring nach Arbeit anfühlte
Dass dieser Umbau 6 Dateien gleichzeitig berührt hat, widerspricht **nicht** dem ELA-Prinzip, sondern ist der Unterschied zwischen zwei völlig verschiedenen Arten von Änderungen:
* **Änderung innerhalb eines gelösten Konzepts:** Sollte im Idealfall **1 Datei** betreffen. Genau das leistet `OpticsProfile` ab heute für die gesamte Optik- und Projektions-Logik.
* **Erstmalige Zentralisierung eines gewachsenen Konzepts:** Berührt zwangsläufig einmalig alle bisherigen Aufrufer. Niemand entwirft an Tag 1 ein `OpticsProfile` für eine Kamera-Kopplung, die erst Monate später entsteht.

### 6.2 Wo TargetVision DeLübs heute steht
* **Architektur-Gesundheit:** 18 Module, **0 Config-Bypasses**, saubere Trennung von Erkennung (`Detection`), Zustand (`StateManager`), Labor-Modell (`LaborContext` / `FrameContext`), Optik (`OpticsProfile`) und Darstellung (`Renderer`).
* **Offene Großbaustellen:** **Keine.** Die verbleibenden Punkte aus dem Architektur-Scan (Durchreich-Wrapper in `LaborDeLuebs.py`, Tkinter-Dialoge in `TargetVisionDeLuebs.py`, gelegentliche auskommentierte Blöcke) sind reine Lesbarkeits-Hygiene ohne Risiko für die Fachlogik.

### 6.3 Vereinbarte Leitplanken für künftige Entwicklung (ELA-Regel)
1. **Dreier-Regel:** Beim ersten Bedarf pragmatisch und sauber lokal lösen; beim zweiten Mal prüfen; beim dritten Mal zentralisieren.
2. **Frühwarnung statt Quick & Dirty:** Bevor ein neues Feature bestehende Logik ein zweites Mal nachbaut oder mehr als zwei Dateien gleichzeitig anfassen müsste, wird kurz gestoppt und bewusst entschieden: *lokaler Prototyp* oder *direkte zentrale Verankerung nach ELA*.
3. **Keine neuen Durchreich-Wrapper:** Controller und Fachmodule werden direkt angesprochen, statt neue Einzeiler-Fassaden aufzubauen.