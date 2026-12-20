"""Monta a página e o e-mail do boletim: python -m macrobrief.boletim"""

import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup, escape

from macrobrief import formatos, grafico
from macrobrief.banco import abrir_banco
from macrobrief.config import RAIZ, carregar_config
from macrobrief.indicadores import Dolar, Indicadores, Surpresa, calcular_indicadores
from macrobrief.resumo import GEMINI, Resumo, buscar_resumo, descrever_movimento

PASTA_SITE = RAIZ / "site"
PREVIA_COMPLETO = RAIZ / "dados" / "previa_email.html"
PREVIA_CURTO = RAIZ / "dados" / "previa_email_curto.html"
AMBIENTE = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=True,
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


def montar_pagina(
    indicadores: Indicadores, texto: Resumo, config: dict[str, Any], agora: datetime
) -> str:
    """Gera o HTML da página a partir dos indicadores já calculados."""
    surpresas, conteudo = indicadores.surpresas, _conteudo(indicadores, texto, config)
    svgs = [
        grafico.gerar_svg(surpresas, conteudo["tolerancia"], conteudo["resumo"], formato)
        for formato in (grafico.CELULAR, grafico.COMPUTADOR)
    ]
    return AMBIENTE.get_template("pagina.html.j2").render(
        **conteudo,
        texto_com_destaques=destacar_valores(texto.texto, _valores_principais(indicadores)),
        surpresas=surpresas,
        svgs=svgs,
        agora=agora,
    )


def montar_email(
    indicadores: Indicadores, texto: Resumo, config: dict[str, Any], url_imagem: str | None
) -> str:
    """Gera o HTML do e-mail.

    Com a imagem do gráfico, é o completo, do dia do IPCA. Sem ela, é o curto, que
    abre com o dólar.
    """
    return AMBIENTE.get_template("email.html.j2").render(
        **_conteudo(indicadores, texto, config),
        titulo=escrever_manchete(indicadores.surpresas[-1])
        if url_imagem
        else escrever_manchete_do_dolar(indicadores.dolar),
        url_imagem=url_imagem,
        largura_imagem=grafico.EMAIL.largura,
        cores=grafico.CORES_DO_EMAIL,
    )


def _conteudo(indicadores: Indicadores, texto: Resumo, config: dict[str, Any]) -> dict[str, Any]:
    """O que a página e o e-mail têm em comum."""
    surpresas, dolar = indicadores.surpresas, indicadores.dolar
    if not surpresas:
        raise ValueError("Não há nenhum IPCA divulgado no banco. Rode macrobrief.atualizar antes.")
    return {
        "f": formatos,
        "manchete": escrever_manchete(surpresas[-1]),
        "frequencia": escrever_frequencia(surpresas),
        "resumo": escrever_resumo(surpresas),
        "texto": texto.texto,
        "texto_da_ia": texto.origem == GEMINI,
        "ultima": surpresas[-1],
        "proximo": indicadores.proximo,
        "dolar": dolar,
        "posicao_dolar": escrever_posicao_do_dolar(dolar) if dolar else "",
        "alerta_dolar": escrever_alerta_do_dolar(dolar, config) if dolar else "",
        "selic": indicadores.selic,
        "regras_dolar": config["dolar"],
        "tolerancia": config["surpresa"]["tolerancia_pp"],
        "endereco": config["site"]["endereco"],
        "repositorio": config["site"]["repositorio"],
    }


def _valores_principais(indicadores: Indicadores) -> list[str]:
    """IPCA, dólar e Selic, escritos como aparecem no resumo."""
    ipca, dolar, selic = indicadores.surpresas[-1].realizado, indicadores.dolar, indicadores.selic
    return [
        *([formatos.porcentagem(ipca)] if ipca is not None else []),
        *([formatos.reais(dolar.cotacao)] if dolar else []),
        *([formatos.porcentagem(selic.meta)] if selic else []),
    ]


def destacar_valores(texto: str, valores: list[str]) -> Markup:
    """Põe em negrito a primeira vez que cada valor aparece. O resto do texto não vira HTML."""
    html = str(escape(texto))
    for valor in dict.fromkeys(valores):
        # Sem isto, 3,75% seria encontrado dentro de 13,75%.
        inteiro = rf"(?<![\d,.]){re.escape(valor)}(?!\d)"
        html = re.sub(inteiro, f"<strong>{valor}</strong>", html, count=1)
    return Markup(html)


