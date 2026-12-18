"""Acesso às APIs públicas, com novas tentativas e tempo limite."""

import time
from collections.abc import Callable
from typing import Any
from urllib.parse import quote, urlencode

import requests

STATUS_TEMPORARIOS = {429, 500, 502, 503, 504}


class ErroDeColeta(Exception):
    """A fonte não respondeu ou respondeu algo que não dá para usar."""


class ErroHttp(ErroDeColeta):
    """A fonte respondeu com um código de erro."""

    def __init__(self, url: str, status: int, corpo: str):
        super().__init__(f"HTTP {status} em {url}: {corpo[:200]}")
        self.status = status
        self.corpo = corpo


def buscar_json(
    url: str,
    parametros: dict[str, Any] | None = None,
    *,
    tentativas: int = 4,
    espera_s: float = 2.0,
    tempo_limite_s: float = 30.0,
    dormir: Callable[[float], None] = time.sleep,
) -> Any:
    """Busca um JSON e tenta de novo quando a falha parece temporária.

    A espera dobra a cada tentativa. Erros definitivos, como um filtro
    inválido (HTTP 400), são devolvidos na hora.
    """
    if parametros:
        # A API do Focus exige espaço como %20; o padrão do requests é "+".
        url = f"{url}?{urlencode(parametros, quote_via=quote, safe='$')}"

    ultimo_erro: Exception | None = None
    for tentativa in range(tentativas):
        if tentativa:
            dormir(espera_s * 2 ** (tentativa - 1))
        try:
            resposta = requests.get(url, timeout=tempo_limite_s)
            if resposta.ok:
                return resposta.json()
        except requests.RequestException as erro:  # inclui JSON inválido
            ultimo_erro = erro
            continue

        ultimo_erro = ErroHttp(url, resposta.status_code, resposta.text)
        if resposta.status_code not in STATUS_TEMPORARIOS:
            raise ultimo_erro

    if isinstance(ultimo_erro, ErroDeColeta):
        raise ultimo_erro
    raise ErroDeColeta(f"Falha após {tentativas} tentativas em {url}: {ultimo_erro}")
