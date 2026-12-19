"""Gravação dos dados coletados no SQLite.

Regravar um valor igual não altera o arquivo. A automação depende disso para só
salvar o banco quando há dado novo.
"""

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from macrobrief.coleta import Divulgacao, Expectativa, Observacao
from macrobrief.config import RAIZ

CAMINHO_SCHEMA = RAIZ / "sql" / "schema.sql"


@contextmanager
def abrir_banco(caminho: Path | str) -> Iterator[sqlite3.Connection]:
    """Abre o banco, cria as tabelas que faltarem e fecha ao terminar."""
    if caminho != ":memory:":
        Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(caminho)
    conexao.row_factory = sqlite3.Row
    try:
        conexao.executescript(CAMINHO_SCHEMA.read_text(encoding="utf-8"))
        yield conexao
    finally:
        conexao.close()


def salvar_observacoes(
    conexao: sqlite3.Connection, serie: int, dados: Iterable[Observacao], agora: datetime
) -> None:
    """Grava uma série. Se um valor for revisado, atualiza e mantém a primeira coleta."""
    with conexao:
        conexao.executemany(
            """
            INSERT INTO observacoes (serie, data, valor, primeira_coleta)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (serie, data) DO UPDATE SET valor = excluded.valor
            WHERE valor IS NOT excluded.valor
            """,
            [(serie, d.data.isoformat(), d.valor, _horario(agora)) for d in dados],
        )


def salvar_expectativas(
    conexao: sqlite3.Connection, dados: Iterable[Expectativa], agora: datetime
) -> None:
    """Grava as pesquisas do Focus, sem duplicar as que já existem."""
    with conexao:
        conexao.executemany(
            """
            INSERT INTO expectativas_ipca (
                mes_referencia, data_pesquisa, base_calculo, mediana,
                desvio_padrao, minimo, maximo, respondentes, primeira_coleta
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (mes_referencia, base_calculo, data_pesquisa) DO UPDATE SET
                mediana = excluded.mediana,
                desvio_padrao = excluded.desvio_padrao,
                minimo = excluded.minimo,
                maximo = excluded.maximo,
                respondentes = excluded.respondentes
            WHERE (mediana, desvio_padrao, minimo, maximo, respondentes) IS NOT (
                excluded.mediana, excluded.desvio_padrao, excluded.minimo,
                excluded.maximo, excluded.respondentes
            )
            """,
            [
                (
                    d.mes_referencia.isoformat(),
                    d.data_pesquisa.isoformat(),
                    d.base_calculo,
                    d.mediana,
                    d.desvio_padrao,
                    d.minimo,
                    d.maximo,
                    d.respondentes,
                    _horario(agora),
                )
                for d in dados
            ],
        )


def salvar_divulgacoes(conexao: sqlite3.Connection, dados: Iterable[Divulgacao]) -> None:
    """Grava o calendário. Se o IBGE remarcar uma data, vale a mais recente."""
    with conexao:
        conexao.executemany(
            """
            INSERT INTO divulgacoes_ipca (mes_referencia, divulgado_em)
            VALUES (?, ?)
            ON CONFLICT (mes_referencia) DO UPDATE SET divulgado_em = excluded.divulgado_em
            WHERE divulgado_em IS NOT excluded.divulgado_em
            """,
            [(d.mes_referencia.isoformat(), _horario(d.divulgado_em)) for d in dados],
        )


def ler_divulgacoes(conexao: sqlite3.Connection) -> list[Divulgacao]:
    """Lê o calendário guardado, em ordem de divulgação."""
    linhas = conexao.execute("SELECT * FROM divulgacoes_ipca ORDER BY divulgado_em")
    return [
        Divulgacao(
            mes_referencia=date.fromisoformat(linha["mes_referencia"]),
            divulgado_em=datetime.fromisoformat(linha["divulgado_em"]),
        )
        for linha in linhas
    ]


def _horario(momento: datetime) -> str:
    if momento.tzinfo is None:
        raise ValueError("O horário precisa ter fuso definido")
    return momento.isoformat(timespec="seconds")