def escrever_manchete(s: Surpresa) -> str:
    mes = formatos.MESES[s.mes_referencia.month - 1]
    if s.classificacao is None:
        return f"O IPCA de {mes} ainda não pode ser comparado com o que o mercado esperava"
    comparacao = "em linha com o" if s.classificacao == "em linha" else f"{s.classificacao} do"
    return f"O IPCA de {mes} veio {comparacao} que o mercado esperava"


def escrever_manchete_do_dolar(dolar: Dolar | None) -> str:
    if dolar is None:
        return "Boletim do dia, sem cotação do dólar"
    cotacao = f"Dólar a {formatos.reais(dolar.cotacao)}"
    if dolar.variacao_dia is None:
        return cotacao
    return f"{cotacao}, com {descrever_movimento(dolar.variacao_dia)} no dia"


def nome_da_imagem(surpresas: list[Surpresa]) -> str:
    """O mês no nome evita que o programa de e-mail mostre uma imagem antiga guardada."""
    return f"surpresa-ipca-{surpresas[-1].mes_referencia:%Y-%m}.png"


def escrever_frequencia(surpresas: list[Surpresa]) -> str:
    """Diz se o resultado do último mês é raro ou comum. Vazio se não houver resultado."""
    classe = surpresas[-1].classificacao
    if classe is None:
        return ""
    com_dado = [s for s in surpresas if s.classificacao]
    vezes = sum(s.classificacao == classe for s in com_dado)
    total = len(com_dado)
    periodo = f"últimos {total} meses" if total == len(surpresas) else f"{total} meses com dado"
    resultado = classe if classe == "em linha" else f"{classe} do esperado"
    return f"O IPCA veio {resultado} em {vezes} dos {periodo}."


def escrever_resumo(surpresas: list[Surpresa]) -> str:
    """Frase que substitui o gráfico para quem não vê a imagem."""
    ultima = surpresas[-1]
    manchete = escrever_manchete(ultima)
    if ultima.classificacao is None:
        return f"{manchete}."
    return (
        f"{manchete}: {formatos.porcentagem(ultima.realizado)} contra"
        f" {formatos.porcentagem(ultima.esperado)}, surpresa de {formatos.pontos(ultima.surpresa)}"
        f" {escrever_frequencia(surpresas)}"
    )


def escrever_posicao_do_dolar(dolar: Dolar) -> str:
    """Diz se a cotação está alta ou baixa para o período. Vazio se faltar histórico."""
    if dolar.percentil is None:
        return ""
    if dolar.percentil == 100:
        return "É a maior cotação dos últimos 12 meses."
    if dolar.percentil == 0:
        return "É a menor cotação dos últimos 12 meses."
    # Só os extremos acima são 0% e 100%; o arredondamento não pode criar outros.
    percentil = min(99, max(1, round(dolar.percentil)))
    return f"A cotação é maior que {percentil}% das registradas nos últimos 12 meses."


def escrever_alerta_do_dolar(dolar: Dolar, config: dict[str, Any]) -> str:
    """Descreve um movimento fora do comum, sem dizer o motivo. Vazio em dias normais."""
    if not dolar.incomum:
        return ""
    return (
        f"A variação do dia foi incomum: passou de {formatos.porcentagem(dolar.limite_alerta)},"
        f" limite calculado com os {config['dolar']['alerta_janela_dias']} dias úteis anteriores."
    )


def main() -> None:
    config, agora = carregar_config(), datetime.now(UTC)
    with abrir_banco(RAIZ / config["banco"]["caminho"]) as conexao:
        indicadores = calcular_indicadores(conexao, config, agora)
        texto = buscar_resumo(conexao, indicadores, config)
    surpresas = indicadores.surpresas
    pagina = montar_pagina(indicadores, texto, config, agora)

    (PASTA_SITE / "fontes").mkdir(parents=True, exist_ok=True)
    for fonte in grafico.FONTES:
        shutil.copy(fonte, PASTA_SITE / "fontes")
    (PASTA_SITE / "index.html").write_text(pagina, encoding="utf-8", newline="\n")

    imagem = PASTA_SITE / nome_da_imagem(surpresas)
    tolerancia = config["surpresa"]["tolerancia_pp"]
    imagem.write_bytes(grafico.gerar_png(surpresas, tolerancia, escrever_resumo(surpresas)))
    for previa, url in ((PREVIA_COMPLETO, imagem.as_uri()), (PREVIA_CURTO, None)):
        email = montar_email(indicadores, texto, config, url_imagem=url)
        previa.write_text(email, encoding="utf-8", newline="\n")

    print(f"Página: {PASTA_SITE / 'index.html'}")
    print(f"Prévias do e-mail: {PREVIA_COMPLETO} e {PREVIA_CURTO}")


if __name__ == "__main__":
    main()
