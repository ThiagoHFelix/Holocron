"""Janela de configurações do Holocron."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from .. import NOME, config, inicializacao, segredos
from ..leitores import LEITORES, FalhaLeitor, elevenlabs
from .dialogos import SecaoDialogos


class JanelaConfiguracoes:
    """
    capturar(retorno): pede ao app o próximo botão/tecla apertado (retorno recebe
        o dicionário do botão ou None se cancelado). Chamado na thread da interface.
    vozes_de(leitor_id): lista de Voz do leitor.
    ao_salvar(cfg, trocou_chave): aplica e grava a nova configuração.
    """

    def __init__(self, raiz: tk.Tk, cfg: dict,
                 capturar: Callable[[Callable[[dict | None], None]], None],
                 cancelar_captura: Callable[[], None],
                 vozes_de: Callable[[str], list],
                 ao_salvar: Callable[[dict, bool], None]) -> None:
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
        cb_leitor.bind("<<ComboboxSelected>>", lambda _e: self._trocou_leitor())
        linha += 1

        # --- só do ElevenLabs --------------------------------------------
        self._chave_salva = segredos.ler("elevenlabs")
        self._vozes_eleven: list | None = None    # resultado do botão Verificar
        self._respostas: queue.Queue = queue.Queue()
        self._q_eleven = fe = ttk.Frame(q)
        fe.grid(row=linha, column=0, columnspan=2, sticky="ew", pady=4)
        fe.columnconfigure(1, weight=1)
        ttk.Label(fe, text="Chave da API").grid(row=0, column=0, sticky="w", padx=(0, 12))
        self._var_chave = tk.StringVar(value=self._chave_salva)
        ttk.Entry(fe, textvariable=self._var_chave, show="•").grid(row=0, column=1, sticky="ew")
        self._b_verificar = ttk.Button(fe, text="Verificar", command=self._verificar)
        self._b_verificar.grid(row=0, column=2, padx=(8, 0))
        ttk.Label(fe, text="Modelo").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self._modelos = {nome: i for i, nome in elevenlabs.MODELOS.items()}
        self._var_modelo = tk.StringVar(value=elevenlabs.MODELOS.get(
            self._cfg.get("modelo_elevenlabs"),
            elevenlabs.MODELOS[elevenlabs.MODELO_PADRAO]))
        ttk.Combobox(fe, textvariable=self._var_modelo, state="readonly",
                     values=list(self._modelos)).grid(
            row=1, column=1, columnspan=2, sticky="ew", pady=(8, 0))
        self._rot_eleven = ttk.Label(
            fe, foreground="#666", wraplength=380,
            text="O texto selecionado é enviado ao ElevenLabs e gasta créditos.\n"
                 "Velocidade: de 0,7× a 1,2×.")
        self._rot_eleven.grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))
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

        # --- diálogos do jogo ----------------------------------------------
        self._dialogos = SecaoDialogos(q, self._cfg, self._lista_vozes, self._mostrar_eleven)
        self._dialogos.quadro.grid(row=linha, column=0, columnspan=2, sticky="ew", pady=(10, 0))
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
        self._mostrar_eleven()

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

    def _lista_vozes(self, leitor_id: str) -> list:
        if leitor_id == "elevenlabs" and self._vozes_eleven is not None:
            return self._vozes_eleven
        return self._vozes_de(leitor_id)

    def _atualizar_vozes(self, preferida: str | None = None) -> None:
        leitor_id = self._leitores[self._var_leitor.get()]
        vozes = self._lista_vozes(leitor_id)
        self._mapa_vozes = {v.nome: v.id for v in vozes}
        self._cb_voz.configure(values=list(self._mapa_vozes))
        atual = preferida or self._mapa_vozes.get(self._var_voz.get())
        nome = next((n for n, i in self._mapa_vozes.items() if i == atual), None)
        self._var_voz.set(nome or (next(iter(self._mapa_vozes)) if self._mapa_vozes else ""))

    # ---- ElevenLabs --------------------------------------------------
    def _mostrar_eleven(self) -> None:
        if "elevenlabs" in (self._leitores[self._var_leitor.get()], self._dialogos.leitor_id):
            self._q_eleven.grid()
            if self._var_chave.get().strip():
                self._verificar()
        else:
            self._q_eleven.grid_remove()

    def _trocou_leitor(self) -> None:
        self._atualizar_vozes()
        self._mostrar_eleven()

    def _verificar(self) -> None:
        """Busca vozes e créditos fora da thread da interface (não gasta créditos)."""
        chave = self._var_chave.get().strip()
        self._b_verificar.state(["disabled"])
        self._rot_eleven.configure(text="Verificando…")

        def buscar() -> None:
            vozes, texto = None, ""
            try:
                vozes = elevenlabs.buscar_vozes(chave)
                texto = f"Chave certa: {len(vozes)} vozes."
                usados, limite = elevenlabs.buscar_creditos(chave)
                restam = f"{max(0, limite - usados):,}".replace(",", ".")
                total = f"{limite:,}".replace(",", ".")
                texto = f"Chave certa: {len(vozes)} vozes. Restam {restam} de {total} créditos."
            except elevenlabs.SemPermissao:
                texto += " A chave não permite ver os créditos."
            except FalhaLeitor as e:
                texto = f"{texto} Créditos: {e}" if vozes is not None else str(e)
            except Exception as e:
                texto = f"Resposta inesperada do ElevenLabs: {type(e).__name__}"
            self._respostas.put((vozes, texto))

        threading.Thread(target=buscar, name="verificar-chave", daemon=True).start()
        self.win.after(100, self._esperar_resposta)

    def _esperar_resposta(self) -> None:
        if not self.existe():
            return
        try:
            vozes, texto = self._respostas.get_nowait()
        except queue.Empty:
            self.win.after(100, self._esperar_resposta)
            return
        self._b_verificar.state(["!disabled"])
        self._rot_eleven.configure(text=texto)
        if vozes is not None:
            self._vozes_eleven = vozes
            if self._leitores[self._var_leitor.get()] == "elevenlabs":
                self._atualizar_vozes(self._mapa_vozes.get(self._var_voz.get())
                                      or self._cfg.get("voz"))
            if self._dialogos.leitor_id == "elevenlabs":
                self._dialogos.atualizar_vozes()

    def _salvar(self) -> None:
        cfg = dict(self._cfg)
        cfg["leitor"] = self._leitores[self._var_leitor.get()]
        cfg["voz"] = self._mapa_vozes.get(self._var_voz.get(), cfg.get("voz"))
        cfg["velocidade"] = round(float(self._var_vel.get()), 2)
        cfg["modelo_elevenlabs"] = self._modelos[self._var_modelo.get()]
        cfg.update(self._dialogos.valores())
        chave = self._var_chave.get().strip()
        trocou_chave = chave != self._chave_salva
        if trocou_chave:
            try:
                segredos.salvar("elevenlabs", chave)
            except OSError as e:
                messagebox.showerror(NOME, f"Não foi possível guardar a chave:\n{e}",
                                     parent=self.win)
                return
        try:
            inicializacao.definir(self._var_iniciar.get())
        except Exception as e:  # pragma: no cover - depende do sistema
            messagebox.showerror(NOME, f"Não foi possível alterar a inicialização:\n{e}",
                                 parent=self.win)
        self._ao_salvar(cfg, trocou_chave)
        self.fechar()

    def fechar(self) -> None:
        if self._gravando:
            self._cancelar_captura()
        if self.win is not None:
            self.win.destroy()
            self.win = None
