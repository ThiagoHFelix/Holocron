"""Escuta global de botões do mouse e teclas (ganchos de baixo nível via pynput).

Os botões configurados são "engolidos": o jogo não recebe o clique.
Com o programa pausado, nada é interceptado e os botões funcionam normalmente.
O trabalho dentro dos ganchos é mínimo: só compara e enfileira a ação.
"""
from __future__ import annotations

import ctypes
import logging
import threading
from typing import Callable

from pynput import keyboard, mouse

log = logging.getLogger(__name__)

WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
WM_MBUTTONDOWN, WM_MBUTTONUP = 0x0207, 0x0208
WM_XBUTTONDOWN, WM_XBUTTONUP = 0x020B, 0x020C
VK_ESCAPE = 0x1B
LLKHF_EXTENDED = 0x01

_user32 = ctypes.windll.user32


def nome_tecla(vk: int, scan: int, flags: int) -> str:
    lparam = (scan << 16) | ((1 if flags & LLKHF_EXTENDED else 0) << 24)
    buf = ctypes.create_unicode_buffer(64)
    if _user32.GetKeyNameTextW(lparam, buf, 64) > 0 and buf.value:
        return buf.value
    return f"Tecla {vk}"


class Atalhos:
    """Liga os botões configurados às ações "ler" e "parar".

    ao_acionar(acao) é chamado na thread do gancho; deve só enfileirar.
    """

    def __init__(self, ao_acionar: Callable[[str], None]) -> None:
        self._ao_acionar = ao_acionar
        self._lock = threading.Lock()
        self._mapa_mouse: dict[str, str] = {}   # "x1" -> "ler"
        self._mapa_teclado: dict[int, str] = {}  # vk -> "parar"
        self._pausado = False
        self._captura: Callable[[dict | None], None] | None = None
        #: se definido, Esc é interceptado e chama esta função (seleção aberta)
        self.ao_esc: Callable[[], None] | None = None
        self._engolindo_mouse: set[str] = set()
        self._engolindo_tecla: set[int] = set()
        self._mouse = mouse.Listener(win32_event_filter=self._filtro_mouse)
        self._teclado = keyboard.Listener(win32_event_filter=self._filtro_teclado)

    # ---- controle -------------------------------------------------------
    def iniciar(self) -> None:
        self._mouse.start()
        self._teclado.start()

    def parar(self) -> None:
        self._mouse.stop()
        self._teclado.stop()

    def definir(self, botao_ler: dict, botao_parar: dict) -> None:
        mapa_m: dict[str, str] = {}
        mapa_t: dict[int, str] = {}
        for acao, b in (("ler", botao_ler), ("parar", botao_parar)):
            if not b:
                continue
            if b.get("tipo") == "mouse":
                mapa_m[b["botao"]] = acao
            elif b.get("tipo") == "teclado":
                mapa_t[int(b["vk"])] = acao
        with self._lock:
            self._mapa_mouse, self._mapa_teclado = mapa_m, mapa_t

    @property
    def pausado(self) -> bool:
        return self._pausado

    def pausar(self, valor: bool) -> None:
        self._pausado = valor

    def capturar_proximo(self, retorno: Callable[[dict | None], None] | None) -> None:
        """O próximo botão lateral/meio ou tecla é entregue a retorno (Esc = None)."""
        self._captura = retorno

    # ---- ganchos (rodam na thread do pynput) ---------------------------
    def _filtro_mouse(self, msg: int, data) -> bool:
        if msg in (WM_XBUTTONDOWN, WM_XBUTTONUP):
            botao = "x1" if ((data.mouseData >> 16) & 0xFFFF) == 1 else "x2"
        elif msg in (WM_MBUTTONDOWN, WM_MBUTTONUP):
            botao = "meio"
        else:
            return False
        descendo = msg in (WM_XBUTTONDOWN, WM_MBUTTONDOWN)

        if descendo and self._captura is not None:
            retorno, self._captura = self._captura, None
            self._engolindo_mouse.add(botao)
            retorno({"tipo": "mouse", "botao": botao})
            self._mouse.suppress_event()

        if not descendo and botao in self._engolindo_mouse:
            self._engolindo_mouse.discard(botao)
            self._mouse.suppress_event()

        if self._pausado:
            return False
        acao = self._mapa_mouse.get(botao)
        if acao is None:
            return False
        if descendo:
            self._engolindo_mouse.add(botao)
            self._ao_acionar(acao)
        self._mouse.suppress_event()
        return False

    def _filtro_teclado(self, msg: int, data) -> bool:
        vk = int(data.vkCode)
        descendo = msg in (WM_KEYDOWN, WM_SYSKEYDOWN)
        subindo = msg in (WM_KEYUP, WM_SYSKEYUP)

        if descendo and self._captura is not None:
            retorno, self._captura = self._captura, None
            self._engolindo_tecla.add(vk)
            if vk == VK_ESCAPE:
                retorno(None)
            else:
                retorno({"tipo": "teclado", "vk": vk,
                         "nome": nome_tecla(vk, int(data.scanCode), int(data.flags))})
            self._teclado.suppress_event()

        if descendo and vk == VK_ESCAPE and self.ao_esc is not None:
            # Esc durante a seleção de área: cancela mesmo sem foco na janela.
            self._engolindo_tecla.add(vk)
            self.ao_esc()
            self._teclado.suppress_event()

        if subindo and vk in self._engolindo_tecla:
            self._engolindo_tecla.discard(vk)
            self._teclado.suppress_event()

        if self._pausado:
            return False
        acao = self._mapa_teclado.get(vk)
        if acao is None:
            return False
        if descendo:
            # Repetição automática de tecla segurada não dispara de novo.
            if vk not in self._engolindo_tecla:
                self._engolindo_tecla.add(vk)
                self._ao_acionar(acao)
        self._teclado.suppress_event()
        return False
