"""Cálculo dos indicadores: python -m macrobrief.indicadores mostra as surpresas."""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from macrobrief.banco import abrir_banco
from macrobrief.config import RAIZ, carregar_config

CONSULTA_SURPRESA = RAIZ / "sql" / "surpresa_ipca.sql"
CONSULTA_PROXIMO = RAIZ / "sql" / "proximo_ipca.sql"


@dataclass(frozen=True)
class Surpresa:
    """IPCA de um mês comparado com o Focus. Dado ausente fica como None."""

    mes_referencia: date
    divulgado_em: datetime
    realizado: float | None
    data_pesquisa: date | None
    esperado: float | None
    surpresa: float | None  # em pontos percentuais
    surpresa_padronizada: float | None  # em desvios-padrão do Focus
    classificacao: str | None


@dataclass(frozen=True)
class ProximoIpca:
    """Próxima divulgação do IPCA e o que o mercado espera até agora."""

    mes_referencia: date
    divulgado_em: datetime
    data_pesquisa: date | None
    esperado: float | None


def classificar(surpresa: float, tolerancia: float) -> str:
    """Diz se o IPCA veio "acima", "abaixo" ou "em linha" com o esperado."""
    if abs(surpresa) <= tolerancia:
        return "em linha"
    return "acima" if surpresa > 0 else "abaixo"


def calcular_surpresas(
    conexao: sqlite3.Connection, config: dict[str, Any], agora: datetime
) -> list[Surpresa]:
    """Calcula a surpresa dos últimos meses divulgados, do mais antigo ao mais novo."""
    parametros = {
        "serie_ipca": config["series_sgs"]["ipca"],
        "base_calculo": config["focus"]["base_calculo"],
        "agora": agora.astimezone(UTC).isoformat(timespec="seconds"),
        "meses": config["surpresa"]["historico_meses"],
    }
    linhas = conexao.execute(CONSULTA_SURPRESA.read_text(encoding="utf-8"), parametros)
    return [_montar(linha, config["surpresa"]["tolerancia_pp"]) for linha in linhas]


def buscar_proximo_ipca(
    conexao: sqlite3.Connection, config: dict[str, Any], agora: datetime
) -> ProximoIpca | None:
    """Busca a próxima divulgação. Devolve None se o calendário não tiver data futura."""
    parametros = {
        "base_calculo": config["focus"]["base_calculo"],
        "agora": agora.astimezone(UTC).isoformat(timespec="seconds"),
    }
    consulta = CONSULTA_PROXIMO.read_text(encoding="utf-8")
    linha = conexao.execute(consulta, parametros).fetchone()
    if linha is None:
        return None
    pesquisa = linha["data_pesquisa"]
    return ProximoIpca(
        mes_referencia=date.fromisoformat(linha["mes_referencia"]),
        divulgado_em=datetime.fromisoformat(linha["divulgado_em"]),
        data_pesquisa=date.fromisoformat(pesquisa) if pesquisa else None,
        esperado=linha["esperado"],
    )


def _montar(linha: sqlite3.Row, tolerancia: float) -> Surpresa:
    surpresa, desvio = linha["surpresa"], linha["desvio_padrao"]
    pesquisa = linha["data_pesquisa"]
    return Surpresa(
        mes_referencia=date.fromisoformat(linha["mes_referencia"]),
        divulgado_em=datetime.fromisoformat(linha["divulgado_em"]),
        realizado=linha["realizado"],
        data_pesquisa=date.fromisoformat(pesquisa) if pesquisa else None,
        esperado=linha["esperado"],
        surpresa=surpresa,
        surpresa_padronizada=surpresa / desvio if surpresa is not None and desvio else None,
        classificacao=classificar(surpresa, tolerancia) if surpresa is not None else None,
    )


def main() -> None:
    config = carregar_config()
    with abrir_banco(RAIZ / config["banco"]["caminho"]) as conexao:
        surpresas = calcular_surpresas(conexao, config, datetime.now(UTC))

    def numero(valor: float | None, formato: str) -> str:
        return "indisp." if valor is None else format(valor, formato).replace(".", ",")

    print(f"{'Mês':8} {'IPCA':>7} {'Focus':>7} {'Surpresa':>9} {'Desvios':>8}  Resultado")
    for s in surpresas:
        print(
            f"{s.mes_referencia:%m/%Y}  {numero(s.realizado, '.2f'):>7}"
            f" {numero(s.esperado, '.2f'):>7} {numero(s.surpresa, '+.2f'):>9}"
            f" {numero(s.surpresa_padronizada, '+.1f'):>8}  {s.classificacao or 'indisponível'}"
        )


if __name__ == "__main__":
    main()
