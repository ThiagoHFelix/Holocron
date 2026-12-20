"""Interface comum para os motores de voz (leitores).

Para adicionar um leitor novo:
  1. Crie um módulo em holocron/leitores/ com uma classe que herda de Leitor.
  2. Registre a classe em LEITORES, no arquivo holocron/leitores/__init__.py.
Nada mais no programa precisa mudar.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Voz:
    id: str      # identificador interno, salvo na configuração
    nome: str    # nome mostrado na janela de configurações


class Leitor(ABC):
    #: identificador interno, salvo na configuração (ex.: "kokoro")
    id: str = ""
    #: nome mostrado na lista "Leitor"
    nome: str = ""

    @abstractmethod
    def carregar(self) -> None:
        """Carrega o modelo. Chamado uma vez, fora da thread da interface."""

    @abstractmethod
    def vozes(self) -> list[Voz]:
        """Vozes em português disponíveis neste leitor."""

    @abstractmethod
    def voz_padrao(self) -> str:
        """Id da voz usada quando a configurada não existe neste leitor."""

    @property
    @abstractmethod
    def taxa_amostragem(self) -> int:
        """Taxa de amostragem (Hz) do áudio devolvido por sintetizar()."""

    @abstractmethod
    def sintetizar(self, texto: str, voz: str, velocidade: float) -> np.ndarray:
        """Gera a fala de um trecho curto de texto.

        Deve devolver um array numpy float32 mono, valores entre -1 e 1.
        """

    def descarregar(self) -> None:
        """Libera memória (opcional)."""
