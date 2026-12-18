"""Gráfico das surpresas do IPCA: SVG para a página e PNG para o e-mail.

Os dois saem da mesma função, então mostram sempre os mesmos dados e destaques.
"""

import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

import resvg_py

from macrobrief import formatos
from macrobrief.indicadores import Surpresa

PASTA_FONTES = Path(__file__).parent / "fontes"
FONTES = [PASTA_FONTES / f"SchibstedGrotesk-{peso}.ttf" for peso in ("Regular", "Bold")]

# No e-mail não há tema escuro; são os mesmos valores do tema claro do estilo.css.
CORES_DO_EMAIL = {
    "fundo": "#ffffff",
    "tinta": "#14304a",
    "tinta-suave": "#4d6579",
    "linha": "#d5dde4",
    "faixa": "#e9eef2",
    "acima": "#b4530a",
    "abaixo": "#1f6fb2",
    "neutro": "#667683",
}
# Na página, as cores vêm do CSS e acompanham o tema claro ou escuro.
CORES_DA_PAGINA = {nome: f"var(--{nome})" for nome in CORES_DO_EMAIL}
COR_DA_CLASSE = {"acima": "acima", "em linha": "neutro", "abaixo": "abaixo"}


@dataclass(frozen=True)
class Formato:
    """Medidas de uma versão do gráfico, em pixels."""

    nome: str
    largura: int
    altura_colunas: int
    meses_entre_rotulos: int


CELULAR = Formato("celular", largura=350, altura_colunas=230, meses_entre_rotulos=6)
COMPUTADOR = Formato("computador", largura=720, altura_colunas=260, meses_entre_rotulos=3)
EMAIL = Formato("email", largura=600, altura_colunas=240, meses_entre_rotulos=3)

TAMANHO_TEXTO = 13
MARGEM_ESQUERDA = 68
TOPO_COLUNAS = 46
FOLGA_ROTULO = 20  # espaço para o número em cima da maior coluna e embaixo da menor
ALTURA_MINIMA = 4  # uma surpresa zero ainda aparece, como um traço sobre a linha


