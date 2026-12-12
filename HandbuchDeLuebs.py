import tkinter as tk
from tkinter import ttk

# =========================================================================
# DATENBANK: HIER WOHNEN ALLE TEXTE (Getrennt von der GUI-Logik!)
# =========================================================================

ERSTE_SCHRITTE_TEXT = """Willkommen bei TargetVision DeLübs! 🎯

Dieses System erkennt Schüsse auf eine Zielscheibe vollautomatisch. Damit du direkt loslegen kannst, führt dich diese Anleitung durch die wichtigsten Schritte.

1. Wo finde ich die Einstellungen?
Im Hauptfenster (Live-System) findest du oben rechts den Button "Labor & Einstellungen". Klicke darauf. Im neuen Fenster klickst du dann unten rechts auf "⚙️ Alle Erweiterten Einstellungen". Hier kannst du das komplette System konfigurieren!

2. Kameras einrichten (Index, Stream, Fenster-Abgriff & Crop)
Als Erstes müssen die Kameras das richtige Bild liefern.
- Kamera-Quelle: Unter "Kameras" trägst du bei "cam_left_index" (bzw. right) deine Quelle ein. Neben normalen USB-Kameras (0, 1, 2...), MP4-Testvideos und RTSP-Links kannst du mit "WIN32:Fenstername" (auch verdeckt im Hintergrund!) oder "WINDOW:Fenstername" (sichtbar auf dem Monitor) jedes beliebige fremde Kamera-Programm (wie z.B. "Video Server E") live anzapfen! Ein Neustart des Programms ist danach erforderlich.
- Bildausschnitt (Crop): Unter "Crop_Links" bzw. "Crop_Rechts" kannst du Ränder abschneiden. Schneide das Bild so zu, dass wirklich nur die Zielscheibe und die leere Wand dahinter zu sehen sind. Kabel, Tische oder Personen verwirren das System.

3. Starre Scheibe vs. Laufende Scheibe
Damit das System weiß, WANN es auswerten soll, gibt es unter "Erkennung" den extrem wichtigen Parameter "ausloeser_durch_erschuetterung":
- Häkchen aus (Standard): Für starre Ziele, Webcams oder Lasertraining. Das System scannt dauerhaft.
- Häkchen an: Für Seilzuganlagen / Laufende Scheiben. Das System ruht, bis sich die Scheibe bewegt, und wertet erst aus, wenn sie wieder absolut stillsteht. Das spart massiv PC-Leistung!

4. Wie das System funktioniert (Referenzbild & Nullpunkt)
Wenn die Kamera ruhig steht und die leere Wand (Hintergrund) von der Zielscheibe verdeckt ist, macht das System ein "Referenzbild". 
Dabei sucht es automatisch das exakte Zentrum der Scheibe (den weißen Punkt) und merkt sich diesen als "Nullpunkt". Ab jetzt vergleicht das System jedes Kamerabild mit dieser Referenz, um neue Löcher zu finden.

5. Treffergröße einstellen (Das Augenmaß für Einsteiger)
Standardmäßig ist die Zehntel-Ringwertung ausgeschaltet. Das System markiert gefundene Treffer einfach mit einem farbigen Kreis. Damit dieser Kreis auf deinem Monitor exakt so groß ist wie das echte Einschussloch, reicht ein simples Augenmaß:
- Schieße ein Loch in die Scheibe.
- Klicke im Live-System auf "Labor & Einstellungen" (Das System pausiert).
- Passe in der rechten Seitenleiste den Schieberegler "Pixel pro mm (X)" (und Y) so an, dass der angezeigte Trefferkreis das echte Loch auf dem Bildschirm gut abdeckt.
- Die komplizierten physikalischen Parameter wie "Linsen-Verzerr." oder "Linsen-r^4" kannst du als Einsteiger komplett ignorieren! (Lass sie einfach auf 0 bzw. 2.0).
- Klicke abschließend oben auf "✅ Einstellungen speichern".

6. Volle Ringwertung & Optische Kalibrierung (Für Profis)
Wenn du echte Wettkampf-Präzision mit Zehntelwertung (z. B. 10.9) willst, muss das System die Linsenkrümmung (Fischaugen-Effekt) der Kamera perfekt herausrechnen:
- Aktiviere in den Erweiterten Einstellungen unter "Zielscheibe" die Option "ringwertung_aktiv = yes".
- Gehe ins Labor und klicke oben auf den Button "📏 Kalibrierung".
- Folge den Anweisungen und klicke präzise auf die 20 geforderten Punkte (Ränder der Ringe) im Bild.
- Das System berechnet nun vollautomatisch das optische Linsenzentrum, die Pixel-Skalierung und die Verzerrung! Klicke danach in der Werkbank auf "✅ Schließen & Übernehmen".

💡 PRO-TIPP: Zentrum setzen (Pixelgenau per Tastatur!)
Wenn der Nullpunkt der Kamera (das Zentrum) leicht verschoben ist, klicke im Live-Bild auf den Button "Zentrum" und klicke grob in die Mitte der Zielscheibe. Es erscheinen für 15 Sekunden grüne, gestrichelte Orientierungskreise. 
Nutze in diesen 15 Sekunden die Pfeiltasten (oder W,A,S,D) auf deiner Tastatur! Damit kannst du das Zentrum (und die Ringwertung aller bisherigen Schüsse) extrem präzise Pixel für Pixel an die echte Papierscheibe heranrücken!

7. Schüsse werden nicht richtig erkannt?
Drücke im Live-System auf "Labor & Einstellungen". Die Kamera pausiert und du kannst in der rechten Seitenleiste mit den Reglern spielen (z. B. "hit_tolerance" verringern, um empfindlicher zu werden). Klicke auf Übernehmen, und das System lernt sofort dazu.
"""

