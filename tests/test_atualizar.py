from datetime import UTC, date, datetime

import pytest

from macrobrief import coleta
from macrobrief.atualizar import atualizar_ipca
from macrobrief.banco import abrir_banco, ler_divulgacoes
from macrobrief.cliente_http import ErroDeColeta, ErroHttp
from macrobrief.coleta import Divulgacao, ErroDeFormato, Expectativa, Observacao

CONFIG = {
    "series_sgs": {"ipca": 433},
    "focus": {"base_calculo": 0},
    "ibge": {"produto_ipca": 9256},
    "surpresa": {"historico_meses": 2},
}
SET, OUT, NOV, DEZ = (date(2026, mes, 1) for mes in (9, 10, 11, 12))
CALENDARIO = [
    Divulgacao(SET, datetime(2026, 10, 9, 12, tzinfo=UTC)),
    Divulgacao(OUT, datetime(2026, 11, 12, 12, tzinfo=UTC)),
    Divulgacao(NOV, datetime(2026, 12, 11, 12, tzinfo=UTC)),
    Divulgacao(DEZ, datetime(2027, 1, 12, 12, tzinfo=UTC)),
]


@pytest.fixture
def apis(monkeypatch):
    """Simula as três fontes e registra o que foi pedido a cada uma."""
    pedidos = {"sgs": [], "focus": []}

    def sgs(serie, inicio, fim):
        pedidos["sgs"].append((serie, inicio, fim))
        return [Observacao(inicio, 0.1), Observacao(fim, 0.2)]

    def focus(mes, base_calculo, desde):
        pedidos["focus"].append(mes)
        return [Expectativa(desde, mes, 0.3, 0.05, 0.1, 0.5, 100, base_calculo)]

    monkeypatch.setattr(coleta, "coletar_calendario_ipca", lambda produto: CALENDARIO)
    monkeypatch.setattr(coleta, "coletar_serie_sgs", sgs)
    monkeypatch.setattr(coleta, "coletar_focus_ipca", focus)
    return pedidos


def test_busca_o_historico_e_o_proximo_mes(apis):
    with abrir_banco(":memory:") as conexao:
        atualizar_ipca(conexao, CONFIG, datetime(2026, 12, 18, 10, tzinfo=UTC))

    assert apis["sgs"] == [(433, OUT, NOV)]
    assert apis["focus"] == [OUT, NOV, DEZ]


def test_segunda_execucao_nao_busca_de_novo_o_focus_antigo(apis):
    agora = datetime(2026, 12, 18, 10, tzinfo=UTC)
    with abrir_banco(":memory:") as conexao:
        atualizar_ipca(conexao, CONFIG, agora)
        apis["focus"].clear()
        atualizar_ipca(conexao, CONFIG, agora)

        total = conexao.execute("SELECT COUNT(*) FROM expectativas_ipca").fetchone()[0]

    assert apis["focus"] == [NOV, DEZ]
    assert total == 3


@pytest.mark.parametrize(("hora", "ultimo_mes"), [(11, OUT), (12, NOV)])
def test_ipca_so_conta_como_divulgado_a_partir_do_horario_do_ibge(apis, hora, ultimo_mes):
    with abrir_banco(":memory:") as conexao:
        atualizar_ipca(conexao, CONFIG, datetime(2026, 12, 11, hora, tzinfo=UTC))

    assert apis["sgs"][0][2] == ultimo_mes


def ibge_falhando(monkeypatch, erro):
    def falhar(produto):
        raise erro

    monkeypatch.setattr(coleta, "coletar_calendario_ipca", falhar)


@pytest.mark.parametrize(
    "erro",
    [ErroHttp("https://ibge", 403, "<!DOCTYPE html>\n<html>"), ErroDeColeta("sem resposta")],
)
def test_sem_o_ibge_usa_o_calendario_guardado(apis, monkeypatch, capsys, erro):
    agora = datetime(2026, 12, 18, 10, tzinfo=UTC)
    with abrir_banco(":memory:") as conexao:
        atualizar_ipca(conexao, CONFIG, agora)
        apis["sgs"].clear()
        ibge_falhando(monkeypatch, erro)
        atualizar_ipca(conexao, CONFIG, agora)

        assert ler_divulgacoes(conexao) == CALENDARIO
    assert apis["sgs"] == [(433, OUT, NOV)]
    assert capsys.readouterr().out.count("\n") == 1  # o aviso do GitHub precisa caber em uma linha


@pytest.mark.parametrize(
    ("erro", "agora"),
    [
        # Um mês depois da última data guardada, já pode haver um IPCA que ela não mostra.
        (ErroHttp("https://ibge", 403, ""), datetime(2027, 2, 9, 12, tzinfo=UTC)),
        # O IBGE mudou a resposta: é preciso corrigir o programa.
        (ErroDeFormato("mudou"), datetime(2026, 12, 18, 10, tzinfo=UTC)),
    ],
)
def test_calendario_guardado_nao_esconde_problema_que_precisa_de_conserto(
    apis, monkeypatch, erro, agora
):
    with abrir_banco(":memory:") as conexao:
        atualizar_ipca(conexao, CONFIG, datetime(2026, 12, 18, 10, tzinfo=UTC))
        ibge_falhando(monkeypatch, erro)

        with pytest.raises(type(erro)):
            atualizar_ipca(conexao, CONFIG, agora)


def test_no_dia_do_ipca_o_calendario_guardado_ainda_vale(apis, monkeypatch):
    """O IBGE publica as datas aos poucos: a última guardada pode ser a de hoje."""
    with abrir_banco(":memory:") as conexao:
        atualizar_ipca(conexao, CONFIG, datetime(2026, 12, 18, 10, tzinfo=UTC))
        ibge_falhando(monkeypatch, ErroHttp("https://ibge", 403, ""))
        atualizar_ipca(conexao, CONFIG, datetime(2027, 1, 12, 12, 23, tzinfo=UTC))

    assert apis["sgs"][-1] == (433, NOV, DEZ)


def test_primeira_execucao_sem_o_ibge_e_erro(apis, monkeypatch):
    ibge_falhando(monkeypatch, ErroHttp("https://ibge", 403, ""))

    with abrir_banco(":memory:") as conexao, pytest.raises(ErroHttp):
        atualizar_ipca(conexao, CONFIG, datetime(2026, 12, 18, 10, tzinfo=UTC))
