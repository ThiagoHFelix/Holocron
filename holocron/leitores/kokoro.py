"""Leitor Kokoro (kokoro-onnx), roda localmente só na CPU."""
from __future__ import annotations

import os

import numpy as np

from ..config import PASTA_MODELOS
from .base import Leitor, Voz

ARQUIVO_MODELO = PASTA_MODELOS / "kokoro-v1.0.int8.onnx"
ARQUIVO_VOZES = PASTA_MODELOS / "voices-v1.0.bin"

NOMES_VOZES = {
    "pf_dora": "Dora (feminina)",
    "pm_alex": "Alex (masculina)",
    "pm_santa": "Santa (masculina)",
}


class KokoroLeitor(Leitor):
    id = "kokoro"
    nome = "Kokoro"

    def __init__(self) -> None:
        self._kokoro = None

    def carregar(self) -> None:
        import onnxruntime as ort
        from kokoro_onnx import Kokoro

        if not ARQUIVO_MODELO.exists() or not ARQUIVO_VOZES.exists():
            raise FileNotFoundError(
                f"Modelo do Kokoro não encontrado em {PASTA_MODELOS}. Rode instalar.bat."
            )
        opcoes = ort.SessionOptions()
        # Deixa núcleos livres para o jogo.
        opcoes.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 4) // 2))
        opcoes.inter_op_num_threads = 1
        sessao = ort.InferenceSession(
            str(ARQUIVO_MODELO), sess_options=opcoes, providers=["CPUExecutionProvider"]
        )
        self._kokoro = Kokoro.from_session(sessao, str(ARQUIVO_VOZES))
        # Aquece o modelo para a primeira leitura começar rápido.
        self.sintetizar("Olá.", self.voz_padrao(), 1.0)

    def vozes(self) -> list[Voz]:
        ids = list(NOMES_VOZES)
        if self._kokoro is not None:
            ids = sorted(v for v in self._kokoro.get_voices() if v.startswith(("pf_", "pm_")))
        return [Voz(i, NOMES_VOZES.get(i, i)) for i in ids]

    def voz_padrao(self) -> str:
        return "pf_dora"

    @classmethod
    def sugerir_vozes(cls, vozes: list[Voz]) -> dict[str, str]:
        return {"narrador": "pm_santa", "homem": "pm_alex", "mulher": "pf_dora"}

    @property
    def taxa_amostragem(self) -> int:
        return 24000

    def sintetizar(self, texto: str, voz: str, velocidade: float) -> np.ndarray:
        if self._kokoro is None:
            raise RuntimeError("Kokoro não carregado")
        amostras, _sr = self._kokoro.create(
            texto, voice=voz, speed=float(velocidade), lang="pt-br"
        )
        return np.asarray(amostras, dtype=np.float32)

    def descarregar(self) -> None:
        self._kokoro = None
