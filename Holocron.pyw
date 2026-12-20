"""Inicia o Holocron sem janela de console.

Pode ser aberto com dois cliques: se não estiver rodando no ambiente virtual
do projeto (.venv), reabre a si mesmo com o pythonw.exe de lá.
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
PYTHONW = os.path.join(RAIZ, ".venv", "Scripts", "pythonw.exe")

if os.path.normcase(os.path.abspath(sys.prefix)) != os.path.normcase(os.path.join(RAIZ, ".venv")):
    if os.path.exists(PYTHONW):
        subprocess.Popen([PYTHONW, os.path.abspath(__file__)], cwd=RAIZ)
    else:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            None, "Ambiente não instalado. Rode instalar.bat na pasta do Holocron.", "Holocron", 0x10)
    sys.exit(0)

os.chdir(RAIZ)
sys.path.insert(0, RAIZ)

from holocron.app import main  # noqa: E402

main()