# Dieses Dictionary wird vom Labor importiert. 
# WICHTIG: Die Keys müssen exakt den Namen in der config.ini entsprechen!
PARAMETER_LEXIKON = {
    "cam_left_index": "Bildquelle für die linke Kamera (analog dazu 'cam_right_index' für rechts). Unterstützt 5 verschiedene Quell-Typen:\n• USB-Kamera (Zahl): z.B. 0, 1, 2 (oder OBS Virtual Camera).\n• Videodatei (Pfad): z.B. C:\\Videos\\test.mp4 (Endlosschleife für Trockentests, mit Leertaste pausierbar).\n• Netzwerk-Stream (URL): z.B. rtsp://... oder http://... für IP-Kameras.\n• WINDOW:Fenstertitel (Screen-Capture via MSS): Greift ein sichtbares Programmfenster extrem schnell direkt vom Bildschirm ab (z.B. WINDOW:Video Server E). Das Zielfenster darf nicht verdeckt oder minimiert sein!\n• WIN32:Fenstertitel (Hidden-Window-Capture via PrintWindow): Liest den Grafikpuffer eines Fensters direkt aus Windows aus (z.B. WIN32:Video Server E). Riesenvorteil: Das Zielfenster darf komplett hinter TargetVision versteckt liegen (nur nicht minimieren!).\n\n💡 Optionaler Direkt-Zuschnitt: Mit '|top,bottom,left,right' am Ende (z.B. WIN32:Video Server E|40,10,10,10) lassen sich Fensterrahmen direkt wegschneiden.\n\n💡 Seitenverhältnis-Korrektur (@Breite,Höhe): Wenn ein Programm (wie z.B. alte Videoserver) im Vollbildmodus ein 4:3-Bild unschön auf 16:9 breitzieht, kannst du das Bild direkt beim Einlesen wieder stauchen und entzerren (z.B. WIN32:Video Server E@1440,1080). Das sorgt für exakt runde Zielscheiben und Schusslöcher!",
    "cam_right_index": "Bildquelle für die rechte Kamera. Unterstützt exakt dieselben Modi wie 'cam_left_index' (inklusive optionalem Zuschnitt '|...' und Seitenverhältnis-Korrektur '@...').",
    "kamera_backend": "Windows-Schnittstelle zur Kamera. Erlaubte Werte: AUTO, MSMF, DSHOW. \n• MSMF (Media Foundation) erzwingt oft die beste Bildrate (30 FPS), genehmigt sich beim Systemstart aber bis zu 15 Sekunden Ladezeit.\n• DSHOW (DirectShow) startet blitzschnell (1-2 Sekunden), drosselt bei einigen Kameras aber künstlich die Bildrate auf unbrauchbare 5-10 FPS.",
    "kamera_codec": "Das Video-Format für die USB-Übertragung. Erlaubte Werte: AUTO, MJPG, YUY2, NONE. \nUm hohe Auflösungen (wie 720p oder 1080p) mit 30 FPS flüssig über USB 2.0 zu übertragen, ist MJPG absolutes Pflichtprogramm! Bei unkomprimierten Formaten (wie YUY2) reicht die USB-Bandbreite nicht aus, weshalb Kameras dann entweder die Bildrate massiv drosseln oder das Bild einfach zuschneiden (Cropping).",
    "kamera_init_modus": "Das Start-Verhalten der Kamera. Erlaubte Werte: PRE, POST. \nBestimmt, wann die Wunsch-Werte (Codec, Auflösung, FPS) an die Kamera gesendet werden.\n• PRE: Übergibt alle Parameter sofort beim Öffnen (Pflicht für flüssiges DSHOW).\n• POST: Öffnet die Kamera nackt und setzt Parameter nachträglich (Pflicht für MSMF, da es bei PRE sonst abstürzt).",
    "hit_tolerance": "Empfindlichkeit: Wie stark muss sich ein Pixel verändern (Referenz vs. Live), damit es ein Loch ist. Kleinere Werte = empfindlicher (erkennt auch blasse Löcher).",
    "min_hole_area": "Mindestfläche in Pixeln. Schützt vor winzigem Rauschen und verschobenen Rändern. Erst wenn so viele Pixel verändert sind, gilt es als potenzieller Schuss.",
    #"caliber_radius": "Projektil-Radius (in Pixeln). Extrem wichtig! Definiert die Größe des echten Projektils. Dient als Basis für die Ringwertung, zeichnet die Trefferkreise auf dem HUD und verhindert als Sperr-Radius Doppelzählungen.",
    "ausloeser_durch_erschuetterung": "Bei 'Aktiv' wartet das System auf Bewegung (z.B. Seilzuganlage) und scannt erst, wenn das Bild wieder stillsteht. Spart massiv PC-Ressourcen. Bei statischen Scheiben (z.B. Lasertraining) deaktivieren.",
    "motion_threshold": "Anzahl veränderter Pixel im Bild, ab der eine Erschütterung (Fahrt der Scheibe) erkannt wird. Verhindert das Auslösen durch reines Bildrauschen.",
    "motion_tolerance": "Farb/Helligkeits-Toleranz für die Bewegungserkennung. Reagiert erst auf Pixel, die sich um mehr als diesen Wert ändern.",
    "max_image_change_percent": "Notbremse gegen Standbild/Ruckler. Wenn sich schlagartig mehr als X % des Gesamtbildes ändern (z.B. Hand im Bild), wird die Auswertung blockiert, um das Referenzbild zu schützen.",
    "min_contrast_stddev": "Signalverlust-Schutz (Mindest-Kontrast im Bildkern). Misst den Helligkeits-Kontrast (Standardabweichung im Graustufenbild) in den mittleren 60 % des Kamerabildes. Einfarbige Stand- oder Umschaltbilder (z. B. Grau, Blau oder Schwarz bei AV-Konvertern ohne Signal) liegen nahe 0.0 bis 1.0 und werden vor der Auswertung sowie beim Start zuverlässig ignoriert. Standard: 5.0 (bei kontrastarmen Analog-Kameras oder Scheiben ohne schwarzen Spiegel auf 2.0–3.0 senken; 0.0 = deaktiviert).",
    "erkennungs_methode": "A = Umschließender Kreis, B = Schwerpunkt, C = Smart-Hybrid (Hough-Kreise + minEnclosingCircle). Methode C ist der stark empfohlene Standard.",
    #"hybrid_riss_faktor": "Smart-Hybrid: Ab diesem Vergrößerungsfaktor (bezogen auf den Kaliberradius) wird ein unsauberer Riss an den speziellen Hough-Filter übergeben, um das eigentliche Loch zu finden.",
    #"hybrid_sichel_faktor": "Smart-Hybrid: Löcher, die kleiner als dieser Faktor sind (Sichel-Risse am Rand bestehender Löcher), werden hart gegen echte Treffer aussortiert.",
    "discard_big_hits": "Massive Risse (größer als dieser Faktor) werden als pure Papierzerstörung gewertet, maskiert und nicht als Treffer gezählt.",
    "hough_min_faktor": "Hough-Kreis-Begrenzung: Der kleinstmögliche Radius, nach dem der Algorithmus in einem unsauberen Riss sucht (Faktor bezogen auf caliber_radius).",
    "hough_max_faktor": "Hough-Kreis-Begrenzung: Der größtmögliche Radius, nach dem der Algorithmus sucht.",
    "hough_param1": "Kanten-Erkennung für unsaubere Löcher. Höhere Werte ignorieren weiche Schatten besser.",
    "hough_param2": "Kreis-Strenge. Niedrigere Werte finden leichter Kreise, produzieren aber eventuell mehr Fehlalarme.",
    "blur_kernel_size": "Weichzeichner-Stärke (muss ungerade sein: 3, 5, 7, 9...). Glättet das Bild vor der Analyse. Hohe Werte (z.B. 11) reduzieren Bildrauschen und glätten ausgefranste Kanten, können aber winzige Löcher 'wegbügeln'. Niedrige Werte (z.B. 3) sind präziser, erfordern aber eine absolut scharfe und rauscharme Kamera.",
    "morph_kernel_size": "Filter-Größe: Schließt kleine Lücken in stark ausgefransten Rissen künstlich, bevor die eigentliche Fläche und das Zentrum berechnet werden.",
    "max_aspect_ratio": "Anti-Verschiebungs-Filter: Extrem flache, in die Länge gezogene Risse (z.B. durch Papierverschiebung) werden ab diesem Seitenverhältnis ignoriert.",
    "gesamt_anteil_am_200score": "Gewichtung: Bestimmt, wie stark das rohe, ungefilterte Diff-Bild gegenüber dem neu gestanzten Loch bei der mathematischen Punktebewertung (0-200 Score) gewichtet wird.",
    #"poll_ms": "Bildwiederholrate (Haupttakt) in Millisekunden. 33 ms entspricht ca. 30 FPS. Niedrigere Werte (schneller) belasten die CPU stärker.",
    "stillness_frames": "Wie viele Frames am Stück absolute Ruhe herrschen muss, damit das Bild nach einer Erschütterung wieder als 'stabil' gilt.",
    #"darstellung_ohne_weissabgleich": "Hübscht das Live-Bild für das menschliche Auge auf (mehr Farbe/Kontrast), ohne die eigentliche Erkennung im Hintergrund zu verfälschen.",
    #"debug_alle_bilder_speichern": "Speichert bei JEDEM erkannten Treffer die rohen und gefilterten Bilder im debug_bilder-Ordner ab. Ausschließlich für Entwicklungszwecke!",
    # ---> NEU: Die ausgelagerten Magic Numbers für die Tooltips <---
    "abriss_max_edge_percent": "Abrisskanten-Limit: Eine erkannte Papierkante muss kürzer als dieser prozentuale Anteil des Vollkreis-Umfangs sein (z.B. 0.75 = 75%), um als echter Riss und nicht als geschlossenes Loch (Donut) zu gelten.",
    "grenzwert_hough": "Battle-Royale Eintrittskarte für den Hough-Filter. Der gefundene Kreis muss zu mindestens X % (z. B. 7.0 %) tatsächlich aus einem dunklen Riss im Bild bestehen, um als Treffer-Kandidat zugelassen zu werden.",
    #"grenzwert_abriss": "Battle-Royale Eintrittskarte für die Abrisskante. Da ein perfekter Abriss oft nur aus einem hauchdünnen Sichel-Rand besteht, reicht hier ein sehr kleiner Wert (z. B. 1.0 %), damit der Kandidat zugelassen wird.",
    "abriss_min_hebel": "Stabilitäts-Netz für die Abrisskante. Misst den Abstand (Hebel) in Pixeln zwischen der gefundenen Papierkante und dem Schwerpunkt des Risses. Ist dieser Abstand kleiner als X Pixel (z.B. 3.0), ist der Riss zu klein für eine stabile Richtungspeilung und wird ignoriert.",
    "abriss_base_bonus": "Basis-Bonus für Abrisskanten. Wird dynamisch mit der Rissfläche multipliziert und auf den Score aufgeschlagen, wenn genau eine echte, abgerissene Papierkante gefunden wird.",
    #"early_exit_min_score": "Mindest-Score für perfekte Löcher. Liegt der Radius in der Norm und der Score über diesem Wert, wird die aufwändige Deep-Analysis übersprungen (spart CPU-Ressourcen).",
    #"early_exit_perfect_score": "Makelloser Score: Liegt die Abdeckung über diesem Wert (z.B. 196.0), wird die Form als so perfekt eingestuft, dass die Deep-Analysis selbst bei leichten Radius-Abweichungen übersprungen wird.",
    "min_score_valid": "Fehlalarm-Filter & Early-Exit. Kandidaten, deren Basis-Score unter 20% dieses Wertes liegen (z.B. < 14.0 bei min_score_valid = 70.0), werden sofort verworfen. Finaler Score unter diesem Wert wird ebenfalls nicht gewertet.",
    "clipping_factor_history": "Sperr-Radius für die Historie (Faktor des Kaliber-Radius). Ein neuer Kandidat muss diesen Mindestabstand zu allen ALTEN (bereits bestätigten) Schüssen einhalten, um nicht als Doppelzählung blockiert zu werden.",
    "clipping_factor_current": "Sichel-Duell-Radius (Faktor des Kaliber-Radius). Wenn zwei Kandidaten im SELBEN Frame zu nah beieinander liegen, tritt dieser Filter in Kraft und nur das Fragment mit dem höheren Score überlebt.",
    # ---> NEUE TOOLTIPS <---
    "px_pro_mm": "Kamera-Skalierung: Definiert, wie viele Pixel im Kamerabild genau einem Millimeter auf der echten Zielscheibe entsprechen. Wird beim Kalibrieren per Augenmaß mit dem grünen Ring ermittelt.",
    "caliber_durchmesser": "Offizielles Projektilmaß in Millimetern. Dient als physische Berechnungs-Grundlage für alle Skalierungen, Filter und Ring-Erkennungen.",
    "randaufschlag_cumulative": "Panzer-Sticker-Filter (in Pixeln). Bläst das frisch gefundene Treffer-Loch künstlich auf, bevor es als Schablone in die Zeitlinie (Historie) gestempelt wird. Verschluckt zuverlässig ausgefranste Ränder von alten Schüssen.",
    "max_treffer_je_frame": "Hard-Limit: Wie viele NEUE Treffer darf das System maximal in einem einzigen Bild (Frame) finden? Wert 0 = Unbegrenzt. Schützt vor massivem Bildrauschen.",
    "farb_bonus_aktiv": "Wandfarben-Spion (Chrominanz-Filter). Die Basis-Erkennung berücksichtigt bereits wenn sich die Farben zum Referenzbild geändert hat. Dieser Filter analysiert ZUSÄTZLICH, ob der geänderte Bereich sich in Richtung dem Farbton der Hintergrundfarbe geändert hat. Damit werden z.B. ausgefranste Ränder nicht mehr als Änderung bewertet.",
    "farb_bonus_limit": "Farb-Toleranzbereich (Übergangsfaktor). Dies ist kein harter Grenzwert, sondern bestimmt die Weichheit des Filters. Er regelt, wie stark ein Pixel von der idealen Wandfarbe abweichen darf, bevor er gleitend auf null gedämpft wird. Größere Werte (z. B. 275) machen den Übergang sanfter, sodass auch beschattete, ausgefranste Risse noch anteilig als Treffer gewertet werden.",
    "farb_bonus_kurve": "Gradationskurve für den Farb-Bonus. Ein Exponent (z.B. 2.0). Bestimmt, wie 'aggressiv' sich der Farb-Bonus aufschaukelt, je näher ein Pixel an der reinen Wandfarbe ist.",
    "lens_offset_x": "Horizontale Verschiebung des optischen Linsenzentrums (in Pixeln) relativ zur Bildmitte. Da Kamerasensoren im Gehäuse oft minimal außermittig sitzen oder schräg auf die Scheibe blicken, liegt der Punkt der geringsten Verzerrung selten exakt in der Bildmitte. Wird vom 20-Punkte-Kalibrierungs-Assistenten automatisch ermittelt.",
    "lens_offset_y": "Vertikale Verschiebung des optischen Linsenzentrums (in Pixeln) relativ zur Bildmitte. Bildet zusammen mit 'lens_offset_x' den wahren optischen Ursprung, von dem aus die radiale Linsenverzerrung berechnet wird.",
    "linsen_verzerrung": "Quadratischer Haupt-Koeffizient (r²) der radialen Linsenverzerrung (Fischaugen- / Tonnen- oder Kissenverzerrung). Korrigiert die optische Krümmung des Objektivs. Negative Werte gleichen typische Weitwinkel-Tonnenverzerrungen aus, positive Werte strecken das Raster nach außen.",
    "linsen_verzerrung_r4": "Ordnungs-Koeffizient 4. Grades (r⁴) für den extremen Randbereich der Linse. Arbeitet im Team mit 'linsen_verzerrung' (r²), um komplexe, nicht-lineare Objektivwölbungen am äußeren Rand der Zielscheibe hochpräzise glattzuziehen.",
    "linsen_verzerrung_limit": "Optisches Sicherheits-Korsett (Radius in mm ab Linsenzentrum). Da Polynome 4. Grades (r⁴) außerhalb des kalibrierten Bereichs mathematisch stark ausschlagen ('explodieren') können, schaltet die Engine ab diesem Radius automatisch auf eine geradlinige Tangente (konstante Steigung) um.\n\n💡 Spezialfall 0.0 (Auto-Korsett): Steht der Wert auf 0.0, ist das Limit NICHT unbegrenzt! Das System wählt dann vollautomatisch den Radius des 3er-Rings (bzw. 1er-Rings) der aktiven Zielscheibe als sichere Grenze. (Für ein echtes 'Unbegrenzt' zu Testzwecken einfach einen hohen Wert wie 999.0 eintragen).",
    # ---> NEUE TOOLTIPS FÜR EXPORT & ANZEIGE <---
    "detail_export_aktiv": "Zeigt im Labor in Ansicht 2) die Subpixel-Ergebnisse an. Zudem können alle Battle-Royale-Kandidaten mit Pfeiltaste Up/Down angezeigt werden.\nHINWEIS: Im Live-System lieber ausgeschaltet lassen aus Performancegründen.",
    "serien_gruppierung": "Fasst die Ringwertung im Live-Bild in Serien zusammen (z.B. '3' für 3er-Serien). Bei '0' ist das Feature deaktiviert und alle Schüsse werden fortlaufend nummeriert.",
    "treffer_zoom": "Zoomfaktor bei der Treffererkennung (z.B. 3 = 3x-facher Zoom). Das System zoomt bei einem neuen Schuss automatisch auf das Loch heran, damit der Schütze den Treffer sofort im Detail sieht.",
    "treffer_anzeigedauer": "Anzeigedauer in Sekunden. Bestimmt, wie lange der herangezoomte Treffer auf dem Monitor groß eingeblendet bleibt, bevor das System wieder in die Gesamtansicht der Zielscheibe wechselt.",
    "verschiebungskorrektur": "Zweistufige Bild-Stabilisierung (yes/no). Gleicht leichte Kamerawackler oder ein ungenaues Anhalten der Seilzuganlage automatisch aus – zuerst grob über die Zielscheiben-Ringe, danach pixelgenau über bereits bekannte Schusslöcher als Ankerpunkte.",
    "fps_limit": "Maximale Bildwiederholrate der Benutzeroberfläche (z. B. 30). Begrenzt die CPU-Last bei sehr schnellen Quellen (wie OBS oder lokalen Videos) und ersetzt das alte 'poll_ms'.",
    "kamera_bildrate": "Ziel-Bildrate (FPS) beim Auslesen der Kameraquelle. Bei USB-Kameras ein Wunschwert an den Treiber; bei WINDOW/WIN32-Fensterabgriff bremst dieser Wert die Abfragen aktiv (z. B. auf 10–15 FPS), um Flackern in fremden Kamera-Programmen zu verhindern.",
    "belichtung_links": "Manuelle Kamera-Belichtung für links (analog 'belichtung_rechts'). Erlaubte Werte: 'Standard' (unverändert), 'Auto' oder manuelle Stufen (meist -1 bis -10, kleinere Werte = dunkler/kürzere Belichtungszeit gegen Bewegungsunschärfe). Wird bei Streams, Videos und Fensterabgriff ignoriert.",
    "live_stream": "Aktiviert den integrierten Web-Stream für Zuschauer auf Smartphones oder Tablets im lokalen Netzwerk (yes/no).",
    "live_stream_port": "Netzwerk-Port für den Zuschauer-Webstream (Standard: 8080, Aufruf im Browser über http://<PC-IP>:8080).",
    "live_stream_fps": "Bildwiederholrate für den Zuschauer-Webstream (z. B. 10). Bei 0 ist die Übertragung pausiert.",
    "export_pfad": "Zielordner für den WM-Shot-Export (lokaler Pfad oder Netzlaufwerk, z. B. savegames/wmshot_export).",
}


