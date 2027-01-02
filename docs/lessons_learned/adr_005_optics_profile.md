# 🏗️ Refactoring-Plan: Zentrales `OpticsProfile` (ELA-Architektur)

**Ziel:** Alle optischen und geometrischen Kamera-Parameter (`px_pro_mm`, `linsen_verzerrung`, `r4`, `limit`, `lens_cx`, `lens_cy`, `kaliber_mm`) an einer einzigen Stelle bündeln, statt sie in 6 verschiedenen Modulen einzeln aus der `config.ini` auszulesen, lokal zu cachen und als 8–10 Einzelparameter durch Funktionsaufrufe zu schleifen.

**Status:** ✅ Umgesetzt

**Leitprinzip (ELA):**
* **Einfach:** Ein einziges Datenpaket (`OpticsProfile`) statt verstreuter Dictionaries (`lens_cache`, `cam_settings`, lokale Variablen).
* **Lesbar:** Methodenaufrufe wie `undistort_point_mm(x, y, optics)` statt langer Parameterketten.
* **Allgemein:** Funktioniert im Live-System, im Labor, im Kalibrator und in der Highscore-Ansicht identisch – unabhängig davon, ob gerade ein `StateManager` existiert oder nur ein ZIP-Paket gelesen wird.

---

## 1. Ist-Zustand & Problemstellung

Aktuell existiert die Optik-Logik (Config-Auslesen + Caching + Weiterreichen) redundant in folgenden Modulen:

1. **`DetectionDeLuebs.py`**: Baut `self.lens_cache[side]` als Dictionary in `refresh_settings_from_config()` und patcht `lens_cx`/`lens_cy` in `set_reference_image()`.
2. **`StateManagerDeLuebs.py`**: Liest in `calculate_score()` jedes Mal aufs Neue `px_x`, `px_y`, `korrektur`, `korr_r4`, `config_limit` aus der Config und holt `lens_cx`/`lens_cy` über `_get_lens_center()`.
3. **`TargetVisionRenderer.py`**: Baut ein eigenes `self.cam_settings[side]` Dictionary in `refresh_settings()` und aktualisiert `lens_cx`/`lens_cy` in `update_gui()`.
4. **`LaborContextDeLuebs.py`**: Kopiert 8 einzelne Felder (`px_x`, `px_y`, `korrektur`, `korr_r4`, `lens_cx`, `lens_cy`, `r_limit_mm`, `kaliber_mm`) aus `detector.lens_cache` in `FrameContext`.
5. **`LaborRendererDeLuebs.py`**: Liest die 8 Felder in `update_image_display()` aus `ctx` – und in `draw_crosshair()` erneut einzeln aus `d_config`.
6. **`KalibrierungDeLuebs.py`**: Rechnet mit eigenen temporären UI-Variablen (`var_px_x`, `var_korr`, …) in `recalculate()` und `cost_function()`.
7. **`HighscoreViewDeLuebs.py`**: Liest alle Optik-Parameter im `export_to_wmshot()` erneut manuell aus der ZIP-`config.ini`.

**Folge:** Jede Änderung an der Optik (z. B. ein neuer Parameter oder die Umstellung auf reale Bildgrößen) erfordert Eingriffe an 6–7 Stellen gleichzeitig.

---

## 2. Ziel-Architektur: `OpticsProfile` in `HelperDeLuebs.py`

Analog zum bewährten **Seiden-Muster (`FrameContext`)** im Labor wird eine unveränderliche (`frozen=True`) Datenklasse `OpticsProfile` eingeführt.

### Entwurf der Datenklasse

