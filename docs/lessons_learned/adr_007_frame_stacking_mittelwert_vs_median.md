# ADR 007: Mittelwert statt Median beim Frame-Stacking

* **Status:** Akzeptiert (Mittelwert beibehalten, Median verworfen)
* **Datum:** 2026-12-20
* **Betroffene Bereiche:** Frame-Stacking (`[Timing] still_stack_size`) im Live-System

## Kontext

Um Sensor- und Kompressionsrauschen vor der Trefferauswertung zu reduzieren, mittelt TargetVision die letzten ruhigen Frames einer stabilen Zielscheibe (`still_stack_size`, Standard: `6`). Dabei stellte sich die Frage, ob statt des arithmetischen Mittelwerts (`np.mean`) der **Median** (`np.median`) verwendet werden sollte, um einzelne Bildausreißer oder Kompressionsartefakte robuster herauszufiltern.

Zur objektiven Bewertung wurde ein A/B-Benchmark über reale Testvideos durchgeführt (Stack-Größe `6`, zentrales 25-%-ROI für Rausch-Standardabweichung, Sobel-Gradientenstärke als Maß für Kantensteilheit sowie Rechenzeit pro Stack).

## Messergebnisse (A/B-Benchmark, `stack_size = 6`)

| Metrik | Mittelwert (`np.mean`) | Median (`np.median`) | Bewertung |
| :--- | :---: | :---: | :--- |
| **Rauschen (ROI-StdDev)** | `8,11` | `8,21` | Praktisch identisch (leichter Vorteil Mittelwert) |
| **Kantensteilheit (Sobel)** | `15,31` | `15,61` | Minimaler Unterschied, visuell irrelevant |
| **Rechenzeit pro Stack** | **`1,46 ms`** | **`24,18 ms`** | **Median ist > 16× langsamer** |

## Entscheidung

Das Frame-Stacking bleibt dauerhaft beim **arithmetischen Mittelwert (`np.mean`)**. Der Median wird **nicht** implementiert und auch nicht als optionaler Parameter in der `config.ini` angeboten.

## Begründung (ELA-Prinzip)

1. **Kein praxisrelevanter Qualitätsgewinn:** Bildrauschen und Kantensteilheit liegen bei beiden Verfahren praktisch gleichauf – der theoretische Ausreißerschutz des Medians bringt auf unseren realen Stand-Aufnahmen keinen messbaren Vorteil.
2. **Performance auf Ziel-Hardware:** Mit über 16-facher Rechenzeit belastet der Median ältere Stand-Rechner unnötig, ohne einen Gegenwert zu liefern.
3. **Schlanker Code & schlanke `config.ini`:** Kein zusätzlicher Schalter, keine Fallunterscheidung, einfach und direkt lesbar.

## Konsequenzen

* **Positiv:** Maximale Geschwindigkeit (`~1,5 ms`), minimaler Code, keine neuen Config-Parameter. Das Einmal-Benchmark-Skript kann nach Dokumentation der Messwerte aus dem Repository entfernt werden (bleibt bei Bedarf in der Git-Historie).
* **Negativ / Akzeptiert:** Einzelne extreme Impulsstörungen in einem einzelnen Ruhe-Frame würden im Mittelwert zu $1/N$ einfließen statt komplett verworfen zu werden.

## Wann neu bewerten?

Erst dann, wenn künftige Kamera- oder Grabber-Hardware **während** der stabilen Ruhephase regelmäßig starke Einzelbild-Glitches (z. B. analoge Sync-Blitzer oder Salt-and-Pepper-Ausreißer) erzeugt, die von der Bewegungserkennung nicht abgefangen werden und nachweislich zu Fehlalarmen führen.