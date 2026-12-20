import re
from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from macrobrief.boletim import (
    destacar_valores,
    escrever_alerta_do_dolar,
    escrever_frequencia,
    escrever_manchete,
    escrever_posicao_do_dolar,
    montar_email,
    montar_pagina,
)
from macrobrief.indicadores import Dolar, Indicadores, ProximoIpca, Selic, Surpresa
from macrobrief.resumo import GEMINI, PADRAO, Resumo

AGORA = datetime(2026, 12, 18, 10, 17, tzinfo=UTC)
CONFIG = {
    "surpresa": {"tolerancia_pp": 0.05},
    "dolar": {"semana_dias": 5, "mes_dias": 21, "media_movel_dias": 20, "alerta_janela_dias": 60},
    "site": {
        "endereco": "https://exemplo.github.io/repo/",
        "repositorio": "https://github.com/exemplo/repo",
    },
}
MARCO = Surpresa(
    mes_referencia=date(2026, 3, 1),
    divulgado_em=datetime(2026, 4, 10, 12, tzinfo=UTC),
    realizado=0.88,
    data_pesquisa=date(2026, 4, 2),
    esperado=0.55,
    surpresa=0.33,
    surpresa_padronizada=1.8,
    classificacao="acima",
)
SEM_IPCA = replace(
    MARCO,
    mes_referencia=date(2026, 4, 1),
    realizado=None,
    surpresa=None,
    surpresa_padronizada=None,
    classificacao=None,
)
SEM_MARCO = replace(SEM_IPCA, mes_referencia=MARCO.mes_referencia)
PROXIMO = ProximoIpca(
    mes_referencia=date(2026, 12, 1),
    divulgado_em=datetime(2027, 1, 12, 12, tzinfo=UTC),
    data_pesquisa=date(2026, 12, 11),
    esperado=0.6973,
)
DOLAR = Dolar(
    data=date(2026, 12, 17),
    cotacao=5.7256,
    variacao_dia=-0.754,
    variacao_semana=0.9,
    variacao_mes=3.217,
    media_movel=5.694,
    percentil=97.6,
    limite_alerta=1.5,
)
SELIC = Selic(meta=13.75, vigente_desde=date(2026, 9, 17), anterior=14.0)

TEXTO = Resumo("Texto do resumo.", GEMINI)


def indicadores(surpresas, proximo=PROXIMO, dolar=DOLAR, selic=SELIC):
    return Indicadores(surpresas, proximo, dolar, selic)


@pytest.mark.parametrize(
    ("classificacao", "final"),
    [
        ("acima", "veio acima do que o mercado esperava"),
        ("abaixo", "veio abaixo do que o mercado esperava"),
        ("em linha", "veio em linha com o que o mercado esperava"),
        (None, "ainda não pode ser comparado com o que o mercado esperava"),
    ],
)
def test_manchete_diz_o_resultado_certo(classificacao, final):
    manchete = escrever_manchete(replace(MARCO, classificacao=classificacao))

    assert manchete == f"O IPCA de março {final}"


def test_pagina_mostra_os_numeros_e_as_datas():
    html = montar_pagina(indicadores([MARCO]), TEXTO, CONFIG, AGORA)

    for texto in (
        "0,88%",
        "0,55%",
        "+0,33 p.p.",
        "Divulgado pelo IBGE em 10/04/2026",
        "pesquisa Focus de 02/04/2026",
        "18/12/2026 às 7h17",
        "12/01/2027, às 9h",
        "0,70%",
        "Não é recomendação de investimento",
    ):
        assert texto in html


def test_dado_ausente_aparece_como_indisponivel():
    html = montar_pagina(indicadores([MARCO, SEM_IPCA], None), TEXTO, CONFIG, AGORA)

    assert "<dd>indisponível</dd>" in html
    assert "None" not in html
    assert "Próximo IPCA" not in html


@pytest.mark.parametrize(
    ("classificacao", "titulo"),
    [
        ("acima", "Inflação de março fica <em>acima</em> do esperado"),
        ("abaixo", "Inflação de março fica <em>abaixo</em> do esperado"),
        ("em linha", "Inflação de março fica <em>em linha</em> com o esperado"),
        (None, "Inflação de março ainda <em>sem comparação</em> com o esperado"),
    ],
)
def test_titulo_da_pagina_diz_o_resultado_certo(classificacao, titulo):
    s = replace(MARCO, classificacao=classificacao) if classificacao else SEM_MARCO

    assert f"<h1>{titulo}</h1>" in montar_pagina(indicadores([s]), TEXTO, CONFIG, AGORA)


def test_destaca_so_a_primeira_vez_de_cada_valor_inteiro():
    texto = "IPCA de 3,75%, projeção de 3,75%. Selic em 13,75%. <b>"

    assert destacar_valores("Selic em 13,75%.", ["3,75%"]) == "Selic em 13,75%."
    assert destacar_valores(texto, ["3,75%", "13,75%"]) == (
        "IPCA de <strong>3,75%</strong>, projeção de 3,75%."
        " Selic em <strong>13,75%</strong>. &lt;b&gt;"
    )


