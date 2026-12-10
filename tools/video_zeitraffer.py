import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime

# --- KONFIGURATION ---
VORLAUF_SEK = 2.0      # Sekunden VOR dem Treffer (Normalgeschwindigkeit)
FENSTER_DAUER = 10.0   # Gesamtdauer in Normalgeschwindigkeit (hier: -2s bis +8s)
SPEED_FAKTOR = 4.0     # Geschwindigkeit dazwischen (z.B. 4.0 = 4x schneller)
CRF_WERT = 23          # Komprimierung (23 = Standard, höher = kleinere Datei)

def get_offset_seconds(video_path, start_zeit_str):
    """Berechnet den Zeitversatz zwischen Videostart (Dateiname) und Match-Start."""
    match = re.search(r'_(\d{8})_(\d{6})', os.path.basename(video_path))
    if not match:
        print("Hinweis: Konnte Startzeit nicht aus Dateinamen lesen. Nutze Offset = 0s.")
        return 0.0
    
    vid_dt = datetime.strptime(match.group(1) + match.group(2), "%Y%m%d%H%M%S")
    match_dt = datetime.strptime(start_zeit_str, "%d.%m.%y %H:%M:%S")
    offset = (match_dt - vid_dt).total_seconds()
    return max(0.0, offset)

def build_intervals(timeline, offset):
    """Erstellt und verschmilzt überlappende Normalgeschwindigkeits-Fenster."""
    raw_intervals = []
    for entry in timeline:
        t_video = entry["t"] + offset
        start = max(0.0, t_video - VORLAUF_SEK)
        end = start + FENSTER_DAUER
        raw_intervals.append((start, end))
    
    raw_intervals.sort()
    merged = []
    for start, end in raw_intervals:
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    return merged

def process_video(video_path, json_path):
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    offset = get_offset_seconds(video_path, data["metadata"]["start_zeit"])
    normal_intervals = build_intervals(data["timeline"], offset)
    print(f"Berechneter Offset: {offset:.1f}s | Gefundene Treffer-Fenster: {len(normal_intervals)}")

    # FFmpeg Filter-Graph bauen
    filter_parts = []
    concat_inputs = []
    idx = 0
    current_pos = 0.0

    for start, end in normal_intervals:
        # 1. Zeitraffer-Abschnitt VOR dem Trefferfenster
        if start > current_pos:
            filter_parts.append(
                f"[0:v]trim=start={current_pos:.3f}:end={start:.3f},"
                f"setpts=(PTS-STARTPTS)/{SPEED_FAKTOR}[v{idx}];"
            )
            concat_inputs.append(f"[v{idx}]")
            idx += 1

        # 2. Normalgeschwindigkeit WÄHREND des Trefferfensters
        filter_parts.append(
            f"[0:v]trim=start={start:.3f}:end={end:.3f},"
            f"setpts=PTS-STARTPTS[v{idx}];"
        )
        concat_inputs.append(f"[v{idx}]")
        idx += 1
        current_pos = end

    # 3. Rest des Videos nach dem letzten Treffer im Zeitraffer
    filter_parts.append(
        f"[0:v]trim=start={current_pos:.3f},"
        f"setpts=(PTS-STARTPTS)/{SPEED_FAKTOR}[v{idx}];"
    )
    concat_inputs.append(f"[v{idx}]")
    idx += 1

    # Alles zusammenfügen
    filter_parts.append(f"{''.join(concat_inputs)}concat=n={idx}:v=1:a=0[outv]")
    filter_script = "\n".join(filter_parts)

    base, ext = os.path.splitext(video_path)
    output_path = f"{base}_fast_small{ext}"

    # Filter in temporäre Datei schreiben (verhindert Windows-Befehlslängen-Limits)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
        tf.write(filter_script)
        filter_file = tf.name

    try:
        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-filter_complex_script", filter_file,
            "-map", "[outv]",
            "-vcodec", "libx264",
            "-crf", str(CRF_WERT),
            "-preset", "fast",
            output_path
        ]
        print(f"Starte FFmpeg... Ausgabe: {output_path}")
        subprocess.run(cmd, check=True)
        print("Fertig!")
    finally:
        if os.path.exists(filter_file):
            os.remove(filter_file)

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Aufruf: python video_zeitraffer.py <Video.mp4> <match.json>")
        sys.exit(1)
    process_video(sys.argv[1], sys.argv[2])