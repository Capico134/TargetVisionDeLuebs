import tkinter as tk
from tkinter import ttk

# =========================================================================
# DATENBANK: HIER WOHNEN ALLE TEXTE (Getrennt von der GUI-Logik!)
# =========================================================================

ERSTE_SCHRITTE_TEXT = """Willkommen bei TargetVision DeLübs! 🎯

Dieses System erkennt Schüsse auf eine Zielscheibe vollautomatisch. Damit du direkt loslegen kannst, führt dich diese Anleitung durch die wichtigsten Schritte.

1. Wo finde ich die Einstellungen?
Im Hauptfenster (Live-System) findest du oben rechts den Button "Labor & Einstellungen". Im Labor-Fenster liegen die wichtigsten Live-Regler direkt in der rechten Seitenleiste. Für alle tiefgreifenden System-Parameter klickst du oben auf "Erweiterte Einstellungen" (oder über "⚙️ Werkzeuge → ⚙️ Erweiterte Einstellungen").

2. Kameras einrichten (Quelle, Filter & Crop)
Als Erstes müssen die Kameras das richtige Bild liefern:
- Kamera-Quelle: Unter "Kameras" trägst du bei "cam_left_index" (bzw. "cam_right_index") deine Quelle ein. Unterstützt werden USB-Kameras (0, 1, 2...), lokale MP4-Testvideos, Netzwerk-Streams (RTSP & HTTP-MJPEG) sowie fremde Kamera-Programme via "WIN32:Fenstername" (auch verdeckt im Hintergrund!) oder "WINDOW:Fenstername" (sichtbar auf dem Monitor).
- Optionale Quellen-Zusätze: Direkt am Ende der Quelle lassen sich in beliebiger Reihenfolge Zusatz-Filter anhängen – etwa "@1440,1080" (Seitenverhältnis entzerren), "|84,46,16,16" (Fensterrahmen/Balken wegschneiden) und bei WINDOW/WIN32 zusätzlich ">1920,50" (Fenster beim Start automatisch auf einen Zweitmonitor/HDMI-Dummy verschieben). Ein Neustart ist danach erforderlich.
- Bildausschnitt (Crop): Unter "Crop_Links" bzw. "Crop_Rechts" schneidest du das Bild so zu, dass nur die Zielscheibe und die leere Wand dahinter zu sehen sind. Kabel, Tische oder Personen im Bild verwirren die Erkennung.
- Hintergrundfarbe: Unter "Hintergrund_Links" bzw. "Hintergrund_Rechts" kannst du den RGB-Farbton der leeren Wand hinter deiner Zielscheibe eintragen. So erkennt das System zuverlässig, wann keine Scheibe davorhängt (Pausen-Erkennung) und trennt bei aktivem 'farb_bonus_aktiv' echte Löcher noch sauberer von Schatten oder Papierrändern.

3. Starre Scheibe vs. Laufende Scheibe
Damit das System weiß, WANN es auswerten soll, gibt es unter "Erkennung" den wichtigen Parameter "ausloeser_durch_erschuetterung":
- Häkchen aus (no): Für starre Ziele, Webcams oder Lasertraining. Das System scannt dauerhaft.
- Häkchen an (yes): Für Seilzuganlagen / Laufende Scheiben. Das System ruht, bis sich die Scheibe bewegt, und wertet erst aus, wenn sie wieder absolut stillsteht. Das spart massiv PC-Leistung!

4. Das Referenzbild & der Reset-Button (Wichtigster Schritt!)
Die gesamte Treffererkennung basiert auf einem einfachen Prinzip: Das System vergleicht jedes neue Bild mit einem gespeicherten "Referenzbild" der unbeschossenen Zielscheibe. Stimmt das Referenzbild nicht, kann die Erkennung nicht sauber arbeiten!

- Wann wird automatisch eine Referenz gesetzt?
  Sobald die Kamera ein ruhiges, kontrastreiches Bild sieht und die konfigurierte Hintergrundwand verdeckt ist, setzt TargetVision automatisch das erste passende Bild als Referenz.
  ⚠️ Typische Falle bei der Ersteinrichtung: Ist die Hintergrundfarbe ([Hintergrund_Links/Rechts]) noch nicht auf deine Wand eingestellt, nimmt das System beim Start einfach das allererste Kamerabild als Referenz – selbst wenn gerade noch keine Scheibe davorhängt oder du noch vor der Kamera hantierst.

- Der "Reset"-Button (unten rechts je Kamera):
  Nutze diesen Button immer dann, wenn eine frische Scheibe hängt oder das Referenzbild nicht passt! Ein Klick auf "Reset" löscht alte Treffer, speichert das aktuelle Kamerabild sofort als neues Referenzbild und blendet es für 6 Sekunden inkl. grüner Orientierungskreise ein. So siehst du sofort, ob die Referenz sauber sitzt.

- Automatische Nullpunkt-Suche:
  Bei aktiver Ringwertung sucht das System beim Setzen der Referenz selbstständig das Zentrum ("Nullpunkt") – bei 10m-Scheiben über den weißen Punkt im schwarzen Spiegel, bei 50m- oder hellen Scheiben per Ring-Korrelation.

- Der ideale Weg zur Ersteinrichtung:
  1) Frische Scheibe aufhängen und auf "Reset" klicken (Referenzbild prüfen).
  2) Ein bis zwei Probeschüsse abgeben.
  3) Oben rechts "Labor & Einstellungen" öffnen – dein aktuelles Referenzbild und die Schüsse werden automatisch ins Labor übergeben. Dort kannst du in Ruhe Scheibe, Kalibrierung und Erkennungs-Regler feinjustieren.

5. Treffergröße einstellen (Das Augenmaß für Einsteiger)
Wenn die Zehntel-Ringwertung ausgeschaltet ist, markiert das System Treffer einfach mit einem farbigen Kreis. Damit dieser exakt so groß ist wie das echte Loch, reicht einfaches Augenmaß:
- Schieße ein Loch in die Scheibe und klicke im Live-System auf "Labor & Einstellungen".
- Passe in der rechten Seitenleiste "Pixel pro mm (X)" und "(Y)" so an, dass der Trefferkreis das echte Loch gut abdeckt.
- Die optischen Feinparameter ("Linsen-Verzerr.", "Linsen-r4", "Linsen-Offset", "Optisches Limit") kannst du als Einsteiger komplett ignorieren (einfach auf 0.0 lassen).
- Klicke abschließend oben auf "✅ Einstellungen speichern".

6. Volle Ringwertung & Optische Kalibrierung (Für Profis)
Für echte Wettkampf-Präzision mit Zehntelwertung (z. B. 10.9) rechnet das System die Linsenkrümmung (Fischaugen-Effekt) exakt heraus:
- Aktiviere in den Erweiterten Einstellungen unter "Zielscheibe" die Option "ringwertung_aktiv = yes" und wähle deine Scheibe unter "aktive_scheibe".
- Öffne im Labor oben "⚙️ Werkzeuge → 📏 Kalibrierungs-Assistent".
- Klicke die geforderten 20 Ring-Punkte an (oder lade eine gespeicherte 20-Punkte-JSON). Bei aktiver Kamera-Kopplung (L ↔ R) steht dir zusätzlich der gekoppelte Feinabgleich über reale Trefferpaare zur Verfügung.
- Das System berechnet vollautomatisch Linsenzentrum, Skalierung (X/Y) und Verzerrung (r²/r⁴). Klicke danach in der Werkbank auf "✅ Schließen & Übernehmen".

💡 PRO-TIPP: Zentrum feinjustieren (Jederzeit per Tastatur!)
Die Feinjustierung des Nullpunkts ist im Live-System jederzeit aktiv – ganz ohne Zeitdruck:
- W, A, S, D: Verschiebt das Zentrum von Kamera Links in feinen 0,2-Pixel-Schritten.
- Pfeiltasten: Verschiebt das Zentrum von Kamera Rechts in feinen 0,2-Pixel-Schritten.
Sobald du eine Taste drückst (oder nach einem Reset), blendet das System für 6 Sekunden automatisch das gespeicherte Referenzbild samt grüner Orientierungskreise ein. So kannst du das Zentrum entspannt und exakt ausrichten – selbst wenn die Scheibe gerade wegfährt – und siehst gleichzeitig, ob das Referenzbild sauber sitzt. Die Ringwertung aller bisherigen Schüsse wird sofort live neu berechnet.
Für ein grobes Neusetzen per Mausklick nutze weiterhin den Button "Zentrum". In der Einzel-Ansicht ist zum Schutz vor versehentlichem Verstellen immer nur die gerade sichtbare Kamera per Tastatur steuerbar.

7. Schüsse werden nicht richtig erkannt?
Öffne im Live-System "Labor & Einstellungen". Die Kamera pausiert und du kannst in der rechten Seitenleiste live mit den Reglern testen (z. B. "hit_tolerance" verringern, um empfindlicher zu werden). Mit "✅ Einstellungen speichern" übernimmt das Live-System die neuen Werte sofort.

💡 Weitere praktische Buttons im Live-System (unten rechts je Kamera):
- "Edit": Korrigiert im Notfall einen fehlenden oder falsch erkannten Treffer manuell.
- "Einzel" / "Split" (bei 2 Kameras): Schaltet zwischen der Doppelansicht und der Großansicht der gerade aktiven Kamera um (unten rechts zeigt ein blinkendes blaues 'L' bzw. rotes 'R', welche Seite aktiv ist).
"""

