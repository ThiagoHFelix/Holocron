"""Registro dos leitores (motores de voz) disponíveis.

Para adicionar um leitor, importe a classe e inclua-a em LEITORES.
"""
from __future__ import annotations

from .base import FalhaLeitor, Leitor, Voz
from .elevenlabs import ElevenLabsLeitor
from .kokoro import KokoroLeitor

LEITORES: dict[str, type[Leitor]] = {
    KokoroLeitor.id: KokoroLeitor,
    ElevenLabsLeitor.id: ElevenLabsLeitor,
}

LEITOR_PADRAO = KokoroLeitor.id


def criar(leitor_id: str) -> Leitor:
    return LEITORES.get(leitor_id, LEITORES[LEITOR_PADRAO])()


__all__ = ["FalhaLeitor", "Leitor", "Voz", "LEITORES", "LEITOR_PADRAO", "criar"]
