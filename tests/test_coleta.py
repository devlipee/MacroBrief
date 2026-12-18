from datetime import UTC, date, datetime

import pytest

from macrobrief import coleta
from macrobrief.cliente_http import ErroHttp
from macrobrief.coleta import (
    Divulgacao,
    ErroDeFormato,
    Expectativa,
    Observacao,
    coletar_calendario_ipca,
    coletar_focus_ipca,
    coletar_serie_sgs,
)

PERIODO = (date(2026, 10, 1), date(2026, 11, 30))
LINHA_FOCUS = {
    "Indicador": "IPCA",
    "Data": "2026-12-10",
    "DataReferencia": "11/2026",
    "Media": 0.3616,
    "Mediana": 0.36,
    "DesvioPadrao": 0.0521,
    "Minimo": 0.2059,
    "Maximo": 0.5,
    "numeroRespondentes": 139,
    "baseCalculo": 0,
}


@pytest.fixture
def simular(monkeypatch):
    """Troca as APIs por uma função e registra os parâmetros de cada chamada."""

    def _simular(responder):
        chamadas = []

        def buscar(url, parametros):
            chamadas.append(parametros)
            resultado = responder(parametros)
            if isinstance(resultado, Exception):
                raise resultado
            return resultado

        monkeypatch.setattr(coleta, "buscar_json", buscar)
        return chamadas

    return _simular


def test_sgs_converte_datas_e_valores(simular):
    chamadas = simular(
        lambda _: [
            {"data": "01/10/2026", "valor": "0.14"},
            {"data": "01/11/2026", "valor": "-0.36"},
        ]
    )

    assert coletar_serie_sgs(433, *PERIODO) == [
        Observacao(date(2026, 10, 1), 0.14),
        Observacao(date(2026, 11, 1), -0.36),
    ]
    assert chamadas[0]["dataInicial"] == "01/10/2026"
    assert chamadas[0]["dataFinal"] == "30/11/2026"


def test_sgs_sem_dado_no_periodo_devolve_lista_vazia(simular):
    simular(lambda _: ErroHttp("url", 404, '{"erro": "Value(s) not found"}'))

    assert coletar_serie_sgs(433, *PERIODO) == []


def test_sgs_outro_404_continua_sendo_erro(simular):
    simular(lambda _: ErroHttp("url", 404, "página não existe"))

    with pytest.raises(ErroHttp):
        coletar_serie_sgs(433, *PERIODO)


@pytest.mark.parametrize(
    "linha",
    [
        {"data": "01/10/2026"},
        {"data": "2026-10-01", "valor": "0.14"},
        {"data": "01/10/2026", "valor": ""},
        {"data": "01/10/2026", "valor": "NaN"},
        {"data": "01/10/2026", "valor": None},
    ],
)
def test_sgs_formato_inesperado_gera_erro(simular, linha):
    simular(lambda _: [linha])

    with pytest.raises(ErroDeFormato):
        coletar_serie_sgs(433, *PERIODO)


def test_focus_filtra_por_mes_e_base(simular):
    chamadas = simular(lambda _: {"value": [LINHA_FOCUS]})

    novembro = date(2026, 11, 1)

    assert coletar_focus_ipca(novembro, base_calculo=0, desde=novembro) == [
        Expectativa(
            data_pesquisa=date(2026, 12, 10),
            mes_referencia=date(2026, 11, 1),
            mediana=0.36,
            desvio_padrao=0.0521,
            minimo=0.2059,
            maximo=0.5,
            respondentes=139,
            base_calculo=0,
        )
    ]
    assert chamadas[0]["$filter"] == (
        "Indicador eq 'IPCA' and DataReferencia eq '11/2026'"
        " and baseCalculo eq 0 and Data ge '2026-11-01'"
    )


def test_focus_sem_a_mediana_gera_erro(simular):
    linha = {k: v for k, v in LINHA_FOCUS.items() if k != "Mediana"}
    simular(lambda _: {"value": [linha]})

    with pytest.raises(ErroDeFormato, match="Mediana"):
        coletar_focus_ipca(date(2026, 11, 1), base_calculo=0, desde=date(2026, 11, 1))


def test_calendario_junta_as_paginas_em_ordem(simular):
    def item(divulgacao, ano, mes):
        return {
            "data_divulgacao": divulgacao,
            "ano_referencia_inicio": ano,
            "mes_referencia_inicio": mes,
        }

    paginas = {
        1: [item("12/01/2027 12:00:00", 2026, 12)],
        2: [item("11/12/2026 12:00:00", 2026, 11)],
    }
    chamadas = simular(lambda p: {"totalPages": 2, "items": paginas[p["page"]]})

    assert coletar_calendario_ipca(9256) == [
        Divulgacao(date(2026, 11, 1), datetime(2026, 12, 11, 12, tzinfo=UTC)),
        Divulgacao(date(2026, 12, 1), datetime(2027, 1, 12, 12, tzinfo=UTC)),
    ]
    assert len(chamadas) == 2