# Dieses Dictionary wird vom Labor (LaborUIDeLuebs.py) direkt für alle Tooltips importiert.
# WICHTIG: Die Keys müssen exakt den Namen in der config.ini entsprechen!
PARAMETER_LEXIKON = {
    # --- [Zielscheibe] ---
    "aktive_scheibe": "Name der verwendeten Zielscheibe. Muss exakt einem Eintrag in der 'zielscheiben.json' entsprechen (z. B. Luftpistole_10m, Laufende_Scheibe_50m). Bestimmt alle Ring-Durchmesser, das offizielle Wettkampf-Kaliber und das automatische optische Limit.",
    "ringwertung_aktiv": "Schaltet die offizielle Ringwertung (inkl. Zehntelwertung bis 10.9) sowie die automatische Nullpunkt-Suche ein (yes) oder aus (no).",
    "ringwertung_nachkommastellen": "Anzahl der Nachkommastellen für die Ring-Anzeige und Auswertung (Standard: 1 für Zehntelwertung wie 10.4; 0 für ganze Ringe).",
    "kamera_kopplung": "Koppelt Kamera Links und Rechts auf dieselbe Zielscheibe (yes/no). Erkennt eine Kamera einen neuen Treffer, wird er per 'Staffelstab' in mm auf die Gegenseite projiziert und dort nur maskiert (Score-Lock), sodass kein Schuss doppelt gezählt wird. Aktiviert zudem die gekoppelte L↔R-Kalibrierung und Diagnose im Labor.",
    "kamera_kopplung_toleranz": "Fang-Radius für den Staffelstab bei aktiver Kamera-Kopplung (Faktor bezogen auf den Kaliber-Radius, z. B. 1.0 bis 2.5). Innerhalb dieses Suchfensters um die projizierte Position wird ein Loch auf der Gegenseite als derselbe Treffer erkannt und maskiert.",
    "kamera_kopplung_rotation": "Relativer Rollwinkel-Ausgleich (in Grad) zwischen Kamera Rechts und Kamera Links bei aktiver Kamera-Kopplung (Standard: 0.0). Gleicht mechanische Verdrehungen der rechten Kamera sauber an der mm-Grenze aus, ohne die Linsenverzerrung (r²/r⁴) zu verbiegen. Den exakten Wert liefert im Labor '⚙️ Werkzeuge → 📊 Abweichungen vergleichen'.",

    # --- [Kameras] ---
    "nutze_kamera_links": "Aktiviert (yes) oder deaktiviert (no) die linke Kamera im Live-System.",
    "nutze_kamera_rechts": "Aktiviert (yes) oder deaktiviert (no) die rechte Kamera im Live-System.",
    "cam_left_index": (
        "Bildquelle für die linke Kamera (analog 'cam_right_index' für rechts). Unterstützt 5 Quell-Typen:\n"
        "• USB-Kamera (Zahl): z. B. 0, 1, 2 (oder OBS Virtual Camera).\n"
        "• Videodatei (Pfad): z. B. C:\\Videos\\test.mp4 (Endlosschleife für Tests, Leertaste = Pause; Anführungszeichen werden automatisch bereinigt).\n"
        "• Netzwerk-Stream (URL): rtsp://... oder http://... (inkl. nativem HTTP-MJPEG-Reader mit Auto-Reconnect für Raspberry Pi / Flask / ustreamer).\n"
        "• WINDOW:Fenstertitel (MSS Screen-Capture): Greift ein sichtbares Fenster direkt vom Monitor ab (darf nicht verdeckt oder minimiert sein!).\n"
        "• WIN32:Fenstertitel (PrintWindow / DWM): Liest das Fenster direkt aus Windows aus – darf komplett hinter TargetVision verdeckt liegen (nur nicht minimieren!).\n\n"
        "🔧 Optionale Zusatz-Filter am Ende der Quelle (Schreib-Reihenfolge beliebig!):\n"
        "1) >X,Y  [NUR WINDOW & WIN32]: Verschiebt das Zielfenster beim Start einmalig an Bildschirmposition X,Y (z. B. >1920,50 auf einen Zweitmonitor/HDMI-Dummy). Bei USB/Video/Stream wirkungslos.\n"
        "2) @Breite,Höhe  [ALLE Quellen]: Entzerrt/skaliert das volle Bild ZUERST auf diese Zielgröße (beide Werte > 10, z. B. @1440,1080 gegen verzerrte 4:3-auf-16:9-Videoserver).\n"
        "3) |top,bottom,left,right  [ALLE Quellen]: Schneidet DANACH (auf dem ggf. bereits entzerrten Bild) Ränder/Fensterrahmen in Pixeln weg (z. B. |84,46,16,16).\n\n"
        "Beispiel: WINDOW:Video Server E@1440,1080|84,46,16,16>1920,50\n"
        "Hinweis: '|...' entfernt fremde Rahmen und bildet die neue Basis-Auflösung; der spätere Zielscheiben-Zuschnitt erfolgt über [Crop_Links/Rechts]."
    ),
    "cam_right_index": "Bildquelle für die rechte Kamera. Unterstützt exakt dieselben Quell-Typen und optionalen Zusatz-Filter ('>X,Y', '@Breite,Höhe', '|top,bottom,left,right' in beliebiger Schreib-Reihenfolge) wie 'cam_left_index'.",
    "cam_width_links": "Gewünschte horizontale Auflösung (Breite in Pixeln) für Kamera Links bei USB-Kameras (z. B. 1280 oder 1920). Dient zudem als Fallback-Breite, falls noch kein Frame vorliegt.",
    "cam_height_links": "Gewünschte vertikale Auflösung (Höhe in Pixeln) für Kamera Links bei USB-Kameras (z. B. 720 oder 1080).",
    "cam_width_rechts": "Gewünschte horizontale Auflösung (Breite in Pixeln) für Kamera Rechts bei USB-Kameras (z. B. 1280 oder 1920).",
    "cam_height_rechts": "Gewünschte vertikale Auflösung (Höhe in Pixeln) für Kamera Rechts bei USB-Kameras (z. B. 720 oder 1080).",
    "px_pro_mm": "Kamera-Skalierung: Definiert, wie viele Pixel im Kamerabild genau einem Millimeter auf der echten Zielscheibe entsprechen. Wird beim Kalibrieren ermittelt.",
    "belichtung_links": "Manuelle Kamera-Belichtung für links. Erlaubte Werte: 'Standard' (unverändert), 'Auto' oder manuelle Stufen (-1 bis -10; kleinere Werte = dunkler/kürzere Belichtungszeit gegen Bewegungsunschärfe). Wird bei Streams, Videos und Fensterabgriff ignoriert.",
    "belichtung_rechts": "Manuelle Kamera-Belichtung für rechts. Erlaubte Werte: 'Standard', 'Auto' oder manuelle Stufen (-1 bis -10). Wird bei Streams, Videos und Fensterabgriff ignoriert.",
    "lens_offset_x": "Horizontale Verschiebung des optischen Linsenzentrums (in Pixeln) relativ zur Bildmitte. Da Kamerasensoren oft minimal außermittig sitzen, liegt der Punkt geringster Verzerrung selten exakt in der Mitte. Wird vom Kalibrierungs-Assistenten automatisch ermittelt.",
    "lens_offset_y": "Vertikale Verschiebung des optischen Linsenzentrums (in Pixeln) relativ zur Bildmitte. Bildet zusammen mit 'lens_offset_x' den wahren optischen Ursprung für die radiale Entzerrung.",
    "linsen_verzerrung": "Quadratischer Haupt-Koeffizient (r²) der radialen Linsenverzerrung (Tonnen-/Kissenverzerrung). Negative Werte gleichen typische Weitwinkel-Tonnenverzerrungen aus, positive Werte strecken das Raster nach außen.",
    "linsen_verzerrung_r4": "Ordnungs-Koeffizient 4. Grades (r⁴) für den äußeren Randbereich der Linse. Arbeitet im Team mit 'linsen_verzerrung' (r²), um komplexe Objektivwölbungen am Scheibenrand glattzuziehen.",
    "linsen_verzerrung_limit": "Optisches Sicherheits-Korsett (Radius in mm ab Linsenzentrum). Da Polynome 4. Grades (r⁴) außerhalb des kalibrierten Bereichs stark ausschlagen können, schaltet die Engine ab diesem Radius automatisch auf eine geradlinige Tangente um.\n\n💡 Spezialfall 0.0 (Auto-Korsett): Steht der Wert auf 0.0, wählt das System automatisch den Radius des 3er-Rings (bzw. 1er-Rings) der aktiven Zielscheibe als sichere Grenze. Für ein echtes 'Unbegrenzt' zu Testzwecken einfach z. B. 999.0 eintragen.",
    "kamera_backend": "Windows-Schnittstelle für USB-Kameras. Erlaubte Werte: AUTO, MSMF, DSHOW.\n• MSMF (Media Foundation) erreicht oft volle 30 FPS, braucht beim Start aber teils bis zu 15 Sekunden.\n• DSHOW (DirectShow) startet in 1–2 Sekunden, drosselt bei manchen Kameras jedoch die Bildrate.",
    "kamera_codec": "Video-Format für die USB-Übertragung. Erlaubte Werte: AUTO, MJPG, YUY2, NONE.\nFür 720p/1080p mit 30 FPS über USB 2.0 ist MJPG fast immer Pflicht, da unkomprimiertes YUY2 die USB-Bandbreite sprengt.",
    "kamera_init_modus": "Start-Verhalten für USB-Kameras. Erlaubte Werte: PRE, POST.\n• PRE: Übergibt Codec, Auflösung und FPS sofort beim Öffnen (empfohlen für DSHOW).\n• POST: Öffnet die Kamera erst und setzt Parameter nachträglich (oft nötig für MSMF).",

    # --- [Erkennung] ---
    "ausloeser_durch_erschuetterung": "Bei 'yes' wartet das System auf Bewegung (z. B. Seilzuganlage) und wertet erst aus, wenn das Bild wieder stillsteht. Spart massiv CPU-Last. Bei statischen Scheiben oder Lasertraining auf 'no' stellen.",
    "erkennungs_methode": "A = Umschließender Kreis (MEC), B = Schwerpunkt (CoG), C = Smart-Hybrid / Battle Royale (CoG + MEC + Hough-Kreise + Abrisskante). Methode C ist der stark empfohlene Standard.",
    "hit_tolerance": "Empfindlichkeit: Wie stark muss sich ein Pixel verändern (Referenz vs. Live), damit es als Loch zählt. Kleinere Werte = empfindlicher (erkennt auch blasse Löcher).",
    "min_hole_area": "Mindestfläche in Pixeln. Schützt vor winzigem Bildrauschen und leichten Kantenverschiebungen. Erst ab dieser Pixelanzahl wird eine Kontur als potenzieller Schuss geprüft.",
    "caliber_durchmesser": (
        "Erkennungs-Projektilmaß in Millimetern für die Computer-Vision-Engine "
        "(Loch-Scores, Hough-Radien, Abrisskanten-Peilung, Doppelzählungs-Schutz & Staffelstab-Fangradius).\n\n"
        "Wichtig: Für die offizielle Ringwertung und die Trefferanzeige (bei 'ringwertung_aktiv = yes') "
        "nutzt das System stattdessen 'kaliber_mm' aus der zielscheiben.json.\n"
        "→ Vollständige Aufschlüsselung aller Ansichten: Handbuch → ⚡ Details für Power-User."
    ),
    "discard_big_hits": "Massive Risse (größer als dieser Faktor × Kaliber-Radius) werden als Papierzerstörung gewertet, still maskiert und nicht als Treffer gezählt.",
    "hough_min_faktor": "Hough-Kreis-Begrenzung: Kleinstmöglicher Such-Radius in unsauberen Rissen (Faktor bezogen auf den lokalen Kaliber-Radius).",
    "hough_max_faktor": "Hough-Kreis-Begrenzung: Größtmöglicher Such-Radius in unsauberen Rissen (Faktor bezogen auf den lokalen Kaliber-Radius).",
    "hough_param1": "Kanten-Schwellwert für den Hough-Algorithmus. Höhere Werte ignorieren weiche Schatten zuverlässiger.",
    "hough_param2": "Kreis-Strenge für den Hough-Algorithmus. Niedrigere Werte finden leichter Kreise, können aber mehr Kandidaten erzeugen.",
    "grenzwert_hough": "Battle-Royale-Eintrittskarte für den Hough-Filter: Der gefundene Kreis muss zu mindestens X % (z. B. 7.0 %) auf neuem Riss liegen, um zugelassen zu werden.",
    "grenzwert_abriss": "Mindest-Flächenanteil (in %) neuer Loch-Pixel innerhalb des Kaliberkreises, damit ein Abrisskanten-Kandidat ins Battle Royale darf (Standard: 2.4). Schützt vor Fehltreffern an winzigen Papier-Splittern; kleinere Werte erlauben extremere Loch-in-Loch-Peilungen auf Kosten der Ausreißer-Sicherheit.",
    "blur_kernel_size": "Weichzeichner-Stärke vor der Analyse (ungerade Zahl: 1, 3, 5, 7...; 0/1 = aus). Höhere Werte glätten Bildrauschen, können aber winzige 50m-Löcher abschwächen. Im Labor in Ansicht 7 ('Engine-Brille') direkt sichtbar.",
    "morph_kernel_size": "Morphologie-Filtergröße (Close): Schließt kleine Lücken in stark ausgefransten Rissen, bevor Fläche und Zentrum berechnet werden (0 = aus).",
    "max_aspect_ratio": "Anti-Verschiebungs-Filter: Extrem schmale, hochkant in die Länge gezogene Fragmente (Höhe/Breite > Limit) werden als Störung ignoriert und maskiert.",
    "gesamt_anteil_am_200score": "Score-Gewichtung: Bestimmt den Anteil des gesamten Diff-Bildes (inkl. Historie) gegenüber dem rein neuen Fragment im 0–200-Punkte-Bewertungssystem.",
    "abriss_max_edge_percent": "Abrisskanten-Limit: Eine erkannte Papierkante muss kürzer als dieser Anteil des Vollkreis-Umfangs sein (z. B. 0.75 = 75 %), um als echter Abriss und nicht als geschlossenes Loch zu gelten.",
    "abriss_base_bonus": "Basis-Bonus für Abrisskanten. Wird quadratisch mit der Rissfläche skaliert und auf den Score aufgeschlagen, wenn genau eine echte Abrisskante gefunden wurde.",
    "abriss_min_hebel": "Stabilitäts-Netz für die Abrisskante (in Pixeln): Mindestabstand zwischen Papierkante und Rumpf-Schwerpunkt für eine stabile Richtungspeilung.",
    "min_score_valid": "Fehlalarm-Filter & Early-Exit: Basis-Kandidaten unter 20 % dieses Wertes werden sofort verworfen; finale Sieger unter diesem Wert werden nicht als Treffer gewertet.",
    "clipping_factor_history": "Sperr-Radius zur Historie (Faktor × Kaliber-Radius). Ein neuer Treffer muss diesen Mindestabstand zu allen bereits bestätigten Schüssen einhalten, um Doppelzählungen zu verhindern.",
    "clipping_factor_current": "Sichel-Duell-Radius im selben Frame (Faktor × Kaliber-Radius). Liegen zwei Fragmente im selben Bild zu nah beieinander, überlebt nur das mit dem höheren Score.",
    "max_treffer_je_frame": "Hard-Limit: Maximale Anzahl neuer Treffer pro einzelnem Frame (nach Fläche sortiert). 0 = unbegrenzt.",
    "randaufschlag_cumulative": "Panzer-Sticker-Filter (in Pixeln): Erweitert frisch erkannte Löcher vor dem Stempeln in die kumulative Maske, um ausgefranste Ränder bei Folge-Frames ruhigzustellen.",
    "farb_bonus_aktiv": "Wandfarben-Spion (Chrominanz-Filter): Dämpft Bildänderungen, deren Farbton nicht in Richtung der konfigurierten Hintergrundfarbe geht. Unterdrückt zuverlässig ausgefranste Papierränder und Schatten.",
    "farb_bonus_limit": "Farb-Toleranzbereich des Farb-Bonus (Übergangsbreite im normierten Farbraum). Größere Werte (z. B. 200–300) machen den Übergang weicher, sodass auch leicht beschattete Löcher noch erkannt werden.",
    "farb_bonus_kurve": "Gradationskurve (Exponent, z. B. 2.0–3.0) für den Farb-Bonus. Steuert, wie steil Pixel abseits der idealen Hintergrundfarbe gedämpft werden.",
    "detail_export_aktiv": "Exportiert Subpixel-Daten und alle Battle-Royale-Kandidaten für das Labor (Subpixel-Overlay in Ansicht 1 & 2 sowie VAR-Modus mit Pfeiltaste Rauf/Runter).\nHINWEIS: Im Live-System aus Performancegründen auf 'no' lassen.",
    "verschiebungskorrektur": "Zweistufige Bild-Stabilisierung (yes/no). Gleicht leichte Kamerawackler oder ungenaues Anhalten der Seilzuganlage aus – zuerst grob über die Zielscheiben-Ringe, danach pixelgenau über bekannte Schusslöcher (bei aktiver Kamera-Kopplung inkl. qualitätsgefilterter Staffelstab-Anker der Gegenseite).",
    "min_contrast_stddev": "Signalverlust-Schutz (Mindest-Kontrast im Bildkern): Misst die Grauwert-Standardabweichung in den mittleren 60 % des Bildes. Einfarbige Stand-/Umschaltbilder (Grau/Blau/Schwarz ohne Signal) liegen nahe 0 und werden ignoriert. Standard: 5.0 (0.0 = aus).",

    # --- [Timing] ---
    "fps_limit": "Maximale Bildwiederholrate der GUI-Hauptschleife (z. B. 30). Begrenzt die CPU-Last bei sehr schnellen Quellen (OBS, lokale Videos).",
    "kamera_bildrate": "Ziel-Bildrate (FPS) beim Auslesen der Kameraquelle. Bei USB ein Treiber-Wunschwert; bei WINDOW/WIN32 bremst dieser Wert die Abfragen aktiv (z. B. 10–15 FPS), um Flackern im fremden Programm zu vermeiden.",
    "stillness_frames": "Anzahl aufeinanderfolgender ruhiger Frames nach einer Bewegung, ab der die Scheibe als absolut stabil gilt und ausgewertet wird.",
    "still_stack_size": "Anzahl der ruhigen Frames, die kurz vor der Auswertung gemittelt (gestackt) werden, um analoges Bildrauschen vor dem Referenz-Vergleich zu reduzieren (1 = kein Stacking).",
    "motion_threshold": "Anzahl veränderter Pixel im Bild, ab der eine Bewegung/Fahrt der Scheibe erkannt wird. Schützt vor Fehlauslösungen durch Bildrauschen.",
    "motion_tolerance": "Helligkeits-Toleranz für die Bewegungserkennung. Pixel gelten erst als bewegt, wenn sie sich um mehr als diesen Wert verändern.",
    "max_image_change_percent": "Sanity-Check / Notbremse (in % der Bildfläche, geprüft auf dem ungedämpften Diff): Ändert sich schlagartig mehr als dieser Anteil (z. B. Hand im Bild, Lichtwechsel), wird der Frame ignoriert.",

    # --- [Hintergrund_Links / Hintergrund_Rechts] ---
    "rgb_r": "Rot-Anteil (0–255) der leeren Hintergrundwand hinter der Zielscheibe. Dient für die Pausenerkennung (Scheibe weg) sowie als Soll-Farbe für den Farb-Bonus.",
    "rgb_g": "Grün-Anteil (0–255) der leeren Hintergrundwand hinter der Zielscheibe.",
    "rgb_b": "Blau-Anteil (0–255) der leeren Hintergrundwand hinter der Zielscheibe.",
    "tolerance": "Farb-Toleranz (± pro RGB-Kanal) für die Hintergrund-Erkennung ('Scheibe weg / Wand sichtbar'). Gleicht leichte Lichtschwankungen aus.",
    "min_area_percent": "Ab wie viel Prozent erkannter Wandfarbe im Kamerabild das System entscheidet: 'Zielscheibe ist außer Sicht' und die Auswertung automatisch pausiert.",

    # --- [Crop_Links / Crop_Rechts] ---
    "cut_top": "Schneidet oben X Pixel vom Kamerabild ab (nach eventuellem Quellen-Zuschnitt '|...'). Wird bei der optischen Linsenmitte automatisch eingerechnet.",
    "cut_bottom": "Schneidet unten X Pixel vom Kamerabild ab.",
    "cut_left": "Schneidet links X Pixel vom Kamerabild ab. Wird bei der optischen Linsenmitte automatisch eingerechnet.",
    "cut_right": "Schneidet rechts X Pixel vom Kamerabild ab.",

    # --- [Anzeige] ---
    "vollbild": "Startet das Live-System im rahmenlosen Vollbild-/Kiosk-Modus (yes/no) für den Schießstand-Monitor.",
    "serien_gruppierung": "Fasst die Ringwertung im Live-Bild in Serien zusammen (z. B. 3 für 3er- oder 10 für 10er-Serien). Bei 0 werden alle Schüsse fortlaufend summiert.",
    "treffer_zoom": "Zoomfaktor bei einem neuen Treffer im Live-Bild (z. B. 3 = 3x-Zoom), damit der Schütze den Einschlag sofort im Detail sieht.",
    "treffer_anzeigedauer": "Anzeigedauer des automatischen Treffer-Zooms in Sekunden, bevor wieder auf die Gesamtansicht zurückgeschaltet wird.",
    "live_stream": "Aktiviert den integrierten Web-Stream für Zuschauer auf Smartphones oder Tablets im lokalen Netzwerk (yes/no).",
    "live_stream_port": "Netzwerk-Port für den Zuschauer-Webstream (Standard: 8080, Aufruf im Browser über http://<PC-IP>:8080).",
    "live_stream_fps": "Bildwiederholrate für den Zuschauer-Webstream (z. B. 10). Bei 0 ist die Übertragung pausiert.",
    "data_pin": "PIN-Schutz für geschützte Daten-/Admin-Aktionen (z. B. beim Web-Interface oder sensiblen Aktionen).",

    # --- [WM_Shot] ---
    "export_pfad": "Zielordner für den WM-Shot-Export (lokaler Pfad oder Netzlaufwerk, z. B. savegames/wmshot_export).",
}


