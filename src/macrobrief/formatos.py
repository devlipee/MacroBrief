"""Números e datas no formato brasileiro."""

from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

# O Brasil não tem horário de verão desde 2019.
BRASILIA = timezone(timedelta(hours=-3))
INDISPONIVEL = "indisponível"
MESES = (
    "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro"
).split()


def numero(valor: float | None, *, sinal: bool = False, casas: int = 2) -> str:
    """Formata com vírgula. Com `sinal`, mostra + ou − (zero fica sem sinal)."""
    if valor is None:
        return INDISPONIVEL
    arredondado = Decimal(str(valor)).quantize(Decimal(1).scaleb(-casas), ROUND_HALF_UP)
    prefixo = "−" if arredondado < 0 else "+" if sinal and arredondado > 0 else ""
    return prefixo + str(abs(arredondado)).replace(".", ",")


def porcentagem(valor: float | None) -> str:
    return INDISPONIVEL if valor is None else f"{numero(valor)}%"


def variacao(valor: float | None) -> str:
    """Porcentagem com sinal: +1,20% ou −0,30%."""
    return INDISPONIVEL if valor is None else f"{numero(valor, sinal=True)}%"


def reais(valor: float | None) -> str:
    return INDISPONIVEL if valor is None else f"R$ {numero(valor)}"


def pontos(valor: float | None) -> str:
    """Diferença em pontos percentuais."""
    return INDISPONIVEL if valor is None else f"{numero(valor, sinal=True)} p.p."


def mes_por_extenso(mes: date) -> str:
    return f"{MESES[mes.month - 1]} de {mes.year}"


def mes_curto(mes: date) -> str:
    return f"{MESES[mes.month - 1][:3]}/{mes:%y}"


def periodo(inicio: date, fim: date) -> str:
    """Intervalo de meses: dez/24 – nov/26."""
    return mes_curto(fim) if inicio == fim else f"{mes_curto(inicio)} – {mes_curto(fim)}"


def dia(data: date | None) -> str:
    return INDISPONIVEL if data is None else f"{data:%d/%m/%Y}"


def dia_abreviado(data: date) -> str:
    """Dia com o mês em letras: 12 jan 2027."""
    return f"{data.day} {MESES[data.month - 1][:3]} {data.year}"


def dia_em_brasilia(momento: datetime) -> str:
    return dia(momento.astimezone(BRASILIA).date())


def hora_em_brasilia(momento: datetime) -> str:
    local = momento.astimezone(BRASILIA)
    return f"{local.hour}h{local.minute:02d}" if local.minute else f"{local.hour}h"
