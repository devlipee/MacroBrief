from datetime import UTC, date, datetime

import pytest

from macrobrief.banco import (
    abrir_banco,
    salvar_divulgacoes,
    salvar_expectativas,
    salvar_observacoes,
)
from macrobrief.coleta import Divulgacao, Expectativa, Observacao
from macrobrief.indicadores import buscar_proximo_ipca, calcular_surpresas, classificar

CONFIG = {
    "series_sgs": {"ipca": 433},
    "focus": {"base_calculo": 0},
    "surpresa": {"tolerancia_pp": 0.05, "historico_meses": 24},
}
AGORA = datetime(2026, 12, 18, 10, tzinfo=UTC)
NOV = date(2026, 11, 1)
SEXTA_11_DEZ = datetime(2026, 12, 11, 12, tzinfo=UTC)


@pytest.fixture
def conexao():
    with abrir_banco(":memory:") as c:
        yield c


def gravar(
    conexao, *, mes=NOV, divulgado_em=SEXTA_11_DEZ, ipca=0.36, focus=(), base=0, desvio=0.05
):
    """Grava um mês. `focus` é uma lista de (data da pesquisa, mediana)."""
    salvar_divulgacoes(conexao, [Divulgacao(mes, divulgado_em)])
    if ipca is not None:
        salvar_observacoes(conexao, 433, [Observacao(mes, ipca)], AGORA)
    salvar_expectativas(
        conexao,
        [Expectativa(dia, mes, med, desvio, med - 1, med + 1, 100, base) for dia, med in focus],
        AGORA,
    )


def test_usa_a_ultima_pesquisa_publicada_e_nao_a_da_vespera(conexao):
    gravar(
        conexao,
        ipca=0.88,
        focus=[(date(2026, 12, 3), 0.50), (date(2026, 12, 4), 0.55), (date(2026, 12, 10), 0.60)],
    )

    [s] = calcular_surpresas(conexao, CONFIG, AGORA)

    assert s.data_pesquisa == date(2026, 12, 4)
    assert s.esperado == 0.55
    assert s.surpresa == 0.33
    assert s.surpresa_padronizada == pytest.approx(6.6)
    assert s.classificacao == "acima"


@pytest.mark.parametrize("dia", range(7, 14))
def test_a_semana_anterior_vale_para_qualquer_dia_de_divulgacao(conexao, dia):
    """De segunda (7) a domingo (13) de dezembro, a pesquisa é a da sexta, dia 4."""
    gravar(
        conexao,
        divulgado_em=datetime(2026, 12, dia, 12, tzinfo=UTC),
        focus=[(date(2026, 12, 4), 0.3), (date(2026, 12, 7), 0.4)],
    )

    [s] = calcular_surpresas(conexao, CONFIG, AGORA)

    assert s.data_pesquisa == date(2026, 12, 4)


def test_com_feriado_na_sexta_usa_a_quinta(conexao):
    gravar(conexao, focus=[(date(2026, 12, 3), 0.3)])

    [s] = calcular_surpresas(conexao, CONFIG, AGORA)

    assert s.data_pesquisa == date(2026, 12, 3)


def test_pesquisa_velha_demais_nao_e_usada(conexao):
    gravar(conexao, focus=[(date(2026, 11, 27), 0.3)])

    [s] = calcular_surpresas(conexao, CONFIG, AGORA)

    assert s.realizado == 0.36
    assert (s.esperado, s.surpresa, s.surpresa_padronizada, s.classificacao) == (None,) * 4


def test_ipca_ainda_ausente_aparece_como_indisponivel(conexao):
    gravar(conexao, ipca=None, focus=[(date(2026, 12, 4), 0.3)])

    [s] = calcular_surpresas(conexao, CONFIG, AGORA)

    assert s.esperado == 0.3
    assert (s.realizado, s.surpresa, s.classificacao) == (None, None, None)


def test_ignora_a_outra_base_do_focus(conexao):
    gravar(conexao, focus=[(date(2026, 12, 3), 0.3)])
    gravar(conexao, focus=[(date(2026, 12, 4), 0.9)], base=1)

    [s] = calcular_surpresas(conexao, CONFIG, AGORA)

    assert s.esperado == 0.3


def test_desvio_zero_nao_quebra_o_calculo(conexao):
    gravar(conexao, focus=[(date(2026, 12, 4), 0.3)], desvio=0)

    [s] = calcular_surpresas(conexao, CONFIG, AGORA)

    assert s.surpresa == 0.06
    assert s.surpresa_padronizada is None


def test_traz_so_os_ultimos_meses_ja_divulgados_em_ordem(conexao):
    for mes, divulgacao in [
        (date(2026, 9, 1), datetime(2026, 10, 9, 12, tzinfo=UTC)),
        (date(2026, 10, 1), datetime(2026, 11, 12, 12, tzinfo=UTC)),
        (NOV, SEXTA_11_DEZ),
        (date(2026, 12, 1), datetime(2027, 1, 12, 12, tzinfo=UTC)),
    ]:
        gravar(conexao, mes=mes, divulgado_em=divulgacao)
    config = CONFIG | {"surpresa": {"tolerancia_pp": 0.05, "historico_meses": 2}}

    meses = [s.mes_referencia for s in calcular_surpresas(conexao, config, AGORA)]

    assert meses == [date(2026, 10, 1), NOV]


@pytest.mark.parametrize(
    ("surpresa", "esperado"),
    [
        (0.0, "em linha"),
        (0.05, "em linha"),
        (-0.05, "em linha"),
        (0.0501, "acima"),
        (-0.0501, "abaixo"),
    ],
)
def test_classificacao_nos_limites_da_tolerancia(surpresa, esperado):
    assert classificar(surpresa, tolerancia=0.05) == esperado


def test_arredondamento_do_computador_nao_muda_a_classificacao(conexao):
    ipca, focus = 0.14, 0.09
    assert ipca - focus > 0.05  # a conta direta passa do limite por um erro minúsculo
    gravar(conexao, ipca=ipca, focus=[(date(2026, 12, 4), focus)])

    [s] = calcular_surpresas(conexao, CONFIG, AGORA)

    assert s.surpresa == 0.05
    assert s.classificacao == "em linha"


def test_proximo_ipca_usa_a_pesquisa_mais_recente(conexao):
    dezembro, janeiro = date(2026, 12, 1), date(2027, 1, 1)
    gravar(conexao)
    gravar(
        conexao,
        mes=dezembro,
        divulgado_em=datetime(2027, 1, 12, 12, tzinfo=UTC),
        ipca=None,
        focus=[(date(2026, 12, 10), 0.68), (date(2026, 12, 11), 0.70)],
    )
    gravar(conexao, mes=janeiro, divulgado_em=datetime(2027, 2, 11, 12, tzinfo=UTC), ipca=None)

    proximo = buscar_proximo_ipca(conexao, CONFIG, AGORA)

    assert proximo.mes_referencia == dezembro
    assert (proximo.data_pesquisa, proximo.esperado) == (date(2026, 12, 11), 0.70)


def test_proximo_ipca_sem_pesquisa_ou_sem_calendario(conexao):
    assert buscar_proximo_ipca(conexao, CONFIG, AGORA) is None

    gravar(conexao, divulgado_em=datetime(2027, 1, 12, 12, tzinfo=UTC), ipca=None)

    assert buscar_proximo_ipca(conexao, CONFIG, AGORA).esperado is None