DATENSTRUKTUR_TEXT = """Ein Blick unter die Haube: Wo speichert das System was?

Obwohl du fast alles bequem über die Programmoberfläche steuern kannst, ist es gut zu wissen, wie die Datenstruktur im Hintergrund arbeitet.

📄 config.ini
Die Hauptkonfigurationsdatei im Hauptordner. Hier speichert das System alle Einstellungen (Kameras, Erkennung, Anzeige). Wenn du im Labor auf "✅ Einstellungen speichern" klickst, werden die aktuellen Werte direkt hier hineingeschrieben.

📂 debug_bilder/ (Der Live-Puffer)
Das Kurzzeitgedächtnis des Live-Systems. Hier speichert TargetVision das aktuelle Referenzbild, die Startmasken und die Differenzbilder des *laufenden* Matches. Speichert man ein Match oder macht einen Reset, räumt das System diesen Ordner automatisch auf.

📄 zielscheiben.json
Die Datenbank für die Ring-Durchmesser (in Millimetern). Wenn dein Schützenverein eine völlig neue, exotische Scheibe nutzt, kannst du sie hier mit einem Texteditor anlegen. Sie erscheint dann automatisch in den Dropdown-Menüs.

📂 savegames/
Hier liegen alle deine gespeicherten Erfolge:
- highscore.json: Die "Bestenliste". Sie speichert nur die reinen Text-Daten (Namen, Ringe, Datum), damit die Highscore-Tabelle blitzschnell laden kann.
- logs/ (Die Match-Archive): Für jedes gespeicherte Match wird hier ein ZIP (z. B. MATCH000042.zip) abgelegt. Dieses ZIP enthält die Zeitlinie aller Schüsse (match.json), einen Snapshot der Einstellungen und alle Kamerabilder. Das ist die Datei, die du später im Labor analysieren kannst.
- rec/ (Video-Aufnahmen): Hier landen deine mit dem Rec-Button aufgezeichneten MP4-Videos (benannt nach Datum und Uhrzeit). Der Video-Zeitraffer im Labor findet das passende Video zu einem geladenen Match hier automatisch.
- configs/ (Gespeicherte Konfigurationen): Hier landen alle eigenständigen .ini-Sicherungen, die du im Labor über das Dropdown-Menü neben "✅ Einstellungen speichern" ablegst (z. B. für verschiedene Scheiben, Montageschlitten oder Kamera-Setups). Alle Dateien dort erscheinen automatisch in der Schnellliste des Dropdown-Menüs (neueste oben).

📂 labor_export/ (Die Transit-Zone)
Der Maschinenraum für das "Live-Tuning". Wenn du aus dem Live-System ins Labor wechselst, packt das System alle Live-Bilder in eine "Live_Tuning_Bridge.zip" und legt sie hier ab.
Klickst du im Labor auf "✅ Einstellungen speichern", generiert es die "Live_Tuning_Handover.zip". Das Live-System wacht auf, schluckt diese neue Datei, aktualisiert sich und löscht die Handover-Datei danach spurlos. Zudem findest du hier automatische Vorher/Nachher-Backups sowie optionale Ebenen-Exporte (.ora/.svg).

📂 testcases/
Wenn du im Labor ein Match perfektionierst und als "Golden Master" (Test-Case-Export) abspeicherst, landet das fertige, unabhängige ZIP-Paket in diesem Ordner.
"""

