# 🏗️ ADR 009: Gekoppelte Kamera-Kalibrierung, Shift-Anker & Treffer-Fusion

* **Status:** Entwurf / Technische Roadmap (nach v1.12.8)
* **Kontext:** TargetVision DeLübs – 50m-Betrieb mit `kamera_kopplung = yes` (Dual-Kamera / Relais-Modus)
* **Leitprinzip:** **ELA** (Einfach, Lesbar, Allgemein) – zentrale Umsetzung über `OpticsProfile`
* **Bezug:** Baut direkt auf **ADR 005** (`OpticsProfile`) und **ADR 008** (Konfigurationsfluss) auf.

---

## 1. Kontext & Diagnose aus den 50m-Echtdaten

Im gekoppelten Betrieb (`kamera_kopplung = yes`) betrachten zwei Kameras (Links und Rechts) zeitlich versetzt dieselbe Zielscheibe. Aktuell fungiert die zweite Kamera über den **Staffelstab (`_match_coupled_shot`)** als reiner Duplikat-Schutz (*Score-Lock*).

Die Auswertung eines realen 50m-Matches über `show_comparison()` (20 beidseitig erkannte Trefferpaare) zeigt folgende Ist-Werte:
* **Aktuelle Projektions-Abweichung:** $\varnothing\,2{,}67\,\text{mm}$ (Max: $5{,}64\,\text{mm}$)
* **Relative Verdrehung (R gegenüber L):** $+1{,}39^\circ$ (im Uhrzeigersinn)
* **Systematischer Nullpunkt-Versatz (R $-$ L):** $X +0{,}83\,\text{mm}$ | $Y +0{,}74\,\text{mm}$
* **Restfehler nach Abzug von Drehung & Versatz:** $\varnothing\,2{,}04\,\text{mm}$ (Max: $5{,}41\,\text{mm}$)

**Ursachen-Analyse:**
1. **Schrägperspektive (Trapez):** Der hohe Restfehler von $2{,}04\,\text{mm}$ zeigt, dass eine oder beide Kameras nicht exakt rechtwinklig zur Scheibe stehen. Das aktuelle radiale Linsenmodell ($r^2$, $r^4$) kann eine Trapezverzerrung nur notdürftig über einen extrem verschobenen Linsenmittelpunkt kaschieren (z. B. `lens_offset_y_rechts = 67`), was die Geometrie an den gegenüberliegenden Rändern verzieht.
2. **Halbierte Shift-Anker:** `align_frame_by_shots()` nutzt aktuell nur Treffer, die auf der jeweiligen Seite *zuerst* erkannt wurden. Per Staffelstab gesehene Löcher der Gegenseite werden zwar maskiert, aber für die Verschiebungskorrektur verschenkt.
3. **Keine Treffer-Fusion möglich:** Solange der geometrische Versatz zwischen L und R bei $2\text{--}5\,\text{mm}$ liegt, darf die zweite Kamera schwache Einzeltreffer (z. B. 5-px-Fragmente) nicht korrigieren, da sonst systematische Fehler statt Präzision entstehen.

---

## 2. Grundsatzentscheidung: Hardware vor Software

Bevor zusätzliche mathematische Freiheitsgrade (Rotation, Perspektive) in die Software aufgenommen werden, gilt das **Hardware-First-Prinzip**:
* **Brennweite im Tele-Bereich halten ($8\text{--}12\,\text{mm}$):** Vario-Objektive ($2{,}8\text{--}12\,\text{mm}$) arbeiten am langen Ende am verzeichnungsärmsten und mit der flachsten Perspektive.
* **Frontal & im Wasser ausrichten:** Beide Kameras möglichst rechtwinklig zur Scheibe und ohne Verdrehung montieren; Fokus im Großbild auf die Ringlinien nachziehen.
* **Nachweis über `show_comparison()`:** Ein neues Test-Match nach dem Umbau liefert sofort objektive Vergleichszahlen für Verdrehung, Nullpunkt-Versatz und Restfehler.

---

## 3. Drei-Stufen-Roadmap (Software)

### Stufe 1: Doppelte Anker für die Verschiebungskorrektur (Sofort-Gewinn, optikunabhängig)
* **Problem:** Bei 16 Löchern auf der Scheibe ankert jede Kamera aktuell nur auf ~8 eigenen Löchern.
* **Lösung:** `_match_coupled_shot()` speichert bereits `best_shot['synced_pos'] = (cx, cy)` – also die *tatsächlich auf dieser Kamera gesehenen Pixel* des Gegenseiten-Treffers.
* **Umsetzung in `DetectionDeLuebs.py`:** `align_frame_by_shots()` sammelt neben `get_shots_for_side(side)` auch alle Gegenseiten-Treffer, die ein `synced_pos` für diese Seite besitzen.
* **Vorteil:** Sofort doppelt so viele Anker pro Frame – **ohne** Projektionsfehler, da jede Kamera ihre eigenen gemessenen Sensor-Pixel als Referenz nutzt.

