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
    "fundo": "#faf6ed",
    "tinta": "#1c272d",
    "tinta-suave": "#605e59",
    "marca": "#a72e23",
    "linha": "#dad5c8",
    "faixa": "#e8e6de",
    "acima": "#b63624",
    "abaixo": "#245f86",
    "neutro": "#6d7379",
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
    # A página já traz o título e as fontes em volta. A imagem do e-mail leva tudo consigo.
    independente: bool = False


CELULAR = Formato("celular", largura=350, altura_colunas=230)
COMPUTADOR = Formato("computador", largura=780, altura_colunas=270)
EMAIL = Formato("email", largura=600, altura_colunas=240, independente=True)

TAMANHO_TEXTO = 13
MARGEM_ESQUERDA = 44
MARGEM_DIREITA = 6  # o marcador do último mês cabe inteiro, mesmo com muitos meses
LARGURA_MAXIMA_COLUNA = 28
FOLGA_ROTULO = 20  # espaço para o número em cima da maior coluna e embaixo da menor
ALTURA_MINIMA = 4  # uma surpresa zero ainda aparece, como um traço sobre a linha
LIMITE_MINIMO = 0.1  # em p.p.; com tudo perto de zero, o eixo não exagera as diferenças
ESPACO_ENTRE_MESES = 64  # distância mínima entre os nomes dos meses
RAIO_MARCADOR = 5