LABOR_TEXT = """🔬 Das Labor: Dein Werkzeugkasten & Deine Zeitmaschine

Das Labor hat zwei verschiedene Betriebs-Modi:

[ 1 ] Stand-Alone Modus (Der Schrauber)
Startest du das Labor ohne ein Match, bearbeitest du direkt die globale config.ini. Alles, was du speicherst, gilt für zukünftige Matches am Schießstand.

[ 2 ] ZIP-Paket laden (Die Sandbox)
Lädst du ein historisches Match, siehst du die Parameter von damals. Du kannst gefahrlos testen ("Was wäre wenn...?"). Es geht nichts kaputt, da alles nur im RAM simuliert wird.
Achtung: Wenn du "✅ Einstellungen speichern" klickst, überschreibst du damit die globale config.ini deines Live-Systems für die Zukunft!

--- 🎮 STEUERUNG (Maus & Tastatur) ---
• Pfeil Links / Rechts: Bild auf der Zeitleiste vor- und zurückspulen
• Mausrad: Rein- und Rauszoomen
• L-Klick + Ziehen: Das Bild verschieben (Panning)
• Strg + L-Klick + Ziehen: Rahmen-Zoom aufziehen
• Mittelklick: Ansicht auf den neuesten Schuss zentrieren
• Rechtsklick: Ansicht komplett zurücksetzen (Auto-Fit)
• W, A, S, D: Zielscheiben-Zentrum (Nullpunkt) Pixel für Pixel feinjustieren
• ESC: Aktionen abbrechen (Röntgenblick, VAR-Modus, Rahmen-Zoom) bzw. letzten Kalibrierungs-Klick zurücknehmen

--- 🎯 SCHUSS-ANALYSE & RÖNTGENBLICK ---
• L-Klick auf einen Schuss: Aktiviert den Röntgen-Scan (zeigt Frame-Nummer und berechnete Kreise).
• Strg + L-Klick auf einen Schuss: 🚀 Zeitreise! Springt direkt zu dem Bild, in dem dieser Schuss gefallen ist.

--- 👑 BATTLE ROYALE (VAR-Modus) ---
⚠️ WICHTIG: Funktioniert nur, wenn unter "Erweiterte Einstellungen" der Parameter "detail_export_aktiv" eingeschaltet ist!
• Drücke [Pfeil Rauf] oder [Pfeil Runter]: Blättert live durch alle verworfenen und siegreichen Kandidaten (Schwerpunkt, MinCircle, Hough, Abrisskante) eines Schusses.

--- 👁️ DIE 7 ANSICHTEN (Rechte Bildhälfte) ---
1) Diff-Bild: Das frisch isolierte Loch (ohne alte Treffer; inkl. Subpixel-Overlay bei detail_export_aktiv).
2) Diff-Gesamt: Die "Schweizer Käse"-Maske (alle bisherigen Löcher übereinander; inkl. Subpixel-Overlay).
3) Überlagerung: Referenzbild gemixt mit Diff-Bild und Maske.
4) Raw-Diff: Die ungeschminkte Wahrheit VOR der Filterung (inkl. Morph-Zuwachs in Blau und Abrisskante in Grün).
5) Rohes Bild (ausgerichtet): Das scharfe Originalbild, exakt um den Shift-Vektor ausgerichtet – Ringe, Treffer und Kalibrierpunkte sitzen hier pixelgenau deckungsgleich.
6) Original (unverschoben): Das unberührte Rohbild zur Shift-Diagnose. Ein schneller A/B-Klick zwischen Ansicht 5 und 6 zeigt direkt den mechanischen Sprung der Scheibe.
7) Engine-Brille (Blur+Norm): Zeigt exakt das vorverarbeitete Bild, das die Engine sieht (Gauß-Blur + 3-Kanal-Abgleich zur Referenz + Shift). Ideal, um die Wirkung von 'blur_kernel_size' und Licht-/Farbänderungen direkt zu prüfen.

--- 🤝 KAMERA-KOPPLUNG (L ↔ R): DIAGNOSE & FEINABGLEICH ---
Bei aktiver Kamera-Kopplung bietet das Labor zwei starke Werkzeuge:
• Diagnose ("⚙️ Werkzeuge → 📊 Abweichungen vergleichen"): Wertet alle beidseitig erkannten Trefferpaare aus und berechnet die exakte relative Verdrehung (°), den Nullpunkt-Versatz (mm) sowie den Restfehler. Den gemeldeten Winkel kannst du direkt als 'kamera_kopplung_rotation' in die config.ini übernehmen.
• Gekoppelte Kalibrierung ("⚙️ Werkzeuge → 📏 Kalibrierungs-Assistent"): Nutzt die gemittelten 2D-Koordinaten aller Trefferpaare statt manuellem 20-Punkte-Klicken.
  Legende im Bild: 🟡 Gelb = Ist-Treffer (diese Kamera) | 🔴 Rot = Soll-Ziel (L/R-Mittelwert).

--- 💾 CONFIG-DATEIEN VERWALTEN (SPLIT-MENÜ) ---
Über den kleinen Pfeil direkt rechts neben "✅ Einstellungen speichern" kannst du komplette Konfigurationen als eigenständige .ini-Dateien verwalten – ideal für verschiedene Scheiben, Schlitten oder Kamera-Setups:
• Config-Datei sichern unter (.ini): Speichert den aktuellen Labor-Stand direkt im Ordner 'savegames/configs/' inklusive Zeitstempel, App-Version und Quellen-Info im Kommentar-Header.
• Schnellliste & Direktladen: Alle gespeicherten .ini-Dateien aus 'savegames/configs/' erscheinen automatisch im Dropdown-Menü (nach Änderungsdatum sortiert, neueste oben). Ein Klick öffnet einen Checkbox-Vergleich gegen deinen aktuellen Labor-Stand – nichts wird blind überschrieben! Erst ein späterer Klick auf "✅ Einstellungen speichern" übernimmt die Werte in deine aktive config.ini.
• Datei löschen: Ganz unten im Dropdown-Menü kannst du nicht mehr benötigte .ini-Sicherungen nach einer Sicherheitsabfrage direkt wieder entfernen.

--- 🎬 MATCH-VIDEO FÜR WHATSAPP (ZEITRAFFER) ---
Du möchtest ein komplettes Match als kompaktes Video verschicken, bei dem die Pausen im Zeitraffer laufen und jeder Treffer in Echtzeit zu sehen ist?

1. Aufnahme starten: Im Live-System mit LINKSKLICK auf den "Rec"-Button klicken (nimmt die komplette Oberfläche inkl. Anzeige auf; Rechtsklick nimmt nur das rohe Kamerabild auf).
2. Match starten: Wie gewohnt die Zielscheibe per Reset-Button als Referenz setzen und schießen.
3. Beenden & Speichern: Nach dem letzten Schuss zuerst die Aufnahme stoppen, danach das Match wie gewohnt speichern.
4. Video kürzen: Das gespeicherte Match im Labor öffnen und oben über "⚙️ Werkzeuge → 🎬 Video-Zeitraffer" das Tool starten. Match-Daten und das passende Video aus savegames/rec/ werden automatisch geladen und synchronisiert.
5. Export: Einfach auf "Video erstellen (FFmpeg)" klicken – die fertige, stark komprimierte MP4-Datei liegt direkt neben der Originalaufnahme.

💡 Tipp: Falls ein Treffer im Video fehlt oder der Versatz bei alten Aufnahmen nicht passt, kannst du fehlende Stellen über "Lücken vorschlagen" ergänzen oder den Offset über die Videovorschau mit einem Klick neu ausrichten.
"""

