"""Cálculo dos indicadores: python -m macrobrief.indicadores mostra todos eles."""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

import pandas as pd

from macrobrief import formatos
from macrobrief.banco import abrir_banco
from macrobrief.config import RAIZ, carregar_config

CONSULTA_SURPRESA = RAIZ / "sql" / "surpresa_ipca.sql"
CONSULTA_PROXIMO = RAIZ / "sql" / "proximo_ipca.sql"
CONSULTA_SELIC = RAIZ / "sql" / "selic.sql"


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


@dataclass(frozen=True)
class Dolar:
    """Última cotação e sua comparação com o histórico, em %. Sem histórico suficiente, None."""

    data: date
    cotacao: float
    variacao_dia: float | None
    variacao_semana: float | None
    variacao_mes: float | None
    media_movel: float | None
    percentil: float | None  # quantos % das outras cotações do período são menores
    limite_alerta: float | None  # a partir daqui, a variação do dia é incomum

    @property
    def incomum(self) -> bool:
        if self.variacao_dia is None or self.limite_alerta is None:
            return False
        return abs(self.variacao_dia) > self.limite_alerta


@dataclass(frozen=True)
class Selic:
    """Meta da Selic em vigor, em % ao ano."""

    meta: float
    vigente_desde: date | None
    anterior: float | None


@dataclass(frozen=True)
class Indicadores:
    """Tudo o que o boletim mostra."""

    surpresas: list[Surpresa]
    proximo: ProximoIpca | None
    dolar: Dolar | None
    selic: Selic | None


def calcular_indicadores(
    conexao: sqlite3.Connection, config: dict[str, Any], agora: datetime
) -> Indicadores:
    return Indicadores(
        surpresas=calcular_surpresas(conexao, config, agora),
        proximo=buscar_proximo_ipca(conexao, config, agora),
        dolar=calcular_dolar(conexao, config, agora),
        selic=buscar_selic(conexao, config, agora),
    )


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


def calcular_dolar(
    conexao: sqlite3.Connection, config: dict[str, Any], agora: datetime
) -> Dolar | None:
    """Compara a última cotação com as anteriores. Devolve None se não houver cotação."""
    linhas = conexao.execute(
        "SELECT data, valor FROM observacoes WHERE serie = ? AND data <= ? ORDER BY data",
        (config["series_sgs"]["dolar"], _hoje(agora)),
    ).fetchall()
    if not linhas:
        return None
    regras = config["dolar"]
    cotacoes = pd.Series([linha["valor"] for linha in linhas])
    atual = cotacoes.iloc[-1]

    def variacao(dias: int) -> float | None:
        if len(cotacoes) <= dias:
            return None
        return float((atual / cotacoes.iloc[-1 - dias] - 1) * 100)

    def ultimas(dias: int) -> pd.Series | None:
        return cotacoes.tail(dias) if len(cotacoes) >= dias else None

    media = ultimas(regras["media_movel_dias"])
    periodo = ultimas(regras["percentil_dias"])
    # O próprio dia fica de fora: um salto grande aumentaria o limite e se esconderia.
    janela = regras["alerta_janela_dias"]
    anteriores = (cotacoes.pct_change() * 100).dropna().iloc[:-1].tail(janela)
    limite = regras["alerta_desvios"] * anteriores.std() if len(anteriores) == janela else None

    return Dolar(
        data=date.fromisoformat(linhas[-1]["data"]),
        cotacao=float(atual),
        variacao_dia=variacao(1),
        variacao_semana=variacao(regras["semana_dias"]),
        variacao_mes=variacao(regras["mes_dias"]),
        media_movel=None if media is None else float(media.mean()),
        percentil=None
        if periodo is None
        else float((periodo < atual).sum() / (len(periodo) - 1) * 100),
        limite_alerta=None if limite is None else float(limite),
    )


def buscar_selic(
    conexao: sqlite3.Connection, config: dict[str, Any], agora: datetime
) -> Selic | None:
    """Busca a meta em vigor. Devolve None se não houver dado."""
    parametros = {"serie_selic": config["series_sgs"]["selic"], "hoje": _hoje(agora)}
    linha = conexao.execute(CONSULTA_SELIC.read_text(encoding="utf-8"), parametros).fetchone()
    if linha is None:
        return None
    desde = linha["vigente_desde"]
    return Selic(
        meta=linha["meta"],
        vigente_desde=date.fromisoformat(desde) if desde else None,
        anterior=linha["anterior"],
    )


def _hoje(agora: datetime) -> str:
    return agora.astimezone(formatos.BRASILIA).date().isoformat()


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
        indicadores = calcular_indicadores(conexao, config, datetime.now(UTC))

    def numero(valor: float | None, formato: str) -> str:
        return "indisp." if valor is None else format(valor, formato).replace(".", ",")

    print(f"{'Mês':8} {'IPCA':>7} {'Focus':>7} {'Surpresa':>9} {'Desvios':>8}  Resultado")
    for s in indicadores.surpresas:
        print(
            f"{s.mes_referencia:%m/%Y}  {numero(s.realizado, '.2f'):>7}"
            f" {numero(s.esperado, '.2f'):>7} {numero(s.surpresa, '+.2f'):>9}"
            f" {numero(s.surpresa_padronizada, '+.1f'):>8}  {s.classificacao or 'indisponível'}"
        )

    if dolar := indicadores.dolar:
        print(f"\nDólar em {formatos.dia(dolar.data)}: {formatos.reais(dolar.cotacao)}")
        print(f"  no dia        {formatos.variacao(dolar.variacao_dia)}")
        print(f"  na semana     {formatos.variacao(dolar.variacao_semana)}")
        print(f"  no mês        {formatos.variacao(dolar.variacao_mes)}")
        print(f"  média móvel   {formatos.reais(dolar.media_movel)}")
        print(f"  percentil     {formatos.numero(dolar.percentil, casas=0)}")
        print(f"  alerta        {'sim' if dolar.incomum else 'não'}", end="")
        print(f" (limite: ±{formatos.porcentagem(dolar.limite_alerta)})")
    if selic := indicadores.selic:
        desde = formatos.dia(selic.vigente_desde)
        print(f"\nSelic: {formatos.porcentagem(selic.meta)} ao ano, desde {desde}")


if __name__ == "__main__":
    main()
