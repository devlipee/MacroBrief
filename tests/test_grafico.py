import re
import struct
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from macrobrief import grafico
from macrobrief.grafico import (
    CELULAR,
    COMPUTADOR,
    CORES_DO_EMAIL,
    EMAIL,
    gerar_png,
    gerar_svg,
)
from macrobrief.indicadores import Surpresa, classificar

SVG = "{http://www.w3.org/2000/svg}"
CSS = (Path(grafico.__file__).parent / "templates" / "estilo.css").read_text(encoding="utf-8")


def meses(*valores: float | None) -> list[Surpresa]:
    """Cria um mês para cada surpresa, a partir de janeiro de 2026."""
    return [
        Surpresa(
            mes_referencia=date(2026 + (i - 1) // 12, (i - 1) % 12 + 1, 1),
            divulgado_em=datetime(2026, 1, 10, 12, tzinfo=UTC),
            realizado=None if v is None else 0.5 + v,
            data_pesquisa=date(2026, 1, 2),
            esperado=0.5,
            surpresa=v,
            surpresa_padronizada=None,
            classificacao=None if v is None else classificar(v, 0.05),
        )
        for i, v in enumerate(valores, start=1)
    ]


def desenhar(surpresas, formato=CELULAR):
    raiz = ET.fromstring(gerar_svg(surpresas, 0.05, "resumo <do> mês", formato))
    return raiz, ["".join(t.itertext()) for t in raiz.iter(f"{SVG}text")]


def altura_no_svg(raiz, valor):
    """Posição vertical de um valor, medida pela linha do zero e pela faixa de ±0,05."""
    faixa = next(r for r in raiz.findall(f"{SVG}rect") if "faixa" in r.get("style"))
    topo, altura = float(faixa.get("y")), float(faixa.get("height"))
    return topo + altura / 2 - valor * altura / 0.10


@pytest.mark.parametrize("formato", [CELULAR, COMPUTADOR, EMAIL])
def test_destaca_o_ultimo_mes_e_explica_o_eixo(formato):
    raiz, textos = desenhar(meses(0.33, -0.16, 0.0, -0.13), formato)
    marcador = raiz.find(f"{SVG}circle")

    assert {"abr/26", "abr/26 · −0,13 p.p."} <= set(textos)
    assert {"Acima 1", "Em linha 1", "Abaixo 2", "0", "Faixa em linha: ±0,05 p.p."} <= set(textos)
    assert float(marcador.get("cy")) == pytest.approx(altura_no_svg(raiz, -0.13), abs=0.5)
    assert "var(--fundo)" in marcador.get("style")  # só o contorno


def test_imagem_do_email_se_explica_sozinha():
    _, textos = desenhar(meses(0.33, -0.13), EMAIL)
    _, sem_dado = desenhar(meses(0.33, None), EMAIL)

    assert {
        "Surpresa do IPCA",
        "IPCA realizado menos a mediana do Focus, em pontos percentuais",
        "jan/26 – fev/26",
        "Fevereiro de 2026: abaixo do esperado (−0,13 p.p.)",
        "Fontes: Banco Central do Brasil e IBGE",
    } <= set(textos)
    assert "Fevereiro de 2026: sem comparação com o esperado" in sem_dado


def test_faixa_acompanha_a_tolerancia_configurada():
    alturas = []
    for tolerancia in (0.05, 0.10):
        raiz = ET.fromstring(gerar_svg(meses(0.33, -0.16), tolerancia, "", COMPUTADOR))
        faixa = next(r for r in raiz.findall(f"{SVG}rect") if "faixa" in r.get("style"))
        alturas.append(float(faixa.get("height")))

    assert alturas[1] == pytest.approx(2 * alturas[0], abs=0.2)


def test_colunas_partem_do_zero_em_escala_linear():
    raiz, _ = desenhar(meses(0.40, 0.20, -0.20, 0.0))
    zero = altura_no_svg(raiz, 0)
    alturas = []
    for mes in raiz.findall(f"{SVG}g")[:3]:
        inicio, ponta = re.match(
            r"M\S+ ([\d.]+)V\S+Q\S+ ([\d.]+)", mes.find(f"{SVG}path").get("d")
        ).groups()
        assert float(inicio) == pytest.approx(zero, abs=0.2)
        alturas.append(zero - float(ponta))

    assert alturas == pytest.approx([alturas[0], alturas[0] / 2, -alturas[0] / 2], abs=0.3)


@pytest.mark.parametrize("formato", [CELULAR, COMPUTADOR, EMAIL])
@pytest.mark.parametrize("quantos", [1, 2, 6, 13, 24, 60, 120])
def test_nomes_dos_meses_nao_se_encostam(formato, quantos):
    surpresas = meses(*[0.1] * quantos)
    raiz, _ = desenhar(surpresas, formato)
    nomes = [t for t in raiz.iter(f"{SVG}text") if re.fullmatch(r"\w{3}/\d\d", t.text)]
    nomes = [n for n in nomes if n.get("y") == nomes[-1].get("y")]  # sem o período do título
    faixas = []
    for nome in nomes:
        x, largura = float(nome.get("x")), grafico._largura_estimada(nome.text)
        inicio = x - largura / (1 if nome.get("text-anchor") == "end" else 2)
        faixas.append((inicio, inicio + largura))

    assert len(nomes) >= min(quantos, 3)
    assert all(a[1] < b[0] for a, b in zip(faixas, faixas[1:], strict=False))
    assert faixas[0][0] >= 0 and faixas[-1][1] <= formato.largura


@pytest.mark.parametrize("quantos", [1, 24, 120])
def test_marcador_do_ultimo_mes_nao_e_cortado(quantos):
    marcador = desenhar(meses(*[0.1] * quantos))[0].find(f"{SVG}circle")

    assert float(marcador.get("cx")) + float(marcador.get("r")) + 1 <= CELULAR.largura


def test_numero_do_extremo_nao_cobre_a_linha_guia():
    raiz, _ = desenhar(meses(*[0.0] * 22, 0.33, 0.0))
    rotulo = next(t for t in raiz.iter(f"{SVG}text") if t.text == "+0,33")
    direita = float(rotulo.get("x")) + grafico._largura_estimada("+0,33") / 2

    assert direita < float(raiz.find(f"{SVG}circle").get("cx"))


def test_classifica_antes_de_arredondar():
    raiz, textos = desenhar(meses(0.0, 0.0512))

    assert {"Acima 1", "fev/26 · +0,05 p.p."} <= set(textos)
    assert "acima" in raiz.findall(f"{SVG}g")[-1].find(f"{SVG}path").get("style")


def test_legenda_conta_cada_resultado():
    _, textos = desenhar(meses(0.33, -0.16, 0.0, -0.13, 0.02))

    assert {"Acima 1", "Em linha 2", "Abaixo 2"} <= set(textos)


def test_surpresa_zero_continua_visivel():
    raiz, _ = desenhar(meses(0.33, 0.0, -0.16))
    _, zero, _ = raiz.findall(f"{SVG}g")
    marca = zero.findall(f"{SVG}rect")[-1]

    assert float(marca.get("height")) == grafico.ALTURA_MINIMA
    assert "neutro" in marca.get("style")


def test_dado_ausente_aparece_como_indisponivel():
    raiz, textos = desenhar(meses(0.33, None))
    ausente = raiz.findall(f"{SVG}g")[-1]

    assert {"fev/26 · indisponível", "Sem dado 1"} <= set(textos)
    assert ausente.find(f"{SVG}title").text == (
        "fevereiro de 2026: IPCA indisponível, esperado 0,50%, surpresa indisponível"
    )
    assert raiz.find(f"{SVG}circle") is None  # nenhum valor é marcado


def test_todos_os_meses_sem_dado_nao_quebra_o_desenho():
    _, textos = desenhar(meses(None, None))

    assert "Sem dado 2" in textos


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

    assert "fev/26 · +0,33 p.p." in textos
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
    # Também usadas em textos: marca, links, manchete, extremos e variação do dólar.
    for texto in ("marca", "acima", "abaixo"):
        assert contraste(cores[texto], cores["fundo"]) >= 4.5, texto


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
