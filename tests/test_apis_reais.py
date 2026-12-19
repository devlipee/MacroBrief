"""Confere se as APIs ainda respondem no formato esperado.

Usa a internet, por isso só roda quando pedido: pytest -m api
"""

from datetime import date

import pytest

from macrobrief.coleta import coletar_calendario_ipca, coletar_focus_ipca, coletar_serie_sgs
from macrobrief.config import carregar_config

pytestmark = pytest.mark.api
CONFIG = carregar_config()
NOVEMBRO = date(2026, 11, 1)


def test_ipca_de_novembro_de_2026():
    dados = coletar_serie_sgs(CONFIG["series_sgs"]["ipca"], NOVEMBRO, NOVEMBRO)

    assert [(d.data, d.valor) for d in dados] == [(NOVEMBRO, 0.36)]


def test_dolar_e_selic_de_17_de_dezembro_de_2026():
    dia = date(2026, 12, 17)
    valores = {
        nome: [d.valor for d in coletar_serie_sgs(CONFIG["series_sgs"][nome], dia, dia)]
        for nome in ("dolar", "selic")
    }

    assert valores == {"dolar": [5.7256], "selic": [13.75]}


def test_focus_de_novembro_de_2026():
    pesquisas = coletar_focus_ipca(NOVEMBRO, CONFIG["focus"]["base_calculo"], desde=NOVEMBRO)
    datas = [p.data_pesquisa for p in pesquisas]

    assert datas == sorted(set(datas))
    assert datas[0] >= NOVEMBRO
    assert {p.base_calculo for p in pesquisas} == {0}
    assert {p.data_pesquisa: p.mediana for p in pesquisas}[date(2026, 12, 10)] == 0.36


def test_calendario_de_novembro_de_2026():
    calendario = coletar_calendario_ipca(CONFIG["ibge"]["produto_ipca"])
    novembro = [d for d in calendario if d.mes_referencia == NOVEMBRO]

    assert [d.divulgado_em.date() for d in novembro] == [date(2026, 12, 11)]
