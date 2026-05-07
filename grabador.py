"""
GrabaPantalla v2.0 — Grabador de pantalla para Windows
Requiere: pip install opencv-python pillow pyaudio numpy keyboard imageio
FFmpeg recomendado para mejor calidad MP4
"""

import tkinter as tk
from tkinter import filedialog, messagebox
import threading
import time
import os
import subprocess
import tempfile
import datetime
import json
import ctypes
import ctypes.wintypes

try:
    import cv2
    import numpy as np
    from PIL import ImageGrab, Image, ImageDraw
    import pyaudio
    import wave
    HAS_DEPS = True
except ImportError as e:
    HAS_DEPS = False
    MISSING = str(e)

try:
    import keyboard
    HAS_KEYBOARD = True
except ImportError:
    HAS_KEYBOARD = False

try:
    import imageio
    HAS_IMAGEIO = True
except ImportError:
    HAS_IMAGEIO = False


# ─── Config persistente ────────────────────────────────────────────────────────
CONFIG_FILE = os.path.join(os.path.expanduser("~"), ".grabapantalla.json")
DEFAULTS = {
    "fps": 30,
    "calidad": "Alta",
    "carpeta": os.path.join(os.path.expanduser("~"), "Videos"),
    "con_audio": True,
    "mostrar_cursor": True,
    "hotkey_grabar": "f9",
    "hotkey_detener": "f10",
    "hotkey_pausa": "f11",
    "cuenta_regresiva": 3,
}

def cargar_config():
    try:
        with open(CONFIG_FILE, "r") as f:
            cfg = json.load(f)
            for k, v in DEFAULTS.items():
                cfg.setdefault(k, v)
            return cfg
    except Exception:
        return dict(DEFAULTS)

def guardar_config(cfg):
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass


# ─── Colores ───────────────────────────────────────────────────────────────────
COLOR_BG     = "#0f0f0f"
COLOR_PANEL  = "#1a1a1a"
COLOR_ACCENT = "#e63946"
COLOR_GREEN  = "#4caf50"
COLOR_BLUE   = "#457b9d"
COLOR_TEXT   = "#f1faee"
COLOR_MUTED  = "#666"
COLOR_BTN    = "#252525"
CALIDADES    = {"Alta": "18", "Media": "26", "Baja": "34"}


# ─── Cursor de Windows ─────────────────────────────────────────────────────────
def get_cursor_pos():
    try:
        pt = ctypes.wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y
    except Exception:
        return None

def dibujar_cursor(img_pil, cursor_abs, region):
    try:
        x1, y1, _, _ = region
        cx, cy = cursor_abs
        rx, ry = cx - x1, cy - y1
        draw = ImageDraw.Draw(img_pil)
        draw.polygon([
            (rx, ry), (rx, ry+16), (rx+5, ry+11),
            (rx+9, ry+18), (rx+11, ry+17), (rx+7, ry+10), (rx+13, ry+10)
        ], fill="white", outline="black")
    except Exception:
        pass
    return img_pil


