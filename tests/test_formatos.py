from datetime import UTC, date, datetime

import pytest

from macrobrief import formatos as f


@pytest.mark.parametrize(
    ("valor", "texto"),
    [(0.33, "+0,33"), (-0.16, "−0,16"), (0.0, "0,00"), (-0.0018, "0,00"), (0.005, "+0,01")],
)
def test_numero_com_sinal(valor, texto):
    assert f.numero(valor, sinal=True) == texto


def test_arredonda_o_cinco_para_cima():
    assert f.porcentagem(0.425) == "0,43%"


def test_dado_ausente_nunca_vira_numero():
    textos = {f.numero(None), f.porcentagem(None), f.pontos(None), f.dia(None)}

    assert textos == {"indisponível"}


def test_periodo_de_um_mes_nao_se_repete():
    novembro = date(2026, 11, 1)

    assert f.periodo(date(2024, 12, 1), novembro) == "dez/24 – nov/26"
    assert f.periodo(novembro, novembro) == "nov/26"


def test_datas_em_portugues_e_no_horario_de_brasilia():
    madrugada_utc = datetime(2026, 12, 12, 1, 5, tzinfo=UTC)

    assert f.mes_por_extenso(date(2026, 3, 1)) == "março de 2026"
    assert f.mes_curto(date(2026, 3, 1)) == "mar/26"
    assert f.dia_abreviado(date(2027, 1, 2)) == "2 jan 2027"
    assert f.dia_em_brasilia(madrugada_utc) == "11/12/2026"
    assert f.hora_em_brasilia(madrugada_utc) == "22h05"
    assert f.hora_em_brasilia(datetime(2026, 12, 11, 12, tzinfo=UTC)) == "9h"
