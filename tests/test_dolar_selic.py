from datetime import UTC, date, datetime, timedelta

import pytest

from macrobrief import coleta
from macrobrief.atualizar import atualizar_dolar_e_selic
from macrobrief.banco import abrir_banco, salvar_observacoes
from macrobrief.coleta import Observacao
from macrobrief.indicadores import buscar_selic, calcular_dolar

CONFIG = {
    "series_sgs": {"dolar": 1, "selic": 432},
    "dolar": {
        "semana_dias": 5,
        "mes_dias": 21,
        "media_movel_dias": 20,
        "percentil_dias": 252,
        "alerta_janela_dias": 60,
        "alerta_desvios": 2,
    },
}
AGORA = datetime(2026, 12, 18, 10, tzinfo=UTC)
HOJE = date(2026, 12, 18)


@pytest.fixture
def conexao():
    with abrir_banco(":memory:") as c:
        yield c


def dolar_de(conexao, valores):
    """Grava uma cotação por dia, terminando hoje, e calcula os indicadores."""
    inicio = HOJE - timedelta(days=len(valores) - 1)
    dados = [Observacao(inicio + timedelta(days=i), v) for i, v in enumerate(valores)]
    salvar_observacoes(conexao, 1, dados, AGORA)
    return calcular_dolar(conexao, CONFIG, AGORA)


def oscilando(dias, ultima_variacao):
    """Cotações que sobem e descem 1%, seguidas de uma variação escolhida (em %)."""
    valores = [5.0]
    for i in range(dias):
        valores.append(valores[-1] * (1.01 if i % 2 == 0 else 0.99))
    return [*valores, valores[-1] * (1 + ultima_variacao / 100)]


def test_variacoes_comparam_com_1_5_e_21_dias_uteis_antes(conexao):
    valores = [9.0] * 22
    valores[-22], valores[-6], valores[-2], valores[-1] = 4.0, 5.5, 4.4, 5.0

    dolar = dolar_de(conexao, valores)

    assert (dolar.data, dolar.cotacao) == (HOJE, 5.0)
    assert dolar.variacao_dia == pytest.approx((5 / 4.4 - 1) * 100)
    assert dolar.variacao_semana == pytest.approx((5 / 5.5 - 1) * 100)
    assert dolar.variacao_mes == pytest.approx(25)


def test_media_movel_usa_so_as_ultimas_20_cotacoes(conexao):
    assert dolar_de(conexao, [100.0, *range(1, 21)]).media_movel == 10.5


@pytest.mark.parametrize(("ultima", "percentil"), [(253, 100), (0.5, 0), (127.5, 50)])
def test_percentil_usa_so_as_ultimas_252_cotacoes(conexao, ultima, percentil):
    # 999 é antiga demais para contar; restam 2 a 252 e a última.
    dolar = dolar_de(conexao, [999, *range(2, 253), ultima])

    assert dolar.percentil == pytest.approx(percentil, abs=0.3)


@pytest.mark.parametrize(
    ("variacao", "incomum"), [(1.9, False), (-1.9, False), (2.1, True), (-2.1, True)]
)
def test_alerta_passa_de_dois_desvios_para_cima_ou_para_baixo(conexao, variacao, incomum):
    dolar = dolar_de(conexao, oscilando(60, variacao))

    assert dolar.limite_alerta == pytest.approx(2.017, abs=0.001)
    assert dolar.incomum is incomum


def test_o_proprio_salto_nao_aumenta_o_limite_do_alerta(conexao):
    assert dolar_de(conexao, oscilando(60, 30)).limite_alerta == pytest.approx(2.017, abs=0.001)


def test_historico_curto_deixa_os_indicadores_vazios(conexao):
    dolar = dolar_de(conexao, [5.0])

    assert dolar.cotacao == 5.0
    assert (dolar.variacao_dia, dolar.variacao_semana, dolar.variacao_mes) == (None,) * 3
    assert (dolar.media_movel, dolar.percentil, dolar.limite_alerta) == (None,) * 3
    assert dolar.incomum is False


def test_alerta_precisa_dos_60_dias_completos(conexao):
    assert dolar_de(conexao, oscilando(59, 30)).limite_alerta is None


def test_sem_nenhum_dado(conexao):
    assert calcular_dolar(conexao, CONFIG, AGORA) is None
    assert buscar_selic(conexao, CONFIG, AGORA) is None


def gravar_selic(conexao, *dados):
    salvar_observacoes(conexao, 432, [Observacao(d, v) for d, v in dados], AGORA)


def test_selic_mostra_a_ultima_mudanca_e_ignora_datas_futuras(conexao):
    gravar_selic(
        conexao,
        (date(2026, 8, 6), 14.25),
        (date(2026, 8, 7), 14.0),
        (date(2026, 9, 16), 14.0),
        (date(2026, 9, 17), 13.75),
        (HOJE, 13.75),
        (HOJE + timedelta(days=1), 13.5),
    )

    selic = buscar_selic(conexao, CONFIG, AGORA)

    assert (selic.meta, selic.vigente_desde, selic.anterior) == (13.75, date(2026, 9, 17), 14.0)


def test_selic_sem_mudanca_no_historico_nao_inventa_a_data(conexao):
    gravar_selic(conexao, (date(2026, 12, 17), 13.75), (HOJE, 13.75))

    selic = buscar_selic(conexao, CONFIG, AGORA)

    assert (selic.meta, selic.vigente_desde, selic.anterior) == (13.75, None, None)


def test_coleta_vai_ate_hoje_no_horario_de_brasilia(conexao, monkeypatch):
    pedidos = {}

    def sgs(serie, inicio, fim):
        pedidos[serie] = (inicio, fim)
        return [Observacao(fim, 5.0)]

    monkeypatch.setattr(coleta, "coletar_serie_sgs", sgs)
    # 1h da manhã em UTC ainda é o dia anterior em Brasília.
    atualizar_dolar_e_selic(conexao, CONFIG, datetime(2026, 12, 19, 1, tzinfo=UTC))

    assert {serie: fim for serie, (_, fim) in pedidos.items()} == {1: HOJE, 432: HOJE}
    assert (HOJE - pedidos[1][0]).days >= 400
    assert (HOJE - pedidos[432][0]).days == 730
    assert conexao.execute("SELECT COUNT(*) FROM observacoes").fetchone()[0] == 2
