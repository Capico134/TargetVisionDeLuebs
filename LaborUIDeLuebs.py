import os
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from HandbuchDeLuebs import PARAMETER_LEXIKON
from LaborContextDeLuebs import LaborContext

# ==========================================
# TOOLTIP-KLASSE FÜR DIE GUI
# ==========================================
class ToolTip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip_window = None
        self.show_id = None
        self.hide_id = None
        
        self.widget.bind("<Enter>", self.enter_widget)
        self.widget.bind("<Leave>", self.leave_widget)
        self.widget.bind("<ButtonPress>", self.hide, add="+")
    
    def hide(self, event=None):
        if self.show_id:
            self.widget.after_cancel(self.show_id)
            self.show_id = None
        self.cancel_hide()
        if self.tip_window:
            self.tip_window.destroy()
            self.tip_window = None
        
    def enter_widget(self, event=None):
        self.cancel_hide()
        if not self.tip_window:
            self.show_id = self.widget.after(500, self.show)
            
    def leave_widget(self, event=None):
        if self.show_id:
            self.widget.after_cancel(self.show_id)
            self.show_id = None
        self.schedule_hide()
        
    def enter_tooltip(self, event=None):
        self.cancel_hide()
        
    def leave_tooltip(self, event=None):
        self.schedule_hide()
        
    def schedule_hide(self):
        self.cancel_hide()
        self.hide_id = self.widget.after(200, self.hide)
        
    def cancel_hide(self):
        if self.hide_id:
            self.widget.after_cancel(self.hide_id)
            self.hide_id = None
            
    def show(self):
        if self.tip_window or not self.text:
            return

        widget = self.widget
        x = widget.winfo_rootx()
        y = widget.winfo_rooty() + widget.winfo_height() + 6

        self.tip_window = tw = tk.Toplevel(widget)
        tw.wm_overrideredirect(True)
        tw.attributes("-topmost", True)

        label = tk.Label(
            tw,
            text=self.text,
            justify=tk.LEFT,
            background="#ffffe0",
            relief=tk.SOLID,
            borderwidth=1,
            font=("Arial", 10),
            wraplength=350,
            padx=6,
            pady=6,
        )
        label.pack()

        tw.update_idletasks()
        tip_w = tw.winfo_reqwidth()
        tip_h = tw.winfo_reqheight()

        screen_w = widget.winfo_screenwidth()
        screen_h = widget.winfo_screenheight()

        # Falls unten kein Platz mehr ist, oberhalb des Buttons anzeigen
        if y + tip_h > screen_h - 8:
            alt_y = widget.winfo_rooty() - tip_h - 6
            if alt_y >= 8:
                y = alt_y

        # Horizontal im sichtbaren Bereich halten
        if x + tip_w > screen_w - 8:
            x = max(8, screen_w - tip_w - 8)
        if x < 8:
            x = 8

        tw.wm_geometry(f"+{int(x)}+{int(y)}")

        tw.bind("<Enter>", self.enter_tooltip)
        tw.bind("<Leave>", self.leave_tooltip)
        label.bind("<Enter>", self.enter_tooltip)
        label.bind("<Leave>", self.leave_tooltip)
        

