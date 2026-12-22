"""Guarda chaves de API criptografadas pelo Windows (DPAPI).

O arquivo só pode ser aberto pelo mesmo usuário do Windows que o gravou.
Sem chave salva, usa a variável de ambiente ou o arquivo .env da pasta do programa
(ex.: ELEVENLABS_API_KEY).
"""
from __future__ import annotations

import ctypes
import logging
import os
from ctypes import wintypes

from .config import PASTA_DADOS, RAIZ

log = logging.getLogger(__name__)

_SEM_INTERFACE = 0x1  # CRYPTPROTECT_UI_FORBIDDEN


class _Blob(ctypes.Structure):
    _fields_ = [("tamanho", wintypes.DWORD), ("dados", ctypes.POINTER(ctypes.c_char))]


_crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_ARGS = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
         ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
for _f in (_crypt32.CryptProtectData, _crypt32.CryptUnprotectData):
    _f.argtypes = _ARGS
    _f.restype = wintypes.BOOL
_kernel32.LocalFree.argtypes = [ctypes.c_void_p]


def _dpapi(funcao, dados: bytes) -> bytes:
    memoria = ctypes.create_string_buffer(dados, len(dados))
    entrada = _Blob(len(dados), ctypes.cast(memoria, ctypes.POINTER(ctypes.c_char)))
    saida = _Blob()
    if not funcao(ctypes.byref(entrada), None, None, None, None, _SEM_INTERFACE,
                  ctypes.byref(saida)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(saida.dados, saida.tamanho)
    finally:
        _kernel32.LocalFree(saida.dados)


def _arquivo(nome: str):
    return PASTA_DADOS / f"{nome}.chave"


def _do_ambiente(nome: str) -> str:
    variavel = f"{nome.upper()}_API_KEY"
    if os.environ.get(variavel):
        return os.environ[variavel].strip()
    try:
        linhas = (RAIZ / ".env").read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError):
        return ""
    for linha in linhas:
        campo, igual, valor = linha.strip().removeprefix("export ").partition("=")
        if igual and campo.strip() == variavel:
            return valor.strip().strip("\"'")
    return ""


def ler(nome: str) -> str:
    """Devolve a chave salva em Configurações, a do ambiente ou ""."""
    return _salva(nome) or _do_ambiente(nome)


def _salva(nome: str) -> str:
    try:
        return _dpapi(_crypt32.CryptUnprotectData, _arquivo(nome).read_bytes()).decode("utf-8")
    except FileNotFoundError:
        return ""
    except Exception:
        log.exception("Não foi possível abrir a chave de %s", nome)
        return ""


def salvar(nome: str, chave: str) -> None:
    """Grava a chave; vazia apaga a que estiver salva."""
    if not chave:
        _arquivo(nome).unlink(missing_ok=True)
        return
    PASTA_DADOS.mkdir(parents=True, exist_ok=True)
    _arquivo(nome).write_bytes(_dpapi(_crypt32.CryptProtectData, chave.encode("utf-8")))