# ─── Selector de región ────────────────────────────────────────────────────────
class SelectorRegion:
    def __init__(self, callback):
        self.callback = callback
        self.start_x = self.start_y = 0
        self.rect = None

        self.root = tk.Toplevel()
        self.root.attributes("-fullscreen", True)
        self.root.attributes("-alpha", 0.3)
        self.root.attributes("-topmost", True)
        self.root.configure(bg="black")

        tk.Label(self.root,
            text="  Arrastra para seleccionar región  •  ESC = cancelar  ",
            fg="white", bg="#111", font=("Consolas", 13),
            padx=12, pady=6).place(relx=0.5, rely=0.03, anchor="n")

        self.canvas = tk.Canvas(self.root, cursor="crosshair",
                                bg="black", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.root.bind("<Escape>", lambda e: self._cancel())

    def _press(self, e):
        self.start_x, self.start_y = e.x, e.y
        if self.rect:
            self.canvas.delete(self.rect)

    def _drag(self, e):
        if self.rect:
            self.canvas.delete(self.rect)
        self.rect = self.canvas.create_rectangle(
            self.start_x, self.start_y, e.x, e.y,
            outline="#e63946", width=2, dash=(6, 3))
        w = abs(e.x - self.start_x)
        h = abs(e.y - self.start_y)
        self.canvas.delete("dim")
        self.canvas.create_text(e.x, e.y + 18,
            text=f"{w}x{h}", fill="white", font=("Consolas", 11), tags="dim")

    def _release(self, e):
        x1 = min(self.start_x, e.x)
        y1 = min(self.start_y, e.y)
        x2 = max(self.start_x, e.x)
        y2 = max(self.start_y, e.y)
        self.root.destroy()
        self.callback((x1, y1, x2, y2) if x2-x1 > 10 and y2-y1 > 10 else None)

    def _cancel(self):
        self.root.destroy()
        self.callback(None)


# ─── Motor de grabación ────────────────────────────────────────────────────────
class Grabador:
    def __init__(self):
        self.grabando = False
        self.pausado  = False
        self.region   = None
        self._frames  = []
        self._audio_frames = []
        self._inicio  = None
        self._pausa_acum = 0
        self._pausa_inicio = None
        self.fps      = 30
        self.calidad  = "Alta"
        self.con_audio = True
        self.mostrar_cursor = True

    def iniciar(self, region):
        self.region = region
        self.grabando = True
        self.pausado  = False
        self._frames  = []
        self._audio_frames = []
        self._inicio  = time.time()
        self._pausa_acum = 0
        self._pausa_inicio = None
        threading.Thread(target=self._grabar_video, daemon=True).start()
        if self.con_audio:
            threading.Thread(target=self._grabar_audio, daemon=True).start()

    def detener(self):
        self.grabando = False
        self.pausado  = False
        time.sleep(0.3)

    def pausar(self):
        if self.grabando and not self.pausado:
            self.pausado = True
            self._pausa_inicio = time.time()

    def reanudar(self):
        if self.grabando and self.pausado:
            self._pausa_acum += time.time() - self._pausa_inicio
            self._pausa_inicio = None
            self.pausado = False

    def duracion(self):
        if not self._inicio:
            return 0
        base = time.time() - self._inicio - self._pausa_acum
        if self.pausado and self._pausa_inicio:
            base -= time.time() - self._pausa_inicio
        return max(0, base)

    def _grabar_video(self):
        x1, y1, x2, y2 = self.region
        intervalo = 1.0 / self.fps
        while self.grabando:
            if self.pausado:
                time.sleep(0.05)
                continue
            t = time.time()
            img = ImageGrab.grab(bbox=(x1, y1, x2, y2))
            if self.mostrar_cursor:
                pos = get_cursor_pos()
                if pos:
                    img = dibujar_cursor(img, pos, self.region)
            self._frames.append(np.array(img))
            espera = intervalo - (time.time() - t)
            if espera > 0:
                time.sleep(espera)

    def _grabar_audio(self):
        pa = pyaudio.PyAudio()
        try:
            stream = pa.open(format=pyaudio.paInt16, channels=1,
                             rate=44100, input=True, frames_per_buffer=1024)
            while self.grabando:
                if not self.pausado:
                    self._audio_frames.append(
                        stream.read(1024, exception_on_overflow=False))
                else:
                    time.sleep(0.05)
            stream.stop_stream()
            stream.close()
        except Exception:
            pass
        finally:
            pa.terminate()

    def exportar_mp4(self, ruta):
        if not self._frames:
            return False, "Sin frames."
        x1, y1, x2, y2 = self.region
        ancho = ((x2-x1)//2)*2
        alto  = ((y2-y1)//2)*2
        crf   = CALIDADES.get(self.calidad, "18")

        tmp_v = tempfile.mktemp(suffix=".avi")
        writer = cv2.VideoWriter(tmp_v, cv2.VideoWriter_fourcc(*"MJPG"), self.fps, (ancho, alto))
        for frame in self._frames:
            f = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            f = cv2.resize(f, (ancho, alto))
            writer.write(f)
        writer.release()

        tmp_a = None
        if self.con_audio and self._audio_frames:
            tmp_a = tempfile.mktemp(suffix=".wav")
            pa = pyaudio.PyAudio()
            with wave.open(tmp_a, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(pa.get_sample_size(pyaudio.paInt16))
                wf.setframerate(44100)
                wf.writeframes(b"".join(self._audio_frames))
            pa.terminate()
            cmd = ["ffmpeg", "-y", "-i", tmp_v, "-i", tmp_a,
                   "-c:v", "libx264", "-crf", crf, "-c:a", "aac", "-shortest", ruta]
        else:
            cmd = ["ffmpeg", "-y", "-i", tmp_v,
                   "-c:v", "libx264", "-crf", crf, ruta]

        try:
            r = subprocess.run(cmd, capture_output=True, timeout=180)
            ok = r.returncode == 0
        except FileNotFoundError:
            import shutil
            out = ruta.replace(".mp4", ".avi")
            shutil.copy(tmp_v, out)
            for f in [tmp_v] + ([tmp_a] if tmp_a else []):
                try: os.remove(f)
                except: pass
            return True, f"FFmpeg no encontrado. Guardado como AVI."
        except Exception as e:
            return False, str(e)

        for f in [tmp_v] + ([tmp_a] if tmp_a else []):
            try: os.remove(f)
            except: pass

        return ok, "OK" if ok else r.stderr.decode()

    def exportar_gif(self, ruta):
        if not HAS_IMAGEIO:
            return False, "Instala imageio: pip install imageio"
        if not self._frames:
            return False, "Sin frames."
        try:
            x1, y1, x2, y2 = self.region
            ancho = ((x2-x1)//2)*2
            alto  = ((y2-y1)//2)*2
            imgs = []
            for frame in self._frames[::2]:
                img = Image.fromarray(frame).resize((ancho, alto))
                imgs.append(np.array(img))
            imageio.mimsave(ruta, imgs, fps=max(1, self.fps//2), loop=0)
            return True, "OK"
        except Exception as e:
            return False, str(e)


# ─── Ventana de configuración ──────────────────────────────────────────────────
class VentanaConfig:
    def __init__(self, parent, cfg, on_save):
        self.cfg = dict(cfg)
        self.on_save = on_save
        self.win = tk.Toplevel(parent)
        self.win.title("Configuracion")
        self.win.geometry("430x560")
        self.win.resizable(False, False)
        self.win.configure(bg=COLOR_BG)
        self.win.grab_set()
        self._build()

    def _panel(self):
        f = tk.Frame(self.win, bg=COLOR_PANEL)
        f.pack(fill=tk.X, padx=16, pady=(0,8))
        return f

    def _sec(self, p, t):
        tk.Label(p, text=t, font=("Helvetica",9,"bold"),
                 fg=COLOR_MUTED, bg=COLOR_PANEL).pack(anchor=tk.W, padx=16, pady=(12,4))

    def _build(self):
        tk.Label(self.win, text="Configuracion", font=("Helvetica",14,"bold"),
                 fg=COLOR_TEXT, bg=COLOR_BG).pack(pady=(18,10))

        # FPS
        p1 = self._panel()
        self._sec(p1, "VELOCIDAD (FPS)")
        self.fps_var = tk.IntVar(value=self.cfg["fps"])
        fr = tk.Frame(p1, bg=COLOR_PANEL)
        fr.pack(fill=tk.X, padx=16, pady=(0,12))
        lbl_fps = tk.Label(fr, text=f"{self.cfg['fps']} fps",
                           font=("Courier",12), fg=COLOR_TEXT, bg=COLOR_PANEL, width=8)
        lbl_fps.pack(side=tk.RIGHT)
        def upd(v): lbl_fps.configure(text=f"{int(float(v))} fps")
        tk.Scale(fr, from_=10, to=60, orient=tk.HORIZONTAL, variable=self.fps_var,
                 command=upd, bg=COLOR_PANEL, fg=COLOR_TEXT, highlightthickness=0,
                 troughcolor="#333", activebackground=COLOR_ACCENT,
                 showvalue=False, resolution=5).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Calidad
        p2 = self._panel()
        self._sec(p2, "CALIDAD DE EXPORTACION")
        self.cal_var = tk.StringVar(value=self.cfg["calidad"])
        fr2 = tk.Frame(p2, bg=COLOR_PANEL)
        fr2.pack(fill=tk.X, padx=16, pady=(0,12))
        for c in ["Alta", "Media", "Baja"]:
            tk.Radiobutton(fr2, text=c, variable=self.cal_var, value=c,
                           font=("Helvetica",11), fg=COLOR_TEXT, bg=COLOR_PANEL,
                           selectcolor=COLOR_BG, activebackground=COLOR_PANEL,
                           activeforeground=COLOR_TEXT).pack(side=tk.LEFT, padx=(0,16))

        # Carpeta
        p3 = self._panel()
        self._sec(p3, "CARPETA PREDETERMINADA")
        fr3 = tk.Frame(p3, bg=COLOR_PANEL)
        fr3.pack(fill=tk.X, padx=16, pady=(0,12))
        self.carpeta_var = tk.StringVar(value=self.cfg["carpeta"])
        tk.Entry(fr3, textvariable=self.carpeta_var, font=("Consolas",9),
                 bg="#222", fg=COLOR_TEXT, insertbackground=COLOR_TEXT,
                 relief=tk.FLAT, bd=4).pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Button(fr3, text=" ... ", command=self._pick_folder, bg=COLOR_BTN,
                  fg=COLOR_TEXT, relief=tk.FLAT, cursor="hand2"
                  ).pack(side=tk.LEFT, padx=(4,0))

        # Hotkeys
        p4 = self._panel()
        self._sec(p4, "ATAJOS DE TECLADO")
        self.hk_grab = tk.StringVar(value=self.cfg["hotkey_grabar"])
        self.hk_det  = tk.StringVar(value=self.cfg["hotkey_detener"])
        self.hk_pau  = tk.StringVar(value=self.cfg["hotkey_pausa"])
        fr4 = tk.Frame(p4, bg=COLOR_PANEL)
        fr4.pack(fill=tk.X, padx=16, pady=(0,12))
        for label, var in [("Grabar:", self.hk_grab),
                            ("Detener:", self.hk_det),
                            ("Pausa:", self.hk_pau)]:
            row = tk.Frame(fr4, bg=COLOR_PANEL)
            row.pack(fill=tk.X, pady=2)
            tk.Label(row, text=label, font=("Helvetica",11), fg=COLOR_MUTED,
                     bg=COLOR_PANEL, width=9, anchor=tk.W).pack(side=tk.LEFT)
            tk.Entry(row, textvariable=var, font=("Consolas",11),
                     bg="#222", fg=COLOR_TEXT, insertbackground=COLOR_TEXT,
                     relief=tk.FLAT, bd=4, width=10).pack(side=tk.LEFT)

        # Cuenta regresiva
        p5 = self._panel()
        self._sec(p5, "CUENTA REGRESIVA")
        self.cr_var = tk.IntVar(value=self.cfg["cuenta_regresiva"])
        fr5 = tk.Frame(p5, bg=COLOR_PANEL)
        fr5.pack(fill=tk.X, padx=16, pady=(0,12))
        for v, t in [(0,"Sin cuenta"), (3,"3 segundos"), (5,"5 segundos")]:
            tk.Radiobutton(fr5, text=t, variable=self.cr_var, value=v,
                           font=("Helvetica",11), fg=COLOR_TEXT, bg=COLOR_PANEL,
                           selectcolor=COLOR_BG, activebackground=COLOR_PANEL,
                           activeforeground=COLOR_TEXT).pack(side=tk.LEFT, padx=(0,12))

        tk.Button(self.win, text="Guardar cambios", command=self._save,
                  font=("Helvetica",12,"bold"), bg=COLOR_ACCENT, fg=COLOR_TEXT,
                  relief=tk.FLAT, bd=0, padx=20, pady=10, cursor="hand2"
                  ).pack(pady=14, padx=16, fill=tk.X)

    def _pick_folder(self):
        d = filedialog.askdirectory(initialdir=self.carpeta_var.get())
        if d:
            self.carpeta_var.set(d)

    def _save(self):
        self.cfg.update({
            "fps": self.fps_var.get(),
            "calidad": self.cal_var.get(),
            "carpeta": self.carpeta_var.get(),
            "hotkey_grabar": self.hk_grab.get(),
            "hotkey_detener": self.hk_det.get(),
            "hotkey_pausa": self.hk_pau.get(),
            "cuenta_regresiva": self.cr_var.get(),
        })
        guardar_config(self.cfg)
        self.on_save(self.cfg)
        self.win.destroy()


# ─── App principal ─────────────────────────────────────────────────────────────
class App:
    def __init__(self):
        self.cfg      = cargar_config()
        self.grabador = Grabador()
        self.region   = None
        self._timer_id   = None
        self._pausado_ui = False

        self.root = tk.Tk()
        self.root.title("GrabaPantalla v2")
        self.root.geometry("420x650")
        self.root.minsize(400, 620)
        self.root.configure(bg=COLOR_BG)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_ui()
        self._registrar_hotkeys()

        if not HAS_DEPS:
            messagebox.showerror("Dependencias",
                f"Instala:\npip install opencv-python pillow pyaudio numpy\n\n{MISSING}")

    def _build_ui(self):
        # Header
        hdr = tk.Frame(self.root, bg=COLOR_BG)
        hdr.pack(fill=tk.X, padx=20, pady=(18,10))
        tk.Label(hdr, text="●", font=("Helvetica",18),
                 fg=COLOR_ACCENT, bg=COLOR_BG).pack(side=tk.LEFT)
        tk.Label(hdr, text="  GrabaPantalla v2",
                 font=("Helvetica",17,"bold"), fg=COLOR_TEXT, bg=COLOR_BG).pack(side=tk.LEFT)
        tk.Button(hdr, text="⚙", font=("Helvetica",15), bg=COLOR_BG, fg=COLOR_MUTED,
                  relief=tk.FLAT, command=self._abrir_config, cursor="hand2"
                  ).pack(side=tk.RIGHT)

        # Region
        p1 = tk.Frame(self.root, bg=COLOR_PANEL)
        p1.pack(fill=tk.X, padx=16, pady=(0,8))
        tk.Label(p1, text="REGION DE CAPTURA", font=("Helvetica",9,"bold"),
                 fg=COLOR_MUTED, bg=COLOR_PANEL).pack(anchor=tk.W, padx=16, pady=(12,4))
        self.lbl_region = tk.Label(p1, text="Sin seleccionar",
                                   font=("Consolas",10), fg=COLOR_MUTED, bg=COLOR_PANEL)
        self.lbl_region.pack(anchor=tk.W, padx=16)
        self._mkbtn(p1, "Seleccionar region", self._sel_region, accent=True
                    ).pack(padx=16, pady=10, fill=tk.X)

        # Opciones
        p2 = tk.Frame(self.root, bg=COLOR_PANEL)
        p2.pack(fill=tk.X, padx=16, pady=(0,8))
        tk.Label(p2, text="OPCIONES", font=("Helvetica",9,"bold"),
                 fg=COLOR_MUTED, bg=COLOR_PANEL).pack(anchor=tk.W, padx=16, pady=(12,6))
        row = tk.Frame(p2, bg=COLOR_PANEL)
        row.pack(fill=tk.X, padx=16, pady=(0,12))
        self.con_audio   = tk.BooleanVar(value=self.cfg["con_audio"])
        self.mostrar_cur = tk.BooleanVar(value=self.cfg["mostrar_cursor"])
        for text, var in [("Microfono", self.con_audio), ("Cursor visible", self.mostrar_cur)]:
            tk.Checkbutton(row, text=text, variable=var, font=("Helvetica",11),
                           fg=COLOR_TEXT, bg=COLOR_PANEL, selectcolor=COLOR_BG,
                           activebackground=COLOR_PANEL, activeforeground=COLOR_TEXT
                           ).pack(side=tk.LEFT, padx=(0,20))

        # Config info
        self.lbl_cfg = tk.Label(self.root, text=self._cfg_txt(),
                                font=("Consolas",10), fg="#555", bg=COLOR_BG)
        self.lbl_cfg.pack(pady=(4,0))

        # Timer
        self.lbl_tiempo = tk.Label(self.root, text="00:00",
                                   font=("Courier",48,"bold"), fg=COLOR_TEXT, bg=COLOR_BG)
        self.lbl_tiempo.pack(pady=(8,2))

        self.lbl_estado = tk.Label(self.root, text="Listo",
                                   font=("Helvetica",11), fg=COLOR_MUTED, bg=COLOR_BG)
        self.lbl_estado.pack()

        # Botones
        fr = tk.Frame(self.root, bg=COLOR_BG)
        fr.pack(pady=14, padx=16, fill=tk.X)
        self.btn_grabar  = self._mkbtn(fr, "GRABAR",   self._iniciar, accent=True,  big=True)
        self.btn_pausar  = self._mkbtn(fr, "PAUSA",    self._pausar,  accent=False, big=True)
        self.btn_detener = self._mkbtn(fr, "DETENER",  self._detener, accent=False, big=True)
        self.btn_grabar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0,3))
        self.btn_pausar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0,3))
        self.btn_detener.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_pausar.configure(state=tk.DISABLED, fg=COLOR_MUTED)
        self.btn_detener.configure(state=tk.DISABLED, fg=COLOR_MUTED)

        # Carpeta y atajos
        self.lbl_carpeta = tk.Label(self.root, text=f"Carpeta: {self.cfg['carpeta']}",
                                    font=("Helvetica",9), fg="#444", bg=COLOR_BG,
                                    wraplength=390, cursor="hand2")
        self.lbl_carpeta.pack(pady=(10,2))
        self.lbl_carpeta.bind("<Button-1>", lambda e: self._abrir_carpeta())

        self.lbl_hotkeys = tk.Label(self.root,
            text=f"{self.cfg['hotkey_grabar'].upper()} grabar  |  "
                 f"{self.cfg['hotkey_detener'].upper()} detener  |  "
                 f"{self.cfg['hotkey_pausa'].upper()} pausa",
            font=("Helvetica",9), fg="#333", bg=COLOR_BG)
        self.lbl_hotkeys.pack(pady=(0,12))

    def _mkbtn(self, parent, text, cmd, accent=False, big=False):
        return tk.Button(parent, text=text, command=cmd,
                         font=("Helvetica", 11 if big else 10, "bold"),
                         bg=COLOR_ACCENT if accent else COLOR_BTN,
                         fg=COLOR_TEXT, relief=tk.FLAT, bd=0,
                         padx=8, pady=9 if big else 7,
                         activebackground=COLOR_BLUE,
                         activeforeground=COLOR_TEXT, cursor="hand2")

    def _cfg_txt(self):
        return f"{self.cfg['fps']} fps  |  Calidad {self.cfg['calidad']}  |  Cuenta {self.cfg['cuenta_regresiva']}s"

    def _sel_region(self):
        self.root.withdraw()
        time.sleep(0.15)
        SelectorRegion(self._on_region)

    def _on_region(self, region):
        self.root.deiconify()
        if region:
            self.region = region
            x1,y1,x2,y2 = region
            self.lbl_region.configure(
                text=f"({x1},{y1}) -> ({x2},{y2})  {x2-x1}x{y2-y1}px", fg=COLOR_TEXT)
        else:
            self.lbl_region.configure(text="Cancelado", fg=COLOR_MUTED)

    def _iniciar(self):
        if not HAS_DEPS:
            messagebox.showerror("Error", "Faltan dependencias."); return
        if not self.region:
            messagebox.showwarning("Region", "Selecciona la region primero."); return
        n = self.cfg["cuenta_regresiva"]
        if n > 0:
            self._cuenta(n)
        else:
            self._comenzar()

    def _cuenta(self, n):
        self.lbl_estado.configure(text=f"Grabando en {n}...", fg=COLOR_ACCENT)
        self.lbl_tiempo.configure(text=f"  {n}  ")
        if n > 0:
            self.root.after(1000, lambda: self._cuenta(n-1))
        else:
            self._comenzar()

    def _comenzar(self):
        self.grabador.fps     = self.cfg["fps"]
        self.grabador.calidad = self.cfg["calidad"]
        self.grabador.con_audio = self.con_audio.get()
        self.grabador.mostrar_cursor = self.mostrar_cur.get()
        self.grabador.iniciar(self.region)
        self.btn_grabar.configure(state=tk.DISABLED, fg=COLOR_MUTED, bg=COLOR_BTN)
        self.btn_pausar.configure(state=tk.NORMAL, fg=COLOR_TEXT, bg="#7a5900")
        self.btn_detener.configure(state=tk.NORMAL, fg=COLOR_TEXT, bg=COLOR_ACCENT)
        self.lbl_estado.configure(text="Grabando...", fg=COLOR_ACCENT)
        self._tick()

    def _pausar(self):
        if not self._pausado_ui:
            self.grabador.pausar()
            self._pausado_ui = True
            self.btn_pausar.configure(text="REANUDAR", bg=COLOR_GREEN)
            self.lbl_estado.configure(text="En pausa", fg="#b07d00")
        else:
            self.grabador.reanudar()
            self._pausado_ui = False
            self.btn_pausar.configure(text="PAUSA", bg="#7a5900")
            self.lbl_estado.configure(text="Grabando...", fg=COLOR_ACCENT)

    def _detener(self):
        self.grabador.detener()
        if self._timer_id:
            self.root.after_cancel(self._timer_id)
        self._pausado_ui = False
        self.btn_grabar.configure(state=tk.NORMAL, bg=COLOR_ACCENT, fg=COLOR_TEXT)
        self.btn_pausar.configure(state=tk.DISABLED, fg=COLOR_MUTED, bg=COLOR_BTN, text="PAUSA")
        self.btn_detener.configure(state=tk.DISABLED, fg=COLOR_MUTED, bg=COLOR_BTN)
        self.lbl_estado.configure(text="Eligiendo formato...", fg=COLOR_BLUE)
        self._elegir_y_guardar()

    def _elegir_y_guardar(self):
        win = tk.Toplevel(self.root)
        win.title("Guardar como")
        win.geometry("300x170")
        win.configure(bg=COLOR_BG)
        win.resizable(False, False)
        win.grab_set()
        tk.Label(win, text="Guardar como...", font=("Helvetica",13,"bold"),
                 fg=COLOR_TEXT, bg=COLOR_BG).pack(pady=(22,14))
        fr = tk.Frame(win, bg=COLOR_BG)
        fr.pack()
        def _save(fmt):
            win.destroy()
            carpeta = self.cfg["carpeta"]
            os.makedirs(carpeta, exist_ok=True)
            nombre = f"grabacion_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.{fmt}"
            ruta = filedialog.asksaveasfilename(
                defaultextension=f".{fmt}",
                filetypes=[(f"{fmt.upper()}", f"*.{fmt}"), ("Todos", "*.*")],
                initialdir=carpeta, initialfile=nombre)
            if ruta:
                self.lbl_estado.configure(text="Exportando...", fg=COLOR_BLUE)
                fn = self.grabador.exportar_gif if fmt == "gif" else self.grabador.exportar_mp4
                threading.Thread(target=self._exportar, args=(fn, ruta), daemon=True).start()
            else:
                self.lbl_estado.configure(text="Descartado", fg=COLOR_MUTED)
                self.lbl_tiempo.configure(text="00:00")
        for label, fmt in [("  MP4  ", "mp4"), ("  GIF  ", "gif")]:
            tk.Button(fr, text=label, command=lambda f=fmt: _save(f),
                      font=("Helvetica",12,"bold"), bg=COLOR_ACCENT, fg=COLOR_TEXT,
                      relief=tk.FLAT, padx=16, pady=8, cursor="hand2"
                      ).pack(side=tk.LEFT, padx=8)
        tk.Button(win, text="Descartar grabacion", command=lambda: [
            win.destroy(),
            self.lbl_estado.configure(text="Descartado", fg=COLOR_MUTED),
            self.lbl_tiempo.configure(text="00:00")],
            font=("Helvetica",10), bg=COLOR_BTN, fg=COLOR_MUTED,
            relief=tk.FLAT, cursor="hand2").pack(pady=12)

    def _exportar(self, fn, ruta):
        ok, msg = fn(ruta)
        def _ui():
            if ok:
                self.lbl_estado.configure(text="Guardado!", fg=COLOR_GREEN)
                messagebox.showinfo("Listo!", f"Guardado en:\n{ruta}")
            else:
                self.lbl_estado.configure(text="Error", fg=COLOR_ACCENT)
                messagebox.showerror("Error", msg)
            self.lbl_tiempo.configure(text="00:00")
        self.root.after(0, _ui)

    def _tick(self):
        if self.grabador.grabando:
            s = int(self.grabador.duracion())
            self.lbl_tiempo.configure(text=f"{s//60:02d}:{s%60:02d}")
            self._timer_id = self.root.after(500, self._tick)

    def _abrir_config(self):
        VentanaConfig(self.root, self.cfg, self._on_cfg_saved)

    def _on_cfg_saved(self, cfg):
        self.cfg = cfg
        self.lbl_cfg.configure(text=self._cfg_txt())
        self.lbl_carpeta.configure(text=f"Carpeta: {cfg['carpeta']}")
        self.lbl_hotkeys.configure(
            text=f"{cfg['hotkey_grabar'].upper()} grabar  |  "
                 f"{cfg['hotkey_detener'].upper()} detener  |  "
                 f"{cfg['hotkey_pausa'].upper()} pausa")
        self._registrar_hotkeys()

    def _abrir_carpeta(self):
        try: os.startfile(self.cfg["carpeta"])
        except: pass

    def _registrar_hotkeys(self):
        if not HAS_KEYBOARD:
            return
        try:
            keyboard.unhook_all_hotkeys()
            keyboard.add_hotkey(self.cfg["hotkey_grabar"],
                lambda: self.root.after(0, self._iniciar))
            keyboard.add_hotkey(self.cfg["hotkey_detener"],
                lambda: self.root.after(0, self._detener) if self.grabador.grabando else None)
            keyboard.add_hotkey(self.cfg["hotkey_pausa"],
                lambda: self.root.after(0, self._pausar) if self.grabador.grabando else None)
        except Exception:
            pass

    def _on_close(self):
        if self.grabador.grabando:
            if not messagebox.askyesno("Salir", "Hay una grabacion en curso. Salir de todas formas?"):
                return
        self.grabador.grabando = False
        if HAS_KEYBOARD:
            try: keyboard.unhook_all_hotkeys()
            except: pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    App().run()