```python
from dataclasses import dataclass, replace
from typing import Optional, Tuple

@dataclass(frozen=True)
class OpticsProfile:
    """
    Single Source of Truth für alle optischen Parameter einer Kamera-Seite.
    Unveränderlich (frozen=True), damit keine unbeabsichtigten Seiteneffekte entstehen.
    """
    px_x: float = 5.0
    px_y: float = 5.0
    korr: float = 0.0
    korr_r4: float = 0.0
    lens_cx: float = 640.0
    lens_cy: float = 360.0
    r_limit_mm: float = 25.0
    kaliber_mm: float = 4.5
    frame_shape: Optional[Tuple[int, int]] = None

    @classmethod
    def from_config(cls, config, side: str, targets: dict = None, frame_shape=None, use_official_caliber: bool = False):
        """
        Zentrale Factory-Methode: Erzeugt ein komplettes OpticsProfile aus Config, Targets und optionaler Bildgröße.
        Nutzt ausschließlich AuditedConfigParser-konforme .get*()-Aufrufe (0 Bypasses im architektur_scanner).
        """
        seite_str = "links" if side == 'left' else "rechts"

        px_x = config.getfloat('Kameras', f'px_pro_mm_x_{seite_str}', fallback=5.0)
        px_y = config.getfloat('Kameras', f'px_pro_mm_y_{seite_str}', fallback=5.0)
        korr = config.getfloat('Kameras', f'linsen_verzerrung_{seite_str}', fallback=0.0)
        korr_r4 = config.getfloat('Kameras', f'linsen_verzerrung_{seite_str}_r4', fallback=0.0)
        cfg_lim = config.getfloat('Kameras', f'linsen_verzerrung_limit_{seite_str}', fallback=0.0)

        aktive_scheibe = config.get('Zielscheibe', 'aktive_scheibe', fallback='Luftpistole_10m')
        r_limit_mm = Helfer.get_r_limit(targets, aktive_scheibe, config_limit_mm=cfg_lim)
        lens_cx, lens_cy = Helfer.get_optical_center_from_frame(config, side, frame_shape)

        ringwertung_aktiv = config.getboolean('Zielscheibe', 'ringwertung_aktiv', fallback=False)
        if use_official_caliber and ringwertung_aktiv and targets and aktive_scheibe in targets:
            kaliber_mm = float(targets[aktive_scheibe].get('kaliber_mm', 4.5))
        else:
            kaliber_mm = config.getfloat('Erkennung', 'caliber_durchmesser', fallback=4.5)

        safe_shape = (int(frame_shape[0]), int(frame_shape[1])) if (frame_shape is not None and len(frame_shape) >= 2) else None

        return cls(
            px_x=px_x,
            px_y=px_y,
            korr=korr,
            korr_r4=korr_r4,
            lens_cx=lens_cx,
            lens_cy=lens_cy,
            r_limit_mm=r_limit_mm,
            kaliber_mm=kaliber_mm,
            frame_shape=safe_shape
        )

    def with_frame_shape(self, config, side: str, frame_shape):
        """Erzeugt eine aktualisierte Kopie mit neuem Linsenmittelpunkt, falls sich die Bildgröße ändert."""
        if frame_shape is None or len(frame_shape) < 2:
            return self
        new_shape = (int(frame_shape[0]), int(frame_shape[1]))
        if new_shape == self.frame_shape:
            return self
        new_cx, new_cy = Helfer.get_optical_center_from_frame(config, side, new_shape)
        return replace(self, lens_cx=new_cx, lens_cy=new_cy, frame_shape=new_shape)
```

---

## 3. Schrittweiser Migrationsplan (Modul für Modul)

Die Umstellung kann **inkrementell** erfolgen, sodass das Programm nach jedem einzelnen Schritt voll lauffähig bleibt und die Test-Suite nach jedem Schritt grün ist.

### Schritt 1: `HelperDeLuebs.py` (Basis schaffen, 100 % abwärtskompatibel)
* `OpticsProfile` als `@dataclass(frozen=True)` oben in `HelperDeLuebs.py` ergänzen.
* Bestehende Signaturen von `Helfer.undistort_point_mm(...)` und `Helfer.draw_smart_ellipse(...)` zunächst **beibehalten**, optional zusätzlich `optics: OpticsProfile = None` akzeptieren (oder kleine Wrapper wie `Helfer.undistort_point_with_optics(x, y, optics)` anbieten).
* Vorteil: Kein Big-Bang-Umbau nötig.

### Schritt 2: `DetectionDeLuebs.py`
* `self.lens_cache[side]` speichert künftig direkt ein `OpticsProfile`-Objekt statt eines Dictionaries:
  * In `refresh_settings_from_config()`:
    ```python
    self.optics = {
        'left': OpticsProfile.from_config(self.config, 'left', targets, ref_shape_l),
        'right': OpticsProfile.from_config(self.config, 'right', targets, ref_shape_r),
    }
    ```
  * In `set_reference_image(frame, side)`:
    ```python
    self.optics[side] = self.optics[side].with_frame_shape(self.config, side, frame.shape[:2])
    ```
