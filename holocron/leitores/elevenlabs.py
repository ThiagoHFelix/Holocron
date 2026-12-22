"""Leitor ElevenLabs: vozes na nuvem (precisa de internet, chave de API e créditos)."""
from __future__ import annotations

import collections
import json
import logging
import urllib.error
import urllib.parse
import urllib.request

import numpy as np

from .. import segredos
from .base import FalhaLeitor, Leitor, Voz

log = logging.getLogger(__name__)

API = "https://api.elevenlabs.io"
TAXA = 24000                      # PCM de 44,1 kHz exige o plano Pro
VEL_MIN, VEL_MAX = 0.7, 1.2       # limites do ElevenLabs
LIMITE_CACHE = 50 * 1024 * 1024   # bytes de áudio guardados na memória

# id do modelo -> nome mostrado nas configurações
MODELOS = {
    "eleven_v4_turbo": "Rápido (v4 Turbo, metade dos créditos)",
    "eleven_v4": "Qualidade (v4)",
}
MODELO_PADRAO = "eleven_v4_turbo"

# Vozes padrão da ElevenLabs: Brian, Eric e Sarah.
VOZES_DIALOGO = {
    "narrador": "nPczCjzI2devNBz1zQrb",
    "homem": "cjVigY5qzO86Huf0OWal",
    "mulher": "EXAVITQu4vr4xnSDxMaL",
}

MENSAGENS = {
    "invalid_api_key": "Chave do ElevenLabs inválida. Confira em Configurações.",
    "missing_api_key": "Falta a chave do ElevenLabs. Abra Configurações.",
    "insufficient_permissions": "A chave do ElevenLabs não tem a permissão necessária.",
    "insufficient_credits": "Os créditos do ElevenLabs acabaram.",
    "quota_exceeded": "Os créditos do ElevenLabs (ou o limite da chave) acabaram.",
    "subscription_required": "Esta voz ou recurso exige um plano pago do ElevenLabs.",
    "paid_plan_required": "Esta voz ou recurso exige um plano pago do ElevenLabs.",
    "voice_access_denied": "Sua conta do ElevenLabs não tem acesso a esta voz.",
    "model_access_denied": "Sua conta do ElevenLabs não tem acesso a este modelo.",
}
POR_STATUS = {
    401: "O ElevenLabs recusou a chave. Confira a chave e as permissões dela.",
    402: "O ElevenLabs pediu créditos ou um plano pago.",
    403: "O ElevenLabs negou o acesso. Confira as permissões da chave.",
    429: "Muitos pedidos ao ElevenLabs. Tente de novo em instantes.",
}


class SemPermissao(FalhaLeitor):
    """A chave é válida, mas não foi liberada para esta consulta."""


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    """Não segue redirecionamentos, para a chave nunca ir a outro endereço."""

    def redirect_request(self, *args, **kwargs):
        return None


_http = urllib.request.build_opener(_SemRedirecionar)


def _traduzir_erro(status: int, corpo: bytes) -> FalhaLeitor:
    codigos: list[str] = []
    try:
        detalhe = json.loads(corpo).get("detail")
        if isinstance(detalhe, dict):
            codigos = [str(detalhe.get("code")), str(detalhe.get("status"))]
    except Exception:
        pass
    log.warning("ElevenLabs respondeu HTTP %s (%s)", status, ", ".join(codigos) or "sem código")
    if "missing_permissions" in codigos or "insufficient_permissions" in codigos:
        return SemPermissao(MENSAGENS["insufficient_permissions"])
    for codigo in codigos:
        if codigo in MENSAGENS:
            return FalhaLeitor(MENSAGENS[codigo])
    return FalhaLeitor(POR_STATUS.get(status, f"Erro do ElevenLabs (HTTP {status})."))


def _pedir(chave: str | None, caminho: str, corpo: dict | None = None) -> bytes:
    """chave=None faz uma consulta pública, sem autenticação."""
    if chave is None:
        return _enviar(caminho, corpo, {})
    if not chave:
        raise FalhaLeitor(MENSAGENS["missing_api_key"])
    if not (chave.isascii() and chave.isprintable()) or " " in chave:
        raise FalhaLeitor(MENSAGENS["invalid_api_key"])
    return _enviar(caminho, corpo, {"xi-api-key": chave})


