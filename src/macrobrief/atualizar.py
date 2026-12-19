"""Atualiza o banco com os dados mais recentes: python -m macrobrief.atualizar"""

import sqlite3
from datetime import UTC, date, datetime, timedelta
from typing import Any

from macrobrief import coleta
from macrobrief.banco import (
    abrir_banco,
    ler_divulgacoes,
    salvar_divulgacoes,
    salvar_expectativas,
    salvar_observacoes,
)
from macrobrief.coleta import Divulgacao, ErroDeColeta, ErroDeFormato
from macrobrief.config import RAIZ, carregar_config
from macrobrief.formatos import BRASILIA

# O Focus chega com alguns dias de atraso, então os meses recentes são buscados de novo.
DIAS_PARA_REVER_FOCUS = 30
# O IPCA é mensal: até este prazo depois da última data guardada, não há outra divulgação.
DIAS_DE_VALIDADE_DO_CALENDARIO = 25
# A meta da Selic pode ficar mais de um ano parada; dois anos alcançam a última mudança.
DIAS_DE_SELIC = 730


def atualizar_ipca(conexao: sqlite3.Connection, config: dict[str, Any], agora: datetime) -> None:
    """Busca calendário, IPCA e Focus dos últimos meses e do próximo a ser divulgado."""
    calendario = _obter_calendario(conexao, config, agora)
    divulgados = [d for d in calendario if d.divulgado_em <= agora]
    divulgados = divulgados[-config["surpresa"]["historico_meses"] :]
    proximos = [d for d in calendario if d.divulgado_em > agora][:1]
    if not divulgados:
        raise ErroDeColeta("O calendário do IBGE não tem nenhuma divulgação passada")

    serie = config["series_sgs"]["ipca"]
    inicio, fim = divulgados[0].mes_referencia, divulgados[-1].mes_referencia
    salvar_observacoes(conexao, serie, coleta.coletar_serie_sgs(serie, inicio, fim), agora)

    base = config["focus"]["base_calculo"]
    for divulgacao in divulgados + proximos:
        if _precisa_do_focus(conexao, divulgacao, base, agora):
            # Do início do mês em diante basta: o IPCA sai no começo do mês seguinte.
            mes = divulgacao.mes_referencia
            pesquisas = coleta.coletar_focus_ipca(mes, base, desde=mes)
            salvar_expectativas(conexao, pesquisas, agora)


def _obter_calendario(
    conexao: sqlite3.Connection, config: dict[str, Any], agora: datetime
) -> list[Divulgacao]:
    """Busca o calendário no IBGE ou, se ele não responder, usa o que está guardado.

    O IBGE às vezes recusa os computadores do GitHub (HTTP 403). As datas raramente
    mudam, então isso não precisa parar o boletim. A cópia deixa de servir quando já
    poderia faltar nela uma divulgação. Uma mudança no formato da resposta continua sendo erro.
    """
    try:
        calendario = coleta.coletar_calendario_ipca(config["ibge"]["produto_ipca"])
    except ErroDeFormato:
        raise
    except ErroDeColeta as erro:
        calendario = ler_divulgacoes(conexao)
        validade = timedelta(days=DIAS_DE_VALIDADE_DO_CALENDARIO)
        if not calendario or agora > calendario[-1].divulgado_em + validade:
            raise
        motivo = " ".join(str(erro).split())[:120]
        print(f"::warning::IBGE indisponível; usando o calendário guardado. {motivo}")
    else:
        salvar_divulgacoes(conexao, calendario)
    return calendario


def atualizar_dolar_e_selic(
    conexao: sqlite3.Connection, config: dict[str, Any], agora: datetime
) -> None:
    """Busca as cotações e a meta da Selic até hoje, no horário de Brasília."""
    hoje = agora.astimezone(BRASILIA).date()
    # 252 dias úteis ocupam cerca de 365 dias corridos; a folga cobre os feriados.
    dias_de_dolar = int(config["dolar"]["percentil_dias"] * 1.6)
    for nome, dias in (("dolar", dias_de_dolar), ("selic", DIAS_DE_SELIC)):
        serie = config["series_sgs"][nome]
        dados = coleta.coletar_serie_sgs(serie, hoje - timedelta(days=dias), hoje)
        salvar_observacoes(conexao, serie, dados, agora)


def _precisa_do_focus(
    conexao: sqlite3.Connection, divulgacao: Divulgacao, base: int, agora: datetime
) -> bool:
    if divulgacao.divulgado_em > agora - timedelta(days=DIAS_PARA_REVER_FOCUS):
        return True
    return not _tem_expectativa(conexao, divulgacao.mes_referencia, base)


def _tem_expectativa(conexao: sqlite3.Connection, mes: date, base: int) -> bool:
    consulta = "SELECT 1 FROM expectativas_ipca WHERE mes_referencia = ? AND base_calculo = ?"
    return conexao.execute(consulta, (mes.isoformat(), base)).fetchone() is not None


def main() -> None:
    config, agora = carregar_config(), datetime.now(UTC)
    with abrir_banco(RAIZ / config["banco"]["caminho"]) as conexao:
        atualizar_ipca(conexao, config, agora)
        atualizar_dolar_e_selic(conexao, config, agora)
        for tabela in ("observacoes", "expectativas_ipca", "divulgacoes_ipca"):
            total = conexao.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
            print(f"{tabela}: {total} linhas")


if __name__ == "__main__":
    main()