DATENSTRUKTUR_TEXT = """Ein Blick unter die Haube: Wo speichert das System was?

Obwohl du fast alles bequem über die Programmoberfläche steuern kannst, ist es gut zu wissen, wie die Datenstruktur im Hintergrund arbeitet.

📄 config.ini
Die Hauptkonfigurationsdatei im Hauptordner. Hier speichert das System alle Einstellungen (Kameras, Erkennung, Anzeige). Wenn du im Menü "Erweiterte Einstellungen" etwas änderst, wird es direkt hier hineingeschrieben. 

📂 debug_bilder/ (Der Live-Puffer)
Das Kurzzeitgedächtnis des Live-Systems. Hier speichert TargetVision das aktuelle Referenzbild, die Startmasken und die Differenzbilder des *laufenden* Matches. Speichert man ein Match oder macht einen Reset, räumt das System diesen Ordner automatisch auf.

📄 zielscheiben.json
Die Datenbank für die Ring-Durchmesser (in Millimetern). Wenn dein Schützenverein eine völlig neue, exotische Scheibe nutzt, kannst du sie hier mit einem Texteditor anlegen. Sie erscheint dann automatisch in den Dropdown-Menüs.

📂 savegames/
Hier liegen alle deine gespeicherten Erfolge:
- highscore.json: Die "Bestenliste". Sie speichert nur die reinen Text-Daten (Namen, Ringe, Datum), damit die Highscore-Tabelle blitzschnell laden kann.
- logs/ (Die Match-Archive): Für jedes gespeicherte Match wird hier ein ZIP (z.B. MATCH000042.zip) abgelegt. Dieses ZIP enthält die Zeitlinie aller Schüsse (match.json), einen Snapshot der Einstellungen und alle Kamerabilder. Das ist die Datei, die du später im Labor analysieren kannst.
- rec/ (Video-Aufnahmen): Hier landen deine mit dem Rec-Button aufgezeichneten MP4-Videos (benannt nach Datum und Uhrzeit). Der Video-Zeitraffer im Labor findet das passende Video zu einem geladenen Match hier automatisch.


📂 labor_export/ (Die Transit-Zone)
Der Maschinenraum für das "Live-Tuning". Wenn du aus dem Live-System ins Labor wechselst, packt das System alle Live-Bilder in eine "Live_Tuning_Bridge.zip" und legt sie hier ab.
Klickst du im Labor auf "Übernehmen", generiert es die "Live_Tuning_Handover.zip". Das Live-System wacht auf, schluckt diese neue Datei, aktualisiert sich und löscht die Handover-Datei danach spurlos. Zudem findest du hier automatische Vorher/Nachher-Backups, falls du dich bei den Parametern verrannt hast.

📂 testcases/
Wenn du im Labor ein Match absolut perfektionierst und als "Golden Master" (Als Test-Case exportieren) abspeicherst, landet das fertige, unabhängige ZIP-Paket in diesem Ordner.
"""
LABOR_TEXT = """🔬 Das Labor: Dein Werkzeugkasten & Deine Zeitmaschine

Das Labor hat zwei verschiedene Betriebs-Modi:

[ 1 ] Stand-Alone Modus (Der Schrauber)
Startest du das Labor ohne ein Match, bearbeitest du direkt die globale config.ini. Alles, was du speicherst, gilt für zukünftige Matches am Schießstand.

[ 2 ] ZIP-Paket laden (Die Sandbox)
Lädst du ein historisches Match, siehst du die Parameter von damals. Du kannst gefahrlos testen ("Was wäre wenn...?"). Es geht nichts kaputt, da alles nur im RAM berechnet wird.
Achtung: Wenn Du jetzt "Einstellungen Speichern" verwendest, dann  nimmst du die aktuell sichtbaren Einstellungen und überschreibst damit gnadenlos dein Live-System für die Zukunft!

--- 🎮 STEUERUNG (Maus & Tastatur) ---
• Mausrad: Rein- und Rauszoomen
• L-Klick + Ziehen: Das Bild verschieben (Panning)
• Strg + L-Klick + Ziehen: Rahmen-Zoom aufziehen
• R-Klick (oder M-Klick): Zoom zurücksetzen & Zentrieren
• W, A, S, D: Zielscheiben-Zentrum manuell Pixel für Pixel verschieben
• ESC: Bricht Röntgenblick, VAR-Modus und Rahmen-Zoom ab

--- 🎯 SCHUSS-ANALYSE & RÖNTGENBLICK ---
• L-Klick auf einen Schuss: Aktiviert den Röntgen-Scan (Zeigt Frame-Nummer und berechnete Kreise).
• Strg + L-Klick auf einen Schuss: 🚀 Zeitreise! Springt direkt zu dem Bild, in dem dieser Schuss gefallen ist.

--- 👑 BATTLE ROYALE (VAR-Modus) ---
⚠️ WICHTIG: Funktioniert nur, wenn unter "Erweiterte Einstellungen" der Parameter "detail_export_aktiv" eingeschaltet ist!
• Drücke [Pfeil Rauf] oder [Pfeil Runter]: Blättert live durch alle verworfenen und siegreichen Kandidaten (Hough, Schwerpunkt, Abrisskante) eines Schusses.

--- 👁️ DIE 5 ANSICHTEN (Rechtes Bild) ---
1) Diff-Bild: Das frisch isolierte Loch (ohne alte Treffer).
2) Diff-Gesamt: Die "Schweizer Käse" Maske (Alle Löcher übereinander).
3) Überlagerung: Kamerabild gemixt mit der Maske.
4) Raw-Diff: Die ungeschminkte Wahrheit VOR der Filterung.
5) Rohes Bild: Das reine Kamerabild aus dem ZIP.

--- 🎬 MATCH-VIDEO FÜR WHATSAPP (ZEITRAFFER) ---
Du möchtest ein komplettes Match als kompaktes Video verschicken, bei dem die Pausen im Zeitraffer laufen und jeder Treffer in Echtzeit zu sehen ist?

1. Aufnahme starten: Im Live-System mit LINKSKLICK auf den "Rec"-Button klicken (nimmt die komplette Oberfläche inkl. Anzeige auf; Rechtsklick nimmt nur das rohe Kamerabild auf).
2. Match starten: Wie gewohnt die Zielscheibe per Reset-Button als Referenz setzen und schießen.
3. Beenden & Speichern: Nach dem letzten Schuss zuerst die Aufnahme stoppen, danach das Match wie gewohnt speichern.
4. Video kürzen: Das gespeicherte Match im Labor öffnen und oben über "⚙️ Werkzeuge → 🎬 Video-Zeitraffer" das Tool starten. Match-Daten und das passende Video aus savegames/rec/ werden automatisch geladen und synchronisiert.
5. Export: Einfach auf "Video erstellen (FFmpeg)" klicken – die fertige, stark komprimierte MP4-Datei liegt direkt neben der Originalaufnahme.

💡 Tipp: Falls ein Treffer im Video fehlt oder der Versatz bei alten Aufnahmen nicht passt, kannst du fehlende Stellen über "Lücken vorschlagen" ergänzen oder den Offset über die Videovorschau mit einem Klick neu ausrichten.

--- ⌛def process_and_display(self): ---
Haupt-Pipeline des Labors für den Bildwechsel (Zeitreise) und die Analyse.

Diese Funktion orchestriert den gesamten Labor-Ablauf, wenn der Nutzer
im UI einen neuen Frame (Bild-Index) auswählt oder die Kamera wechselt.
Sie simuliert den Zustand der Zielscheibe bis zum gewählten Frame ("Time-Travel")
und bereitet alle Bildschichten (Layers) für den Renderer auf.

Ablauf im Detail:
-----------------
1. Aufräumen & Setup:
   - Stoppt den VAR-Modus (Subpixel-Analyse), falls aktiv.
   - Synchronisiert die aktive Kamera (Links/Rechts) und leert alte Geister-Treffer.
   - Berechnet einmalig den offiziellen Wettkampf-Radius in Pixeln (official_radius_px) 
     aus der Config, um CPU-Zyklen beim Rendern zu sparen.
     
2. Sonderfall Frame 0 (Referenzbild):
   - Ist der Index 0, wird keine Treffererkennung gestartet.
   - Es werden lediglich die sauberen Referenzbilder und (falls vorhanden) 
     eine kumulierte Startmaske (fortgesetztes Match) geladen.
   - Die Anzeige der Treffer in der GUI wird auf "- keine -" gesetzt.
   - Die Renderer-Pipeline wird direkt aufgerufen und die Funktion beendet.
     
3. Initialisierung der Analyse-Engine (Index > 0):
   - Dummy-Instanzen für DateiManager und StateManager werden erzeugt.
     Diese Dummy-Klassen fangen die Dateisystem-Aufrufe der Engine ab 
     und lenken sie in den Arbeitsspeicher (RAM) um.
   - Die echte 'TargetDetector'-Instanz wird gestartet und mit den Dummys gefüttert.
   - Das Kalibrierungszentrum aus den Original-Metadaten wird wiederhergestellt.
     
4. Time-Travel Simulation (Zeitreise):
   - Die Engine verarbeitet unsichtbar alle Bilder in chronologischer Reihenfolge
     (Frame 1 bis Ziel-Frame), um die Schuss-Historie (kumulative Maske) korrekt 
     aufzubauen.
   - Für das aktuell sichtbare Ziel-Frame werden saubere Log-Ausgaben erzeugt
     und alle gefundenen Treffer ('shots') mit der aktuellen Frame-Nummer gestempelt.
     
5. Visualisierung & GUI-Update:
   - Die Scores der im Ziel-Frame neu erkannten Treffer werden formatiert 
     und in die grüne Score-Box der GUI geschrieben.
   - Diff-Bilder und Masken werden aus den Dummys extrahiert.
   - Die Bild-Elemente werden für den Renderer vorbereitet (Layering):
     * Layer 1 (Grün): Alte, bereits im Frame vorhandene Treffer.
     * Layer 2 (Gelb): Original-Treffer aus der JSON (zur optischen Kontrolle, falls aktiv).
     * Layer 3 (Rot): Der brandneu erkannte Treffer in diesem Frame (Fokus).
     
6. Matrix-Simulation & Farb-Bonus (Ansicht 4):
   - Um Ansicht 4 (Raw-Filter) korrekt darstellen zu können, simuliert das Labor 
     den Subtraktions- und Thresholding-Prozess der Engine nach.
   - Falls der Farb-Bonus aktiviert ist, wird die euklidische Distanz 
     im normalisierten RGB-Raum (Chrominanz) berechnet und der Multiplikator 
     für das Rausch-Plateau angewendet.
   - Die berechneten Matrizen ('raw_diff', 'thresh_raw', 'history_mask') werden
     als 'last_'-Attribute gespeichert, damit der Renderer oder das Maus-Fadenkreuz 
     (für Echtzeit-Werte) jederzeit darauf zugreifen können.
     
7. Abschluss:
   - Aufruf von 'self.renderer.update_image_display()', um alle gesammelten
     und vorbereiteten Daten auf das Canvas zu zeichnen.
"""

