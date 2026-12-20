"""Atalho "Holocron" na pasta Inicializar do Windows (abre junto com o Windows)."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from . import NOME
import sys

from .config import EXECUTAVEL, RAIZ

PASTA_INICIALIZAR = (
    Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
)
ATALHO = PASTA_INICIALIZAR / f"{NOME}.lnk"
if EXECUTAVEL:
    # O atalho abre o próprio Holocron.exe, que também serve de ícone.
    PYTHONW = Path(sys.executable).resolve()
    SCRIPT = None
    ICONE = PYTHONW
else:
    PYTHONW = RAIZ / ".venv" / "Scripts" / "pythonw.exe"
    SCRIPT = RAIZ / "Holocron.pyw"
    ICONE = RAIZ / "holocron" / "recursos" / "holocron.ico"


def ativa() -> bool:
    return ATALHO.exists()


def definir(ligar: bool) -> None:
    if not ligar:
        if ATALHO.exists():
            ATALHO.unlink()
        return
    if not PYTHONW.exists():
        raise FileNotFoundError(f"{PYTHONW} não encontrado. Rode instalar.bat primeiro.")

    def ps(s: str) -> str:
        return "'" + str(s).replace("'", "''") + "'"

    comando = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(" + ps(ATALHO) + ");"
        "$s.TargetPath = " + ps(PYTHONW) + ";"
        + ("$s.Arguments = " + ps(f'"{SCRIPT}"') + ";" if SCRIPT else "")
        + "$s.WorkingDirectory = " + ps(RAIZ) + ";"
        "$s.Description = " + ps(NOME) + ";"
        + ("$s.IconLocation = " + ps(ICONE) + ";" if ICONE.exists() else "")
        + "$s.Save()"
    )
    PASTA_INICIALIZAR.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", comando],
        check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
    )
