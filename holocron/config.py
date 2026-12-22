"""Configurações persistentes do Holocron (arquivo dados/config.json)."""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

# Executável (PyInstaller): dados/ e modelos/ ficam ao lado do Holocron.exe.
EXECUTAVEL = bool(getattr(sys, "frozen", False))
RAIZ = Path(sys.executable).resolve().parent if EXECUTAVEL else Path(__file__).resolve().parent.parent
PASTA_DADOS = RAIZ / "dados"
PASTA_MODELOS = RAIZ / "modelos"
ARQUIVO_CONFIG = PASTA_DADOS / "config.json"

log = logging.getLogger(__name__)

# Um "botão" é um dicionário:
#   {"tipo": "mouse", "botao": "x1" | "x2" | "meio"}
#   {"tipo": "teclado", "vk": <código virtual>, "nome": "F12"}
PADRAO = {
    "botao_ler": {"tipo": "mouse", "botao": "x1"},
    "botao_parar": {"tipo": "mouse", "botao": "x2"},
    "leitor": "kokoro",
    "voz": "pf_dora",
    "velocidade": 1.0,
    "modelo_elevenlabs": "eleven_v4_turbo",
    # Leitura automática dos diálogos do Pathfinder: Wrath of the Righteous
    "dialogos": True,
    "dialogos_pular_dublados": True,
    "dialogos_leitor": "kokoro",
    "dialogos_vozes": {},               # {"narrador" | "homem" | "mulher": id da voz}
    "dialogos_personagem": "homem",     # sexo do personagem do jogador
}


def carregar() -> dict:
    cfg = dict(PADRAO)
    try:
        if ARQUIVO_CONFIG.exists():
            dados = json.loads(ARQUIVO_CONFIG.read_text(encoding="utf-8"))
            if isinstance(dados, dict):
                cfg.update({k: v for k, v in dados.items() if k in PADRAO})
    except Exception:
        log.exception("Falha ao ler %s; usando padrões", ARQUIVO_CONFIG)
    return cfg


def salvar(cfg: dict) -> None:
    PASTA_DADOS.mkdir(parents=True, exist_ok=True)
    tmp = ARQUIVO_CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ARQUIVO_CONFIG)


NOMES_MOUSE = {
    "x1": "Mouse: botão lateral 1 (voltar)",
    "x2": "Mouse: botão lateral 2 (avançar)",
    "meio": "Mouse: botão do meio",
}


def descrever_botao(b: dict | None) -> str:
    if not b:
        return "(nenhum)"
    if b.get("tipo") == "mouse":
        return NOMES_MOUSE.get(b.get("botao"), "Mouse: ?")
    return "Teclado: " + str(b.get("nome") or f"tecla {b.get('vk')}")
