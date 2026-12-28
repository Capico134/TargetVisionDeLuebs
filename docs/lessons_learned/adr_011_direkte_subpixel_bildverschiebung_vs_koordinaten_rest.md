# ADR 011: Direkte Subpixel-Bildverschiebung (`INTER_LINEAR`) vs. Ganzzahl-Shift mit Koordinaten-Rest

* **Status:** Abgelehnt (Beibehaltung der bisherigen Methode: Ganzzahl-Shift + Subpixel-Koordinaten-Rest)
* **Datum:** 28.12.2026
* **Betroffene Module:** `DetectionDeLuebs.py`, `LaborRendererDeLuebs.py`

---

## 1. Kontext & Motivation

Bei der Verschiebungskorrektur (`align_frame_by_shots`) liefert `cv2.phaseCorrelate` in Stufe 1 (Grob-Ausrichtung) einen kontinuierlichen Float-Vektor `(exact_dx, exact_dy)`.

Im produktiven 50m-Anwendungsfall (Laufende Scheibe 50m, PAL-Kameras mit `768 × 576` Pixeln) liegt die Auflösung bei lediglich **~1,4 px/mm**. Bei einem Ringabstand von `17 mm` entspricht eine Zehntelwertung `1,7 mm` (`~2,38 px`):
* Ein vermeidbarer Rundungsfehler von `0,5 px` entspricht bereits **~0,36 mm** – also rund **21 % einer Zehntelwertung**.
* Gleichzeitig führte das harte Runden (`int(round(exact_dx))`) in einem 10m-HD-Testmatch an der `0,5 px`-Kippgrenze (`-0.51 px` → `-1 px`) zu zusätzlichen Kanten-Artefakten im Differenzbild und einer Verdopplung der Konturen.

Es wurde daher geprüft, ob eine **direkte Subpixel-Bildverschiebung** per `cv2.warpAffine(..., flags=cv2.INTER_LINEAR)` das Bild sauberer auf die Referenz legt und den nachträglichen Subpixel-Koordinaten-Rest (`last_shift_subpixel`) überflüssig macht.

---

## 2. Entscheidung

Wir **verwerfen** die direkte Subpixel-Bildverschiebung (`INTER_LINEAR`) und **behalten** die zweigeteilte Methode bei:
1. **Bildmatrix:** Verlustfreier Ganzzahl-Shift (`cv2.INTER_NEAREST`) auf Basis von `int(round(exact_dx))`.
2. **Subpixel-Präzision:** Nachträgliche Addition des Subpixel-Rests (`sub_dx, sub_dy`) auf die finale Trefferkoordinate `(cx, cy)` (sofern Stufe 2 auf der jeweiligen Achse nicht nachgeschoben hat).

---

## 3. Testergebnisse & Vergleich

### A) 10m HD-Match (~4.500 px pro Einschussloch)
Auf hochauflösenden Bildern wirkte `INTER_LINEAR` positiv und beruhigte das Differenzbild:
* **Bild #1:** Trotz `-0.50 px` Shift `0` Konturen (`0.000%` Zuwachs) statt `40` Geister-Konturen beim harten `round()`-Sprung.
* **Bild #2–#4:** Ruhigere Konturen, leicht höhere Anker-Deckung (`85.4%` / `87.9%`), Treffer #3 wieder sauber auf der realen Position (`X:700.50` statt `X:702.50`).
* **Performance:** Kein messbarer Einfluss auf die Berechnungsdauer.

### B) 50m PAL-Match (40 Frames, L+R gekoppelt, ~20–60 px pro Einschussloch)
Auf dem relevanten 50m-PAL-Testmatch drehte sich das Bild deutlich zugunsten der bisherigen Methode:

| Kennzahl (40 Frames, L + R gekoppelt) | Bisher (`round()` + Koord.-Rest) | Test (`INTER_LINEAR`) |
| :--- | :--- | :--- |
| Bestätigte Treffer gesamt | **37** | 39 (`+2`) |
| Staffelstab-Abweichung Ø / Median | **1,98 mm / 1,90 mm** | 2,12 mm / 2,27 mm |
| Stufe-2-Nachschub auf `RIGHT` (`Fein X ≠ 0`) | **3 Frames** | 13 Frames (fast immer `+1.00 px`) |

