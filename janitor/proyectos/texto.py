"""Qué caracteres de un proyecto ajeno se pueden enseñar.

Un nombre de carpeta o un texto de la ficha acaban en pantalla y en el prompt. Se
rechazan los que hacen ver una cosa y decir otra: controles (secuencias de terminal),
separadores de línea invisibles y caracteres de formato, que invierten la dirección
del texto o esconden texto que no se ve (etiquetas, espacios de ancho cero). Lo demás
se respeta: espacios no separables, emoji compuestos, escrituras no latinas.
"""

from __future__ import annotations

import unicodedata

# De formato pero legítimos: unen emoji y letras (persa, árabe) o marcan dónde partir una palabra.
_FORMATO_PERMITIDO = frozenset("‌‍­")
_CATEGORIAS = ("Cc", "Cf", "Cs", "Zl", "Zp")


def _peligroso(c: str) -> bool:
    return c not in _FORMATO_PERMITIDO and unicodedata.category(c) in _CATEGORIAS


def mostrable(texto: str) -> bool:
    return not any(_peligroso(c) for c in texto)


def limpiar(texto: str, conservar: str = "") -> str:
    return "".join(c for c in texto if c in conservar or not _peligroso(c))


def legible(texto: str) -> str:
    """Para nombrar en un aviso algo que no es ``mostrable``."""
    return "".join("?" if _peligroso(c) else c for c in texto)
