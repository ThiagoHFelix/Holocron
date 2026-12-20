"""Desenha o ícone do Holocron (um cristal/cubo estilizado) com Pillow."""
from __future__ import annotations

from PIL import Image, ImageDraw


def desenhar(tamanho: int = 64, pausado: bool = False) -> Image.Image:
    s = tamanho
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    azul = (120, 120, 120, 255) if pausado else (95, 180, 255, 255)
    claro = (170, 170, 170, 255) if pausado else (200, 235, 255, 255)
    escuro = (55, 55, 55, 255) if pausado else (25, 70, 130, 255)
    m = s * 0.08
    cx, cy = s / 2, s / 2
    topo, base = (cx, m), (cx, s - m)
    esq_a, dir_a = (m, s * 0.3), (s - m, s * 0.3)
    esq_b, dir_b = (m, s * 0.7), (s - m, s * 0.7)
    centro = (cx, cy)
    d.polygon([topo, dir_a, centro, esq_a], fill=claro)        # face de cima
    d.polygon([esq_a, centro, base, esq_b], fill=azul)          # face esquerda
    d.polygon([dir_a, dir_b, base, centro], fill=escuro)        # face direita
    d.line([topo, dir_a, dir_b, base, esq_b, esq_a, topo], fill=(255, 255, 255, 255),
           width=max(1, s // 32))
    r = s * 0.09
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 255))
    return img
