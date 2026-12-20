"""Ícone pequeno de "lendo" no canto inferior direito, por cima do jogo.

A janela não rouba o foco e deixa os cliques passarem para o jogo.
"""
from __future__ import annotations

import ctypes
import tkinter as tk

_user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOPMOST = 0x00000008
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
HWND_TOPMOST = -1
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0010

TAMANHO = 44
MARGEM = 28
COR_FUNDO_TRANSPARENTE = "#ff00ff"


class Indicador:
    def __init__(self, raiz: tk.Tk) -> None:
        self.win = win = tk.Toplevel(raiz)
        win.withdraw()
        win.overrideredirect(True)
        win.configure(bg=COR_FUNDO_TRANSPARENTE)
        win.attributes("-topmost", True)
        win.attributes("-transparentcolor", COR_FUNDO_TRANSPARENTE)
        c = tk.Canvas(win, width=TAMANHO, height=TAMANHO, bg=COR_FUNDO_TRANSPARENTE,
                      highlightthickness=0)
        c.pack()
        self._desenhar(c)
        win.update_idletasks()
        self._hwnd = int(win.wm_frame(), 16)
        estilo = _user32.GetWindowLongW(self._hwnd, GWL_EXSTYLE)
        _user32.SetWindowLongW(
            self._hwnd, GWL_EXSTYLE,
            estilo | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW
            | WS_EX_NOACTIVATE | WS_EX_TOPMOST,
        )
        self._visivel = False

    @staticmethod
    def _desenhar(c: tk.Canvas) -> None:
        s = TAMANHO
        c.create_oval(1, 1, s - 2, s - 2, fill="#1d2633", outline="#5fb4ff", width=2)
        # alto-falante
        c.create_rectangle(11, 17, 17, 27, fill="#e8f2ff", outline="")
        c.create_polygon(17, 17, 24, 11, 24, 33, 17, 27, fill="#e8f2ff", outline="")
        # ondas
        c.create_arc(20, 14, 32, 30, start=-50, extent=100, style="arc", outline="#5fb4ff", width=2)
        c.create_arc(20, 9, 38, 35, start=-50, extent=100, style="arc", outline="#5fb4ff", width=2)

    def mostrar(self, monitor: dict) -> None:
        x = monitor["left"] + monitor["width"] - TAMANHO - MARGEM
        y = monitor["top"] + monitor["height"] - TAMANHO - MARGEM
        _user32.SetWindowPos(self._hwnd, HWND_TOPMOST, x, y, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE)
        _user32.ShowWindow(self._hwnd, SW_SHOWNOACTIVATE)
        self._visivel = True

    def esconder(self) -> None:
        if self._visivel:
            _user32.ShowWindow(self._hwnd, SW_HIDE)
            self._visivel = False
