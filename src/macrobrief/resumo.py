"""Fatos, conferência e texto padrão do resumo do boletim.

A IA não escreve números nem diz se algo subiu ou caiu. Ela usa marcadores, como
{dolar_dia}, e o código troca cada um por um trecho já calculado. Um texto que
não siga essa regra é recusado.
"""

import hashlib
import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from macrobrief import formatos
from macrobrief.indicadores import Indicadores

GEMINI, PADRAO = "gemini", "padrao"

# O que precisa aparecer em cada frase, e só nela.
OBRIGATORIOS = {
    "inflacao": ("ipca", "resultado"),
    "dolar": ("dolar", "dolar_dia"),
    "juros": ("selic", "proximo_ipca"),
}
OPCIONAIS = {
    "inflacao": ("esperado",),
    "dolar": ("dolar_semana", "dolar_mes", "dolar_incomum"),
    "juros": ("proximo_esperado",),
}
TAMANHO_MAXIMO = 260  # caracteres por frase, já com os valores

# Fora dos marcadores, estas palavras afirmariam algo que o código não calculou.
# A lista ignora acentos e maiúsculas. Ela reduz o risco, mas não cobre todo caso.
PROIBIDAS = {
    "número": r"\d|%|\b(dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|metade|dobro|triplo)\b",
    "direção": (
        r"\b(acima|abaixo|em linha|altas?|baixas?|quedas?|maior(es)?|menor(es)?|mais|menos"
        r"|sub(iu|ir|ida|idas|indo|iram|a)|ca(iu|ir|iram|indo|i|em)|aument\w+|redu[cz]\w+"
        r"|recu\w+|avanc\w+|super(ou|ar|ando)|surpre\w+|(des)?valoriz\w+|(des)?aceler\w+"
        r"|dispar\w+|despenc\w+|fortes?|frac[oa]s?|estavel|estabil\w+|elev\w+|diminu\w+"
        r"|cresc\w+|ganh\w+|perd\w+)\b"
    ),
    # "Não ficou {resultado}" inverteria o sentido do marcador.
    "negação": r"\b(nao|nem|nunca|jamais|sem|contrario|exceto|quase)\b",
    "causa": (
        r"\b(porque|por causa|por conta|devido|gracas|em razao|reflet\w+|reflex\w+|influenc\w+"
        r"|impact\w+|pression\w+|impulsion\w+|puxad\w+|motiv\w+|consequen\w+|provoc\w+"
        r"|result(ou|ando|ado) (em|de))\b"
    ),
    "previsão ou recomendação": (
        r"\b(compr(e|ar|a)|vend(a|er)|invest\w+|invist\w+|recomend\w+|oportunidades?|aproveit\w+"
        r"|dev(e|em|era|erao|eria|eriam)|tend(e|em|encia)|prova\w+|vai|vao|bom|boa|ruim|otim\w+"
        r"|pessim\w+)\b"
    ),
}


class TextoRecusado(ValueError):
    """O texto da IA não passou na conferência."""


@dataclass(frozen=True)
class Resumo:
    """Texto do boletim e quem o escreveu: GEMINI ou PADRAO."""

    texto: str
    origem: str


def montar_fatos(indicadores: Indicadores, config: dict[str, Any]) -> dict[str, str] | None:
    """Trechos que podem entrar no texto, por marcador. None se faltar algum dado.

    Só o próximo IPCA pode faltar: o IBGE leva um tempo para publicar as datas do ano.

    Cada trecho diz o que o número é. Assim, trocar a ordem dos marcadores não
    transforma a projeção em resultado, por exemplo.
    """
    s, proximo = indicadores.surpresas[-1], indicadores.proximo
    dolar, selic = indicadores.dolar, indicadores.selic
    if s.classificacao is None or selic is None:
        return None
    if dolar is None or None in (dolar.variacao_dia, dolar.variacao_semana, dolar.variacao_mes):
        return None

    mes = formatos.MESES[s.mes_referencia.month - 1]
    semana, mes_util = config["dolar"]["semana_dias"], config["dolar"]["mes_dias"]
    fatos = {
        "ipca": f"IPCA de {formatos.porcentagem(s.realizado)} em {mes}",
        "resultado": _resultado(s.classificacao),
        "esperado": f"projeção de {formatos.porcentagem(s.esperado)} para {mes}",
        "dolar": f"dólar a {formatos.reais(dolar.cotacao)}",
        "dolar_dia": f"{descrever_movimento(dolar.variacao_dia)} no dia",
        "dolar_semana": f"{descrever_movimento(dolar.variacao_semana)} em {semana} dias úteis",
        "dolar_mes": f"{descrever_movimento(dolar.variacao_mes)} em {mes_util} dias úteis",
        "selic": f"Selic em {formatos.porcentagem(selic.meta)} ao ano",
    }
    if proximo:
        seguinte = formatos.MESES[proximo.mes_referencia.month - 1]
        sai_em = formatos.dia_em_brasilia(proximo.divulgado_em)
        fatos["proximo_ipca"] = f"IPCA de {seguinte}, com divulgação em {sai_em}"
        if proximo.esperado is not None:
            esperado = formatos.porcentagem(proximo.esperado)
            fatos["proximo_esperado"] = f"projeção de {esperado} para {seguinte}"
    if dolar.incomum:
        fatos["dolar_incomum"] = "variação fora do comum para um dia"
    return fatos


def _resultado(classificacao: str) -> str:
    inicio = "em linha com o" if classificacao == "em linha" else f"{classificacao} do"
    return f"{inicio} esperado pelo mercado"


