import sqlite3
from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from macrobrief.banco import (
    abrir_banco,
    salvar_divulgacoes,
    salvar_expectativas,
    salvar_observacoes,
)
from macrobrief.coleta import Divulgacao, Expectativa, Observacao

DIA_1 = datetime(2026, 12, 17, 10, tzinfo=UTC)
DIA_2 = datetime(2026, 12, 18, 10, tzinfo=UTC)
NOVEMBRO = date(2026, 11, 1)
PESQUISA = Expectativa(
    data_pesquisa=date(2026, 12, 10),
    mes_referencia=NOVEMBRO,
    mediana=0.36,
    desvio_padrao=0.05,
    minimo=0.2,
    maximo=0.5,
    respondentes=139,
    base_calculo=0,
)


@pytest.fixture
def conexao():
    with abrir_banco(":memory:") as c:
        yield c


def linhas(conexao, tabela):
    return [dict(linha) for linha in conexao.execute(f"SELECT * FROM {tabela}")]


def test_dados_continuam_no_arquivo_depois_de_fechar(tmp_path):
    caminho = tmp_path / "nova_pasta" / "teste.db"
    with abrir_banco(caminho) as c:
        salvar_observacoes(c, 433, [Observacao(NOVEMBRO, 0.36)], DIA_1)

    with abrir_banco(caminho) as c:
        assert len(linhas(c, "observacoes")) == 1


def test_valor_revisado_e_atualizado_e_mantem_a_primeira_coleta(conexao):
    salvar_observacoes(conexao, 433, [Observacao(NOVEMBRO, 0.36)], DIA_1)
    salvar_observacoes(conexao, 433, [Observacao(NOVEMBRO, 0.37)], DIA_2)

    assert linhas(conexao, "observacoes") == [
        {
            "serie": 433,
            "data": "2026-11-01",
            "valor": 0.37,
            "primeira_coleta": "2026-12-17T10:00:00+00:00",
        }
    ]


def test_series_diferentes_na_mesma_data_nao_se_misturam(conexao):
    salvar_observacoes(conexao, 1, [Observacao(NOVEMBRO, 5.7)], DIA_1)
    salvar_observacoes(conexao, 433, [Observacao(NOVEMBRO, 0.36)], DIA_1)

    assert {(x["serie"], x["valor"]) for x in linhas(conexao, "observacoes")} == {
        (1, 5.7),
        (433, 0.36),
    }


def test_repetir_a_pesquisa_nao_duplica(conexao):
    salvar_expectativas(conexao, [PESQUISA], DIA_1)
    salvar_expectativas(conexao, [PESQUISA], DIA_2)

    [linha] = linhas(conexao, "expectativas_ipca")
    assert linha["mediana"] == 0.36
    assert linha["primeira_coleta"] == "2026-12-17T10:00:00+00:00"


def test_pesquisa_revisada_e_atualizada(conexao):
    salvar_expectativas(conexao, [PESQUISA], DIA_1)
    salvar_expectativas(conexao, [replace(PESQUISA, respondentes=140)], DIA_2)

    [linha] = linhas(conexao, "expectativas_ipca")
    assert linha["respondentes"] == 140


def test_regravar_os_mesmos_dados_nao_altera_o_arquivo(tmp_path):
    """A automação compara o arquivo para saber se há dado novo."""
    caminho = tmp_path / "teste.db"

    def gravar(agora):
        with abrir_banco(caminho) as c:
            salvar_observacoes(c, 433, [Observacao(NOVEMBRO, 0.36)], agora)
            salvar_expectativas(c, [PESQUISA], agora)
            salvar_divulgacoes(c, [Divulgacao(NOVEMBRO, DIA_1)])
        return caminho.read_bytes()

    assert gravar(DIA_1) == gravar(DIA_2)


def test_dado_incoerente_cancela_a_gravacao_inteira(conexao):
    incoerente = replace(PESQUISA, data_pesquisa=date(2026, 12, 11), mediana=9.0)

    with pytest.raises(sqlite3.IntegrityError):
        salvar_expectativas(conexao, [PESQUISA, incoerente], DIA_1)

    assert linhas(conexao, "expectativas_ipca") == []


def test_divulgacao_remarcada_substitui_a_anterior(conexao):
    salvar_divulgacoes(conexao, [Divulgacao(NOVEMBRO, datetime(2026, 12, 10, 12, tzinfo=UTC))])
    salvar_divulgacoes(conexao, [Divulgacao(NOVEMBRO, datetime(2026, 12, 11, 12, tzinfo=UTC))])

    assert linhas(conexao, "divulgacoes_ipca") == [
        {"mes_referencia": "2026-11-01", "divulgado_em": "2026-12-11T12:00:00+00:00"}
    ]


def test_horario_sem_fuso_e_recusado(conexao):
    with pytest.raises(ValueError, match="fuso"):
        salvar_observacoes(conexao, 433, [Observacao(NOVEMBRO, 0.36)], datetime(2026, 12, 17))
