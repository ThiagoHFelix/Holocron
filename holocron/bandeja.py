"""Ícone e menu na bandeja do sistema (pystray)."""
from __future__ import annotations

import threading
from typing import Callable

import pystray

from . import NOME
from .icone import desenhar


class _IconeClique(pystray.Icon):
    """Abre o menu também com o clique esquerdo (o padrão é só o direito)."""

    def _on_notify(self, wparam, lparam):  # noqa: D401 - API interna do pystray (Windows)
        from pystray._util import win32

        if lparam == win32.WM_LBUTTONUP:
            lparam = win32.WM_RBUTTONUP
        return super()._on_notify(wparam, lparam)


class Bandeja:
    def __init__(self, ao_pausar: Callable[[], None], ao_configurar: Callable[[], None],
                 ao_sair: Callable[[], None], esta_pausado: Callable[[], bool]) -> None:
        self._esta_pausado = esta_pausado
        menu = pystray.Menu(
            pystray.MenuItem("Pausar", lambda: ao_pausar(), checked=lambda _i: esta_pausado()),
            pystray.MenuItem("Configurações", lambda: ao_configurar()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Sair", lambda: ao_sair()),
        )
        self._icone = _IconeClique(NOME, desenhar(64), NOME, menu)

    def iniciar(self) -> None:
        threading.Thread(target=self._icone.run, name="bandeja", daemon=True).start()

    def atualizar(self) -> None:
        pausado = self._esta_pausado()
        self._icone.icon = desenhar(64, pausado)
        self._icone.title = f"{NOME} (pausado)" if pausado else NOME
        self._icone.update_menu()

    def notificar(self, texto: str) -> None:
        try:
            self._icone.notify(texto, NOME)
        except Exception:
            pass

    def parar(self) -> None:
        self._icone.stop()
