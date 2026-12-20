"""OCR com o motor nativo do Windows (Windows.Media.Ocr), apenas pt-BR."""
from __future__ import annotations

import asyncio
import re

from PIL import Image
from winsdk.windows.globalization import Language
from winsdk.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
from winsdk.windows.media.ocr import OcrEngine
from winsdk.windows.storage.streams import DataWriter

IDIOMA = "pt-BR"


class OcrIndisponivel(RuntimeError):
    pass


class Ocr:
    def __init__(self) -> None:
        if not OcrEngine.is_language_supported(Language(IDIOMA)):
            raise OcrIndisponivel(
                "O OCR do Windows em português (Brasil) não está instalado. "
                "Instale o idioma Português (Brasil) em Configurações > Hora e idioma."
            )
        self._motor = OcrEngine.try_create_from_language(Language(IDIOMA))
        self._max = int(OcrEngine.max_image_dimension)

    def _preparar(self, img: Image.Image) -> Image.Image:
        # O OCR do Windows acerta mais com letras maiores: amplia trechos pequenos.
        w, h = img.size
        fator = 1.0
        if h < 400:
            fator = 2.0
        fator = min(fator, self._max / max(w, 1), self._max / max(h, 1))
        if fator != 1.0:
            img = img.resize((max(1, int(w * fator)), max(1, int(h * fator))), Image.LANCZOS)
        return img

    def ler(self, img: Image.Image) -> str:
        img = self._preparar(img.convert("RGB"))
        w, h = img.size
        writer = DataWriter()
        writer.write_bytes(img.convert("RGBA").tobytes("raw", "BGRA"))
        bmp = SoftwareBitmap.create_copy_from_buffer(
            writer.detach_buffer(), BitmapPixelFormat.BGRA8, w, h, BitmapAlphaMode.PREMULTIPLIED
        )
        resultado = asyncio.run(self._reconhecer(bmp))
        return juntar_linhas([linha.text for linha in resultado.lines])

    async def _reconhecer(self, bmp):
        return await self._motor.recognize_async(bmp)


def juntar_linhas(linhas: list[str]) -> str:
    texto = ""
    for linha in (l.strip() for l in linhas):
        if not linha:
            continue
        if texto.endswith("-") and linha[:1].islower():
            texto = texto[:-1] + linha        # palavra hifenizada na quebra de linha
        else:
            texto = f"{texto} {linha}" if texto else linha
    return re.sub(r"\s+", " ", texto).strip()


_FIM_FRASE = re.compile(r"(?<=[.!?…:;])[\"'”»)]*\s+")


def dividir_frases(texto: str, limite: int = 220) -> list[str]:
    """Divide em frases para a fala começar logo e poder ser cortada a qualquer momento."""
    partes = [p.strip() for p in _FIM_FRASE.split(texto) if p and p.strip()]
    frases: list[str] = []
    for p in partes:
        while len(p) > limite:
            corte = p.rfind(",", 0, limite)
            if corte < limite // 3:
                corte = p.rfind(" ", 0, limite)
            if corte <= 0:
                corte = limite
            frases.append(p[: corte + 1].strip())
            p = p[corte + 1:].strip()
        if p:
            frases.append(p)
    # Junta frases muito curtas à seguinte (soa mais natural).
    juntas: list[str] = []
    for f in frases:
        if juntas and len(juntas[-1]) < 25:
            juntas[-1] = f"{juntas[-1]} {f}"
        else:
            juntas.append(f)
    return [f for f in juntas if re.search(r"\w", f)]
