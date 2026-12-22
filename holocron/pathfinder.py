"""Lê os diálogos do Pathfinder: Wrath of the Righteous sem modificar o jogo.

O jogo anota em GameLogFull.txt o id de cada fala mostrada. O texto em português e
quem fala vêm dos arquivos do próprio jogo, reunidos uma vez em dados/pathfinder.db
(refeito quando o jogo é atualizado). Tudo aqui é só leitura; as conquistas não são
afetadas.
"""
from __future__ import annotations

import collections
import json
import logging
import os
import re
import sqlite3
import threading
import time
import zipfile
from contextlib import closing
from pathlib import Path
from typing import Callable

from .config import PASTA_DADOS

log = logging.getLogger(__name__)

PASTA_JOGO = (Path(os.environ.get("USERPROFILE", "")) / "AppData" / "LocalLow"
              / "Owlcat Games" / "Pathfinder Wrath Of The Righteous")
REGISTRO = PASTA_JOGO / "GameLogFull.txt"
BANCO = PASTA_DADOS / "pathfinder.db"
VERSAO_BANCO = 1
INTERVALO = 0.1   # segundos entre as consultas ao registro

# Papéis: quem deve ler cada trecho.
NARRADOR, HOMEM, MULHER = "narrador", "homem", "mulher"

_FALA = re.compile(r"\[History\.Dialog\] \S+ \(([0-9a-f]{32})\)played\s*$")
_FIM = "Stopped mode Dialog "
_ID = re.compile(rb'"AssetId": "([0-9a-f]{32})"')
_SEXO = re.compile(rb'"Gender": "(\w+)"')


# ---- textos do jogo ------------------------------------------------------
def pasta_instalacao() -> Path | None:
    """O jogo escreve o caminho da instalação na primeira linha do Player.log."""
    try:
        with open(PASTA_JOGO / "Player.log", encoding="utf-8", errors="replace") as f:
            m = re.search(r"'(.+)/Wrath_Data/Managed'", f.readline())
    except OSError:
        return None
    return Path(m.group(1)) if m else None


def _textos(arquivo: Path) -> dict:
    return json.loads(arquivo.read_text(encoding="utf-8-sig"))["strings"]


def _sexo_pela_narracao(textos: list[str]) -> str:
    """Palpite para quando nenhum arquivo diz quem fala: "{n}Ela sorri", "{n}O sacerdote"."""
    juntos = " ".join(textos)
    ela = len(re.findall(r"\{n\}(?:Ela|A|Uma)\b", juntos))
    ele = len(re.findall(r"\{n\}(?:Ele|O|Um)\b", juntos))
    return MULHER if ela > ele else HOMEM


def _assinatura(arquivos: list[Path]) -> str:
    return json.dumps([VERSAO_BANCO] + [[str(a), a.stat().st_size, a.stat().st_mtime_ns]
                                        for a in arquivos])


def preparar_banco(jogo: Path) -> None:
    """Cria dados/pathfinder.db se faltar ou se o jogo mudou (leva alguns segundos)."""
    idiomas = jogo / "Wrath_Data" / "StreamingAssets" / "Localization"
    arquivos = [jogo / "blueprints.zip", idiomas / "ptBR.json", idiomas / "Sound.json"]
    assinatura = _assinatura(arquivos)
    if BANCO.exists():
        try:
            with closing(sqlite3.connect(BANCO)) as bd:
                if bd.execute("SELECT valor FROM info").fetchone() == (assinatura,):
                    return
        except sqlite3.Error:
            log.warning("Banco de diálogos ilegível; refazendo")

    log.info("Preparando os diálogos do Pathfinder")
    falas: list[tuple] = []           # id, pasta, chave do texto, quem fala, sem personagem
    sexos: dict[str, str] = {}        # id do personagem -> papel
    with zipfile.ZipFile(arquivos[0]) as z:
        for nome in z.namelist():
            dados = z.read(nome)
            inicio = dados[:200]
            if b', BlueprintCue"' in inicio:
                d = json.loads(dados.decode("utf-8-sig"))
                fala, texto = d["Data"], d["Data"]["Text"]
                chave = (texto.get("Shared") or {}).get("stringkey") or texto["m_Key"]
                quem = fala["Speaker"]
                falas.append((d["AssetId"], nome.rpartition("/")[0], chave,
                              (quem["m_SpeakerPortrait"] or quem["m_Blueprint"] or "")[-32:],
                              bool(quem["NoSpeaker"])))
            elif b', BlueprintUnit"' in inicio:
                ident, sexo = _ID.search(inicio), _SEXO.search(dados)
                if ident and sexo:
                    sexos[ident.group(1).decode()] = MULHER if sexo.group(1) == b"Female" else HOMEM

    textos, dubladas = _textos(arquivos[1]), _textos(arquivos[2])

    def texto_de(chave: str) -> str:
        t = textos.get(chave) or ""
        return (t.get("Text") or "") if isinstance(t, dict) else t

    # Metade das falas não diz quem fala (é "a pessoa com quem se conversa"):
    # usa o sexo mais comum entre as outras falas da mesma conversa.
    por_pasta: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    textos_pasta: dict[str, list[str]] = collections.defaultdict(list)
    for _id, pasta, chave, quem, _sem in falas:
        textos_pasta[pasta].append(texto_de(chave))
        if quem in sexos:
            por_pasta[pasta][sexos[quem]] += 1
    padrao = {p: por_pasta[p].most_common(1)[0][0] if por_pasta.get(p)
              else _sexo_pela_narracao(t) for p, t in textos_pasta.items()}

    linhas = [(ident, texto_de(chave),
               NARRADOR if sem else sexos.get(quem, padrao[pasta]), chave in dubladas)
              for ident, pasta, chave, quem, sem in falas if texto_de(chave)]
    PASTA_DADOS.mkdir(parents=True, exist_ok=True)
    temporario = BANCO.with_suffix(".tmp")
    temporario.unlink(missing_ok=True)
    with closing(sqlite3.connect(temporario)) as bd:
        bd.execute("CREATE TABLE falas (id TEXT PRIMARY KEY, texto TEXT, papel TEXT, dublada INT)")
        bd.execute("CREATE TABLE info (valor TEXT)")
        bd.executemany("INSERT OR REPLACE INTO falas VALUES (?, ?, ?, ?)", linhas)
        bd.execute("INSERT INTO info VALUES (?)", (assinatura,))
        bd.commit()
    temporario.replace(BANCO)
    log.info("Diálogos do Pathfinder prontos: %d falas", len(linhas))