# ==========================================
# DER UI-BAUMEISTER
# ==========================================
class LaborUIBuilder:
    def __init__(self, app):
        """Der Baumeister erhält Zugriff auf das Zentralhirn (app)"""
        self.app = app

    def make_slider(self, parent, label_text, tk_var, from_, to_, res=1, section="Erkennung", key=None, force_odd=False, tooltip_key=None, hide_scale=False):
        """Hilfsfunktion für Slider mit direkter Eingabe, Reset und Live-Data-Binding"""
        if key:
            self.app.registered_sliders[key] = tk_var  
            
        frame = tk.Frame(parent)
        frame.pack(fill=tk.X, pady=2)
        
        lbl = tk.Label(frame, text=label_text, width=25, anchor="w")
        lbl.pack(side=tk.LEFT)
        
        t_key = tooltip_key if tooltip_key else key
        if t_key and t_key in PARAMETER_LEXIKON:
            ToolTip(lbl, PARAMETER_LEXIKON[t_key])
        
        is_float = isinstance(tk_var, tk.DoubleVar)
        vcmd = self.app.vcmd_float if is_float else self.app.vcmd_int
        
        # Das Entry bekommt für High-Precision-Werte etwas mehr Platz (z.B. Breite 14), 
        # damit man lange Dezimalzahlen wie -0.0001418 komplett sieht!
        entry_width = 14 if is_float and hide_scale else 8
        entry = tk.Entry(frame, width=entry_width, justify="right", validate="key", validatecommand=vcmd)
        entry.pack(side=tk.RIGHT, padx=(5, 0))
        entry.insert(0, str(tk_var.get()))
        
        def scale_cmd(val_str):
            if hide_scale: return
            if getattr(scale, '_ignore_cmd', False):
                return
            try:
                v = int(float(val_str)) if isinstance(tk_var, tk.IntVar) else float(val_str)
                old_val = tk_var.get()
                
                if force_odd and isinstance(tk_var, tk.IntVar):
                    if v == 0:
                        pass
                    elif v % 2 == 0:
                        if v < old_val:
                            v = max(int(from_), v - 1)
                        else:
                            v = min(int(to_), v + 1)
                        
                if old_val != v:
                    tk_var.set(v)
                    self.app.on_param_change()
                elif int(float(val_str)) != v:
                    scale._ignore_cmd = True
                    scale.set(v)
                    scale._ignore_cmd = False
            except ValueError:
                pass

        # Skala nur erzeugen, wenn hide_scale False ist!
        scale = None
        if not hide_scale:
            scale = tk.Scale(frame, from_=from_, to_=to_, resolution=res, orient=tk.HORIZONTAL, command=scale_cmd, showvalue=0)
            scale._ignore_cmd = True
            scale.set(tk_var.get())
            scale._ignore_cmd = False
            scale.pack(side=tk.RIGHT, fill=tk.X, expand=True)
        
        def apply_entry_val(event=None):
            try:
                # Hier greift jetzt die exakte Konvertierung (Float behält jede Dezimalstelle!)
                val = int(float(entry.get())) if isinstance(tk_var, tk.IntVar) else float(entry.get())
                
                if force_odd and isinstance(tk_var, tk.IntVar):
                    if val != 0 and val % 2 == 0:
                        val += 1
                        
                if val != tk_var.get():
                    tk_var.set(val)
                    self.app.on_param_change(force=True)
            except ValueError:
                pass 
                
            entry.delete(0, tk.END)
            entry.insert(0, str(tk_var.get()))

            if event and hasattr(event, 'keysym') and event.keysym == 'Return':
                self.app.root.focus_set()

        entry.bind('<Return>', apply_entry_val)
        entry.bind('<FocusOut>', apply_entry_val)
        
        def sync_entry(*args):
            if self.app.root.focus_get() != entry:
                entry.delete(0, tk.END)
                # Zeigt im Entry immer den exakten, ungeschnittenen Wert an!
                entry.insert(0, str(tk_var.get()))
                
            if not hide_scale and scale:
                scale._ignore_cmd = True
                scale.set(tk_var.get())
                scale._ignore_cmd = False
                
            var_key = str(tk_var)
            if hasattr(self.app, 'original_values') and var_key in self.app.original_values:
                # Vergleich mit Toleranz für Floats, damit winzige Sensor-Abweichungen nicht ruckeln
                val_current = tk_var.get()
                val_orig = self.app.original_values[var_key]
                is_changed = (val_current != val_orig) if not is_float else (abs(val_current - val_orig) > 1e-15)
                
                if is_changed:
                    lbl.config(fg="#e74c3c", font=("Segoe UI", 9, "bold"))
                    if not lbl.cget("text").startswith("*"):
                        lbl.config(text=f"* {label_text}")
                else:
                    lbl.config(fg="black", font=("Segoe UI", 9, "normal")) 
                    lbl.config(text=label_text)
                
        tk_var.trace_add("write", sync_entry)

        if key:
            def sync_to_config(*args):
                if getattr(self.app, 'package_data', None) and self.app.package_data.get('config'):
                    parser = self.app.package_data['config']
                    if not parser.has_section(section):
                        parser.add_section(section)
                    parser.set(section, key, str(tk_var.get()))
            tk_var.trace_add("write", sync_to_config)

        def reset_to_original(event):
            self.app.root.focus_set()
            var_key = str(tk_var)
            if hasattr(self.app, 'original_values') and var_key in self.app.original_values:
                tk_var.set(self.app.original_values[var_key])
                self.app.on_param_change(force=True)
            return "break" 
                
        if not hide_scale and scale:
            scale.bind('<Button-2>', reset_to_original)
        lbl.bind('<Button-2>', reset_to_original)
        entry.bind('<Button-2>', reset_to_original)

    def setup_ui(self):
        # TOP FRAME
        top_frame = tk.Frame(self.app.root, pady=10, padx=10)
        top_frame.pack(fill=tk.X)
        
        btn_load = tk.Button(top_frame, text="📦 ZIP-Paket laden", command=self.app.load_zip, bg="#f5b041", fg="black", font=("Arial", 10, "bold"))
        btn_load.pack(side=tk.LEFT, padx=(1.5, 0))
        ToolTip(btn_load, "Lädt ein gespeichertes Match-Archiv (.zip) aus dem 'savegames/logs' Ordner. Ideal, um alte Schüsse mit neuen Parametern zu simulieren.")

        btn_export = tk.Button(top_frame, text="💾 Test-Case-Export", command=self.app.export_test_case, bg="#2980b9", fg="white", font=("Arial", 10, "bold"))
        btn_export.pack(side=tk.LEFT, pady=5, padx=(15, 15))
        ToolTip(btn_export, "Exportiert das aktuell geladene Match inkl. aller manueller Korrekturen als neuen 'Golden Master' in den 'testcases' Ordner.")
        
        apply_split = tk.Frame(top_frame)
        apply_split.pack(side=tk.LEFT, pady=5, padx=(0, 15))


        #START EINSTELLUNGEN SPEICHER!!!!!!!!!!!!!!!!!!!!!
        self.app.btn_apply = tk.Button(
            apply_split, text="✅ Einstellungen speichern",
            command=self.app.apply_to_live, bg="#27ae60", fg="white", font=("Arial", 10, "bold")
        )
        self.app.btn_apply.pack(side=tk.LEFT)
        ToolTip(self.app.btn_apply, "Öffnet die Änderungs-Auswahl und schreibt gewählte Werte in die aktive config.ini deines Systems.")

        btn_cfg_menu = tk.Menubutton(
            apply_split, text="▾", relief=tk.RAISED,
            bg="#219150", fg="white", font=("Arial", 10, "bold"), padx=4
        )
        btn_cfg_menu.pack(side=tk.LEFT, fill=tk.Y)
        ToolTip(btn_cfg_menu, "Config-Dateien (.ini) laden oder den aktuellen Stand als .ini sichern.")

        #cfg_menu = tk.Menu(btn_cfg_menu, tearoff=0, font=("Arial", 10))
        #btn_cfg_menu.config(menu=cfg_menu)
        #cfg_menu.add_command(label="📂 Config-Datei laden (.ini)...", command=self.app.load_config_ini)
        #cfg_menu.add_command(label="💾 Config-Datei sichern unter (.ini)...", command=self.app.save_config_ini_as)
        cfg_menu = tk.Menu(btn_cfg_menu, tearoff=0, font=("Arial", 10))
        rename_menu = tk.Menu(cfg_menu, tearoff=0, font=("Arial", 10))
        del_menu = tk.Menu(cfg_menu, tearoff=0, font=("Arial", 10))
        btn_cfg_menu.config(menu=cfg_menu)
        cfg_menu.add_command(label="📂 Config-Datei laden (.ini)...", command=self.app.load_config_ini)
        cfg_menu.add_command(label="💾 Config-Datei sichern unter (.ini)...", command=self.app.save_config_ini_as)

        def rename_config_file(filepath, filename):
            base_name = os.path.splitext(filename)[0]
            new_input = simpledialog.askstring(
                "Config-Datei umbenennen",
                f"Neuer Name für '{filename}':\n(Endung .ini wird automatisch ergänzt)",
                initialvalue=base_name,
                parent=self.app.root
            )
            if new_input is None:
                return

            new_name = new_input.strip().rstrip(". ")
            if not new_name:
                messagebox.showwarning("Ungültiger Name", "Der Dateiname darf nicht leer sein.", parent=self.app.root)
                return

            invalid_chars = '<>:"/\\|?*'
            if any(c in new_name or ord(c) < 32 for c in invalid_chars if c in new_name) or any(ord(c) < 32 for c in new_name):
                messagebox.showwarning(
                    "Ungültiger Name",
                    f"Der Dateiname darf keines dieser Zeichen enthalten:\n{invalid_chars}",
                    parent=self.app.root
                )
                return

            if not new_name.lower().endswith(".ini"):
                new_name += ".ini"

            if new_name == filename:
                return

            new_path = os.path.join(os.path.dirname(filepath), new_name)
            if os.path.exists(new_path) and new_name.lower() != filename.lower():
                messagebox.showwarning(
                    "Datei existiert bereits",
                    f"Eine Datei mit dem Namen '{new_name}' existiert bereits.",
                    parent=self.app.root
                )
                return

            try:
                os.rename(filepath, new_path)
                self.app.print_log("SYSTEM", f"✏️ Config-Datei umbenannt: {filename} -> {new_name}")
            except Exception as e:
                messagebox.showerror("Fehler", f"Konnte Datei nicht umbenennen:\n{e}", parent=self.app.root)

        def delete_config_file(filepath, filename):
            if not messagebox.askyesno(
                "Config-Datei löschen",
                f"Möchtest du diese gespeicherte Konfiguration wirklich dauerhaft löschen?\n\n{filename}",
                icon="warning"
            ):
                return
            try:
                os.remove(filepath)
                self.app.print_log("SYSTEM", f"🗑️ Config-Datei gelöscht: {filename}")
            except Exception as e:
                messagebox.showerror("Fehler", f"Konnte Datei nicht löschen:\n{e}")

        cfg_parse_cache = {}  # filepath -> (mtime, ConfigParser)

        def _configs_equal(saved_cfg, target_cfg):
            # Einseitig: Alle in der gespeicherten .ini enthaltenen Werte müssen im Ziel übereinstimmen
            # (bleibt dadurch abwärtskompatibel bei neuen Parametern nach Updates und konsistent mit load_config_ini)
            return not LaborContext._diff_configs(saved_cfg, target_cfg)

        #def _configs_equal(cfg_a, cfg_b):
        #    return (
        #        not LaborContext._diff_configs(cfg_a, cfg_b)
        #        and not LaborContext._diff_configs(cfg_b, cfg_a)
        #    )

        def populate_cfg_menu():
            # Offene Eingaben in Entry-Feldern zuerst übernehmen
            try:
                self.app.root.focus_set()
                self.app.root.update_idletasks()
            except Exception:
                pass

            # Alles ab Index 2 (hinter Laden / Sichern) frisch aufbauen
            last_idx = cfg_menu.index(tk.END)
            if last_idx is not None and last_idx >= 2:
                cfg_menu.delete(2, tk.END)

            cfg_menu.add_separator()
            cfg_menu.add_command(
                label="Gespeicherte config.ini-Dateien  (🟢 Live | 🔵 Labor)",
                state=tk.DISABLED
            )

            cfg_dir = self.app.dm.CONFIGS_FOLDER
            ini_files = []
            if os.path.isdir(cfg_dir):
                try:
                    with os.scandir(cfg_dir) as it:
                        for entry in it:
                            if entry.is_file() and entry.name.lower().endswith(".ini"):
                                mtime = entry.stat().st_mtime
                                ini_files.append((mtime, entry.name))
                    # Neueste zuerst; bei gleichem Zeitstempel alphabetisch
                    ini_files.sort(key=lambda x: (-x[0], x[1].lower()))
                except OSError:
                    ini_files = []

            if not ini_files:
                cfg_menu.add_command(label="   (noch keine Dateien vorhanden)", state=tk.DISABLED)
                return

            # Aktuelle Stände für den 100%-Abgleich einmalig holen
            try:
                live_cfg = self.app.dm.read_config_readonly()
            except Exception:
                live_cfg = None
            labor_cfg = (getattr(self.app, 'package_data', None) or {}).get('config')

            max_items = 25
            rename_menu.delete(0, tk.END)
            del_menu.delete(0, tk.END)

            for mtime, fname in ini_files[:max_items]:
                full_path = os.path.abspath(os.path.join(cfg_dir, fname))
                display_name = fname if len(fname) <= 42 else f"{fname[:39]}..."
                date_str = datetime.fromtimestamp(mtime).strftime("%d.%m.%Y")

                # Gespeicherte INI aus Cache holen oder frisch einlesen
                cached = cfg_parse_cache.get(full_path)
                if cached and cached[0] == mtime:
                    saved_cfg = cached[1]
                else:
                    try:
                        saved_cfg = self.app.dm.read_config_readonly(full_path, apply_legacy=True)
                    except Exception:
                        saved_cfg = None
                    cfg_parse_cache[full_path] = (mtime, saved_cfg)

                is_live = False
                is_labor = False
                if saved_cfg and saved_cfg.sections():
                    if live_cfg and live_cfg.sections():
                        is_live = _configs_equal(saved_cfg, live_cfg)
                    if labor_cfg and labor_cfg.sections():
                        is_labor = _configs_equal(saved_cfg, labor_cfg)

                if is_live and is_labor:
                    prefix, status_tag, fg_color = "✅ ", "[Live & Labor]  ", "#1e8449"
                elif is_live:
                    prefix, status_tag, fg_color = "🟢 ", "[Live aktiv]  ", "#27ae60"
                elif is_labor:
                    prefix, status_tag, fg_color = "🔵 ", "[Labor aktiv]  ", "#2980b9"
                else:
                    prefix, status_tag, fg_color = "   ", "", None

                cmd_kwargs = {
                    "label": f"{prefix}{display_name}",
                    "accelerator": f"{status_tag}({date_str})",
                    "command": lambda p=full_path: self.app.load_config_ini(p),
                }
                if fg_color:
                    cmd_kwargs["foreground"] = fg_color

                cfg_menu.add_command(**cmd_kwargs)
                rename_menu.add_command(
                    label=display_name, accelerator=f"({date_str})",
                    command=lambda p=full_path, n=fname: rename_config_file(p, n)
                )
                del_menu.add_command(
                    label=display_name, accelerator=f"({date_str})",
                    command=lambda p=full_path, n=fname: delete_config_file(p, n)
                )

            if len(ini_files) > max_items:
                cfg_menu.add_command(
                    label=f"   … und {len(ini_files) - max_items} weitere (über 'Laden...' öffnen)",
                    state=tk.DISABLED
                )

            cfg_menu.add_separator()
            cfg_menu.add_cascade(label="✏️ Datei umbenennen", menu=rename_menu)
            cfg_menu.add_cascade(label="🗑️ Datei löschen", menu=del_menu)

        cfg_menu.config(postcommand=populate_cfg_menu)
        #ENDE EINSTELLUNGEN SPEICHER!!!!!!!!!!!!!!!!!!!!!
        
        btn_erweiterte_einstellungen = tk.Button(top_frame, text="Erweiterte Einstellungen", 
                                   command=self.open_all_settings_dialog, bg="#34495e", fg="white", font=("Arial", 10, "bold"))
        btn_erweiterte_einstellungen.pack(side=tk.LEFT, pady=5)
        ToolTip(btn_erweiterte_einstellungen, "Öffnet ein Fenster mit tiefgreifenden Systemeinstellungen (Kameras, Crop, FPS, etc.). Warnung: Werden sofort aktiv!")
        
        self.app.color_picker_active = False
        self.app.calib_mode_active = False
        self.app.calib_points = []
        
        # ---> NEU: Das aufgeräumte Zahnrad-Menü für Werkzeuge <---
        self.app.btn_tools = tk.Menubutton(top_frame, text="⚙️ Werkzeuge", relief=tk.RAISED, bg="#8e44ad", fg="white", font=("Arial", 10, "bold"), padx=10)
        self.app.btn_tools.pack(side=tk.LEFT, padx=(15, 0))
        # ---> NEU: Unsichtbarer Multifunktions-Frame für kontextbezogene Aktionen <---
        self.app.context_action_frame = tk.Frame(top_frame)
        
        ToolTip(self.app.btn_tools, "Öffnet das Werkzeug-Menü (Farbpipette, Kalibrierung, Härtetest, Handbuch, etc.)")
        
        tool_menu = tk.Menu(self.app.btn_tools, tearoff=0, font=("Arial", 10))
        self.app.btn_tools.config(menu=tool_menu)
        
        ## Monkey-Patch für den Farbe-Picken-Button, damit er das Menü rot färbt!
        #def new_toggle_color():
        #    self.app.color_picker_active = not getattr(self.app, 'color_picker_active', False)
        #    if self.app.color_picker_active:
        #        self.app.btn_tools.config(bg="#e74c3c", text="🔴 Klick ins Bild...")
        #        self.app.lbl_image.config(cursor="crosshair")
        #    else:
        #        self.app.btn_tools.config(bg="#8e44ad", text="⚙️ Werkzeuge")
        #        self.app.lbl_image.config(cursor="")
        #self.app.toggle_color_picker = new_toggle_color
        self.app.btn_pick_color = self.app.btn_tools  # Dummy Zuweisung gegen Crashes
        
        tool_menu.add_command(label="🎨 Farbe picken", command=self.app.toggle_color_picker)
        tool_menu.add_command(label="📏 Kalibrierungs-Assistent", command=self.app.start_calibration_assist)
        tool_menu.add_command(label="📊 Abweichungen vergleichen", command=self.app.show_comparison)
        tool_menu.add_command(label="🔍 Match-Integrität prüfen", command=self.app.start_match_integrity)
        tool_menu.add_command(label="🎬 Video-Zeitraffer", command=self.app.start_video_zeitraffer)  # <--- NEU
        tool_menu.add_separator()
        # ---> NEU: Der Kamera-Härtetest direkt aus dem Menü! <---
        tool_menu.add_command(label="🎥 Kamera-Härtetest", command=self.app.start_kamera_test)
        tool_menu.add_separator()
        tool_menu.add_command(label="⚙️ Erweiterte Einstellungen", command=self.open_all_settings_dialog)
        
        def open_handbuch():
            import subprocess
            subprocess.Popen(["python", "HandbuchDeLuebs.py"])
        tool_menu.add_command(label="📘 Handbuch öffnen", command=open_handbuch)
        

        
        self.app.lbl_coords = tk.Label(top_frame, text="Maus nicht im Bild", font=("Consolas", 12, "bold"), fg="#3498db")
        self.app.lbl_coords.pack(side=tk.RIGHT, padx=15)
        
        # MAIN FRAME
        main_frame = tk.Frame(self.app.root, padx=10, pady=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        self.app.image_frame = tk.LabelFrame(main_frame, text=" Zoom: 1.0x  |  Rad: Zoom  |  L-Klick: Bewegen  |  R-Klick: Reset  |  M-Klick: Zentrieren  |  Strg+Ziehen: Rahmen  |  Warte auf ZIP... ", bg="#222222", fg="white")
        self.app.image_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        
        self.app.paned_window = tk.PanedWindow(self.app.image_frame, orient=tk.VERTICAL, sashwidth=9, sashrelief=tk.RAISED, bg="#555555")
        self.app.paned_window.pack(fill=tk.BOTH, expand=True)

        self.app.img_container = tk.Frame(self.app.paned_window, bg="#222222")
        
        self.app.lbl_image = tk.Label(self.app.img_container, text="Warte auf ZIP-Datei...", bg="#222222", fg="gray", font=("Arial", 14))
        self.app.lbl_image.place(x=0, y=0, anchor=tk.NW)
        
        self.app.lbl_image.bind('<Motion>', self.app.on_mouse_move)
        self.app.lbl_image.bind('<Leave>', self.app.on_mouse_leave)
        self.app.lbl_image.bind('<MouseWheel>', self.app.nav_ctrl.on_mouse_scroll)
        self.app.lbl_image.bind('<Button-4>', self.app.nav_ctrl.on_mouse_scroll)
        self.app.lbl_image.bind('<Button-5>', self.app.nav_ctrl.on_mouse_scroll)
        
        # Standard Drag & Drop (Verschieben)
        self.app.lbl_image.bind('<ButtonPress-1>', self.app.nav_ctrl.on_drag_start)
        self.app.lbl_image.bind('<B1-Motion>', self.app.nav_ctrl.on_drag_motion)
        self.app.lbl_image.bind('<ButtonRelease-1>', self.app.nav_ctrl.on_drag_stop)
        
        # ---> DER FIX: Wir zwingen Tkinter, beim Box-Zoom NUR die speziellen Funktionen aufzurufen 
        # und ignorieren die normalen Motion-Events komplett! <---
        self.app.lbl_image.bind('<Control-ButtonPress-1>', self.app.nav_ctrl.on_zoom_box_start)
        self.app.lbl_image.bind('<Shift-ButtonPress-1>', self.app.nav_ctrl.on_zoom_box_start)
        self.app.lbl_image.bind('<Control-B1-Motion>', self.app.nav_ctrl.on_zoom_box_motion)
        self.app.lbl_image.bind('<Shift-B1-Motion>', self.app.nav_ctrl.on_zoom_box_motion)
        self.app.lbl_image.bind('<Control-ButtonRelease-1>', self.app.nav_ctrl.on_zoom_box_stop)
        self.app.lbl_image.bind('<Shift-ButtonRelease-1>', self.app.nav_ctrl.on_zoom_box_stop)
        
        self.app.lbl_image.bind('<Button-3>', self.app.nav_ctrl.reset_view)
        self.app.lbl_image.bind('<Button-2>', self.app.nav_ctrl.center_on_last_shot)
        
        self.app.log_container = tk.Frame(self.app.paned_window)
        self.app.log_text = tk.Text(self.app.log_container, height=12, bg="#1e1e1e", fg="#00ff00", font=("Consolas", 10))
        # =====================================================================
        # ---> DER FIX: Monospace-Schriftart erzwingen (für saubere Tabellen) <---
        # =====================================================================
        # Fallback auf Courier, falls Consolas auf dem System nicht existiert
        self.app.log_text.configure(font=("Consolas", 10, "normal"))
        # Ein Tag definieren, das wir für alles verwenden, um sicherzugehen
        self.app.log_text.tag_configure("mono", font=("Consolas", 10, "normal"))
        
        # =====================================================================
        # ---> NEU: STRG+A zum schnellen Markieren des gesamten Logs <---
        # =====================================================================
        def select_all_log(event):
            event.widget.tag_add(tk.SEL, "1.0", tk.END)
            event.widget.mark_set(tk.INSERT, "1.0")
            event.widget.see(tk.INSERT)
            return "break" # Blockiert das sture Standard-Verhalten von Tkinter
        self.app.log_text.bind("<Control-a>", select_all_log)
        self.app.log_text.bind("<Control-A>", select_all_log)
        
        # =====================================================================
        # ---> ELA FIX: Log-Scrollen per Mausrad/Bild-Tasten <---
        # =====================================================================
        def scroll_log_mouse(event):
            # Prüfen ob der Fokus im Textfeld ist, ansonsten ignorieren
            if self.app.root.focus_get() != self.app.log_text:
                return
            if event.num == 4 or getattr(event, 'delta', 0) > 0:
                self.app.log_text.yview_scroll(-1, "units")
            elif event.num == 5 or getattr(event, 'delta', 0) < 0:
                self.app.log_text.yview_scroll(1, "units")
            return "break"
            
        def scroll_log_page(event, direction):
            if self.app.root.focus_get() != self.app.log_text:
                return
            self.app.log_text.yview_scroll(direction, "pages")
            return "break"
            
        def scroll_log_home_end(event, position):
            if self.app.root.focus_get() != self.app.log_text:
                return
            # Tkinter Text widgets need a specific format, we can use the 'see' method
            # but yview_moveto is more direct. 0.0 is top, 1.0 is bottom.
            self.app.log_text.yview_moveto(position)
            return "break"

        # Mausrad (Windows/Mac)
        self.app.log_text.bind("<MouseWheel>", scroll_log_mouse)
        # Mausrad (Linux X11)
        self.app.log_text.bind("<Button-4>", scroll_log_mouse)
        self.app.log_text.bind("<Button-5>", scroll_log_mouse)
        
        # Bild-Auf/Bild-Ab
        self.app.log_text.bind("<Prior>", lambda e: scroll_log_page(e, -1))
        self.app.log_text.bind("<Next>", lambda e: scroll_log_page(e, 1))
        
        # Pos1/Ende
        self.app.log_text.bind("<Home>", lambda e: scroll_log_home_end(e, 0.0))
        self.app.log_text.bind("<End>", lambda e: scroll_log_home_end(e, 1.0))
        
        # =====================================================================
        # ---> ELA FIX: Der dunkle ttk-Scrollbalken (Windows überlisten) <---
        # =====================================================================
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")
            
        style.configure("Dark.Vertical.TScrollbar",
            background="#444444",       # Dunkelgrauer Griff
            troughcolor="#1e1e1e",      # Schiene (wie Textfeld)
            bordercolor="#1e1e1e",      # Kein Rahmen
            arrowcolor="white",         # Weiße Pfeile
            width=11                    # Schmaler
        )
        
        # ---> NEU: Dropdowns im Einstellungs-Fenster wieder hell machen! <---
        style.configure("TCombobox",
            fieldbackground="white",    # Innenfeld weiß
            background="#e0e0e0",       # Dropdown-Button hellgrau
            foreground="black",         # Schrift schwarz
            arrowcolor="black"          # Pfeil schwarz
        )
        
        # =====================================================================
        # ---> DER FIX: Den hartnäckigen Readonly-Zustand überschreiben! <---
        # =====================================================================
        style.map("TCombobox",
            fieldbackground=[("readonly", "white")],
            selectbackground=[("readonly", "white"), ("focus", "#0078D7")],
            selectforeground=[("readonly", "black"), ("focus", "white")]
        )
        
        self.app.log_scrollbar = ttk.Scrollbar(
            self.app.log_container,
            orient="vertical",
            command=self.app.log_text.yview,
            style="Dark.Vertical.TScrollbar"
        )
        self.app.log_text.config(yscrollcommand=self.app.log_scrollbar.set)
        
        # Packen von Log und Scrollbar in den gemeinsamen log_container
        self.app.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.app.log_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Dem PanedWindow die Container hinzufügen
        self.app.paned_window.add(self.app.img_container, stretch="always")
        self.app.paned_window.add(self.app.log_container, stretch="never")
        
        # RECHTS: Steuerpult
        control_frame = tk.Frame(main_frame, width=400)
        control_frame.pack(side=tk.RIGHT, fill=tk.Y)
        
        # ==========================================================
        # ---> DER KAMERA-UMSCHALTER <---
        # ==========================================================
        cam_frame = tk.LabelFrame(control_frame, text=" Aktive Kamera ", pady=5, padx=5)
        cam_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.app.active_camera_var = tk.StringVar(value="left") # <--- HIER WAR DER FEHLER
        
        self.app.rb_cam_left = tk.Radiobutton(cam_frame, text="Kamera Links", variable=self.app.active_camera_var, value="left", command=self.app.switch_camera)
        self.app.rb_cam_left.pack(side=tk.LEFT, expand=True)
        
        self.app.rb_cam_right = tk.Radiobutton(cam_frame, text="Kamera Rechts", variable=self.app.active_camera_var, value="right", command=self.app.switch_camera)
        self.app.rb_cam_right.pack(side=tk.LEFT, expand=True)
        
        nav_frame = tk.LabelFrame(control_frame, text=" Bild-Navigation ", pady=10, padx=10)
        nav_frame.pack(fill=tk.X, pady=(0, 15))
        
        self.app.btn_first = tk.Button(nav_frame, text="<<", state=tk.DISABLED, command=self.app.first_shot, width=3)
        self.app.btn_first.pack(side=tk.LEFT, padx=(0, 2))
        self.app.btn_prev = tk.Button(nav_frame, text="◀ Zurück", state=tk.DISABLED, command=self.app.prev_shot, width=8)
        self.app.btn_prev.pack(side=tk.LEFT)
        
        self.app.shot_nav_frame = tk.Frame(nav_frame)
        self.app.shot_nav_frame.pack(side=tk.LEFT, expand=True)
        tk.Label(self.app.shot_nav_frame, text="Bild ", font=("Arial", 10, "bold")).pack(side=tk.LEFT)
        
        self.app.shot_jump_var = tk.StringVar(value="-") # <--- DIESE ZEILE EINFÜGEN!
        
        self.app.entry_shot_jump = tk.Entry(self.app.shot_nav_frame, textvariable=self.app.shot_jump_var, width=4, font=("Arial", 10, "bold"), justify="center")
        self.app.entry_shot_jump.pack(side=tk.LEFT)
        self.app.entry_shot_jump.bind('<Return>', self.app.jump_to_shot)
        self.app.lbl_shot_total = tk.Label(self.app.shot_nav_frame, text=" / -", font=("Arial", 10, "bold"))
        self.app.lbl_shot_total.pack(side=tk.LEFT)
        
        self.app.btn_last = tk.Button(nav_frame, text=">>", state=tk.DISABLED, command=self.app.last_shot, width=3)
        self.app.btn_last.pack(side=tk.RIGHT, padx=(2, 0))
        self.app.btn_next = tk.Button(nav_frame, text="Weiter ▶", state=tk.DISABLED, command=self.app.next_shot, width=8)
        self.app.btn_next.pack(side=tk.RIGHT)
        
        view_outer_frame = tk.Frame(control_frame)
        view_outer_frame.pack(fill=tk.X, pady=(0, 15))
        
        view_frame = tk.LabelFrame(view_outer_frame, text=" Rechte Bildhälfte ", pady=10, padx=10)
        view_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        tk.Radiobutton(view_frame, text="1) Diff-Bild", variable=self.app.view_mode_var, value=1, command=self.app.renderer.update_image_display).pack(anchor=tk.W)
        tk.Radiobutton(view_frame, text="2) Diff-Gesamt", variable=self.app.view_mode_var, value=2, command=self.app.renderer.update_image_display).pack(anchor=tk.W)
        tk.Radiobutton(view_frame, text="3) Überlagerung", variable=self.app.view_mode_var, value=3, command=self.app.renderer.update_image_display).pack(anchor=tk.W)
        tk.Radiobutton(view_frame, text="4) Raw-Diff", variable=self.app.view_mode_var, value=4, command=self.app.renderer.update_image_display).pack(anchor=tk.W)
        rb_view5 = tk.Radiobutton(view_frame, text="5) Rohes Bild (ausgerichtet)", variable=self.app.view_mode_var, value=5, command=self.app.renderer.update_image_display)
        rb_view5.pack(anchor=tk.W)
        ToolTip(rb_view5, "Scharfes Originalbild, exakt um den Shift-Vektor ausgerichtet (deckungsgleich mit Ringen & Treffern).")

        rb_view6 = tk.Radiobutton(view_frame, text="6) Original (unverschoben)", variable=self.app.view_mode_var, value=6, command=self.app.renderer.update_image_display)
        rb_view6.pack(anchor=tk.W)
        ToolTip(rb_view6, "Unverschobenes Originalbild zur Shift-Diagnose (unterscheidet sich von Ansicht 5 nur bei aktiver Verschiebungskorrektur).")

        rb_view7 = tk.Radiobutton(view_frame, text="7) Engine-Brille (Blur+Norm)", variable=self.app.view_mode_var, value=7, command=self.app.renderer.update_image_display)
        rb_view7.pack(anchor=tk.W)
        ToolTip(rb_view7, "Zeigt exakt das vorverarbeitete Bild, das die Engine sieht: Gauß-Blur + 3-Kanal-Abgleich + Shift.")
        
        # ---> NEU: Checkboxen direkt in den Sichtbereich hochgezogen! <---
        tk.Frame(view_frame, height=2, bd=1, relief=tk.SUNKEN).pack(fill=tk.X, pady=10)
        
        self.app.show_target_rings_var = tk.BooleanVar(value=False)
        tk.Checkbutton(view_frame, text="🎯 Ringe einblenden", 
                       variable=self.app.show_target_rings_var, fg="#27ae60", font=("Arial", 9, "bold"),
                       command=lambda: self.app.renderer.update_image_display(full_rebuild=True)).pack(anchor=tk.W, pady=(0, 2))

        self.app.show_orig_hits_var = tk.BooleanVar(value=False)
        tk.Checkbutton(view_frame, text="🟡 Original-Treffer einblenden", 
                       variable=self.app.show_orig_hits_var, fg="#f1c40f", font=("Arial", 9, "bold"),
                       command=lambda: self.app.renderer.update_image_display(full_rebuild=True)).pack(anchor=tk.W)

        self.app.score_frame = tk.LabelFrame(view_outer_frame, text=" Ringwertung (Live) ", pady=10, padx=10)
        self.app.score_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5, 0))
        
        self.app.lbl_current_scores = tk.Label(self.app.score_frame, text="-", justify=tk.LEFT, anchor="nw", font=("Consolas", 12, "bold"), fg="#27ae60")
        self.app.lbl_current_scores.pack(fill=tk.BOTH, expand=True)
        
        param_outer_frame = tk.LabelFrame(control_frame, text=" Erkennungs-Parameter (Live) ", pady=5, padx=5)
        param_outer_frame.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(param_outer_frame, borderwidth=0, highlightthickness=0)
        scrollbar = tk.Scrollbar(param_outer_frame, orient="vertical", command=canvas.yview)
        param_frame = tk.Frame(canvas)
        
        param_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas_window = canvas.create_window((0, 0), window=param_frame, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(canvas_window, width=e.width))
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.app.calib_outer_frame = tk.LabelFrame(param_frame, text=" Kalibrierung: Kamera Links ", pady=5, padx=5, fg="#2980b9", font=("Arial", 10, "bold"))
        self.app.calib_outer_frame.pack(fill=tk.X, pady=(5, 10))
        
        # ---> HIER HABEN DIE DREI VARIABLEN GEFEHLT <---
        self.app.calib_x_var = tk.DoubleVar(value=5.0)
        self.app.calib_y_var = tk.DoubleVar(value=5.0)
        self.app.calib_linsen_verzerrung_var = tk.DoubleVar(value=0.0) 
        self.app.calib_linsen_verzerrung_r4_var = tk.DoubleVar(value=0.0)
        self.app.calib_lens_offset_x_var = tk.IntVar(value=0)
        self.app.calib_lens_offset_y_var = tk.IntVar(value=0)
        self.app.calib_linsen_verzerrung_limit_var = tk.DoubleVar(value=0.0) # <--- NEU
        
        self.make_slider(self.app.calib_outer_frame, "Pixel pro mm (X):", self.app.calib_x_var, 1.0, 30.0, 0.00001, key=None, tooltip_key="px_pro_mm")
        self.make_slider(self.app.calib_outer_frame, "Pixel pro mm (Y):", self.app.calib_y_var, 1.0, 30.0, 0.00001, key=None, tooltip_key="px_pro_mm")
        self.make_slider(self.app.calib_outer_frame, "Linsen-Offset X:", self.app.calib_lens_offset_x_var, -900, 900, 1, key=None, tooltip_key="lens_offset_x")
        self.make_slider(self.app.calib_outer_frame, "Linsen-Offset Y:", self.app.calib_lens_offset_y_var, -900, 900, 1, key=None, tooltip_key="lens_offset_y")
        self.make_slider(self.app.calib_outer_frame, "Optisches Limit (mm):", self.app.calib_linsen_verzerrung_limit_var, 0.0, 250.0, 0.01, key=None, tooltip_key="linsen_verzerrung_limit")
        # ---> HIER GREFT AB SOFORT DIE VOLE PRÄZISION OHNE SCALE-BESCHNITT! <---
        self.make_slider(self.app.calib_outer_frame, "Linsen-Verzerr.:", self.app.calib_linsen_verzerrung_var, -0.01, 0.01, 0.0, key=None, tooltip_key="linsen_verzerrung", hide_scale=True)
        self.make_slider(self.app.calib_outer_frame, "Linsen-r4 (Rand):", self.app.calib_linsen_verzerrung_r4_var, -0.0005, 0.0005, 0.0, key=None, tooltip_key="linsen_verzerrung_r4", hide_scale=True)
        
        
        def sync_calib_config(*args):
            if getattr(self.app, 'package_data', None) and self.app.package_data.get('config'):
                parser = self.app.package_data['config']
                side = self.app.active_camera_var.get()
                seite_str = "links" if side == 'left' else "rechts"
                
                if not parser.has_section('Kameras'): parser.add_section('Kameras')
                
                parser.set('Kameras', f'px_pro_mm_x_{seite_str}', str(self.app.calib_x_var.get()))
                parser.set('Kameras', f'px_pro_mm_y_{seite_str}', str(self.app.calib_y_var.get()))
                parser.set('Kameras', f'linsen_verzerrung_{seite_str}', str(self.app.calib_linsen_verzerrung_var.get()))
                parser.set('Kameras', f'linsen_verzerrung_{seite_str}_r4', str(self.app.calib_linsen_verzerrung_r4_var.get()))
                parser.set('Kameras', f'lens_offset_x_{seite_str}', str(self.app.calib_lens_offset_x_var.get()))
                parser.set('Kameras', f'lens_offset_y_{seite_str}', str(self.app.calib_lens_offset_y_var.get()))
                parser.set('Kameras', f'linsen_verzerrung_limit_{seite_str}', str(self.app.calib_linsen_verzerrung_limit_var.get())) # <--- NEU
                
                self.app.on_param_change()
                
        self.app.calib_x_var.trace_add("write", sync_calib_config)
        self.app.calib_y_var.trace_add("write", sync_calib_config)
        self.app.calib_linsen_verzerrung_var.trace_add("write", sync_calib_config) 
        self.app.calib_linsen_verzerrung_r4_var.trace_add("write", sync_calib_config)
        self.app.calib_lens_offset_x_var.trace_add("write", sync_calib_config)
        self.app.calib_lens_offset_y_var.trace_add("write", sync_calib_config)
        self.app.calib_linsen_verzerrung_limit_var.trace_add("write", sync_calib_config) # <--- NEU
        
        tk.Label(param_frame, text="--- Engine Parameter ---", fg="#3498db").pack(pady=(5, 5))
        
        self.make_slider(param_frame, "hit_tolerance:", self.app.hit_tolerance_var, 1, 300, key="hit_tolerance")
        self.make_slider(param_frame, "min_hole_area:", self.app.min_hole_area_var, 5, 500, key="min_hole_area")
        self.make_slider(param_frame, "caliber_durchmesser (mm):", self.app.caliber_durchmesser_var, 3.00, 10.00, res=0.01, key="caliber_durchmesser")
        tk.Label(param_frame, text="--- Hybrid & Hough Faktoren ---", fg="#3498db").pack(pady=(10, 5))
        self.make_slider(param_frame, "discard_big_hits:", self.app.discard_big_hits_var, 1.5, 5.0, 0.1, key="discard_big_hits")
        self.make_slider(param_frame, "grenzwert_hough:", self.app.grenzwert_hough_var, 0.0, 20.0, 0.5, key="grenzwert_hough") 
        self.make_slider(param_frame, "hough_min_faktor:", self.app.hough_min_faktor_var, 0.5, 1.0, 0.01, key="hough_min_faktor")
        self.make_slider(param_frame, "hough_max_faktor:", self.app.hough_max_faktor_var, 1.0, 2.0, 0.01, key="hough_max_faktor")
        self.make_slider(param_frame, "hough_param1 (Kanten):", self.app.hough_param1_var, 10, 100, key="hough_param1")
        self.make_slider(param_frame, "hough_param2 (Strenge):", self.app.hough_param2_var, 1, 20, key="hough_param2")
        tk.Label(param_frame, text="--- Bild-Filterung ---", fg="#3498db").pack(pady=(10, 5))
        # Für den Blur-Kernel (Startet bei 1 -> 1, 3, 5, 7...)
        self.make_slider(param_frame, "blur_kernel_size:", self.app.blur_kernel_size_var, 1, 31, key="blur_kernel_size", force_odd=True)
        self.make_slider(param_frame, "randaufschlag_cumulative:", self.app.randaufschlag_cumulative_var, 0, 10, key="randaufschlag_cumulative")
        # ---> DER FIX FÜR DEN MORPH-KERNEL (Startet bei 1, damit res=2 -> 1,3,5,7 macht) <---
        # Die 0 (Abschalten) holen wir uns über das Textfeld!
        self.make_slider(param_frame, "morph_kernel_size:", self.app.morph_kernel_var, 0, 15, key="morph_kernel_size", force_odd=True)
        self.make_slider(param_frame, "max_aspect_ratio (Sichel):", self.app.max_aspect_ratio_var, 1.5, 6.0, 0.1, key="max_aspect_ratio")
        tk.Label(param_frame, text="--- Score-Gewichtung ---", fg="#3498db").pack(pady=(10, 5))
        self.make_slider(param_frame, "gesamt_anteil (Raw):", self.app.gesamt_anteil_am_200score_var, 0.1, 0.9, 0.001, key="gesamt_anteil_am_200score")
        tk.Label(param_frame, text="--- Heuristik & Limits ---", fg="#3498db").pack(pady=(10, 5))
        self.make_slider(param_frame, "abriss_max_edge_percent:", self.app.abriss_max_edge_percent_var, 0.4, 1.5, 0.01, key="abriss_max_edge_percent")
        self.make_slider(param_frame, "abriss_base_bonus:", self.app.abriss_base_bonus_var, 0.0, 30.0, 0.5, key="abriss_base_bonus")
        self.make_slider(param_frame, "abriss_min_hebel (px):", self.app.abriss_min_hebel_var, 0.0, 10.0, 0.5, key="abriss_min_hebel") 
        self.make_slider(param_frame, "grenzwert_abriss (%):", self.app.grenzwert_abriss_var, 0.0, 20.0, 0.1, key="grenzwert_abriss")
        self.make_slider(param_frame, "min_score_valid (Discard):", self.app.min_score_valid_var, 10.0, 150.0, 1.0, key="min_score_valid")
        tk.Label(param_frame, text="--- Anti-Doppelzählung ---", fg="#3498db").pack(pady=(10, 5))
        self.make_slider(param_frame, "clipping_factor_history:", self.app.clipping_factor_history_var, 0.05, 1.5, 0.01, key="clipping_factor_history")
        self.make_slider(param_frame, "clipping_factor_current:", self.app.clipping_factor_current_var, 0.5, 2.0, 0.01, key="clipping_factor_current")
        self.make_slider(param_frame, "max_treffer_je_frame:", self.app.max_treffer_je_frame_var, 0, 10, key="max_treffer_je_frame")
        tk.Label(param_frame, text="--- Anti-Weiß Filter (Farb-Bonus) ---", fg="#3498db").pack(pady=(10, 5))
        
        base_text_farb = "🟢 farb_bonus_aktiv"
        chk_farb = tk.Checkbutton(param_frame, text=base_text_farb, variable=self.app.farb_bonus_aktiv_var)
        chk_farb.pack(anchor=tk.W)
        self.app.registered_sliders["farb_bonus_aktiv"] = self.app.farb_bonus_aktiv_var
        
        if "farb_bonus_aktiv" in PARAMETER_LEXIKON:
            ToolTip(chk_farb, PARAMETER_LEXIKON["farb_bonus_aktiv"])
        
        def sync_farb_config(*args):
            if getattr(self.app, 'package_data', None) and self.app.package_data.get('config'):
                parser = self.app.package_data['config']
                if not parser.has_section('Erkennung'): parser.add_section('Erkennung')
                val_str = "yes" if self.app.farb_bonus_aktiv_var.get() else "no"
                parser.set('Erkennung', "farb_bonus_aktiv", val_str)
                self.app.on_param_change()
                
            var_key = str(self.app.farb_bonus_aktiv_var)
            if hasattr(self.app, 'original_values') and var_key in self.app.original_values:
                if self.app.farb_bonus_aktiv_var.get() != self.app.original_values[var_key]:
                    chk_farb.config(fg="#e74c3c", font=("Segoe UI", 9, "bold"), text=f"* {base_text_farb}")
                else:
                    chk_farb.config(fg="black", font=("Segoe UI", 9, "normal"), text=base_text_farb)
                    
        self.app.farb_bonus_aktiv_var.trace_add("write", sync_farb_config)

        def reset_farb_to_original(event):
            var_key = str(self.app.farb_bonus_aktiv_var)
            if hasattr(self.app, 'original_values') and var_key in self.app.original_values:
                self.app.farb_bonus_aktiv_var.set(self.app.original_values[var_key])
                self.app.on_param_change(force=True)
            return "break" 
            
        chk_farb.bind('<Button-2>', reset_farb_to_original)
        
        self.make_slider(param_frame, "farb_bonus_limit (Distanz):", self.app.farb_bonus_limit_var, 50.0, 750.0, 5.0, key="farb_bonus_limit")
        self.make_slider(param_frame, "farb_bonus_kurve (Exponent):", self.app.farb_bonus_kurve_var, 1.0, 5.0, 0.1, key="farb_bonus_kurve")
        
        tk.Checkbutton(param_frame, text="💾 Simulations-Bilder exportieren", 
                       variable=self.app.export_images_var, fg="#00aaff").pack(anchor=tk.W, pady=(15, 0))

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

        _bind_scroll_recursive(canvas)
        _bind_scroll_recursive(param_frame)
        
        self.app.root.bind('<Left>', self.app.safe_prev_shot)
        self.app.root.bind('<Right>', self.app.safe_next_shot)
        # ---> NEU: Tasten-Bindings für das Battle Royale VAR <---
        self.app.root.bind('<Up>', lambda e: self.app.toggle_var_mode(1))
        self.app.root.bind('<Down>', lambda e: self.app.toggle_var_mode(-1))

        for key_char in ['w', 'a', 's', 'd', 'W', 'A', 'S', 'D']:
            self.app.root.bind(f'<{key_char}>', self.app.nudge_center)
            
        # ---> NEU: Backspace global binden für saubere Struktur <---
        self.app.root.bind('<BackSpace>', lambda e: self.app.undo_calibration_click())

        def release_focus(event):
            try:
                valid_classes = ('Entry', 'TEntry', 'Spinbox', 'TSpinbox', 'TCombobox', 'Text', 'Listbox', 'Treeview', 'Scrollbar', 'TScrollbar')
                if event.widget.winfo_class() not in valid_classes:
                    if event.widget != self.app.lbl_image:
                        # ---> DER FIX: Fokus bleibt in dem Fenster (Toplevel), in das geklickt wurde! <---
                        target_win = event.widget.winfo_toplevel()
                        target_win.focus_set()
            except AttributeError:
                pass
        self.app.root.bind_all('<Button-1>', release_focus, add="+")

        # ---> DER FIX: Kombiniertes und intelligentes ESC-Binding <---
        def handle_escape(event):
            self.app.root.focus_set()
            
            # 1. Sonderfall: Wenn der Kalibrierungs-Assistent läuft!
            if getattr(self.app, 'calib_mode_active', False):
                if self.app.calib_points:
                    # Wenn schon Punkte geklickt wurden -> einen Schritt zurück
                    self.app.undo_calibration_click()
                else:
                    # Wenn noch 0 Punkte da sind -> Kalibrierung komplett abbrechen
                    self.app.cancel_calibration()
                return # WICHTIG: Danach abbrechen, damit ESC hier nicht andere Overlays schließt!
            
            # 2. Reguläres Verhalten für den Rest des Programms
            self.app.nav_ctrl.abort_zoom_box(event)
            
            if hasattr(self.app, 'clear_var_mode'):
                self.app.clear_var_mode()
                
            self.app.clear_highlight()
            
        self.app.root.bind_all('<Escape>', handle_escape, add="+")

    def open_all_settings_dialog(self):
        """Öffnet ein dynamisches Fenster mit allen ERWEITERTEN Werten aus der aktuellen config.ini."""
        if not getattr(self.app, 'package_data', None) or not self.app.package_data.get('config'):
            messagebox.showwarning("Fehler", "Es ist kein ZIP-Paket geladen!")
            return

        parser = self.app.package_data['config']

        ignore_keys = set(self.app.registered_sliders.keys())
        ignore_keys.add('caliber_radius') 
        ignore_keys.update([
            'px_pro_mm_x_links', 'px_pro_mm_y_links', 'linsen_verzerrung_links', 'linsen_verzerrung_links_r4',
            'px_pro_mm_x_rechts', 'px_pro_mm_y_rechts', 'linsen_verzerrung_rechts', 'linsen_verzerrung_rechts_r4',
            'lens_offset_x_links', 'lens_offset_y_links', 'linsen_verzerrung_limit_links',
            'lens_offset_x_rechts', 'lens_offset_y_rechts', 'linsen_verzerrung_limit_rechts'
        ])

        dialog = tk.Toplevel(self.app.root)
        dialog.title("Erweiterte Einstellungen (Live Data-Binding)")
        
        sf = self.app.root.winfo_fpixels('1i') / 96.0
        w = int(550 * sf)
        
        # Tatsächliche Bildschirmhöhe ermitteln, um Abschneiden zu verhindern
        screen_h = dialog.winfo_screenheight()
        target_h = min(int(850 * sf), int(screen_h * 0.85))
        
        dialog.geometry(f"{w}x{target_h}")
        
        dialog.transient(self.app.root)  
        dialog.focus_force()     

        info_frame = tk.Frame(dialog, bg="#fff3cd", bd=1, relief=tk.SOLID)
        info_frame.pack(fill=tk.X, padx=10, pady=(10, 0))
        info_lbl = tk.Label(info_frame, 
                            text="⚠️ WICHTIGER HINWEIS:\nTiefe Systemeinstellungen (wie Kameraänderungen oder Vollbild)\nwerden erst nach einem Neustart von TargetVision aktiv!",
                            bg="#fff3cd", fg="#856404", font=("Arial", 9), justify=tk.CENTER)
        info_lbl.pack(padx=5, pady=5)

        canvas = tk.Canvas(dialog, borderwidth=0, highlightthickness=0)
        scrollbar = tk.Scrollbar(dialog, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas)

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas_window = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(canvas_window, width=e.width))
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        targets = list(self.app.dm.load_targets().keys()) if self.app.dm.load_targets() else ["Luftgewehr_10m"]

        # =========================================================================
        # ---> DER FIX: Scrollrad-Hijacking HIER GLOBAL für alle Dropdowns definieren <---
        # =========================================================================
        def block_cb_scroll(event):
            if event.num == 4 or getattr(event, 'delta', 0) > 0:
                canvas.yview_scroll(-1, "units")
            elif event.num == 5 or getattr(event, 'delta', 0) < 0:
                canvas.yview_scroll(1, "units")
            return "break" 

        def update_lbl_highlight(s, k, lbl_widget, curr_v_str):
            """Färbt das Label rot mit Sternchen, wenn der aktuelle Wert vom geladenen Original-Snapshot abweicht."""
            if hasattr(self.app, 'is_config_value_changed') and self.app.is_config_value_changed(s, k, curr_v_str):
                lbl_widget.config(fg="#e74c3c", font=("Segoe UI", 9, "bold"), text=f"* {k}")
            else:
                lbl_widget.config(fg="black", font=("Segoe UI", 9, "normal"), text=k)

        for section in parser.sections():
            visible_keys = [k for k in parser.options(section) if k not in ignore_keys]
            if not visible_keys:
                continue 

            sec_frame = tk.LabelFrame(scrollable_frame, text=f" {section} ", font=("Arial", 11, "bold"), pady=8, padx=8)
            sec_frame.pack(fill=tk.X, pady=5, padx=10)

            for key, val in parser.items(section):
                if key in ignore_keys:
                    continue
                    
                val_str = str(val).strip()
                
                row = tk.Frame(sec_frame)
                row.pack(fill=tk.X, pady=2)
                
                lbl_key = tk.Label(row, text=key, width=32, anchor="w")
                lbl_key.pack(side=tk.LEFT)
                
                if key in PARAMETER_LEXIKON:
                    ToolTip(lbl_key, PARAMETER_LEXIKON[key])

                # ---> NEU: Sofort beim Öffnen des Fensters gegen den Original-Snapshot prüfen! <---
                update_lbl_highlight(section, key, lbl_key, val_str)

                def make_trace_cmd(s, k, var_obj, lbl_widget):
                    def cmd(*args):
                        try:
                            v = var_obj.get()
                        except tk.TclError:
                            return
                            
                        if isinstance(v, bool):
                            v_str = "yes" if v else "no"
                        else:
                            v_str = str(v)
                            
                        parser.set(s, k, v_str)
                        update_lbl_highlight(s, k, lbl_widget, v_str)
                        self.app.on_param_change() 
                    return cmd

                def bind_middle_click_reset(s, k, var_obj, widget_list):
                    def reset_cmd(event):
                        dialog.focus_set()
                        orig_v = self.app.get_orig_config_value(s, k, fallback=None) if hasattr(self.app, 'get_orig_config_value') else None
                        if orig_v is not None:
                            if isinstance(var_obj, tk.BooleanVar):
                                var_obj.set(str(orig_v).strip().lower() in ('yes', 'true', '1', 'on'))
                            elif isinstance(var_obj, tk.DoubleVar):
                                try: var_obj.set(float(orig_v))
                                except ValueError: pass
                            elif isinstance(var_obj, tk.IntVar):
                                try: var_obj.set(int(float(orig_v)))
                                except ValueError: pass
                            else:
                                var_obj.set(str(orig_v).strip().strip('\'"').strip())
                            self.app.on_param_change(force=True)
                        return "break"
                    for w_item in widget_list:
                        w_item.bind('<Button-2>', reset_cmd)

                if key == 'aktive_scheibe':
                    var = tk.StringVar(value=val_str)
                    cb = ttk.Combobox(row, textvariable=var, values=targets, state="readonly", width=20)
                    cb.pack(side=tk.RIGHT)
                    cb.var_ref = var 
                    var.trace_add("write", make_trace_cmd(section, key, var, lbl_key))
                    bind_middle_click_reset(section, key, var, [lbl_key, cb])
                    
                    cb.bind("<MouseWheel>", block_cb_scroll)
                    cb.bind("<Button-4>", block_cb_scroll)
                    cb.bind("<Button-5>", block_cb_scroll)

                elif key in ['belichtung_links', 'belichtung_rechts']:
                    var = tk.StringVar(value=val_str)
                    belichtungs_werte = ["Standard", "Auto", "-1", "-2", "-3", "-4", "-5", "-6", "-7", "-8", "-9", "-10"]
                    cb = ttk.Combobox(row, textvariable=var, values=belichtungs_werte, state="readonly", width=20)
                    cb.pack(side=tk.RIGHT)
                    cb.var_ref = var 
                    var.trace_add("write", make_trace_cmd(section, key, var, lbl_key))
                    bind_middle_click_reset(section, key, var, [lbl_key, cb])
                    
                    cb.bind("<MouseWheel>", block_cb_scroll)
                    cb.bind("<Button-4>", block_cb_scroll) 
                    cb.bind("<Button-5>", block_cb_scroll)

                elif key in ['cam_left_index', 'cam_right_index']:
                    var = tk.StringVar(value=val_str.strip('\'"'))
                    entry = tk.Entry(row, textvariable=var, width=38, justify="right")
                    entry.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(10, 0))
                    def make_cam_trace(s, k, var_obj, lbl_widget):
                        def cmd(*args):
                            try:
                                clean_v = str(var_obj.get()).strip().strip('\'"').strip()
                            except tk.TclError:
                                return
                            parser.set(s, k, clean_v)
                            update_lbl_highlight(s, k, lbl_widget, clean_v)
                            self.app.on_param_change()
                        return cmd
                    var.trace_add("write", make_cam_trace(section, key, var, lbl_key))
                    bind_middle_click_reset(section, key, var, [lbl_key, entry])

                elif val_str.lower() in ['yes', 'no', 'true', 'false', 'on', 'off']:
                    is_true = val_str.lower() in ['yes', 'true', 'on']
                    var = tk.BooleanVar(value=is_true)
                    chk = tk.Checkbutton(row, text="Aktiv", variable=var)
                    chk.pack(side=tk.RIGHT)
                    var.trace_add("write", make_trace_cmd(section, key, var, lbl_key))
                    bind_middle_click_reset(section, key, var, [lbl_key, chk])

                elif '.' in val_str and val_str.replace('.', '', 1).replace('-', '', 1).isdigit():
                    var = tk.DoubleVar(value=float(val_str))
                    entry = tk.Entry(row, textvariable=var, width=12, justify="right", validate="key", validatecommand=self.app.vcmd_float)
                    entry.pack(side=tk.RIGHT)
                    var.trace_add("write", make_trace_cmd(section, key, var, lbl_key))
                    bind_middle_click_reset(section, key, var, [lbl_key, entry])

                elif val_str.replace('-', '', 1).isdigit():
                    var = tk.IntVar(value=int(val_str))
                    entry = tk.Entry(row, textvariable=var, width=12, justify="right", validate="key", validatecommand=self.app.vcmd_int)
                    entry.pack(side=tk.RIGHT)
                    var.trace_add("write", make_trace_cmd(section, key, var, lbl_key))
                    bind_middle_click_reset(section, key, var, [lbl_key, entry])

                else:
                    var = tk.StringVar(value=val_str)
                    entry = tk.Entry(row, textvariable=var, width=22, justify="right")
                    entry.pack(side=tk.RIGHT)
                    var.trace_add("write", make_trace_cmd(section, key, var, lbl_key))
                    bind_middle_click_reset(section, key, var, [lbl_key, entry])

        def _on_mousewheel(event):
            if event.num == 4 or getattr(event, 'delta', 0) > 0:
                canvas.yview_scroll(-1, "units")
            elif event.num == 5 or getattr(event, 'delta', 0) < 0:
                canvas.yview_scroll(1, "units")

        dialog.bind("<MouseWheel>", _on_mousewheel)
        dialog.bind("<Button-4>", _on_mousewheel)
        dialog.bind("<Button-5>", _on_mousewheel)
        
    def show_context_actions(self, actions):
        """Blendet kontextbezogene Aktions-Buttons im Top-Frame ein und ersetzt ggf. vorherige."""
        frame = getattr(self.app, "context_action_frame", None)
        if frame is None:
            return

        self.clear_context_actions()

        for idx, act in enumerate(actions):
            btn = tk.Button(
                frame,
                text=act.get("text", "Aktion"),
                command=act.get("command"),
                bg=act.get("bg", "#e74c3c"),
                fg=act.get("fg", "white"),
                font=act.get("font", ("Arial", 9, "bold")),
                padx=8,
                pady=2
            )
            btn.pack(side=tk.LEFT, padx=(0 if idx == 0 else 6, 0))

        frame.pack(side=tk.LEFT, padx=(15, 0))

    def clear_context_actions(self):
        """Entfernt alle kontextbezogenen Buttons und versteckt den Multifunktions-Frame."""
        frame = getattr(self.app, "context_action_frame", None)
        if frame is None:
            return

        for child in frame.winfo_children():
            child.destroy()
        frame.pack_forget()