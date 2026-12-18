import re
from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from macrobrief.boletim import (
    escrever_frequencia,
    escrever_manchete,
    montar_email,
    montar_pagina,
)
from macrobrief.indicadores import ProximoIpca, Surpresa

AGORA = datetime(2026, 12, 18, 10, 17, tzinfo=UTC)
CONFIG = {
    "surpresa": {"tolerancia_pp": 0.05},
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
PROXIMO = ProximoIpca(
    mes_referencia=date(2026, 12, 1),
    divulgado_em=datetime(2027, 1, 12, 12, tzinfo=UTC),
    data_pesquisa=date(2026, 12, 11),
    esperado=0.6973,
)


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
    html = montar_pagina([MARCO], PROXIMO, CONFIG, AGORA)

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
    html = montar_pagina([MARCO, SEM_IPCA], None, CONFIG, AGORA)

    assert "<dd>indisponível</dd>" in html
    assert "None" not in html
    assert "Próximo IPCA" not in html


def test_pagina_funciona_sem_javascript_e_sem_outros_sites():
    html = montar_pagina([MARCO], PROXIMO, CONFIG, AGORA)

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
    html = montar_email([MARCO, MARCO], PROXIMO, CONFIG, url_imagem="https://exemplo/g.png")
    antes, depois = html.split("<img", 1)

    for texto in ("O IPCA de março veio acima", "0,88%", "0,55%", "+0,33 p.p."):
        assert texto in antes
    assert (
        'alt="O IPCA de março veio acima do que o mercado esperava: 0,88% contra 0,55%,'
        " surpresa de +0,33 p.p. O IPCA veio acima do esperado em 2 dos últimos 2 meses."
    ) in depois
    assert "Não é recomendação de investimento" in depois


def test_email_sem_dado_mostra_indisponivel():
    html = montar_email([MARCO, SEM_IPCA], None, CONFIG, url_imagem="g.png")

    assert "indisponível" in html
    assert "None" not in html


def test_sem_dados_avisa_em_vez_de_publicar_pagina_vazia():
    with pytest.raises(ValueError, match="macrobrief.atualizar"):
        montar_pagina([], PROXIMO, CONFIG, AGORA)