def test_pagina_funciona_sem_javascript_e_sem_outros_sites():
    html = montar_pagina(indicadores([MARCO]), TEXTO, CONFIG, AGORA)

    assert html.count("<svg") == 2  # celular e computador
    assert "<script" not in html
    assert not re.search(r'(?:src=|url\(|<link[^>]+href=)"https?:', html)


def test_frequencia_diz_se_o_resultado_e_raro_ou_comum():
    em_linha = replace(MARCO, classificacao="em linha")

    assert escrever_frequencia([em_linha, MARCO, MARCO]) == (
        "O IPCA veio acima do esperado em 2 dos últimos 3 meses."
    )
    assert escrever_frequencia([SEM_IPCA, MARCO, em_linha]) == (
        "O IPCA veio em linha em 1 dos 2 meses com dado."
    )
    assert escrever_frequencia([MARCO, SEM_IPCA]) == ""


def test_email_traz_o_resultado_em_texto_antes_da_imagem():
    html = montar_email(
        indicadores([MARCO, MARCO]), TEXTO, CONFIG, url_imagem="https://exemplo/g.png"
    )
    antes, depois = html.split("<img", 1)

    for texto in ("O IPCA de março veio acima", "0,88%", "0,55%", "+0,33 p.p."):
        assert texto in antes
    assert (
        'alt="O IPCA de março veio acima do que o mercado esperava: 0,88% contra 0,55%,'
        " surpresa de +0,33 p.p. O IPCA veio acima do esperado em 2 dos últimos 2 meses."
    ) in depois
    assert "Não é recomendação de investimento" in depois


def test_email_sem_dado_mostra_indisponivel():
    html = montar_email(indicadores([MARCO, SEM_IPCA], None), TEXTO, CONFIG, url_imagem="g.png")

    assert "indisponível" in html
    assert "None" not in html


def test_sem_dados_avisa_em_vez_de_publicar_pagina_vazia():
    with pytest.raises(ValueError, match="macrobrief.atualizar"):
        montar_pagina(indicadores([]), TEXTO, CONFIG, AGORA)


@pytest.mark.parametrize("montar", [montar_pagina, montar_email])
def test_pagina_e_email_mostram_dolar_e_selic(montar):
    html = montar(indicadores([MARCO]), TEXTO, CONFIG, AGORA)

    for texto in (
        "Cotação de 17/12/2026",
        "R$ 5,73",
        "−0,75%",
        "+0,90%",
        "+3,22%",
        "maior que 98% das registradas nos últimos 12 meses",
        "13,75% ao ano",
        "em vigor desde 17/09/2026. Antes, era de 14,00%",
    ):
        assert texto in html
    assert "incomum" not in html


@pytest.mark.parametrize("montar", [montar_pagina, montar_email])
def test_dolar_e_selic_com_dados_faltando(montar):
    novo = Dolar(date(2026, 12, 17), 5.7, None, None, None, None, None, None)
    html = montar(
        indicadores([MARCO], dolar=novo, selic=Selic(13.75, None, None)), TEXTO, CONFIG, AGORA
    )
    vazio = montar(indicadores([MARCO], dolar=None, selic=None), TEXTO, CONFIG, AGORA)

    assert "indisponível" in html
    assert "None" not in html
    assert "em vigor desde" not in html
    assert "Dólar</h2>" not in vazio
    assert "Selic</h2>" not in vazio


@pytest.mark.parametrize(
    ("percentil", "texto"),
    [
        (100, "É a maior cotação dos últimos 12 meses."),
        (99.6, "A cotação é maior que 99% das registradas nos últimos 12 meses."),
        (0.4, "A cotação é maior que 1% das registradas nos últimos 12 meses."),
        (0, "É a menor cotação dos últimos 12 meses."),
        (None, ""),
    ],
)
def test_posicao_do_dolar_nos_extremos(percentil, texto):
    assert escrever_posicao_do_dolar(replace(DOLAR, percentil=percentil)) == texto


def test_alerta_do_dolar_so_aparece_em_movimento_incomum():
    queda = replace(DOLAR, variacao_dia=-1.8)

    assert escrever_alerta_do_dolar(DOLAR, CONFIG) == ""
    assert escrever_alerta_do_dolar(queda, CONFIG) == (
        "A variação do dia foi incomum: passou de 1,50%,"
        " limite calculado com os 60 dias úteis anteriores."
    )
    assert "foi incomum" in montar_pagina(indicadores([MARCO], dolar=queda), TEXTO, CONFIG, AGORA)


@pytest.mark.parametrize("montar", [montar_pagina, montar_email])
def test_diz_quem_escreveu_o_resumo_e_nao_aceita_html(montar):
    da_ia = montar(indicadores([MARCO]), Resumo("Um <b>resumo</b>.", GEMINI), CONFIG, AGORA)
    padrao = montar(indicadores([MARCO]), Resumo("Um resumo.", PADRAO), CONFIG, AGORA)

    assert "Um &lt;b&gt;resumo&lt;/b&gt;." in da_ia
    assert "escrito por inteligência artificial (Gemini)" in da_ia
    assert "Texto padrão" not in da_ia
    assert "Texto padrão" in padrao
    assert "Gemini" not in padrao
