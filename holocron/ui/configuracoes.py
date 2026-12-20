"""Janela de configurações do Holocron."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from .. import NOME, config, inicializacao
from ..leitores import LEITORES


class JanelaConfiguracoes:
    """
    capturar(retorno): pede ao app o próximo botão/tecla apertado (retorno recebe
        o dicionário do botão ou None se cancelado). Chamado na thread da interface.
    vozes_de(leitor_id): lista de Voz do leitor.
    ao_salvar(cfg): aplica e grava a nova configuração.
    """

    def __init__(self, raiz: tk.Tk, cfg: dict,
                 capturar: Callable[[Callable[[dict | None], None]], None],
                 cancelar_captura: Callable[[], None],
                 vozes_de: Callable[[str], list],
                 ao_salvar: Callable[[dict], None]) -> None:
        self._cfg = dict(cfg)
        self._capturar = capturar
        self._cancelar_captura = cancelar_captura
        self._vozes_de = vozes_de
        self._ao_salvar = ao_salvar
        self._gravando: str | None = None

        self.win = win = tk.Toplevel(raiz)
        win.title(f"{NOME} — Configurações")
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self.fechar)
        try:
            win.iconphoto(False, raiz.icone_tk)  # type: ignore[attr-defined]
        except Exception:
            pass

        q = ttk.Frame(win, padding=16)
        q.grid(sticky="nsew")
        q.columnconfigure(1, weight=1)
        linha = 0

        ttk.Label(q, text=NOME, font=("Segoe UI", 14, "bold")).grid(
            row=linha, column=0, columnspan=2, sticky="w", pady=(0, 10))
        linha += 1

        # --- botões --------------------------------------------------------
        self._botoes: dict[str, ttk.Button] = {}
        for chave, rotulo in (("botao_ler", "Botão de leitura"), ("botao_parar", "Botão de parar")):
            ttk.Label(q, text=rotulo).grid(row=linha, column=0, sticky="w", pady=4, padx=(0, 12))
            b = ttk.Button(q, width=36, command=lambda k=chave: self._gravar(k))
            b.grid(row=linha, column=1, sticky="ew", pady=4)
            self._botoes[chave] = b
            linha += 1
        self._dica = ttk.Label(
            q, foreground="#666",
            text="Clique no campo e aperte o botão do mouse (lateral ou meio)\n"
                 "ou a tecla desejada. Esc cancela.")
        self._dica.grid(row=linha, column=0, columnspan=2, sticky="w", pady=(0, 8))
        linha += 1

        # --- leitor / voz ------------------------------------------------
        ttk.Label(q, text="Leitor").grid(row=linha, column=0, sticky="w", pady=4)
        self._leitores = {cls.nome: cls.id for cls in LEITORES.values()}
        self._var_leitor = tk.StringVar(
            value=next((n for n, i in self._leitores.items() if i == self._cfg["leitor"]),
                       next(iter(self._leitores))))
        cb_leitor = ttk.Combobox(q, textvariable=self._var_leitor, state="readonly",
                                 values=list(self._leitores))
        cb_leitor.grid(row=linha, column=1, sticky="ew", pady=4)
        cb_leitor.bind("<<ComboboxSelected>>", lambda _e: self._atualizar_vozes())
        linha += 1

        ttk.Label(q, text="Voz").grid(row=linha, column=0, sticky="w", pady=4)
        self._var_voz = tk.StringVar()
        self._cb_voz = ttk.Combobox(q, textvariable=self._var_voz, state="readonly")
        self._cb_voz.grid(row=linha, column=1, sticky="ew", pady=4)
        linha += 1

        # --- velocidade ----------------------------------------------------
        ttk.Label(q, text="Velocidade").grid(row=linha, column=0, sticky="w", pady=4)
        fv = ttk.Frame(q)
        fv.grid(row=linha, column=1, sticky="ew", pady=4)
        fv.columnconfigure(0, weight=1)
        self._var_vel = tk.DoubleVar(value=float(self._cfg["velocidade"]))
        self._rot_vel = ttk.Label(fv, width=5)
        ttk.Scale(fv, from_=0.5, to=2.0, variable=self._var_vel,
                  command=lambda _v: self._mostrar_vel()).grid(row=0, column=0, sticky="ew")
        self._rot_vel.grid(row=0, column=1, padx=(8, 0))
        self._mostrar_vel()
        linha += 1

        # --- inicialização -------------------------------------------------
        self._var_iniciar = tk.BooleanVar(value=inicializacao.ativa())
        ttk.Checkbutton(q, text=f"Iniciar o {NOME} com o Windows",
                        variable=self._var_iniciar).grid(
            row=linha, column=0, columnspan=2, sticky="w", pady=(10, 4))
        linha += 1

        # --- ações -----------------------------------------------------------
        fb = ttk.Frame(q)
        fb.grid(row=linha, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(fb, text="Cancelar", command=self.fechar).pack(side="right")
        ttk.Button(fb, text="Salvar", command=self._salvar).pack(side="right", padx=(0, 8))

        self._atualizar_botoes()
        self._atualizar_vozes(self._cfg.get("voz"))

        win.update_idletasks()
        x = (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2
        y = (win.winfo_screenheight() - win.winfo_reqheight()) // 3
        win.geometry(f"+{x}+{y}")
        win.lift()
        win.attributes("-topmost", True)
        win.after(300, lambda: win.attributes("-topmost", False))
        win.focus_force()

    # ------------------------------------------------------------------
    def existe(self) -> bool:
        return self.win is not None and bool(self.win.winfo_exists())

    def trazer_para_frente(self) -> None:
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def _mostrar_vel(self) -> None:
        v = round(self._var_vel.get() * 20) / 20  # passos de 0,05
        self._var_vel.set(v)
        self._rot_vel.configure(text=f"{v:.2f}×".replace(".", ","))

    def _atualizar_botoes(self) -> None:
        for chave, b in self._botoes.items():
            if self._gravando == chave:
                b.configure(text="Aperte o botão ou a tecla…")
            else:
                b.configure(text=config.descrever_botao(self._cfg.get(chave)))

    def _gravar(self, chave: str) -> None:
        self._gravando = chave
        self._atualizar_botoes()

        def recebido(botao: dict | None) -> None:
            if self._gravando != chave or not self.existe():
                return
            if botao is not None:
                outra = "botao_parar" if chave == "botao_ler" else "botao_ler"
                if self._cfg.get(outra) == botao:
                    # Troca: não deixa o mesmo botão nas duas funções.
                    self._cfg[outra] = self._cfg.get(chave)
                self._cfg[chave] = botao
            self._gravando = None
            self._atualizar_botoes()

        self._capturar(recebido)

    def _atualizar_vozes(self, preferida: str | None = None) -> None:
        leitor_id = self._leitores[self._var_leitor.get()]
        vozes = self._vozes_de(leitor_id)
        self._mapa_vozes = {v.nome: v.id for v in vozes}
        self._cb_voz.configure(values=list(self._mapa_vozes))
        atual = preferida or self._mapa_vozes.get(self._var_voz.get())
        nome = next((n for n, i in self._mapa_vozes.items() if i == atual), None)
        self._var_voz.set(nome or (next(iter(self._mapa_vozes)) if self._mapa_vozes else ""))

    def _salvar(self) -> None:
        cfg = dict(self._cfg)
        cfg["leitor"] = self._leitores[self._var_leitor.get()]
        cfg["voz"] = self._mapa_vozes.get(self._var_voz.get(), cfg.get("voz"))
        cfg["velocidade"] = round(float(self._var_vel.get()), 2)
        try:
            inicializacao.definir(self._var_iniciar.get())
        except Exception as e:  # pragma: no cover - depende do sistema
            from tkinter import messagebox
            messagebox.showerror(NOME, f"Não foi possível alterar a inicialização:\n{e}",
                                 parent=self.win)
        self._ao_salvar(cfg)
        self.fechar()

    def fechar(self) -> None:
        if self._gravando:
            self._cancelar_captura()
        if self.win is not None:
            self.win.destroy()
            self.win = None
