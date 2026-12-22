"""Holocron: junta atalhos, seleção, captura, OCR, voz, bandeja e configurações.

Threads:
  * principal  – Tkinter (seleção, ícone de leitura, configurações)
  * ganchos    – pynput (mouse/teclado); só enfileiram ações
  * bandeja    – pystray
  * leitura    – OCR + síntese de voz, frase por frase
  * pathfinder – acompanha os diálogos do jogo
  * PortAudio  – reprodução do áudio
"""
from __future__ import annotations

import ctypes
import logging
import logging.handlers
import queue
import sys
import threading
import time
import tkinter as tk
import winsound
from functools import partial
from tkinter import messagebox

from PIL import ImageTk

from . import NOME, VERSAO, config, leitores, pathfinder
from .atalhos import Atalhos
from .bandeja import Bandeja
from .captura import capturar, monitor_do_cursor
from .icone import desenhar
from .ocr import Ocr, OcrIndisponivel, dividir_frases
from .player import Player
from .ui.configuracoes import JanelaConfiguracoes
from .ui.indicador import Indicador
from .ui.selecao import Selecao

log = logging.getLogger("holocron")


class _Motor:
    """Um leitor carregado (ou carregando) em segundo plano."""

    def __init__(self, leitor_id: str, cfg: dict, avisar) -> None:
        self.leitor: leitores.Leitor | None = None
        self.pronto = threading.Event()
        self._descartado = False

        def carregar() -> None:
            novo = leitores.criar(leitor_id)
            try:
                novo.configurar(cfg)
                novo.carregar()
                if self._descartado:
                    novo.descarregar()
                    return
                self.leitor = novo
                log.info("Leitor %s carregado", novo.nome)
            except Exception as e:
                log.exception("Falha ao carregar o leitor %s", leitor_id)
                avisar(f"Erro ao carregar a voz: {e}")
            finally:
                self.pronto.set()

        threading.Thread(target=carregar, name="carregar-leitor", daemon=True).start()

    def descartar(self) -> None:
        self._descartado = True
        if self.leitor is not None:
            self.leitor.descarregar()


