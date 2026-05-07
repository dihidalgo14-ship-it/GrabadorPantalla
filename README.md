# 🎥 GrabadorPantalla

Grabador de pantalla liviano para Windows. Selecciona cualquier región de tu pantalla, graba con audio y exporta en MP4 o GIF — sin complicaciones.

![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)
![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey.svg)
![License](https://img.shields.io/badge/License-MIT-green.svg)

---

## ✨ Características

- 🖱 **Selección visual** — arrastra el mouse para elegir el área a grabar
- 🎙 **Audio del micrófono** — graba tu voz al mismo tiempo
- ⏸ **Pausa y reanuda** — sin perder la grabación
- ⏱ **Cuenta regresiva** — 0, 3 o 5 segundos antes de empezar
- 🖥 **Cursor visible** — ideal para tutoriales
- 🎞 **Exporta en MP4 o GIF**
- ⌨️ **Atajos de teclado** — F9 grabar, F10 detener, F11 pausa
- 📁 **Carpeta predeterminada** — configurable desde la app
- ⚙️ **FPS ajustable** — 10 a 60 fps
- 🎨 **Calidad configurable** — Alta, Media o Baja

---

## 🚀 Instalación

### Requisitos
- Python 3.8+
- FFmpeg (recomendado para exportar MP4)

### 1. Clona el repositorio
```bash
git clone https://github.com/dihidalgo14-ship-it/GrabadorPantalla.git
cd GrabadorPantalla
```

### 2. Instala dependencias
```bash
pip install "numpy<2" "opencv-python==4.8.1.78" pillow pyaudio keyboard imageio
```

### 3. Ejecuta la app
```bash
python grabador.py
```

---

## 📦 Compilar como .exe

Para generar un ejecutable de Windows standalone:

```bash
python build.py
```

El `.exe` quedará en la carpeta `dist/`. No requiere Python instalado para ejecutarse.

> Para incluir dependencias la primera vez:
> ```bash
> python build.py --instalar
> ```

---

## 🎬 Cómo usar

1. Abre la app
2. Haz clic en **"Seleccionar región"** y arrastra sobre el área a grabar
3. Activa/desactiva micrófono y cursor según necesites
4. Presiona **GRABAR** (o F9)
5. Cuando termines, presiona **DETENER** (o F10)
6. Elige formato MP4 o GIF y dónde guardar

---

## ⚙️ Configuración

Haz clic en el ícono ⚙ para ajustar:
- FPS (velocidad de grabación)
- Calidad de exportación
- Carpeta predeterminada
- Atajos de teclado
- Cuenta regresiva

La configuración se guarda automáticamente entre sesiones.

---

## 🛠 Tecnologías

- **Python** + **Tkinter** — interfaz gráfica
- **OpenCV** — procesamiento de video
- **Pillow** — captura de pantalla
- **PyAudio** — captura de audio
- **FFmpeg** — exportación MP4
- **PyInstaller** — compilación a .exe

---

## 📄 Licencia

MIT © [dihidalgo14-ship-it](https://github.com/dihidalgo14-ship-it)
