import re
import struct
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from macrobrief import grafico
from macrobrief.grafico import CELULAR, COMPUTADOR, CORES_DO_EMAIL, gerar_png, gerar_svg
from macrobrief.indicadores import Surpresa, classificar

SVG = "{http://www.w3.org/2000/svg}"
CSS = (Path(grafico.__file__).parent / "templates" / "estilo.css").read_text(encoding="utf-8")


def meses(*valores: float | None) -> list[Surpresa]:
    """Cria um mês para cada surpresa, a partir de janeiro de 2026."""
    return [
        Surpresa(
            mes_referencia=date(2026, i, 1),
            divulgado_em=datetime(2026, i, 10, 12, tzinfo=UTC),
            realizado=None if v is None else 0.5 + v,
            data_pesquisa=date(2026, i, 2),
            esperado=0.5,
            surpresa=v,
            surpresa_padronizada=None,
            classificacao=None if v is None else classificar(v, 0.05),
        )
        for i, v in enumerate(valores, start=1)
    ]


def desenhar(surpresas, formato=CELULAR):
    raiz = ET.fromstring(gerar_svg(surpresas, 0.05, "resumo <do> mês", formato))
    return raiz, [t.text for t in raiz.iter(f"{SVG}text")]


@pytest.mark.parametrize("formato", [CELULAR, COMPUTADOR])
def test_destaca_o_ultimo_mes_e_explica_o_eixo(formato):
    _, textos = desenhar(meses(0.33, -0.16, 0.0, -0.13), formato)

    assert {"Abril de 2026", "abaixo: −0,13 p.p."} <= set(textos)
    assert {
        "p.p. em relação à expectativa",
        "acima do esperado",
        "esperado",
        "abaixo do esperado",
        "faixa “em linha”: até 0,05 p.p. do esperado",
    } <= set(textos)


def test_legenda_conta_cada_resultado():
    _, textos = desenhar(meses(0.33, -0.16, 0.0, -0.13, 0.02))

    assert {"acima: 1", "em linha: 2", "abaixo: 2"} <= set(textos)


def test_surpresa_zero_continua_visivel():
    raiz, _ = desenhar(meses(0.33, 0.0, -0.16))
    _, zero, _ = raiz.findall(f"{SVG}g")
    marca = zero.findall(f"{SVG}rect")[-1]

    assert float(marca.get("height")) == grafico.ALTURA_MINIMA
    assert "neutro" in marca.get("style")


def test_dado_ausente_aparece_como_indisponivel():
    raiz, textos = desenhar(meses(0.33, None))
    ausente = raiz.findall(f"{SVG}g")[-1]

    assert {"indisponível", "sem dado: 1"} <= set(textos)
    assert ausente.find(f"{SVG}title").text == (
        "fevereiro de 2026: IPCA indisponível, esperado 0,50%, surpresa indisponível"
    )


def test_todos_os_meses_sem_dado_nao_quebra_o_desenho():
    _, textos = desenhar(meses(None, None))

    assert "sem dado: 2" in textos


def test_tem_titulo_e_descricao_para_leitor_de_tela():
    raiz, _ = desenhar(meses(0.1))
    textos = {e.get("id"): e.text for e in raiz if e.get("id")}
    titulo, descricao = raiz.get("aria-labelledby").split()

    assert raiz.get("role") == "img"
    assert textos[titulo].startswith("Surpresa do IPCA")
    assert textos[descricao] == "resumo <do> mês"


def test_numeros_so_nos_extremos_fora_da_faixa():
    _, textos = desenhar(meses(0.33, 0.10, -0.16, 0.0))
    _, so_em_linha = desenhar(meses(0.04, -0.03, 0.0))

    assert {"+0,33", "−0,16"} <= set(textos)
    assert "+0,10" not in textos
    assert "+0,04" not in so_em_linha


def test_ultimo_mes_nao_repete_o_numero_quando_e_o_extremo():
    _, textos = desenhar(meses(-0.16, 0.33))

    assert "acima: +0,33 p.p." in textos
    assert "+0,33" not in textos


@pytest.mark.parametrize(
    ("maior", "marcas"), [(0.33, [-0.1, 0.1, 0.2, 0.3]), (2.0, [0.5, 1.0, 1.5, 2.0])]
)
def test_eixo_usa_valores_redondos(maior, marcas):
    assert grafico._marcas_do_eixo(-0.16, maior) == marcas


def test_png_do_email_tem_600_px_em_dobro():
    png = gerar_png(meses(0.33, None, -0.16, 0.0), 0.05, "resumo")

    assert png.startswith(b"\x89PNG")
    assert struct.unpack(">I", png[16:20])[0] == 1200


def test_email_usa_as_mesmas_cores_do_tema_claro():
    assert cores_do_css()[0] == CORES_DO_EMAIL


@pytest.mark.parametrize("tema", [0, 1], ids=["claro", "escuro"])
def test_contraste_atende_ao_nivel_aa(tema):
    cores = cores_do_css()[tema]
    for superficie in ("fundo", "faixa"):
        for texto in ("tinta", "tinta-suave"):
            assert contraste(cores[texto], cores[superficie]) >= 4.5, (texto, superficie)
        for coluna in ("acima", "abaixo", "neutro"):
            assert contraste(cores[coluna], cores[superficie]) >= 3, (coluna, superficie)


def cores_do_css() -> list[dict[str, str]]:
    """Cores do tema claro e do escuro, na ordem em que aparecem no CSS."""
    blocos = re.findall(r":root \{(.*?)\}", CSS, re.S)
    return [dict(re.findall(r"--([\w-]+): (#\w{6});", bloco)) for bloco in blocos]


def contraste(a: str, b: str) -> float:
    """Razão de contraste da WCAG."""

    def luminancia(cor: str) -> float:
        canais = [int(cor[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canais)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    escuro, claro = sorted((luminancia(a), luminancia(b)))
    return (claro + 0.05) / (escuro + 0.05)
