"""Reprodução de áudio em fluxo: toca um trecho enquanto o próximo é gerado.

parar() corta na hora. Os eventos ao_iniciar/ao_terminar avisam a interface
(para mostrar/esconder o ícone de leitura).
"""
from __future__ import annotations

import collections
import logging
import threading
from typing import Callable

import numpy as np
import sounddevice as sd

log = logging.getLogger(__name__)


class Player:
    def __init__(self, ao_iniciar: Callable[[], None], ao_terminar: Callable[[], None]) -> None:
        self._ao_iniciar = ao_iniciar
        self._ao_terminar = ao_terminar
        self._lock = threading.Lock()
        self._stream: sd.OutputStream | None = None
        self._buf: collections.deque[np.ndarray] = collections.deque()
        self._pos = 0
        self._sem_mais_dados = False
        self._ativo = False     # há uma leitura em andamento (ícone visível)
        self._sessao = 0

    # ---- chamado pela thread de leitura -------------------------------
    def iniciar(self, taxa: int) -> int:
        self.parar()
        with self._lock:
            self._sessao += 1
            sessao = self._sessao
            self._buf.clear()
            self._pos = 0
            self._sem_mais_dados = False
        stream = sd.OutputStream(
            samplerate=taxa, channels=1, dtype="float32", latency="low",
            callback=lambda *a: self._callback(sessao, *a),
            finished_callback=lambda: self._acabou(sessao),
        )
        with self._lock:
            if sessao != self._sessao:   # parar() chegou no meio
                stream.close()
                return sessao
            self._stream = stream
        return sessao

    def adicionar(self, sessao: int, audio: np.ndarray) -> None:
        avisar = False
        with self._lock:
            if sessao != self._sessao or self._stream is None:
                return
            self._buf.append(audio.astype(np.float32, copy=False))
            if not self._ativo:
                self._ativo = True
                avisar = True
                self._stream.start()
        if avisar:
            self._ao_iniciar()

    def pendente(self, sessao: int) -> float:
        """Segundos de áudio na fila que ainda não tocaram."""
        with self._lock:
            if sessao != self._sessao or self._stream is None:
                return 0.0
            return (sum(map(len, self._buf)) - self._pos) / self._stream.samplerate

    def finalizar(self, sessao: int) -> None:
        terminou_vazio = False
        with self._lock:
            if sessao != self._sessao:
                return
            self._sem_mais_dados = True
            if not self._ativo:          # nada foi tocado
                terminou_vazio = True
        if terminou_vazio:
            self.parar(sessao)

    # ---- pode ser chamado de qualquer thread ---------------------------
    def parar(self, somente_sessao: int | None = None) -> None:
        with self._lock:
            if somente_sessao is not None and somente_sessao != self._sessao:
                return
            self._sessao += 1
            stream, self._stream = self._stream, None
            self._buf.clear()
            estava_ativo, self._ativo = self._ativo, False
        if stream is not None:
            try:
                stream.abort()
                stream.close()
            except Exception:
                log.exception("Erro ao fechar o áudio")
        if estava_ativo:
            self._ao_terminar()

    # ---- callbacks do PortAudio -----------------------------------------
    def _callback(self, sessao, outdata, frames, _time, _status) -> None:
        with self._lock:
            if sessao != self._sessao:
                outdata.fill(0)
                raise sd.CallbackAbort
            i = 0
            while i < frames and self._buf:
                trecho = self._buf[0]
                n = min(frames - i, len(trecho) - self._pos)
                outdata[i:i + n, 0] = trecho[self._pos:self._pos + n]
                i += n
                self._pos += n
                if self._pos >= len(trecho):
                    self._buf.popleft()
                    self._pos = 0
            outdata[i:, 0] = 0
            if not self._buf and self._sem_mais_dados:
                raise sd.CallbackStop

    def _acabou(self, sessao: int) -> None:
        # Fim natural: avisa e deixa o fechamento do stream para outra thread.
        with self._lock:
            if sessao != self._sessao or not self._ativo:
                return
        threading.Thread(target=self.parar, args=(sessao,), daemon=True).start()