def gerar_svg(
    surpresas: list[Surpresa],
    tolerancia: float,
    resumo: str,
    formato: Formato,
    cores: dict[str, str] = CORES_DA_PAGINA,
) -> str:
    """Desenha uma coluna por mês e destaca o último, que é o assunto do boletim."""
    ultima = surpresas[-1]
    valores = [s.surpresa for s in surpresas if s.surpresa is not None]
    maior, menor = max([*valores, tolerancia]), min([*valores, -tolerancia])

    base_colunas = TOPO_COLUNAS + formato.altura_colunas
    escala = (formato.altura_colunas - 2 * FOLGA_ROTULO) / (maior - menor)
    zero = TOPO_COLUNAS + FOLGA_ROTULO + maior * escala
    passo = (formato.largura - MARGEM_ESQUERDA) / len(surpresas)
    largura_coluna = min(22.0, passo * 0.68)

    def altura_de(valor: float) -> float:
        return zero - valor * escala

    def centro(indice: int) -> float:
        return MARGEM_ESQUERDA + passo * (indice + 0.5)

    def texto(x: float, y: float, conteudo: str, cor="tinta-suave", ancora="start", peso=400):
        return (
            f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{ancora}" font-weight="{peso}"'
            f' style="fill:{cores[cor]}">{escape(conteudo)}</text>'
        )

    def linha(x1: float, y1: float, x2: float, y2: float, cor: str, espessura: float = 1) -> str:
        return (
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"'
            f' style="stroke:{cores[cor]};stroke-width:{espessura}"/>'
        )

    def retangulo(x: float, y: float, larg: float, alt: float, cor: str, raio: float = 0) -> str:
        return (
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{larg:.1f}" height="{alt:.1f}" rx="{raio}"'
            f' style="fill:{cores[cor]}"/>'
        )

    # Faixa "em linha", grade e linha do zero.
    topo_faixa = altura_de(tolerancia)
    partes = [retangulo(0, topo_faixa, formato.largura, 2 * tolerancia * escala, "faixa")]
    for marca in _marcas_do_eixo(menor, maior):
        y = altura_de(marca)
        rotulo = formatos.numero(marca, sinal=True, casas=1)
        partes.append(linha(MARGEM_ESQUERDA, y, formato.largura, y, "linha"))
        partes.append(texto(MARGEM_ESQUERDA - 8, y + 4.5, rotulo, ancora="end"))
    partes.append(linha(MARGEM_ESQUERDA, zero, formato.largura, zero, "tinta", 1.5))
    partes.append(texto(MARGEM_ESQUERDA - 8, zero + 4.5, "esperado", "tinta", "end"))

    # Unidade e direção do eixo.
    partes.append(texto(0, 14, "p.p. em relação à expectativa"))
    partes.append(_seta(0, 24, cores["acima"], para_cima=True))
    partes.append(texto(15, 33, "acima do esperado", "tinta"))
    partes.append(_seta(0, base_colunas + 4, cores["abaixo"], para_cima=False))
    partes.append(texto(15, base_colunas + 13, "abaixo do esperado", "tinta"))

    # Uma coluna por mês.
    for i, s in enumerate(surpresas):
        if s.surpresa is None:
            desenho = _sem_dado(centro(i), zero, cores["tinta-suave"])
        else:
            cor = cores[COR_DA_CLASSE[s.classificacao]]
            desenho = _coluna(centro(i), zero, altura_de(s.surpresa), largura_coluna, cor)
        partes.append(
            f'<g class="mes"><title>{escape(_descrever_mes(s))}</title>'
            f'<rect x="{centro(i) - passo / 2:.1f}" y="{TOPO_COLUNAS}" width="{passo:.1f}"'
            f' height="{formato.altura_colunas}" fill="none" pointer-events="all"/>{desenho}</g>'
        )

    # Os extremos dão a medida do que é raro. O último mês já tem destaque próprio.
    for extremo, deslocamento in ((maior, -7), (menor, 16)):
        for i, s in enumerate(surpresas[:-1]):
            if s.surpresa == extremo and s.classificacao != "em linha":
                rotulo = formatos.numero(extremo, sinal=True)
                y = altura_de(extremo) + deslocamento
                partes.append(texto(centro(i), y, rotulo, ancora="middle"))
                break

    # Destaque do último mês: nome, resultado e linha de chamada até a coluna.
    nome = formatos.mes_por_extenso(ultima.mes_referencia).capitalize()
    partes.append(texto(formato.largura, 14, nome, "tinta", "end", 700))
    partes.append(texto(formato.largura, 33, _resultado(ultima), "tinta", "end", 700))
    x_ultimo = centro(len(surpresas) - 1)
    ponta = altura_de(max(ultima.surpresa or 0, 0)) - 5
    partes.append(linha(x_ultimo, 40, x_ultimo, ponta, "tinta", 1.5))
    partes.append(
        f'<circle cx="{x_ultimo:.1f}" cy="{ponta:.1f}" r="3.5" style="fill:{cores["tinta"]}"/>'
    )

    # Meses, contados a partir do último.
    y_meses = base_colunas + 36
    for i, s in enumerate(surpresas[:-1]):
        if (len(surpresas) - 1 - i) % formato.meses_entre_rotulos == 0:
            rotulo = formatos.mes_curto(s.mes_referencia)
            partes.append(texto(centro(i), y_meses, rotulo, ancora="middle"))
    rotulo = formatos.mes_curto(ultima.mes_referencia)
    partes.append(texto(formato.largura, y_meses, rotulo, "tinta", "end", 700))

    # Legenda, com quantas vezes cada resultado apareceu.
    contagem = Counter(s.classificacao for s in surpresas)
    x, y = 0.0, y_meses + 28
    for classe, cor in COR_DA_CLASSE.items():
        rotulo = f"{classe}: {contagem[classe]}"
        partes.append(retangulo(x, y - 10, 11, 11, cor, raio=2))
        partes.append(texto(x + 17, y, rotulo, "tinta"))
        x += 33 + _largura_estimada(rotulo)
    if contagem[None]:
        rotulo = f"sem dado: {contagem[None]}"
        if x + 17 + _largura_estimada(rotulo) > formato.largura:
            x, y = 0.0, y + 22
        partes.append(_sem_dado(x + 5, y - 4.5, cores["tinta-suave"]))
        partes.append(texto(x + 17, y, rotulo, "tinta"))
        x += 33 + _largura_estimada(rotulo)

    explicacao = f"faixa “em linha”: até {formatos.numero(tolerancia)} p.p. do esperado"
    if x + 24 + _largura_estimada(explicacao) > formato.largura:
        x, y = 0.0, y + 22
    partes.append(retangulo(x, y - 10, 18, 11, "faixa"))
    partes.append(linha(x, y - 4.5, x + 18, y - 4.5, "tinta", 1.5))
    partes.append(texto(x + 24, y, explicacao, "tinta"))

    altura = y + 8
    titulo, descricao = f"titulo-{formato.nome}", f"descricao-{formato.nome}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" class="grafico grafico-{formato.nome}"'
        f' viewBox="0 0 {formato.largura} {altura:.0f}" width="{formato.largura}"'
        f' height="{altura:.0f}" role="img" aria-labelledby="{titulo} {descricao}"'
        f' font-family="Schibsted Grotesk, Segoe UI, sans-serif" font-size="{TAMANHO_TEXTO}">'
        f'<title id="{titulo}">Surpresa do IPCA nos últimos {len(surpresas)} meses</title>'
        f'<desc id="{descricao}">{escape(resumo)}</desc>{"".join(partes)}</svg>'
    )