POWER_USER_TEXT = """⚡ Details für Power-User: Blick in den Maschinenraum

Dieser Bereich richtet sich an alle, die ganz genau verstehen wollen, wie TargetVision intern rechnet, welche Weichen im Code greifen und warum sich bestimmte Anzeigen im Labor gezielt unterscheiden.

========================================================================
1. ZWEI KALIBER-WELTEN: 'caliber_durchmesser' vs. 'kaliber_mm'
========================================================================
In TargetVision gibt es bewusst zwei getrennte Kaliber-Werte:
• 'caliber_durchmesser' (config.ini → [Erkennung]):
  Das optische/visuelle Prüf-Maß für die Computer-Vision-Engine. In der Praxis stanzt ein 5,6-mm-KK-Geschoss im Papier (oder auf einem leicht weichgezeichneten Kamerabild) oft ein optisch kleineres oder minimal ausgefranstes Loch (z. B. 4,0–4,8 mm). Über 'caliber_durchmesser' passt du die Erkennung perfekt an das echte Erscheinungsbild deiner Scheibenpappe an, OHNE die sportliche Wettkampf-Wertung zu verfälschen!
• 'kaliber_mm' (zielscheiben.json):
  Das offizielle Sportordnungs-Kaliber der gewählten Zielscheibe (z. B. 4.5 mm für 10m Luftdruck, 5.6 mm für .22 lfb). Es dient der regelkonformen Außenkanten-Wertung und der maßstabsgetreuen Anzeige.

Grundsatz (Die einfache Merkregel):
Alles für Wertung & Anzeige nutzt das Sport-Kaliber ('kaliber_mm', bei ringwertung_aktiv = yes;
sonst Fallback auf 'caliber_durchmesser'). Alles für die Engine-Berechnung nutzt 'caliber_durchmesser'.

• Ringwertung (Berechnung)  : immer 'kaliber_mm' (DSB/ISSF-Außenkantenwertung)
• Positionserkennung (CV)   : immer 'caliber_durchmesser' (lokal linsenkorrigiert)
• Live-System (Anzeige)     : immer 'kaliber_mm'
• Labor – Übersicht (links) : immer 'kaliber_mm'
• Labor – Render (rechts)   : immer 'kaliber_mm'
• Ausnahmen (nur rechts im Labor, reine Engine-Diagnose):
    1) 4×4-Subpixel-Overlay (Ansicht 1 & 2 bei detail_export_aktiv = yes)
    2) Angeklickter Treffer (Röntgenblick rechts = echter CV-Prüfkreis, links = Sport-Kaliber)
    3) VAR-Modus (Pfeil Rauf/Runter = echter CV-Prüfkreis jedes Battle-Royale-Kandidaten)

Weitere Details:

Die zentrale Weiche ('OpticsProfile.from_config' in HelperDeLuebs.py):
Alle Module beziehen ihre Optik-Daten (px/mm, r², r⁴, Linsenmitte, Limit, Kaliber) über das zentrale 'OpticsProfile'. Der Schalter 'use_official_caliber' entscheidet dort über das gelieferte Kaliber:
• use_official_caliber = True UND ringwertung_aktiv = yes (und Scheibe in zielscheiben.json vorhanden)
  → liefert das offizielle 'kaliber_mm' aus der zielscheiben.json.
• In allen anderen Fällen (use_official_caliber = False ODER ringwertung_aktiv = no)
  → liefert 'caliber_durchmesser' aus der config.ini.

Exakte Zuordnung nach Einsatzbereich:
1) Positionsermittlung (CV-Engine in DetectionDeLuebs.py):
   → IMMER 'caliber_durchmesser' (lokal linsenkorrigiert über get_local_caliber_radius).
   Steuert: 0–200 Loch-Score-Kreis, Hough-Suchradien, Discard-Limit (discard_big_hits), Abrisskanten-Umfang/-Fläche/-Peilungsweg, Doppelzählungs-Schutz (clipping_factor_history / _current), Staffelstab-Fangradius und Verschiebungskorrektur-Anker.

2) Ermittlung der Ringwertung (StateManagerDeLuebs.py):
   → IMMER 'kaliber_mm' aus der zielscheiben.json (Fallback 4.5 mm), völlig unabhängig von 'caliber_durchmesser'.
   Berechnet die Außenkanten-Grenze des 10er-Rings: radius_10_score = (d_10 + kaliber_mm) / 2.

3) Darstellung im Live-System (TargetVisionRenderer.py):
   → 'kaliber_mm' bei ringwertung_aktiv = yes, sonst 'caliber_durchmesser'.
   Gezeichnet als exakt linsenkorrigierte Ellipse (draw_smart_ellipse).

4) Übersichtsansicht im Labor – linke Bildhälfte (LaborRendererDeLuebs.py):
   → 'kaliber_mm' bei ringwertung_aktiv = yes, sonst 'caliber_durchmesser'.
   Wird als schneller, ungekrümmter Kreis (über den mittleren px/mm-Wert) für alte Treffer (Grün), neue Treffer (Rot/Blau), projizierte Staffelstab-Treffer (Cyan) und Original-Treffer (Gelb) gezeichnet.

5) Renderansicht im Labor – rechte Bildhälfte (LaborRendererDeLuebs.py):
   → Trefferkreise (Lila/Pink blinkend, Gelb = Original, Cyan = Staffelstab), das gespiegelte Maus-Fadenkreuz sowie die Zehntel-Hilfsringe im 10er-Ring nutzen 'kaliber_mm' (bei ringwertung_aktiv = yes, sonst 'caliber_durchmesser') als linsenkorrigierte Ellipse.
   → Ausnahme Subpixel-Overlay (Ansicht 1 & 2 bei detail_export_aktiv = yes): Zeigt die echten orangen/roten 4×4-Subpixel aus calculate_hole_score – also exakt 'caliber_durchmesser'!

6) Angeklickte Treffer (Röntgenblick) & VAR-Modus im Labor:
   → Klick auf einen Treffer (5s Röntgen-Markierung in Rosa):
     • Linke Bildhälfte (Übersicht): zeichnet den offiziellen Radius ('kaliber_mm', sonst 'caliber_durchmesser').
     • Rechte Bildhälfte (Renderansicht): zeichnet den gespeicherten, lokal linsenkorrigierten CV-Prüfradius ('cal_radius' aus 'caliber_durchmesser') – du siehst also links & rechts direkt den Vergleich zwischen Sport-Kaliber und Engine-Prüfkreis!
   → VAR-Modus (Pfeil Rauf / Runter bei detail_export_aktiv = yes):
     • Zeigt rechts für jeden Battle-Royale-Kandidaten den echten CV-Prüfradius ('cal_radius' aus 'caliber_durchmesser') sowie bei MinCircle-Kandidaten zusätzlich den hellblauen MEC-Umkreis.


========================================================================
2. DAS "BATTLE ROYALE" (METHODE C) & DER 0–200-SCORE
========================================================================
Für jede erkannte neue Kontur lässt Methode C mehrere Positions-Kandidaten gegeneinander antreten:
1) Schwerpunkt (CoG): Flächenmitte der neuen Kontur – erhält +1.0 Punkte Heimvorteil gegen unsichere Rand-Schätzer.
2) MinCircle (MEC): Mittelpunkt des kleinsten umschließenden Kreises.
3) Hough-Sieger: Kreissuche auf der Konturmaske (nur lokal verankerte Kreise mit mind. 25 % Kontur-Einschluss und ≥ 'grenzwert_hough' % Deckung auf neuem Riss).
4) Abrisskanten-Kandidaten (nur wenn bereits ältere Löcher existieren): Peilt von der äußeren intakten Papierkante in Richtung Rumpf (CoG/MEC in den Varianten Classic, Dynamic und Cross). Reißt ein großes Papierstück an einem alten Loch weg, sorgt der quadratische Scharnier-Bonus ('abriss_base_bonus' × Flächenverhältnis²) dafür, dass die Abrisskante den Riss zuverlässig gewinnt.

Bewertung (0–200 Punkte via 4×4-Supersampling):
Jeder Kandidat wird mit dem lokalen Kaliber-Kreis auf zwei Ebenen vermessen: Deckung auf dem rein neuen Fragment (0–100 %) und Deckung auf dem Gesamt-Diff inkl. Historie (0–100 %). 'gesamt_anteil_am_200score' steuert die Gewichtung zwischen beiden Ebenen.

Gleichstands-Regel (Tie-Breaker, gerundet auf 0,1 Punkte):
• Prioritäts-Rangfolge: 1. CoG  >  2. Hough  >  3. MEC  >  4. Abrisskante.
• Bei gleicher Priorität entscheidet die kürzere Distanz zum dynamischen Anker: Bei großen, vollen Löchern (Fläche ≥ 80 % der Soll-Kaliberfläche) ist der Anker CoG, bei schmalen Sicheln (< 80 %) ist der Anker MEC.


========================================================================
3. OPTIK, LINSENVERZERRUNG (r² / r⁴) & TANGENTEN-KORSETT
========================================================================
• Optischer Ursprung (lens_cx, lens_cy):
  Die radiale Entzerrung rechnet nicht vom Zielscheiben-Nullpunkt, sondern vom wahren Linsenmittelpunkt des Sensors:
  (Basisbreite / 2) − cut_left + lens_offset_x  (analog für Y mit cut_top und lens_offset_y).
  Ändert sich der Crop ([Crop_Links/Rechts]), wandert die Linsenmitte automatisch korrekt mit.
• Das Tangenten-Korsett ('linsen_verzerrung_limit'):
  Polynome 4. Grades (r + k2·r³ + k4·r⁵) sind extrem genau innerhalb des kalibrierten Bereichs, können außerhalb aber steil abkippen oder sogar umkehren. Ab dem eingestellten Radius (in mm ab Linsenmitte; 0.0 = automatisch 3er- bzw. 1er-Ring) setzt die Engine die Kurve exakt mit ihrer Tangenten-Steigung geradlinig fort – so bleiben selbst Randtreffer stabil und streng umkehrbar (distort ↔ undistort).


========================================================================
4. ZWEISTUFIGE VERSCHIEBUNGSKORREKTUR (GROB + FEIN + SUBPIXEL)
========================================================================
Bei 'verschiebungskorrektur = yes' stabilisiert die Engine jedes Bild in zwei Stufen:
• Stufe 1 (Grob-Ausrichtung via phaseCorrelate):
  Vergleicht den mittleren 60 %-Kernbereich von Referenz- und Live-Bild. Liegt die Konfidenz ≥ 4 %, wird der Ganzpixel-Shift sofort angewendet und der verbleibende Subpixel-Rest (z. B. +0.34 px) gemerkt.
• Stufe 2 (Fein-Ausrichtung über bekannte Schusslöcher):
  Zeichnet alle bekannten Löcher (inkl. historischer Treffer und – bei aktiver Kopplung – qualitätsgefilterter Staffelstab-Anker mit CV-Score ≥ 100.0) als weichgezeichnete Gewichtungs-Schablone und richtet das Diff-Bild per Template-Matching nach.
• Subpixel-Korrektur:
  Auf Achsen, auf denen Stufe 2 nicht nachschieben musste, wird der gemerkte Subpixel-Rest aus Stufe 1 direkt auf die berechnete Trefferkoordinate addiert.
• Diagnose im Labor:
  Ansicht 5 zeigt das scharfe Bild MIT Shift, Ansicht 6 das echte Original OHNE Shift, und bei aktiviertem Bilder-Export erzeugt die Engine komplette Ebenen-Pakete (.ora für GIMP / .svg für Inkscape).


========================================================================
5. KAMERA-KOPPLUNG (L ↔ R): STAFFELSTAB, SCORE-LOCK & ROTATION
========================================================================
• Brücke über reale Millimeter:
  Jeder Treffer wird per 'pixel_to_mm' (inkl. Linsen-Entzerrung) in das gemeinsame Scheiben-Koordinatensystem umgerechnet und per 'mm_to_pixel' auf die Gegenseite projiziert.
• Rollwinkel-Ausgleich ('kamera_kopplung_rotation'):
  Steht Kamera Rechts leicht verdreht zur linken Kamera, dreht 'pixel_to_mm' / 'mm_to_pixel' die Koordinaten von Kamera Rechts sauber an der mm-Grenze – komplett entkoppelt von der Linsenverzerrung.
• Score-Lock & Historien-Schutz:
  Erkennt die zweite Kamera das Loch innerhalb von 'kamera_kopplung_toleranz' × Kaliber-Radius, wird es nur maskiert (Score-Lock bleibt bei der erst-erkennenden Kamera). Auch spätere Rand-Nachzügler werden durch den erweiterten Historien-Schutz gegen 'synced_pos' und die projizierte Position abgefangen.
• Einzelbild-Modus im Live-System:
  Unten rechts zeigt ein farbsynchron blinkendes 'L' (Blau, synchron zu blauen Treffern) bzw. 'R' (Rot, synchron zu roten Treffern) jederzeit an, welche Kamera gerade im Großbild aktiv ist.


========================================================================
6. FARB-BONUS & UNGEDÄMPFTER SANITY-CHECK
========================================================================
• Chrominanz-Filter ('farb_bonus_aktiv = yes'):
  Vergleicht den normierten Farbton (B/G/R-Anteil unabhängig von der Helligkeit) jedes Pixels mit der eingestellten Wandfarbe ([Hintergrund_*]). Pixel mit stark abweichendem Farbton (z. B. weiße Papierfetzen oder graue Schatten) werden über 'farb_bonus_limit' und 'farb_bonus_kurve' gezielt gedämpft.
• Brightness-Gate:
  Sehr dunkle Pixel (RGB-Summe < 90) werden automatisch heruntergeregelt, damit dunkles Sensorrauschen durch die Normierung keinen künstlichen Farb-Bonus erhält.
• Ungedämpfter Sanity-Check:
  Die Notbremse 'max_image_change_percent' prüft bewusst auf das UNGEDÄMPFTE Differenzbild VOR dem Farb-Bonus. So erkennt das System eine Hand im Bild oder einen plötzlichen Lichtwechsel auch dann zuverlässig, wenn der Farb-Bonus große Teile davon weggedämpft hätte.
"""

