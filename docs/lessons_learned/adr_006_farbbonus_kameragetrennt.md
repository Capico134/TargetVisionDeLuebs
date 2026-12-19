# ADR 006: Keine kameragetrennte Konfiguration für den Farbbonus

* **Status:** Abgelehnt (Global in `[Erkennung]` beibehalten)
* **Datum:** 2026-12-19
* **Betroffene Dateien:** `DetectionDeLuebs.py`, `config.ini` (sowie potenziell Labor-UI & Migration)

## Kontext

Am Schießstand wurde testweise auf einer Seite ein Magenta-LED-Panel als Hintergrundbeleuchtung installiert, während die zweite Seite noch nicht umgerüstet war. Dadurch entstand kurzfristig der Bedarf, den Farbbonus (`farb_bonus_aktiv`, `farb_bonus_limit`, `farb_bonus_kurve`) pro Kamera getrennt ein- bzw. ausschalten und parametrisieren zu können.

In einem verworfenen Prototyp wurden dafür optionale Seiten-Overrides in `[Hintergrund_Links]` und `[Hintergrund_Rechts]` über ein `self.farb_bonus_cfg`-Dictionary umgesetzt, die auf die globalen Werte aus `[Erkennung]` zurückfallen.

## Entscheidung

Die kameragetrennte Konfiguration des Farbbonus wird **nicht** übernommen. Die drei Parameter bleiben **zentral und global** in `[Erkennung]`:

* `farb_bonus_aktiv`
* `farb_bonus_limit`
* `farb_bonus_kurve`

Die eigentliche Soll-Farbe (`rgb_r`, `rgb_g`, `rgb_b`) bleibt wie bisher sauber pro Seite über `[Hintergrund_Links]` und `[Hintergrund_Rechts]` getrennt.

## Begründung (ELA-Prinzip)

1. **Übergangszustand statt Dauerproblem:** Das zweite LED-Panel wird ohnehin zeitnah installiert. Ein dauerhafter Software-Umbau für einen temporären Hardware-Zwischenstand lohnt sich nicht.
2. **Realistischer Anwendungsfall:** Wer den Farbbonus produktiv nutzt, beleuchtet sinnvollerweise beide Seiten einheitlich – eine getrennte Aktivierung wird im Regelbetrieb nicht benötigt.
3. **Schlanke `config.ini`:** Zusätzliche Parameter in der `config.ini` erhöhen den Wartungs-, Migrations- und Erklärungsaufwand (Live-System, Labor-Slider, Smart-Save, Auto-Heilung) und sind nur bei einem echten, dauerhaften Mehrwert gerechtfertigt.
4. **Einfach, Lesbar, Allgemein & Kurz:** Ohne `self.farb_bonus_cfg`-Override-Logik bleiben `refresh_settings_from_config()`, `calculate_raw_diff_mask()` und `_log_color_bonus_diagnostics()` in `DetectionDeLuebs.py` direkt lesbar und frei von unnötigen Sonderfällen.

## Konsequenzen

* **Positiv:** Keine neuen Config-Parameter, keine zusätzliche Komplexität im Labor oder in `DetectionDeLuebs.py`, einheitliches Verhalten für alle Anwender.
* **Negativ / Akzeptiert:** Während einer Übergangsphase mit nur einem LED-Panel ist das Testvideo mit aktiviertem Farbbonus nur für die bereits umgerüstete Seite aussagekräftig.

## Wann neu bewerten?

Erst dann, wenn im produktiven Dauerbetrieb mit **beiden** installierten Panels (z. B. durch stark unterschiedliche Kamerasensoren oder Lichtverhältnisse auf 50 m) nachweislich ein gemeinsamer Wert für `farb_bonus_limit` und `farb_bonus_kurve` trotz getrennt kalibrierter Soll-Farben (`[Hintergrund_Links/Rechts]`) nicht mehr ausreicht.