**Beobachtete Probleme mit `INTER_LINEAR` auf 50m PAL:**
1. **Phasenabhängige Unschärfe:** Ein 5,6-mm-Loch ist bei PAL nur ~8 Pixel breit. `INTER_LINEAR` wirkt wie ein zusätzlicher Weichzeichner, dessen Stärke je nach Nachkommastelle schwankt (bei `.00` null, bei `.50` maximal).
2. **Anker-Drift:** Durch das Aufweichen der Lochkanten kippte bei `RIGHT #1` die Gewinner-Methode (`Hough-Sieger` statt `CoG`), wodurch frühe Anker ~1 px nach rechts wanderten und Stufe 2 in der Folge fast permanent `+1.00 px` nachschieben musste.
3. **Rand-Abrisse / Mini-Fehlalarme:** Durch die leicht verschobenen 1-Pixel-Ränder alter Löcher entstanden kleine Geister-Fragmente (`5,5–7,5 px`) neben bestehenden Treffern (z. B. `LEFT #5`, `LEFT #12`, `RIGHT #9`).

---

## 4. Verworfene Alternativen (`INTER_CUBIC` / `INTER_LANCZOS4`)

Als mögliche Alternative zu `INTER_LINEAR` wurden schärfere Interpolations-Kernel (`cv2.INTER_CUBIC` und `cv2.INTER_LANCZOS4`) diskutiert:
* **Vorteil:** Deutlich weniger Weichzeichnung als `INTER_LINEAR`, da größere Nachbarschaften (4×4 bzw. 8×8 Pixel) ausgewertet werden.
* **Nachteil (Ausschlussgrund):** Auch kubische und Lanczos-Kernel unterliegen physikalisch der **phasenabhängigen Interpolation** (unterschiedliches Kantenverhalten bei `.00` vs. `.50` Shift). Zusätzlich erzeugen beide an harten Kontrastkanten leichtes **Überschwingen (Ringing)**, was auf winzigen 8-Pixel-PAL-Löchern neue Diff-Artefakte am Rand bestehender Masken begünstigt.
* **Fazit:** Der potenzielle Nutzen rechtfertigt die zusätzliche Komplexität und das Artefakt-Risiko auf PAL-Auflösung nicht.

---

## 5. Technische Referenz (Implementierungs-Skizze für spätere Tests)

Falls das Thema zu einem späteren Zeitpunkt (z. B. bei Umstellung der 50m-Anlage auf reine HD/4K-Kameras) erneut aufgegriffen wird, dokumentiert dieser Abschnitt die minimalinvasive Umsetzung in 3 Schritten:

### Schritt 1: `DetectionDeLuebs.py` → `_shift_image_exact`
Ganzzahlige Shifts (insbesondere für binäre Masken) bleiben verlustfrei bei `INTER_NEAREST`; echte Float-Shifts nutzen automatisch `INTER_LINEAR` (oder testweise `INTER_CUBIC` / `INTER_LANCZOS4`):

```python
interp = cv2.INTER_LINEAR if (dx % 1 != 0 or dy % 1 != 0) else cv2.INTER_NEAREST
return cv2.warpAffine(img, M, (w, h), flags=interp, borderMode=cv2.BORDER_REPLICATE)
```

### Schritt 2: `DetectionDeLuebs.py` → `align_frame_by_shots`
In Stufe 1 direkt den exakten Float-Shift anwenden und den nachträglichen Koordinaten-Rest auf `0.0` setzen:

```python
coarse_dx = exact_dx
coarse_dy = exact_dy
sub_dx, sub_dy = 0.0, 0.0
```
*Hinweis:* Format-Strings in `align_frame_by_shots` und `_export_shift_layers` von `:+d` auf `:+.2f` anpassen. Zudem sollte beim Speichern der Schuss-Metadaten (`shift_x`, `shift_y`) `round(float(applied_shift[0]), 2)` statt `int(...)` verwendet werden, damit der Subpixel-Anteil in `match.json` und bei `known_shift`-Wiederholungen erhalten bleibt.

### Schritt 3: `LaborRendererDeLuebs.py`
Die Shift-Anzeige im Overlay ebenfalls auf Float-Formatierung umstellen:

```python
txt = f"SHIFT: X {dx:+.2f} | Y {dy:+.2f}"
```

---

## 6. Konsequenzen
* Maximale Kantenschärfe auf kleinen PAL-Einschusslöchern bleibt erhalten.
* Die Subpixel-Genauigkeit für die 50m-Ringwertung wird weiterhin verlustfrei über `last_shift_subpixel` auf die finale Koordinate gerechnet.
* Das Risiko von phasenabhängigen Rand-Artefakten an alten Masken wird vermieden.