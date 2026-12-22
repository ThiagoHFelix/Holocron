"""Seção "Diálogos do Pathfinder" da janela de configurações."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from .. import leitores, pathfinder

PAPEIS = ((pathfinder.NARRADOR, "Narrador"), (pathfinder.HOMEM, "Homens"),
          (pathfinder.MULHER, "Mulheres"))
PERSONAGENS = {"Masculino": pathfinder.HOMEM, "Feminino": pathfinder.MULHER}


class SecaoDialogos:
    """vozes_de(leitor_id): lista de Voz. ao_trocar(): o leitor escolhido mudou."""

    def __init__(self, pai: tk.Misc, cfg: dict, vozes_de: Callable[[str], list],
                 ao_trocar: Callable[[], None]) -> None:
        self._vozes_de = vozes_de
        self._ao_trocar = ao_trocar
        self.quadro = q = ttk.LabelFrame(pai, text="Diálogos do Pathfinder", padding=10)
        q.columnconfigure(1, weight=1)

        self._ativo = tk.BooleanVar(value=bool(cfg["dialogos"]))
        ttk.Checkbutton(q, text="Ler os diálogos automaticamente", variable=self._ativo).grid(
            row=0, column=0, columnspan=2, sticky="w")
        self._pular = tk.BooleanVar(value=bool(cfg["dialogos_pular_dublados"]))
        ttk.Checkbutton(q, text="Pular as falas já dubladas pelo jogo",
                        variable=self._pular).grid(row=1, column=0, columnspan=2, sticky="w")

        self._ids = {cls.nome: cls.id for cls in leitores.LEITORES.values()}
        self._leitor = self._lista(2, "Leitor", list(self._ids))
        self._leitor.set(next((n for n, i in self._ids.items() if i == cfg["dialogos_leitor"]),
                              next(iter(self._ids))))
        self._leitor.bind("<<ComboboxSelected>>", lambda _e: self._trocou())

        self._vozes: dict[str, ttk.Combobox] = {}
        self._mapa: dict[str, str] = {}
        for i, (papel, rotulo) in enumerate(PAPEIS):
            self._vozes[papel] = self._lista(3 + i, rotulo, [])
        self._personagem = self._lista(6, "Meu personagem", list(PERSONAGENS))
        self._personagem.set(next((n for n, p in PERSONAGENS.items()
                                   if p == cfg["dialogos_personagem"]), "Masculino"))
        self.atualizar_vozes(dict(cfg["dialogos_vozes"]))

    def _lista(self, linha: int, rotulo: str, valores: list[str]) -> ttk.Combobox:
        ttk.Label(self.quadro, text=rotulo).grid(row=linha, column=0, sticky="w",
                                                 padx=(0, 12), pady=3)
        cb = ttk.Combobox(self.quadro, state="readonly", values=valores)
        cb.grid(row=linha, column=1, sticky="ew", pady=3)
        return cb

    @property
    def leitor_id(self) -> str:
        return self._ids[self._leitor.get()]

    def _trocou(self) -> None:
        self.atualizar_vozes({})
        self._ao_trocar()

    def _escolhidas(self) -> dict[str, str]:
        return {p: self._mapa[cb.get()] for p, cb in self._vozes.items() if cb.get() in self._mapa}

    def atualizar_vozes(self, preferidas: dict[str, str] | None = None) -> None:
        """Refaz as listas; sem preferidas, mantém as vozes já escolhidas."""
        if preferidas is None:
            preferidas = self._pendentes | self._escolhidas()
        self._pendentes = preferidas      # vozes da nuvem podem chegar depois
        vozes = self._vozes_de(self.leitor_id)
        sugeridas = leitores.LEITORES[self.leitor_id].sugerir_vozes(vozes)
        self._mapa = {v.nome: v.id for v in vozes}
        nomes = {v.id: v.nome for v in vozes}
        for papel, cb in self._vozes.items():
            cb.configure(values=list(self._mapa))
            cb.set(nomes.get(preferidas.get(papel, "")) or nomes.get(sugeridas.get(papel, ""), ""))

    def valores(self) -> dict:
        return {
            "dialogos": self._ativo.get(),
            "dialogos_pular_dublados": self._pular.get(),
            "dialogos_leitor": self.leitor_id,
            "dialogos_vozes": self._pendentes | self._escolhidas(),
            "dialogos_personagem": PERSONAGENS[self._personagem.get()],
        }