# =========================================================================
# GUI: DAS HILFE-FENSTER
# =========================================================================

class HelpWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("TargetVision DeLübs - Hilfe & Handbuch")
        self.root.geometry("900x680")

        # Tabs erstellen
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.tab_erste_schritte = ttk.Frame(self.notebook)
        self.tab_labor = ttk.Frame(self.notebook)
        self.tab_lexikon = ttk.Frame(self.notebook)
        self.tab_power_user = ttk.Frame(self.notebook)
        self.tab_datenstruktur = ttk.Frame(self.notebook)

        self.notebook.add(self.tab_erste_schritte, text=" 📖 Erste Schritte ")
        self.notebook.add(self.tab_labor, text=" 🔬 Das Labor ")
        self.notebook.add(self.tab_lexikon, text=" ⚙️ Parameter-Lexikon ")
        self.notebook.add(self.tab_power_user, text=" ⚡ Details für Power-User ")
        self.notebook.add(self.tab_datenstruktur, text=" 📁 Dateien & Ordner ")

        self.build_text_tab(self.tab_erste_schritte, ERSTE_SCHRITTE_TEXT, bg="#f9f9f9")
        self.build_text_tab(self.tab_labor, LABOR_TEXT, bg="#f9f9f9")
        self.build_lexikon()
        self.build_text_tab(self.tab_power_user, POWER_USER_TEXT, bg="#f9f9f9")
        self.build_text_tab(self.tab_datenstruktur, DATENSTRUKTUR_TEXT, bg="#fdfdfd")

    def build_text_tab(self, parent_tab, content_text, bg="#f9f9f9"):
        frame = tk.Frame(parent_tab)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        scrollbar = ttk.Scrollbar(frame, orient="vertical")
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        txt = tk.Text(
            frame, wrap=tk.WORD, font=("Arial", 11),
            padx=15, pady=15, bg=bg, yscrollcommand=scrollbar.set
        )
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=txt.yview)

        txt.insert(tk.END, content_text)
        txt.config(state=tk.DISABLED)

    def build_lexikon(self):
        canvas = tk.Canvas(self.tab_lexikon, borderwidth=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self.tab_lexikon, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas)

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas_window = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(canvas_window, width=e.width))
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        tk.Label(scrollable_frame, text="Erklärung aller Einstellungs-Parameter:",
                 font=("Arial", 12, "bold")).grid(row=0, column=0, columnspan=2, sticky=tk.W, pady=(10, 15), padx=10)

        scrollable_frame.grid_columnconfigure(1, weight=1)

        for i, (key, description) in enumerate(PARAMETER_LEXIKON.items(), start=1):
            lbl_key = tk.Label(scrollable_frame, text=key, font=("Consolas", 11, "bold"), fg="#2980b9", anchor=tk.NW)
            lbl_key.grid(row=i, column=0, sticky=tk.NW, padx=(10, 15), pady=8)

            lbl_desc = tk.Label(scrollable_frame, text=description, font=("Arial", 10), justify=tk.LEFT, wraplength=480, anchor=tk.NW)
            lbl_desc.grid(row=i, column=1, sticky=tk.NW, padx=(0, 10), pady=8)

        def _on_mousewheel(event):
            if event.num == 4 or getattr(event, 'delta', 0) > 0:
                canvas.yview_scroll(-1, "units")
            elif event.num == 5 or getattr(event, 'delta', 0) < 0:
                canvas.yview_scroll(1, "units")

        def _bind_scroll_recursive(widget):
            widget.bind("<MouseWheel>", _on_mousewheel)
            widget.bind("<Button-4>", _on_mousewheel)
            widget.bind("<Button-5>", _on_mousewheel)
            for child in widget.winfo_children():
                _bind_scroll_recursive(child)

        _bind_scroll_recursive(self.tab_lexikon)


if __name__ == "__main__":
    root = tk.Tk()
    app = HelpWindow(root)
    root.mainloop()
