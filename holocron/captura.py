"""Captura de tela (mss) e utilidades de monitor.

O processo é marcado como "DPI aware" em app.py, então todas as coordenadas
aqui são pixels físicos, iguais aos da captura.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

import mss
from PIL import Image


def posicao_cursor() -> tuple[int, int]:
    pt = wintypes.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def monitor_do_cursor() -> dict:
    """Retângulo {left, top, width, height} do monitor onde está o mouse."""
    x, y = posicao_cursor()
    with mss.mss() as sct:
        monitores = sct.monitors[1:]
        for m in monitores:
            if m["left"] <= x < m["left"] + m["width"] and m["top"] <= y < m["top"] + m["height"]:
                return dict(m)
        return dict(monitores[0])


def capturar(regiao: dict) -> Image.Image:
    with mss.mss() as sct:
        shot = sct.grab(regiao)
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
