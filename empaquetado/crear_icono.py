# -*- coding: utf-8 -*-
"""Genera empaquetado/icono.ico (una onda sobre fondo azul). Solo hace falta volver a ejecutarlo
si se quiere cambiar el icono:   python empaquetado/crear_icono.py"""
import math
import os

from PIL import Image, ImageDraw

AQUI = os.path.dirname(os.path.abspath(__file__))


def dibujar(n=256):
    img = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = n * 0.18
    d.rounded_rectangle((0, 0, n - 1, n - 1), radius=r, fill=(31, 78, 121, 255))
    # ejes
    m = n * 0.16
    d.line((m, n / 2, n - m, n / 2), fill=(255, 255, 255, 90), width=max(1, n // 64))
    # onda amortiguada (respuesta en frecuencia)
    pts = []
    for i in range(200):
        t = i / 199
        x = m + t * (n - 2 * m)
        y = n / 2 - math.sin(t * 4.2 * math.pi) * (n * 0.30) * math.exp(-1.6 * t)
        pts.append((x, y))
    d.line(pts, fill=(255, 255, 255, 255), width=max(2, n // 18), joint='curve')
    # punto de medida
    x, y = pts[60]
    rr = n * 0.06
    d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(255, 190, 60, 255))
    return img


if __name__ == '__main__':
    destino = os.path.join(AQUI, 'icono.ico')
    dibujar().save(destino, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print('Guardado', destino)