def gerar_svg(
    surpresas: list[Surpresa],
    tolerancia: float,
    resumo: str,
    formato: Formato,
    cores: dict[str, str] = CORES_DA_PAGINA,
) -> str:
    """Desenha uma coluna por mês e destaca o último, que é o assunto do boletim."""
    ultima, largura = surpresas[-1], formato.largura
    passo = (largura - MARGEM_ESQUERDA - MARGEM_DIREITA) / len(surpresas)
    largura_coluna = min(LARGURA_MAXIMA_COLUNA, passo * 0.64)
    partes: list[str] = []

    def centro(indice: int) -> float:
        return MARGEM_ESQUERDA + passo * (indice + 0.5)

    def texto(
        x: float,
        y: float,
        conteudo: str,
        cor: str = "tinta-suave",
        ancora: str = "start",
        peso: int = 400,
        *,
        negrito: str = "",
        tamanho: int = TAMANHO_TEXTO,
        contorno: bool = False,
    ) -> str:
        """Escreve um texto. O contorno separa o número da grade que passa atrás dele."""
        fim = f' <tspan font-weight="700">{escape(negrito)}</tspan>' if negrito else ""
        borda = f";stroke:{cores['fundo']};stroke-width:4;paint-order:stroke" if contorno else ""
        medida = f' font-size="{tamanho}"' if tamanho != TAMANHO_TEXTO else ""
        return (
            f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{ancora}" font-weight="{peso}"{medida}'
            f' style="fill:{cores[cor]}{borda}">{escape(conteudo)}{fim}</text>'
        )

    def linha(
        x1: float, y1: float, x2: float, y2: float, cor: str, espessura: float = 1, traco: str = ""
    ) -> str:
        tracejado = f";stroke-dasharray:{traco}" if traco else ""
        return (
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"'
            f' style="stroke:{cores[cor]};stroke-width:{espessura}{tracejado}"/>'
        )

    def retangulo(x: float, y: float, larg: float, alt: float, cor: str, raio: float = 0) -> str:
        return (
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{larg:.1f}" height="{alt:.1f}" rx="{raio}"'
            f' style="fill:{cores[cor]}"/>'
        )

    def no_ultimo_mes(y: float, conteudo: str) -> str:
        """Centraliza no último mês. Se não couber, encosta na borda direita."""
        x = centro(len(surpresas) - 1)
        if x + _largura_estimada(conteudo) / 2 + 4 > largura:  # o negrito é mais largo
            return texto(largura, y, conteudo, "tinta", "end", 700)
        return texto(x, y, conteudo, "tinta", "middle", 700)

    # Título, só na imagem do e-mail.
    y = 14.0
    if formato.independente:
        partes.append(texto(0, 22, "Surpresa do IPCA", "tinta", peso=700, tamanho=22))
        partes.append(texto(largura, 22, "MacroBrief", "marca", "end", 700, tamanho=16))
        partes.append(
            texto(0, 45, "IPCA realizado menos a mediana do Focus, em pontos percentuais")
        )
        periodo = formatos.periodo(surpresas[0].mes_referencia, ultima.mes_referencia)
        partes.append(texto(largura, 45, periodo, ancora="end"))
        y = 77.0

    # Legenda, com quantas vezes cada resultado apareceu.
    contagem = Counter(s.classificacao for s in surpresas)
    itens = [(classe, classe.capitalize()) for classe in COR_DA_CLASSE]
    if contagem[None]:
        itens.append((None, "Sem dado"))
    x = 0.0
    for classe, nome in itens:
        fim = x + 17 + _largura_estimada(f"{nome} {contagem[classe]}")
        if fim > largura:
            x, y, fim = 0.0, y + 22, fim - x
        if classe is None:
            partes.append(_sem_dado(x + 5, y - 4.5, cores["tinta-suave"]))
        else:
            partes.append(retangulo(x, y - 10, 11, 11, COR_DA_CLASSE[classe], raio=2))
        partes.append(texto(x + 17, y, nome, "tinta", negrito=str(contagem[classe])))
        x = fim + 16

    faixa = f"Faixa em linha: ±{formatos.numero(tolerancia)} p.p."
    if x + _largura_estimada(faixa) <= largura:
        partes.append(texto(largura, y, faixa, ancora="end"))
    else:
        y += 22
        partes.append(texto(0, y, faixa))

    # Escala linear, com folga nas pontas para os números dos extremos.
    valores = [s.surpresa for s in surpresas if s.surpresa is not None]
    maior = max([*valores, tolerancia, LIMITE_MINIMO])
    menor = min([*valores, -tolerancia, -LIMITE_MINIMO])
    y_destaque = y + 36
    topo = y_destaque + 8
    base = topo + formato.altura_colunas
    escala = (formato.altura_colunas - 2 * FOLGA_ROTULO) / (maior - menor)
    zero = topo + FOLGA_ROTULO + maior * escala

    def altura_de(valor: float) -> float:
        return zero - valor * escala

    # Faixa "em linha", grade e linha do zero, que é a expectativa do Focus.
    largura_grade, alto_da_faixa = largura - MARGEM_ESQUERDA, 2 * tolerancia * escala
    partes.append(
        retangulo(MARGEM_ESQUERDA, altura_de(tolerancia), largura_grade, alto_da_faixa, "faixa")
    )
    folga = FOLGA_ROTULO / escala
    for marca in _marcas_do_eixo(menor - folga, maior + folga):
        y = altura_de(marca)
        rotulo = formatos.numero(marca, sinal=True, casas=1)
        partes.append(linha(MARGEM_ESQUERDA, y, largura, y, "linha"))
        partes.append(texto(MARGEM_ESQUERDA - 9, y + 4.5, rotulo, ancora="end"))
    partes.append(linha(MARGEM_ESQUERDA, zero, largura, zero, "tinta-suave", 1.5))
    partes.append(texto(MARGEM_ESQUERDA - 9, zero + 4.5, "0", "tinta", "end", 700))

    # Uma coluna por mês.
    for i, s in enumerate(surpresas):
        if s.surpresa is None:
            desenho = _sem_dado(centro(i), zero, cores["tinta-suave"])
        else:
            cor = cores[COR_DA_CLASSE[s.classificacao]]
            desenho = _coluna(centro(i), zero, altura_de(s.surpresa), largura_coluna, cor)
        partes.append(
            f'<g class="mes"><title>{escape(_descrever_mes(s))}</title>'
            f'<rect x="{centro(i) - passo / 2:.1f}" y="{topo:.1f}" width="{passo:.1f}"'
            f' height="{formato.altura_colunas}" fill="none" pointer-events="all"/>{desenho}</g>'
        )

    # Destaque do último mês: resultado, linha-guia até a coluna e marcador no valor.
    x_ultimo = centro(len(surpresas) - 1)
    resultado = f"{formatos.mes_curto(ultima.mes_referencia)} · {formatos.pontos(ultima.surpresa)}"
    partes.append(no_ultimo_mes(y_destaque, resultado))
    fim_da_guia = altura_de(max(ultima.surpresa or 0, 0)) - RAIO_MARCADOR - 1
    partes.append(linha(x_ultimo, y_destaque + 7, x_ultimo, fim_da_guia, "tinta-suave", 1.2, "4 3"))
    if ultima.surpresa is not None:
        partes.append(
            f'<circle cx="{x_ultimo:.1f}" cy="{altura_de(ultima.surpresa):.1f}"'
            f' r="{RAIO_MARCADOR}"'
            f' style="fill:{cores["fundo"]};stroke:{cores["tinta"]};stroke-width:2"/>'
        )

    # Os extremos dão a medida do que é raro. O último mês já tem destaque próprio.
    for extremo, deslocamento in ((maior, -7), (menor, 17)):
        for i, s in enumerate(surpresas[:-1]):
            if s.surpresa == extremo and s.classificacao != "em linha":
                rotulo = formatos.numero(extremo, sinal=True)
                # O número não encosta na linha-guia nem no eixo.
                meio = _largura_estimada(rotulo) / 2
                x = max(MARGEM_ESQUERDA + meio, min(centro(i), x_ultimo - RAIO_MARCADOR - meio))
                y, cor = altura_de(extremo) + deslocamento, COR_DA_CLASSE[s.classificacao]
                partes.append(texto(x, y, rotulo, cor, "middle", 700, contorno=True))
                break

    # Meses, contados a partir do primeiro. O último sempre aparece.
    y = base + 18
    nome_ultimo = formatos.mes_curto(ultima.mes_referencia)
    meio = _largura_estimada(nome_ultimo) / 2
    inicio_do_ultimo = min(x_ultimo, largura - meio) - meio
    for i in range(0, len(surpresas) - 1, _meses_entre_rotulos(passo)):
        if centro(i) + meio + 6 <= inicio_do_ultimo:
            rotulo = formatos.mes_curto(surpresas[i].mes_referencia)
            partes.append(texto(centro(i), y, rotulo, ancora="middle"))
    partes.append(no_ultimo_mes(y, nome_ultimo))

    # Conclusão e fontes, só na imagem do e-mail.
    if formato.independente:
        y += 20
        partes.append(linha(0, y, largura, y, "linha"))
        mes = formatos.mes_por_extenso(ultima.mes_referencia).capitalize()
        partes.append(texto(0, y + 24, f"{mes}:", "tinta", negrito=_conclusao(ultima)))
        y += 45
        partes.append(texto(0, y, "Fontes: Banco Central do Brasil e IBGE"))

    altura = y + 8
    titulo, descricao = f"titulo-{formato.nome}", f"descricao-{formato.nome}"
    quantos = f"nos últimos {len(surpresas)} meses" if len(surpresas) > 1 else "no último mês"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" class="grafico grafico-{formato.nome}"'
        f' viewBox="0 0 {largura} {altura:.0f}" width="{largura}"'
        f' height="{altura:.0f}" role="img" aria-labelledby="{titulo} {descricao}"'
        f' font-family="Schibsted Grotesk, Segoe UI, sans-serif" font-size="{TAMANHO_TEXTO}">'
        f'<title id="{titulo}">Surpresa do IPCA {quantos}</title>'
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


