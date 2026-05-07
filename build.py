"""
build.py — Compila grabador.py en un .exe para Windows
Ejecutar desde VS Code con: python build.py
"""

import subprocess
import sys
import os

print("=" * 55)
print("  GrabaPantalla v2 — Compilador de .exe")
print("=" * 55)

print("\n[1/3] Instalando dependencias...")
deps = ["pyinstaller", "opencv-python", "pillow", "pyaudio",
        "numpy", "keyboard", "imageio"]
for dep in deps:
    print(f"  -> {dep}")
    subprocess.run([sys.executable, "-m", "pip", "install", dep, "--quiet"], check=False)

print("\n[2/3] Compilando con PyInstaller...")
cmd = [
    sys.executable, "-m", "PyInstaller",
    "--onefile",
    "--windowed",
    "--name", "GrabaPantalla",
    "--clean",
    "--exclude-module", "matplotlib",
    "--exclude-module", "scipy",
    "--exclude-module", "numba",
    "--exclude-module", "gensim",
    "--exclude-module", "contourpy",
    "grabador.py"
]
resultado = subprocess.run(cmd)

print("\n[3/3] Resultado:")
if resultado.returncode == 0:
    exe_path = os.path.join("dist", "GrabaPantalla.exe")
    print(f"\n  OK - El .exe esta en:")
    print(f"     {os.path.abspath(exe_path)}")
    print("\n  Puedes copiar ese archivo a cualquier PC con Windows.")
else:
    print("\n  ERROR al compilar. Revisa los mensajes de arriba.")

print("\n" + "=" * 55)