def descrever_movimento(variacao: float) -> str:
    """Alta, queda ou estabilidade, já com o arredondamento que o leitor vê."""
    valor = formatos.numero(variacao)
    if valor == "0,00":
        return "estabilidade"
    return f"{'queda' if variacao < 0 else 'alta'} de {valor.lstrip('−')}%"


def conferir(frases: dict[str, str], fatos: dict[str, str]) -> str:
    """Valida as frases da IA e devolve o texto com os valores. Se algo falhar, recusa."""
    return " ".join(_conferir_frase(nome, frases[nome], fatos) for nome in OBRIGATORIOS)


def _conferir_frase(nome: str, frase: str, fatos: dict[str, str]) -> str:
    frase = " ".join(frase.split())
    usados = re.findall(r"\{(\w+)\}", frase)
    obrigatorios = [m for m in OBRIGATORIOS[nome] if m in fatos]
    permitidos = {*obrigatorios, *(m for m in OPCIONAIS[nome] if m in fatos)}

    if faltando := [m for m in obrigatorios if m not in usados]:
        raise TextoRecusado(f"{nome}: faltou usar {', '.join(faltando)}")
    if estranhos := sorted(set(usados) - permitidos):
        raise TextoRecusado(f"{nome}: marcador não permitido: {', '.join(estranhos)}")
    if len(usados) != len(set(usados)):
        raise TextoRecusado(f"{nome}: marcador repetido")

    livre = re.sub(r"\{\w+\}", " ¤ ", frase)
    if re.search(r"[{}<>\[\]*_#`]|https?:|www\.", livre):
        raise TextoRecusado(f"{nome}: símbolo não permitido")
    if not frase.endswith("."):
        raise TextoRecusado(f"{nome}: a frase precisa terminar com ponto")
    simples = _sem_acentos(livre)
    for tipo, padrao in PROIBIDAS.items():
        if achado := re.search(padrao, simples):
            raise TextoRecusado(f"{nome}: {tipo} fora dos marcadores: “{achado[0]}”")

    texto = re.sub(r"\{(\w+)\}", lambda m: fatos[m[1]], frase)
    if len(texto) > TAMANHO_MAXIMO:
        raise TextoRecusado(f"{nome}: frase longa demais ({len(texto)} caracteres)")
    return texto[0].upper() + texto[1:]


def _sem_acentos(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def escrever_padrao(indicadores: Indicadores) -> str:
    """Resumo sem IA. Deixa de fora o que não tiver dado."""
    s, proximo = indicadores.surpresas[-1], indicadores.proximo
    dolar, selic = indicadores.dolar, indicadores.selic
    mes = formatos.MESES[s.mes_referencia.month - 1]
    if s.classificacao:
        frases = [
            f"O IPCA de {mes} foi de {formatos.porcentagem(s.realizado)},"
            f" {_resultado(s.classificacao)} ({formatos.porcentagem(s.esperado)})."
        ]
    else:
        frases = [f"O IPCA de {mes} ainda não pode ser comparado com o esperado pelo mercado."]
    if dolar:
        variacao = dolar.variacao_dia
        movimento = "" if variacao is None else f", com {descrever_movimento(variacao)} no dia"
        cotacao = formatos.reais(dolar.cotacao)
        frases.append(f"Em {formatos.dia(dolar.data)}, o dólar ficou em {cotacao}{movimento}.")
    if selic:
        frases.append(f"A Selic está em {formatos.porcentagem(selic.meta)} ao ano.")
    if proximo:
        mes_seguinte = formatos.MESES[proximo.mes_referencia.month - 1]
        sai_em = formatos.dia_em_brasilia(proximo.divulgado_em)
        frases.append(f"O próximo IPCA, de {mes_seguinte}, sai em {sai_em}.")
    return " ".join(frases)


def identificar(fatos: dict[str, str]) -> str:
    """Código que só muda quando os fatos mudam. Evita pedir o mesmo texto duas vezes."""
    return hashlib.sha256(json.dumps(fatos, sort_keys=True).encode()).hexdigest()


def buscar_resumo(
    conexao: sqlite3.Connection, indicadores: Indicadores, config: dict[str, Any]
) -> Resumo:
    """Texto da IA para os dados atuais ou, se não houver, o texto padrão."""
    fatos = montar_fatos(indicadores, config)
    if fatos:
        linha = conexao.execute(
            "SELECT texto FROM resumos WHERE fatos = ? AND origem = ?",
            (identificar(fatos), GEMINI),
        ).fetchone()
        if linha:
            return Resumo(linha["texto"], GEMINI)
    return Resumo(escrever_padrao(indicadores), PADRAO)


def salvar_resumo(
    conexao: sqlite3.Connection,
    fatos: dict[str, str],
    resumo: Resumo,
    modelo: str,
    motivo: str | None,
    agora: datetime,
) -> None:
    """Registra o texto usado. Uma falha nunca substitui um texto da IA já aprovado."""
    with conexao:
        conexao.execute(
            """
            INSERT INTO resumos (fatos, origem, texto, modelo, motivo, criado_em)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (fatos) DO UPDATE SET
                origem = excluded.origem,
                texto = excluded.texto,
                modelo = excluded.modelo,
                motivo = excluded.motivo,
                criado_em = excluded.criado_em
            WHERE origem = 'padrao'
                AND (origem, modelo, motivo)
                    IS NOT (excluded.origem, excluded.modelo, excluded.motivo)
            """,
            (
                identificar(fatos),
                resumo.origem,
                resumo.texto,
                modelo,
                motivo,
                agora.isoformat(timespec="seconds"),
            ),
        )
