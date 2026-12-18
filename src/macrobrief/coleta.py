"""Coleta do IPCA, das expectativas do Focus e do calendário do IBGE."""

import math
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime

from macrobrief.cliente_http import ErroDeColeta, ErroHttp, buscar_json

URL_SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados"
URL_FOCUS = (
    "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
    "ExpectativaMercadoMensais"
)
URL_CALENDARIO = "https://servicodados.ibge.gov.br/api/v3/calendario/{produto}"


class ErroDeFormato(ErroDeColeta):
    """A fonte respondeu, mas os dados não têm o formato esperado."""


@dataclass(frozen=True)
class Observacao:
    """Um valor de uma série do Banco Central."""

    data: date
    valor: float


@dataclass(frozen=True)
class Expectativa:
    """Projeções do Focus para o IPCA de um mês, em uma data de pesquisa."""

    data_pesquisa: date
    mes_referencia: date
    mediana: float
    desvio_padrao: float
    minimo: float
    maximo: float
    respondentes: int
    base_calculo: int


@dataclass(frozen=True)
class Divulgacao:
    """Data e hora (UTC) em que o IBGE divulga o IPCA de um mês."""

    mes_referencia: date
    divulgado_em: datetime


@contextmanager
def _validando(fonte: str) -> Iterator[None]:
    try:
        yield
    except (KeyError, TypeError, ValueError) as erro:
        raise ErroDeFormato(f"Formato inesperado em {fonte}: {erro!r}") from erro


def _numero(valor: str | float) -> float:
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError(f"número inválido: {valor!r}")
    return numero


def coletar_serie_sgs(serie: int, inicio: date, fim: date) -> list[Observacao]:
    """Busca uma série do SGS. Devolve lista vazia se não há dado no período."""
    parametros = {
        "formato": "json",
        "dataInicial": inicio.strftime("%d/%m/%Y"),
        "dataFinal": fim.strftime("%d/%m/%Y"),
    }
    try:
        linhas = buscar_json(URL_SGS.format(serie=serie), parametros)
    except ErroHttp as erro:
        # O SGS usa 404 para "sem dado no período", que não é uma falha.
        if erro.status == 404 and "Value(s) not found" in erro.corpo:
            return []
        raise

    with _validando(f"SGS, série {serie}"):
        return [
            Observacao(
                data=datetime.strptime(linha["data"], "%d/%m/%Y").date(),
                valor=_numero(linha["valor"]),
            )
            for linha in linhas
        ]


def coletar_focus_ipca(mes_referencia: date, base_calculo: int, desde: date) -> list[Expectativa]:
    """Busca as pesquisas do Focus para o IPCA de um mês, da mais antiga à mais nova."""
    parametros = {
        "$filter": (
            "Indicador eq 'IPCA'"
            f" and DataReferencia eq '{mes_referencia:%m/%Y}'"
            f" and baseCalculo eq {base_calculo}"
            f" and Data ge '{desde.isoformat()}'"
        ),
        "$orderby": "Data asc",
        "$format": "json",
    }
    resposta = buscar_json(URL_FOCUS, parametros)

    with _validando("Focus"):
        return [
            Expectativa(
                data_pesquisa=date.fromisoformat(linha["Data"]),
                mes_referencia=datetime.strptime(linha["DataReferencia"], "%m/%Y").date(),
                mediana=_numero(linha["Mediana"]),
                desvio_padrao=_numero(linha["DesvioPadrao"]),
                minimo=_numero(linha["Minimo"]),
                maximo=_numero(linha["Maximo"]),
                respondentes=int(linha["numeroRespondentes"]),
                base_calculo=int(linha["baseCalculo"]),
            )
            for linha in resposta["value"]
        ]


def coletar_calendario_ipca(produto: int) -> list[Divulgacao]:
    """Busca as datas de divulgação do IPCA, passadas e futuras, em ordem."""
    url = URL_CALENDARIO.format(produto=produto)
    divulgacoes: list[Divulgacao] = []
    pagina, total_paginas = 1, 1
    while pagina <= total_paginas:
        resposta = buscar_json(url, {"qtd": 100, "page": pagina})
        with _validando("calendário do IBGE"):
            total_paginas = int(resposta["totalPages"])
            divulgacoes += [
                Divulgacao(
                    mes_referencia=date(
                        item["ano_referencia_inicio"], item["mes_referencia_inicio"], 1
                    ),
                    divulgado_em=datetime.strptime(
                        item["data_divulgacao"], "%d/%m/%Y %H:%M:%S"
                    ).replace(tzinfo=UTC),
                )
                for item in resposta["items"]
            ]
        pagina += 1
    return sorted(divulgacoes, key=lambda d: d.divulgado_em)