# =========================================================================
# GUI: DAS HILFE-FENSTER
# =========================================================================

class HelpWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("TargetVision DeLübs - Hilfe & Handbuch")
        self.root.geometry("850x650")
        
        # Tabs erstellen
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        self.tab_erste_schritte = ttk.Frame(self.notebook)
        self.tab_labor = ttk.Frame(self.notebook) # <--- NEU
        self.tab_lexikon = ttk.Frame(self.notebook)
        self.tab_datenstruktur = ttk.Frame(self.notebook) # <--- NEU
        
        self.notebook.add(self.tab_erste_schritte, text=" 📖 Erste Schritte ")
        self.notebook.add(self.tab_labor, text=" 🔬 Das Labor ") # <--- NEU
        self.notebook.add(self.tab_lexikon, text=" ⚙️ Parameter-Lexikon ")
        self.notebook.add(self.tab_datenstruktur, text=" 📁 Dateien & Ordner ")
        
        self.build_erste_schritte()
        self.build_labor() # <--- NEU
        self.build_lexikon()
        self.build_datenstruktur()
        
    def build_erste_schritte(self):
        # ---> FIX: Frame und Scrollbar für das Textfeld <---
        frame = tk.Frame(self.tab_erste_schritte)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        scrollbar = ttk.Scrollbar(frame, orient="vertical")
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        txt = tk.Text(frame, wrap=tk.WORD, font=("Arial", 11), padx=15, pady=15, bg="#f9f9f9", yscrollcommand=scrollbar.set)
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=txt.yview)
        
        txt.insert(tk.END, ERSTE_SCHRITTE_TEXT)
        txt.config(state=tk.DISABLED) # Nur lesen!
    
    def build_labor(self):
        frame = tk.Frame(self.tab_labor)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        scrollbar = ttk.Scrollbar(frame, orient="vertical")
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        txt = tk.Text(frame, wrap=tk.WORD, font=("Arial", 11), padx=15, pady=15, bg="#f9f9f9", yscrollcommand=scrollbar.set)
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=txt.yview)
        
        txt.insert(tk.END, LABOR_TEXT)
        txt.config(state=tk.DISABLED)
    
    def build_lexikon(self):
        # Scrollbarer Bereich für das Lexikon
        canvas = tk.Canvas(self.tab_lexikon, borderwidth=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self.tab_lexikon, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas)

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas_window = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(canvas_window, width=e.width))
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # ---> NEU: Wir nutzen ein Grid (Tabelle) für perfekte Ausrichtung! <---
        tk.Label(scrollable_frame, text="Erklärung der wichtigsten Einstellungs-Werte:", 
                 font=("Arial", 12, "bold")).grid(row=0, column=0, columnspan=2, sticky=tk.W, pady=(10, 15), padx=10)
        
        # Spalte 1 (die Erklärungen) darf sich ausdehnen
        scrollable_frame.grid_columnconfigure(1, weight=1)
        
        for i, (key, description) in enumerate(PARAMETER_LEXIKON.items(), start=1):
            # Spalte 0: Der Parameter-Name
            lbl_key = tk.Label(scrollable_frame, text=key, font=("Consolas", 11, "bold"), fg="#2980b9", anchor=tk.NW)
            lbl_key.grid(row=i, column=0, sticky=tk.NW, padx=(10, 15), pady=8)
            
            # Spalte 1: Die Erklärung
            lbl_desc = tk.Label(scrollable_frame, text=description, font=("Arial", 10), justify=tk.LEFT, wraplength=450, anchor=tk.NW)
            lbl_desc.grid(row=i, column=1, sticky=tk.NW, padx=(0, 10), pady=8)

        # ---> Globales Mausrad-Scrolling (Rekursives Binding) <---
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

    def build_datenstruktur(self):
        frame = tk.Frame(self.tab_datenstruktur)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        scrollbar = ttk.Scrollbar(frame, orient="vertical")
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        txt = tk.Text(frame, wrap=tk.WORD, font=("Arial", 11), padx=15, pady=15, bg="#fdfdfd", yscrollcommand=scrollbar.set)
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=txt.yview)
        
        txt.insert(tk.END, DATENSTRUKTUR_TEXT)
        txt.config(state=tk.DISABLED) # Nur lesen!

if __name__ == "__main__":
    root = tk.Tk()
    app = HelpWindow(root)
    root.mainloop()