class App:
    def __init__(self) -> None:
        self.cfg = config.carregar()
        self._fila_ui: queue.Queue = queue.Queue()
        self._fila_leitura: queue.Queue = queue.Queue()
        self._geracao = 0
        self._monitor_atual: dict | None = None
        self._selecao: Selecao | None = None
        self._janela_cfg: JanelaConfiguracoes | None = None
        self._saindo = False

        self.raiz = tk.Tk()
        self.raiz.withdraw()
        self.raiz.title(NOME)
        self.raiz.report_callback_exception = (
            lambda *exc: log.error("Erro na interface", exc_info=exc))
        self.raiz.icone_tk = ImageTk.PhotoImage(desenhar(32))  # type: ignore[attr-defined]
        self.raiz.iconphoto(True, self.raiz.icone_tk)  # type: ignore[attr-defined]

        self.indicador = Indicador(self.raiz)
        self.player = Player(
            ao_iniciar=lambda: self._na_ui(self._mostrar_indicador),
            ao_terminar=lambda: self._na_ui(self.indicador.esconder),
        )

        self._motores: dict[str, _Motor] = {}
        self._carregar_motores()

        self.atalhos = Atalhos(self._acionado)
        self.atalhos.definir(self.cfg["botao_ler"], self.cfg["botao_parar"])

        self.bandeja = Bandeja(
            ao_pausar=lambda: self._na_ui(self._alternar_pausa),
            ao_configurar=lambda: self._na_ui(self._abrir_configuracoes),
            ao_sair=lambda: self._na_ui(self.sair),
            esta_pausado=lambda: self.atalhos.pausado,
        )

    # ---- ciclo de vida ----------------------------------------------------
    def executar(self) -> None:
        threading.Thread(target=self._trabalhar, name="leitura", daemon=True).start()
        self.atalhos.iniciar()
        self.bandeja.iniciar()
        self._observador: pathfinder.Observador | None = None
        self._preparando = threading.Lock()
        threading.Thread(target=self._preparar_dialogos, name="dialogos", daemon=True).start()
        self.raiz.after(40, self._bombear)
        log.info("%s %s iniciado", NOME, VERSAO)
        self.raiz.mainloop()

    def sair(self) -> None:
        if self._saindo:
            return
        self._saindo = True
        log.info("Saindo")
        self._geracao += 1
        self._fila_leitura.put(None)
        for etapa in (self.atalhos.parar, self.player.parar, self.bandeja.parar):
            try:
                etapa()
            except Exception:
                log.exception("Erro ao encerrar")
        self.raiz.quit()

    def _na_ui(self, func) -> None:
        """Agenda func para rodar na thread da interface (seguro de qualquer thread)."""
        self._fila_ui.put(func)

    def _bombear(self) -> None:
        try:
            while True:
                func = self._fila_ui.get_nowait()
                try:
                    func()
                except Exception:
                    log.exception("Erro ao processar evento")
        except queue.Empty:
            pass
        if not self._saindo:
            self.raiz.after(40, self._bombear)

    # ---- leitor (motor de voz) -------------------------------------------
    def _carregar_motores(self) -> None:
        """Mantém carregados só os leitores em uso (seleção e diálogos)."""
        em_uso = {self.cfg["leitor"]}
        if self.cfg["dialogos"] and pathfinder.PASTA_JOGO.exists():
            em_uso.add(self.cfg["dialogos_leitor"])
        for leitor_id in list(self._motores):
            if leitor_id not in em_uso:
                self._motores.pop(leitor_id).descartar()
        for leitor_id in em_uso - set(self._motores):
            self._motores[leitor_id] = _Motor(leitor_id, self.cfg, self._avisar)

    def _avisar(self, texto: str) -> None:
        self._na_ui(lambda: self.bandeja.notificar(texto))

    def _vozes_de(self, leitor_id: str) -> list:
        motor = self._motores.get(leitor_id)
        if motor is not None and motor.leitor is not None:
            return motor.leitor.vozes()
        return leitores.criar(leitor_id).vozes()

    # ---- botões ---------------------------------------------------------
    def _acionado(self, acao: str) -> None:  # thread do gancho
        self._na_ui(self._iniciar_selecao if acao == "ler" else self._parar_leitura)

    def _iniciar_selecao(self) -> None:
        if self._selecao is not None or self._saindo:
            return
        try:
            monitor = monitor_do_cursor()
            # "Congela" a tela antes de escurecer: o recorte vem desta imagem.
            imagem = capturar(monitor)
        except Exception:
            log.exception("Falha na captura de tela")
            return
        self.atalhos.ao_esc = lambda: self._na_ui(self._cancelar_selecao)
        self._selecao = Selecao(self.raiz, monitor,
                                partial(self._area_escolhida, imagem, monitor))

    def _cancelar_selecao(self) -> None:
        if self._selecao is not None:
            self._selecao.cancelar()

    def _area_escolhida(self, imagem, monitor: dict, regiao: dict | None) -> None:
        self._selecao = None
        self.atalhos.ao_esc = None
        if regiao is None:
            return
        x = regiao["left"] - monitor["left"]
        y = regiao["top"] - monitor["top"]
        recorte = imagem.crop((x, y, x + regiao["width"], y + regiao["height"]))
        self._parar_leitura()            # corta a leitura atual
        self._monitor_atual = monitor
        self._fila_leitura.put((self._geracao, recorte))

    def _parar_leitura(self) -> None:
        self._geracao += 1
        self._cancelar_selecao()
        self.player.parar()

    def _mostrar_indicador(self) -> None:
        self.indicador.mostrar(self._monitor_atual or monitor_do_cursor())

    # ---- thread de leitura -------------------------------------------
    def _trabalhar(self) -> None:
        try:
            ocr = Ocr()
        except OcrIndisponivel as e:
            log.error(str(e))
            self._na_ui(lambda: messagebox.showerror(NOME, str(e)))
            return
        except Exception:
            log.exception("Falha ao iniciar o OCR")
            return

        while True:
            item = self._fila_leitura.get()
            if item is None:
                return
            geracao, conteudo = item
            try:
                if isinstance(conteudo, list):
                    self._ler_dialogo(geracao, conteudo)
                else:
                    self._ler(ocr, geracao, conteudo)
            except leitores.FalhaLeitor as e:
                log.warning("Leitura interrompida: %s", e)
                if geracao == self._geracao:
                    self._avisar(str(e))
                    self.player.parar()
            except Exception:
                log.exception("Erro durante a leitura")
                self.player.parar()

    def _ler(self, ocr: Ocr, geracao: int, imagem) -> None:
        if geracao != self._geracao:
            return
        texto = ocr.ler(imagem)
        if geracao != self._geracao:
            return
        frases = dividir_frases(texto) if texto else []
        if not frases:
            winsound.Beep(660, 90)
            return
        log.info("Lendo %d frase(s), %d caracteres", len(frases), len(texto))
        voz = self.cfg["voz"]
        self._falar(geracao, self.cfg["leitor"], [(f, voz) for f in frases])

    def _falar(self, geracao: int, leitor_id: str, frases: list[tuple[str, str]]) -> None:
        """Lê [(frase, id da voz ou papel), ...] até o fim ou até a geração mudar."""
        motor = self._motores.get(leitor_id)
        if motor is None:
            return
        motor.pronto.wait()
        leitor = motor.leitor
        if leitor is None:
            winsound.Beep(330, 150)
            return
        vozes = leitor.vozes()
        disponiveis = {v.id for v in vozes}
        papeis = leitor.sugerir_vozes(vozes)
        velocidade = float(self.cfg["velocidade"])

        sessao = self.player.iniciar(leitor.taxa_amostragem)
        for frase, voz in frases:
            while (leitor.antecedencia is not None and geracao == self._geracao
                   and self.player.pendente(sessao) > leitor.antecedencia):
                time.sleep(0.05)
            if geracao != self._geracao:
                break
            voz = papeis.get(voz, voz)
            if voz not in disponiveis:
                voz = leitor.voz_padrao()
            audio = leitor.sintetizar(frase, voz, velocidade)
            if geracao != self._geracao:
                break
            self.player.adicionar(sessao, audio)
        self.player.finalizar(sessao)

    # ---- diálogos do Pathfinder ----------------------------------------
    def _preparar_dialogos(self) -> None:
        with self._preparando:
            if not self.cfg["dialogos"] or self._observador is not None:
                return
            jogo = pathfinder.pasta_instalacao()
            if jogo is None:
                return
            try:
                pathfinder.preparar_banco(jogo)
            except Exception:
                log.exception("Falha ao preparar os diálogos do Pathfinder")
                self._avisar("Não foi possível preparar os diálogos do Pathfinder.")
                return
            self._observador = pathfinder.Observador(
                ao_falar=lambda ids: self._na_ui(partial(self._dialogo_novo, ids)),
                ao_terminar=lambda: self._na_ui(self._dialogo_terminou))
            self._observador.iniciar()
            log.info("Acompanhando os diálogos do Pathfinder")

    def _dialogo_novo(self, ids: list[str]) -> None:
        if not self.cfg["dialogos"] or self.atalhos.pausado or self._saindo:
            return
        self._geracao += 1               # corta a fala anterior
        self.player.parar()
        self._monitor_atual = monitor_do_cursor()
        self._fila_leitura.put((self._geracao, ids))

    def _dialogo_terminou(self) -> None:
        if self.cfg["dialogos"] and not self.atalhos.pausado:
            self._geracao += 1
            self.player.parar()

    def _ler_dialogo(self, geracao: int, ids: list[str]) -> None:
        nome = pathfinder.nome_do_personagem()
        escolhidas = self.cfg["dialogos_vozes"]
        frases: list[tuple[str, str]] = []
        for ident in ids:
            fala = pathfinder.buscar_fala(ident)
            if fala is None:
                continue
            texto, papel, dublada = fala
            if dublada and self.cfg["dialogos_pular_dublados"]:
                continue
            for quem, trecho in pathfinder.montar(
                    texto, papel, self.cfg["dialogos_personagem"], nome):
                voz = escolhidas.get(quem) or quem
                frases += [(f, voz) for f in dividir_frases(trecho)]
        if frases and geracao == self._geracao:
            log.info("Lendo diálogo: %d frase(s), %d caracteres",
                     len(frases), sum(len(f) for f, _ in frases))
            self._falar(geracao, self.cfg["dialogos_leitor"], frases)

    # ---- bandeja / configurações ----------------------------------------
    def _alternar_pausa(self) -> None:
        self.atalhos.pausar(not self.atalhos.pausado)
        self.bandeja.atualizar()

    def _abrir_configuracoes(self) -> None:
        if self._janela_cfg is not None and self._janela_cfg.existe():
            self._janela_cfg.trazer_para_frente()
            return
        self._janela_cfg = JanelaConfiguracoes(
            self.raiz, self.cfg,
            capturar=lambda retorno: self.atalhos.capturar_proximo(
                lambda b: self._na_ui(partial(retorno, b))),
            cancelar_captura=lambda: self.atalhos.capturar_proximo(None),
            vozes_de=self._vozes_de,
            ao_salvar=self._salvar_configuracoes,
        )

    def _salvar_configuracoes(self, novo: dict, trocou_chave: bool = False) -> None:
        antigo = self.cfg
        self.cfg = novo
        config.salvar(novo)
        self.atalhos.definir(novo["botao_ler"], novo["botao_parar"])
        if trocou_chave or novo["modelo_elevenlabs"] != antigo["modelo_elevenlabs"]:
            motor = self._motores.pop("elevenlabs", None)
            if motor is not None:
                motor.descartar()
        if any(novo[k] != antigo[k] for k in ("leitor", "dialogos_leitor")) or trocou_chave:
            self._parar_leitura()
        self._carregar_motores()
        threading.Thread(target=self._preparar_dialogos, name="dialogos", daemon=True).start()
        log.info("Configurações salvas")


# ---- inicialização do processo -------------------------------------------
def _configurar_log() -> None:
    config.PASTA_DADOS.mkdir(parents=True, exist_ok=True)
    manipulador = logging.handlers.RotatingFileHandler(
        config.PASTA_DADOS / "holocron.log", maxBytes=512_000, backupCount=1, encoding="utf-8")
    manipulador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)
    raiz.addHandler(manipulador)
    if sys.stderr is not None and sys.stderr.isatty():
        raiz.addHandler(logging.StreamHandler())
    sys.excepthook = lambda *exc: log.critical("Erro não tratado", exc_info=exc)
    threading.excepthook = lambda a: log.critical(
        "Erro não tratado na thread %s", a.thread, exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


def _instancia_unica():
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\Holocron_InstanciaUnica")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return mutex


def _dpi_aware() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # por monitor
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()


def main() -> None:
    _configurar_log()
    mutex = _instancia_unica()
    if mutex is None:
        ctypes.windll.user32.MessageBoxW(None, f"O {NOME} já está aberto (veja a bandeja).", NOME, 0x40)
        return
    _dpi_aware()
    try:
        App().executar()
    except Exception:
        log.exception("Falha fatal")
        raise
