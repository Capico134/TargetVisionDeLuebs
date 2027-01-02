# Architektur-Entscheidungen & Lessons Learned (ADRs)

Übersicht aller Architecture Decision Records (ADRs) und zentralen Erkenntnisse von **TargetVision DeLübs**.  
Leitprinzip für alle Entscheidungen ist **ELA** (*Einfach, Lesbar, Allgemein*).

## Legende
* ✅ **Umgesetzt / Aktiv** – Produktiv im Code verankert (gilt aktuell)
* 📘 **Referenz / Ist-Stand** – Lebende Architektur-Dokumentation
* 💡 **Offen / Roadmap** – Geplant oder vorbereitet, noch nicht (vollständig) umgesetzt
* 🔴 **Verworfen / Abgelehnt** – Bewusst *nicht* umgesetzt (Dokumentation, um Sackgassen nicht doppelt zu testen)

---

## Gesamtübersicht

| Nr. | Datum | Status | Titel | Kernaussage |
| :--- | :--- | :--- | :--- | :--- |
| [ADR-001](adr_001_supersampling_cache.md) | 2026-10-23 | 🔴 Verworfen | Supersampling-Cache vs. lokaler ROI | Zentraler 4×-Super-Puffer spart < 1 % Zeit (~50 ms); Bottleneck sind Bitwise-Ops, nicht `cv2.resize`. |
| [ADR-002](adr_002_dynamischer_linsen_shift.md) | 2026-11-20 | 🔴 Verworfen | Dynamischer Linsen-Shift | Inverses Mitverschieben von `lens_cx/cy` bei Bildstabilisierung ist im Praxisrauschen irrelevant und verletzt ELA. |
| [ADR-003](adr_003_lesson_learned_state_leakage.md) | 2026-11-21 | ✅ Gelöst | State Leakage & Seiden-Muster | Diagnose paralleler Bildzustände im Labor; Zielbild (*FrameResult-Pattern*) via ADR-004 & `FrameResult` umgesetzt. |
| [ADR-004](adr_004_labor_frame_context.md) | 2026-11-22 | ✅ Umgesetzt | Labor `FrameContext` | Strikte MVC-Trennung: `LaborContext` friert Frames als `FrameContext`-Pakete ein, `LaborRenderer` bleibt zustandslos. |
| [ADR-005](adr_005_optics_profile.md) | 2026-12 | ✅ Umgesetzt | Zentrales `OpticsProfile` | Unveränderliche (`frozen=True`) Single Source of Truth für alle Optik- & Linsenparameter in `HelperDeLuebs.py`. |
| [ADR-006](adr_006_farbbonus_kameragetrennt.md) | 2026-12-19 | 🔴 Verworfen | Kameragetrennter Farbbonus | Farbbonus-Parameter bleiben global in `[Erkennung]`; nur Soll-RGB bleibt pro Kamera getrennt. |
| [ADR-007](adr_007_frame_stacking_mittelwert_vs_median.md) | 2026-12-20 | ✅ Umgesetzt | Frame-Stacking: Mittelwert vs. Median | `np.mean` (~1,5 ms) bleibt Standard; `np.median` (> 16× langsamer) bringt im Benchmark keinen Qualitätsgewinn. |
| [ADR-008](adr_008_konfiguration_optik_ela_architektur.md) | 2026-12 | 📘 Referenz | Konfigurationsfluss, Optik & ELA | Ist-Stand nach `OpticsProfile`: 4 Config-Ebenen, `apply_to_live`-Fluss, Attribut-Landkarte & ELA-Leitplanken. |
| [ADR-009](adr_009_gekoppelte_kalibrierung_kamera_fusion.md) | 2026-12 | 💡 Teilweise | Gekoppelte Kalibrierung & Fusion | 3-Stufen-Roadmap für 50 m (`kamera_kopplung`): Stufe 1 (Shift-Anker) aktiv; Stufe 2 (Joint Fit) & 3 (Fusion) offen. |
| [ADR-010](adr_010_config_plausibilit_t_konfliktmatrix.md) | 2026-12-27 | 💡 Offen | Config-Plausibilität & Konfliktmatrix | Katalog kritischer `config.ini`-Kombinationen (Relais, Kopplung, ZeroDivision) inkl. minimaler Start-Checks & Guards. |
| [ADR-011](adr_011_direkte_subpixel_bildverschiebung_vs_koordinaten_rest.md) | 2026-12-28 | 🔴 Verworfen | Subpixel-Shift (`INTER_LINEAR`) vs. Rest | Ganzzahl-Shift (`INTER_NEAREST`) + Subpixel-Koordinaten-Rest bleibt; `INTER_LINEAR` weicht kleine 50m-PAL-Löcher auf. |

---

## Schnell-Einstieg nach Bedarf

* **Offene Punkte / Nächste Baustellen:** [ADR-009](adr_009_gekoppelte_kalibrierung_kamera_fusion.md) (Stufe 2/3), [ADR-010](adr_010_config_plausibilit_t_konfliktmatrix.md)
* **Wie tickt die aktuelle Architektur?** [ADR-008](adr_008_konfiguration_optik_ela_architektur.md), [ADR-004](adr_004_labor_frame_context.md), [ADR-005](adr_005_optics_profile.md)
* **„Haben wir das nicht schon mal probiert?“ (Bewusst verworfen):** [ADR-001](adr_001_supersampling_cache.md), [ADR-002](adr_002_dynamischer_linsen_shift.md), [ADR-006](adr_006_farbbonus_kameragetrennt.md), [ADR-007](adr_007_frame_stacking_mittelwert_vs_median.md), [ADR-011](adr_011_direkte_subpixel_bildverschiebung_vs_koordinaten_rest.md)