* `get_local_caliber_radius()` greift sauber auf `opt.lens_cx`, `opt.px_x`, `opt.korr`, `opt.r_limit_mm` zu.

### Schritt 3: `StateManagerDeLuebs.py`
* `StateManager` hält `self.frame_shapes = {'left': None, 'right': None}` weiterhin als Laufzeit-Zustand.
* `calculate_score(side, cx, cy)` baut (oder cacht) ein `OpticsProfile.from_config(self.config, side, targets, self.frame_shapes.get(side), use_official_caliber=True)` und übergibt es an `Helfer.undistort_point_mm`.
* Die separate Hilfsmethode `_get_lens_center()` kann entfallen.

### Schritt 4: `LaborContextDeLuebs.py` & `LaborRendererDeLuebs.py`
* In `FrameContext` werden die 8 einzelnen Optik-Felder (`px_x`, `px_y`, `korrektur`, `korr_r4`, `lens_cx`, `lens_cy`, `r_limit_mm`, `kaliber_mm`) durch **ein einziges Feld** ersetzt:
  ```python
  optics: OpticsProfile = field(default_factory=OpticsProfile)
  ```
* `LaborRenderer.update_image_display()` und `LaborRenderer.draw_crosshair()` nutzen beide einfach `ctx.optics` – damit verschwinden die doppelten Config-Abfragen in `draw_crosshair()` komplett.

### Schritt 5: `TargetVisionRenderer.py`
* `self.cam_settings[side]` wird durch `self.optics[side]` (`OpticsProfile`) ersetzt.
* In `update_gui()` reicht ein Einzeiler bei Bildgrößenwechsel:
  ```python
  self.optics[side] = self.optics[side].with_frame_shape(self.tracker.config, side, active_frame.shape[:2])
  ```

### Schritt 6: `HighscoreViewDeLuebs.py`
* In `export_to_wmshot()` werden die kompletten Optik-Abfragen pro Seite durch zwei Zeilen ersetzt:
  ```python
  optics_l = OpticsProfile.from_config(config, 'left', targets, get_zip_frame_shape('left'))
  optics_r = OpticsProfile.from_config(config, 'right', targets, get_zip_frame_shape('right'))
  ```

### Schritt 7: `KalibrierungDeLuebs.py` (Sonderfall)
* In der Optimierungsschleife `do_auto_fit()` → `cost_function(p)` werden pro Durchlauf tausende Kandidaten getestet. Dort bleiben die flachen Float-Parameter (`p_x, p_y, k2, k4, ox, oy`) aus Performance-Gründen unverändert – nur `Helfer.get_base_resolution()` und `Helfer.get_optical_center()` werden wie bisher genutzt.
* In `recalculate()` kann optional ein temporäres `OpticsProfile(...)` aus den aktuellen UI-Werten gebaut werden.

---

## 4. Qualitätssicherung & Abnahme-Checkliste

Nach Abschluss des Refactorings (oder nach jedem einzelnen Schritt) müssen folgende Prüfungen grün sein:

1. **`python run_tests.py`**: Alle Golden-Master-Testcases (inkl. 10m- und 50m-Matches) liefern exakt identische Trefferpositionen und Ringwerte.
2. **`python architektur_scanner.py`**:
   * `🚨 Gefundene Bypasses: 0`
   * Deutlicher Rückgang der direkten Config-Aufrufe in `HighscoreViewDeLuebs.py`, `LaborRendererDeLuebs.py`, `TargetVisionRenderer.py` und `StateManagerDeLuebs.py`.
3. **Manueller Gegencheck:**
   * Live-System mit USB-Kamera (inkl. `[Crop_Links]`) → Ringe, Linsen-Mitte und Ringwertung identisch.
   * Live-System / Labor mit 50m-MP4 (`|84,46,8,8`) → Linsen-Mitte exakt im Bildzentrum, Fadenkreuz im Labor fehlerfrei.
   * WM-Shot-Export aus `HighscoreViewDeLuebs.py` → Teiler und X/Y-mm stimmen mit der Live-Ringwertung überein.