def buscar_fala(ident: str) -> tuple[str, str, bool] | None:
    """(texto, papel, dublada) ou None."""
    with closing(sqlite3.connect(BANCO)) as bd:
        linha = bd.execute("SELECT texto, papel, dublada FROM falas WHERE id = ?",
                           (ident,)).fetchone()
    return (linha[0], linha[1], bool(linha[2])) if linha else None


def nome_do_personagem() -> str:
    """Nome no save mais recente (o jogo escreve {name} nas falas)."""
    try:
        save = max((PASTA_JOGO / "Saved Games").glob("*.zks"), key=lambda p: p.stat().st_mtime)
        with zipfile.ZipFile(save) as z:
            return str(json.loads(z.read("header.json")).get("PlayerCharacterName") or "")
    except Exception:
        return ""


_MARCA = re.compile(r"\{([^{}]*)\}")


def montar(texto: str, papel: str, personagem: str, nome: str) -> list[tuple[str, str]]:
    """Resolve as marcações do jogo e separa narração ({n}...{/n}) de fala.

    personagem: HOMEM ou MULHER, o sexo do personagem do jogador.
    Devolve [(papel, trecho), ...].
    """
    def trocar(m: re.Match) -> str:
        marca, *opcoes = m.group(1).split("|")
        if marca in ("n", "/n"):
            return "\x01" if marca == "n" else "\x02"
        if marca == "mf":
            indice = 1 if personagem == MULHER else 0
            return opcoes[indice] if len(opcoes) > indice else ""
        if marca.lower() == "name":
            return nome
        if marca == "br":
            return " "
        return ""

    anterior = None
    while anterior != texto:       # de dentro para fora, se houver marca dentro de marca
        anterior, texto = texto, _MARCA.sub(trocar, texto)
    texto = re.sub(r"<[^<>]*>", "", texto).replace("\u200b", "")

    partes: list[tuple[str, str]] = []
    for pedaco in re.split("(\x01[^\x02]*\x02?)", texto):
        quem = NARRADOR if pedaco.startswith("\x01") else papel
        limpo = re.sub(r"\s+", " ", re.sub("[\x01\x02\"“”«»]", " ", pedaco))
        limpo = re.sub(r"\s+([,.;:!?…])", r"\1", limpo).strip()
        if not re.search(r"\w", limpo):
            continue
        if partes and partes[-1][0] == quem:
            partes[-1] = (quem, f"{partes[-1][1]} {limpo}")
        else:
            partes.append((quem, limpo))
    return partes


# ---- registro do jogo ----------------------------------------------------
class Observador:
    """Acompanha o registro do jogo em uma thread própria.

    ao_falar(ids): falas novas na tela (a leitura anterior deve ser cortada).
    ao_terminar(): o diálogo acabou.
    """

    def __init__(self, ao_falar: Callable[[list[str]], None],
                 ao_terminar: Callable[[], None], registro: Path = REGISTRO) -> None:
        self._ao_falar = ao_falar
        self._ao_terminar = ao_terminar
        self._registro = registro
        self._posicao = self._tamanho()     # o que já estava escrito não interessa
        self._resto = b""
        self._parar = threading.Event()

    def iniciar(self) -> None:
        threading.Thread(target=self._observar, name="pathfinder", daemon=True).start()

    def parar(self) -> None:
        self._parar.set()

    def _tamanho(self) -> int:
        try:
            return os.stat(self._registro).st_size
        except OSError:
            return 0

    def _linhas_novas(self) -> list[str]:
        tamanho = self._tamanho()
        if tamanho < self._posicao:          # o jogo foi reaberto e recomeçou o arquivo
            self._posicao, self._resto = 0, b""
        if tamanho == self._posicao:
            return []
        try:
            with open(self._registro, "rb") as f:
                f.seek(self._posicao)
                dados = f.read()
        except OSError:
            return []
        self._posicao += len(dados)
        *linhas, self._resto = (self._resto + dados).split(b"\n")
        return [l.decode("utf-8", "replace") for l in linhas]

    def _observar(self) -> None:
        while not self._parar.wait(INTERVALO):
            try:
                linhas = self._linhas_novas()
                if any(_FALA.search(l) for l in linhas):
                    # Páginas de livro mostram várias falas de uma vez: espera o resto.
                    time.sleep(0.05)
                    linhas += self._linhas_novas()
                self._processar(linhas)
            except Exception:
                log.exception("Erro ao acompanhar o Pathfinder")

    def _processar(self, linhas: list[str]) -> None:
        falas: list[str] = []
        terminou = False
        for linha in linhas:
            m = _FALA.search(linha)
            if m:
                falas.append(m.group(1))
                terminou = False
            elif _FIM in linha:
                falas.clear()
                terminou = True
        if falas:
            self._ao_falar(falas)
        elif terminou:
            self._ao_terminar()