---

### Stufe 2: Gekoppelter Optik-Feinabgleich (Joint Fit auf Basis von Match-ZIPs)

Falls nach der mechanischen Ausrichtung weiterhin eine messbare Abweichung ($\varnothing > 1{,}0\,\text{mm}$) oder eine Rest-Rotation ($> 0{,}5^\circ$) verbleibt, wird der Kalibrator im Labor um einen **gekoppelten Feinabgleich** erweitert.

#### 2.1 Erweiterung von `OpticsProfile` (ELA / Seidenmuster)
Dank v1.12.8 genügt für eine echte Rotationskorrektur eine einzige Erweiterung in `HelperDeLuebs.py`:
* Neues optionales Feld `rotation_deg: float = 0.0` in `OpticsProfile` (Standard `0.0` = 100 % abwärtskompatibel).
* In `undistort_mm()` wird der entzerrte Vektor um $+\theta$ gedreht, in `distort_px()` um $-\theta$ zurückgedreht:
  $$x' = x \cos\theta - y \sin\theta, \qquad y' = x \sin\theta + y \cos\theta$$
* Live-System, Labor, Highscore-Ansicht und WM-Shot-Export profitieren automatisch ohne weitere Modul-Änderungen.

#### 2.2 Prinzip des gekoppelten Optimierers (Joint Fit)
Ein naiver Optimierer, der nur den Abstand zwischen Kamera L und R minimiert, birgt die **Drift-Falle**: Beide Kameras könnten sich perfekt einig sein, aber gemeinsam von der realen Zielscheibe abweichen.

Daher kombiniert die Kostenfunktion $J$ zwei gewichtete Fehlerterme:
$$J = \underbrace{\sum_{i} E_{\text{Ring}, L}(i) + \sum_{j} E_{\text{Ring}, R}(j)}_{\text{Absoluter Maßstabs-Anker (Zielscheibe)}} + \lambda \cdot \underbrace{\sum_{k} \left\| P_{L\to\text{mm}}(k) - P_{R\to\text{mm}}(k) \right\|^2}_{\text{Relativer Abgleich (Match-ZIP-Trefferpaare)}}$$

* **Input:** Die geklickten Ring-Kalibrierpunkte beider Seiten + die automatisch extrahierten Staffelstab-Trefferpaare (`pos` $\leftrightarrow$ `synced_pos`) aus einem oder mehreren Match-ZIPs.
* **Wirkung:** Die Ringe halten den absoluten Maßstab (mm) fest; die Trefferpaare brechen Mehrdeutigkeiten auf und ziehen beide Kameras im gesamten Sichtfeld deckungsgleich übereinander.
* **Workflow im Labor:** Einmaliger Durchlauf auf Basis eines guten 50m-Match-ZIPs $\rightarrow$ optimierte Werte landen per *Smart-Save* in der `config.ini`.

---

### Stufe 3: Confidence-gewichtete Treffer-Fusion (Erst ab Restfehler $< 0{,}5\,\text{mm}$)

Sobald beide Kameras geometrisch sauber deckungsgleich sind, kann der Staffelstab vom reinen *Score-Lock* zur echten **Zwei-Kamera-Fusion** aufgewertet werden:
* **Auslöser:** Kamera A erkennt einen Treffer nur schwach (z. B. `cv_score < 100` oder kleine Fläche), Kamera B sieht dasselbe Loch wenige Sekunden später knackscharf (`cv_score > 140`).
* **Mechanismus:** Statt den schwachen Erstwert blind einzufrieren, wird die finale Position in Millimetern gewichtet nach Konfidenz (CV-Score / Flächen-Ratio) gemittelt oder bei eindeutigem Qualitätsunterschied durch die bessere Messung verfeinert.
* **Voraussetzung:** Strikt erst freischalten, wenn `show_comparison()` über mindestens ein vollständiges Match einen Restfehler von $< 0{,}5\,\text{mm}$ bestätigt.

---

## 4. Entscheidungs-Matrix nach dem Hardware-Check

| Befund in `show_comparison()` nach Umbau | Nächster sinnvoller Schritt |
| :--- | :--- |
| **Drehung $< 0{,}5^\circ$ & Restfehler $< 0{,}8\,\text{mm}$** | Kein Optik-Umbau nötig! Direkt **Stufe 1** (doppelte Shift-Anker) umsetzen und bei Bedarf **Stufe 3** testen. |
| **Drehung $> 0{,}8^\circ$, aber Restfehler $< 0{,}8\,\text{mm}$** | Reiner Rotationsfehler $\rightarrow$ `rotation_deg` in `OpticsProfile` ergänzen (kleiner Ein-Datei-Umbau). |
| **Restfehler weiterhin $> 1{,}2\,\text{mm}$** | **Stufe 2** (gekoppelter Joint Fit über Match-ZIPs + ggf. Homographie/Trapez-Prüfung) im Labor umsetzen. |