def _enviar(caminho: str, corpo: dict | None, autenticacao: dict) -> bytes:
    pedido = urllib.request.Request(
        API + caminho,
        data=None if corpo is None else json.dumps(corpo).encode("utf-8"),
        headers={**autenticacao, "Content-Type": "application/json"},
    )
    try:
        with _http.open(pedido, timeout=15) as resposta:
            return resposta.read()
    except urllib.error.HTTPError as e:
        with e:
            raise _traduzir_erro(e.code, e.read()) from None
    except OSError as e:   # inclui URLError e tempo esgotado
        log.warning("Sem resposta do ElevenLabs: %s", e)
        raise FalhaLeitor("Sem resposta do ElevenLabs. Confira a internet.") from None


def _nome_voz(v: dict) -> str:
    nome = str(v.get("name") or v["voice_id"])
    if v.get("category") == "professional" and not v.get("is_owner"):
        nome += " [biblioteca: exige plano pago]"
    return nome


def buscar_vozes(chave: str) -> list[Voz]:
    """Vozes da conta; as verificadas em português vêm primeiro."""
    try:
        dados = json.loads(_pedir(chave, "/v2/voices?page_size=100"))
    except SemPermissao:
        # Chave só de Text to Speech: usa a lista pública das vozes padrão.
        dados = json.loads(_pedir(None, "/v1/voices"))

    def fala_portugues(v: dict) -> bool:
        return any(i.get("language") == "pt" for i in v.get("verified_languages") or [])

    vozes = sorted(dados.get("voices", []),
                   key=lambda v: (not fala_portugues(v), str(v.get("name")).lower()))
    resultado: list[Voz] = []
    usados: set[str] = set()
    for v in vozes:
        nome = _nome_voz(v)
        if nome in usados:       # a janela identifica a voz pelo nome
            nome = f"{nome} ({v['voice_id'][:6]})"
        usados.add(nome)
        resultado.append(Voz(v["voice_id"], nome))
    return resultado


def buscar_creditos(chave: str) -> tuple[int, int]:
    """(usados, limite) do período atual."""
    d = json.loads(_pedir(chave, "/v1/user/subscription"))
    return int(d["character_count"]), int(d["character_limit"])


class ElevenLabsLeitor(Leitor):
    id = "elevenlabs"
    nome = "ElevenLabs (internet)"
    antecedencia = 8.0   # não gera (nem gasta) o texto todo de uma vez

    # Compartilhada: a janela de configurações consulta sem carregar o leitor.
    _vozes: list[Voz] = []

    def __init__(self) -> None:
        self._chave = ""
        self._modelo = MODELO_PADRAO
        self._cache: collections.OrderedDict[tuple, np.ndarray] = collections.OrderedDict()
        self._tamanho_cache = 0

    def configurar(self, cfg: dict) -> None:
        modelo = cfg.get("modelo_elevenlabs")
        self._modelo = modelo if modelo in MODELOS else MODELO_PADRAO

    def carregar(self) -> None:
        self._chave = segredos.ler(self.id)
        type(self)._vozes = buscar_vozes(self._chave)
        if not self._vozes:
            raise FalhaLeitor("Nenhuma voz disponível na conta do ElevenLabs.")

    def vozes(self) -> list[Voz]:
        return list(self._vozes)

    def voz_padrao(self) -> str:
        return self._vozes[0].id if self._vozes else ""

    @classmethod
    def sugerir_vozes(cls, vozes: list[Voz]) -> dict[str, str]:
        ids = {v.id for v in vozes}
        return super().sugerir_vozes(vozes) | {p: i for p, i in VOZES_DIALOGO.items() if i in ids}

    @property
    def taxa_amostragem(self) -> int:
        return TAXA

    def sintetizar(self, texto: str, voz: str, velocidade: float) -> np.ndarray:
        velocidade = round(min(VEL_MAX, max(VEL_MIN, float(velocidade))), 2)
        item = (texto, voz, velocidade, self._modelo)
        if item in self._cache:
            self._cache.move_to_end(item)
            return self._cache[item]

        pcm = _pedir(
            self._chave,
            f"/v1/text-to-speech/{urllib.parse.quote(voz, safe='')}?output_format=pcm_{TAXA}",
            {
                "text": texto,
                "model_id": self._modelo,
                "language_code": "pt",
                "voice_settings": {"speed": velocidade},
            },
        )
        audio = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0

        self._cache[item] = audio
        self._tamanho_cache += audio.nbytes
        while self._tamanho_cache > LIMITE_CACHE and len(self._cache) > 1:
            _, antigo = self._cache.popitem(last=False)
            self._tamanho_cache -= antigo.nbytes
        return audio

    def descarregar(self) -> None:
        self._cache.clear()
        self._tamanho_cache = 0
