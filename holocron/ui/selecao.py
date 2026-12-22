"""Tela escurecida para arrastar um retângulo em volta do texto.

A janela recebe o mouse mas nunca o foco: há jogos que minimizam ao perdê-lo.
O Esc chega pelo gancho global (Atalhos.ao_esc).
"""
from __future__ import annotations

import ctypes
import tkinter as tk
from typing import Callable

_user32 = ctypes.windll.user32
TAMANHO_MINIMO = 8
GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000


class Selecao:
    """Escurece o monitor dado; devolve o retângulo (coordenadas de tela) ou None.

    ao_terminar(regiao | None) é chamado na thread da interface.
    """

    def __init__(self, raiz: tk.Tk, monitor: dict, ao_terminar: Callable[[dict | None], None]):
        self._monitor = monitor
        self._ao_terminar = ao_terminar
        self._inicio: tuple[int, int] | None = None
        self._rect = None
        self._janela_anterior = _user32.GetForegroundWindow()

        self.win = win = tk.Toplevel(raiz)
        win.withdraw()
        win.overrideredirect(True)
        win.configure(bg="black", cursor="crosshair")
        win.geometry(f"{monitor['width']}x{monitor['height']}+{monitor['left']}+{monitor['top']}")
        win.attributes("-alpha", 0.35)
        win.attributes("-topmost", True)

        self._canvas = c = tk.Canvas(win, bg="black", highlightthickness=0, cursor="crosshair")
        c.pack(fill="both", expand=True)
        c.bind("<ButtonPress-1>", self._apertou)
        c.bind("<B1-Motion>", self._arrastou)
        c.bind("<ButtonRelease-1>", self._soltou)
        c.bind("<ButtonPress-3>", lambda _e: self.cancelar())

        win.update_idletasks()
        hwnd = int(win.wm_frame(), 16)
        _user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                               _user32.GetWindowLongW(hwnd, GWL_EXSTYLE) | WS_EX_NOACTIVATE)
        win.deiconify()
        win.lift()

    def _apertou(self, e) -> None:
        self._inicio = (e.x, e.y)
        if self._rect is not None:
            self._canvas.delete(self._rect)
        self._rect = self._canvas.create_rectangle(
            e.x, e.y, e.x, e.y, outline="white", width=2, fill="#3a3a3a"
        )

    def _arrastou(self, e) -> None:
        if self._inicio and self._rect is not None:
            x0, y0 = self._inicio
            self._canvas.coords(self._rect, x0, y0, e.x, e.y)

    def _soltou(self, e) -> None:
        if not self._inicio:
            return
        x0, y0 = self._inicio
        x1, y1 = e.x, e.y
        esq, dir_ = sorted((x0, x1))
        topo, base = sorted((y0, y1))
        if dir_ - esq < TAMANHO_MINIMO or base - topo < TAMANHO_MINIMO:
            self.cancelar()
            return
        regiao = {
            "left": self._monitor["left"] + esq,
            "top": self._monitor["top"] + topo,
            "width": dir_ - esq,
            "height": base - topo,
        }
        self._fechar(regiao)

    def cancelar(self) -> None:
        self._fechar(None)

    def _fechar(self, regiao: dict | None) -> None:
        if self.win is None:
            return
        self.win.destroy()
        self.win = None
        # Se mesmo assim o foco mudou, devolve ao jogo.
        if self._janela_anterior and _user32.GetForegroundWindow() != self._janela_anterior:
            _user32.SetForegroundWindow(self._janela_anterior)
        self._ao_terminar(regiao)