def _conclusao(s: Surpresa) -> str:
    if s.surpresa is None:
        return "sem comparação com o esperado"
    comparacao = "em linha com o" if s.classificacao == "em linha" else f"{s.classificacao} do"
    return f"{comparacao} esperado ({formatos.pontos(s.surpresa)})"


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


def _meses_entre_rotulos(passo: float) -> int:
    """Menor intervalo em que os nomes dos meses não se encostam."""
    anos = math.ceil(ESPACO_ENTRE_MESES / (12 * passo))
    return next((n for n in (1, 2, 3, 6) if n * passo >= ESPACO_ENTRE_MESES), 12 * anos)


def _coluna(x: float, zero: float, ponta: float, largura: float, cor: str) -> str:
    """Coluna do zero até o valor, arredondada só na ponta."""
    esquerda, direita = x - largura / 2, x + largura / 2
    altura = abs(zero - ponta)
    if altura < ALTURA_MINIMA:
        return (
            f'<rect x="{esquerda:.1f}" y="{zero - ALTURA_MINIMA / 2:.1f}" width="{largura:.1f}"'
            f' height="{ALTURA_MINIMA}" style="fill:{cor}"/>'
        )
    raio = min(2.5, altura / 2, largura / 2)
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


def _largura_estimada(conteudo: str) -> float:
    """Largura aproximada, com folga. Letras e sinais finos ocupam cerca de metade."""
    return sum(0.32 if c in "fijl.,:·/ " else 0.58 for c in conteudo) * TAMANHO_TEXTO