def gerar_png(surpresas: list[Surpresa], tolerancia: float, resumo: str) -> bytes:
    """Gera a imagem do e-mail: 600 px de largura, com o dobro de resolução."""
    svg = gerar_svg(surpresas, tolerancia, resumo, EMAIL, CORES_DO_EMAIL)
    imagem = resvg_py.svg_to_bytes(
        svg_string=svg,
        zoom=2,
        background=CORES_DO_EMAIL["fundo"],
        font_files=[str(fonte) for fonte in FONTES],
        skip_system_fonts=True,
    )
    return bytes(imagem)


def _resultado(s: Surpresa) -> str:
    if s.surpresa is None:
        return formatos.INDISPONIVEL
    return f"{s.classificacao}: {formatos.pontos(s.surpresa)}"


def _descrever_mes(s: Surpresa) -> str:
    return (
        f"{formatos.mes_por_extenso(s.mes_referencia)}: IPCA {formatos.porcentagem(s.realizado)},"
        f" esperado {formatos.porcentagem(s.esperado)}, surpresa {_resultado(s)}"
    )


def _marcas_do_eixo(menor: float, maior: float) -> list[float]:
    """Valores redondos dentro do intervalo, sem o zero, que tem rótulo próprio."""
    intervalo = maior - menor
    passo = next((p for p in (0.1, 0.2, 0.5) if intervalo / p <= 7), math.ceil(intervalo / 7))
    primeira, ultima = math.ceil(menor / passo), math.floor(maior / passo)
    return [round(n * passo, 1) for n in range(primeira, ultima + 1) if n]


def _coluna(x: float, zero: float, ponta: float, largura: float, cor: str) -> str:
    """Coluna do zero até o valor, arredondada só na ponta."""
    esquerda, direita = x - largura / 2, x + largura / 2
    altura = abs(zero - ponta)
    if altura < ALTURA_MINIMA:
        return (
            f'<rect x="{esquerda:.1f}" y="{zero - ALTURA_MINIMA / 2:.1f}" width="{largura:.1f}"'
            f' height="{ALTURA_MINIMA}" style="fill:{cor}"/>'
        )
    raio = min(3.0, altura / 2)
    volta = raio if ponta < zero else -raio
    return (
        f'<path d="M{esquerda:.1f} {zero:.1f}V{ponta + volta:.1f}'
        f"Q{esquerda:.1f} {ponta:.1f} {esquerda + raio:.1f} {ponta:.1f}"
        f"H{direita - raio:.1f}Q{direita:.1f} {ponta:.1f} {direita:.1f} {ponta + volta:.1f}"
        f'V{zero:.1f}Z" style="fill:{cor}"/>'
    )


def _sem_dado(x: float, y: float, cor: str) -> str:
    return (
        f'<path d="M{x - 4:.1f} {y - 4:.1f}l8 8m0 -8l-8 8"'
        f' style="stroke:{cor};stroke-width:2;fill:none"/>'
    )


def _seta(x: float, y: float, cor: str, *, para_cima: bool) -> str:
    caminho = f"M{x} {y + 9}h10l-5 -9z" if para_cima else f"M{x} {y}h10l-5 9z"
    return f'<path d="{caminho}" style="fill:{cor}"/>'


def _largura_estimada(conteudo: str) -> float:
    return len(conteudo) * TAMANHO_TEXTO * 0.53
