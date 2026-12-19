from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
import requests

from macrobrief import enviar
from macrobrief.banco import abrir_banco, salvar_observacoes
from macrobrief.coleta import Observacao
from macrobrief.enviar import Envio, ErroDeEnvio, decidir_envio, registrar_envio
from macrobrief.formatos import BRASILIA
from macrobrief.indicadores import Dolar, Indicadores, ProximoIpca, Selic, Surpresa

CONFIG = {
    "series_sgs": {"dolar": 1},
    "surpresa": {"tolerancia_pp": 0.05},
    "dolar": {"semana_dias": 5, "mes_dias": 21, "media_movel_dias": 20, "alerta_janela_dias": 60},
    "site": {"endereco": "https://exemplo.github.io/repo/", "repositorio": "https://exemplo"},
}
NOVEMBRO = Surpresa(
    mes_referencia=date(2026, 11, 1),
    divulgado_em=datetime(2026, 12, 11, 12, tzinfo=UTC),
    realizado=0.36,
    data_pesquisa=date(2026, 12, 4),
    esperado=0.36,
    surpresa=0.0,
    surpresa_padronizada=0.0,
    classificacao="em linha",
)
DEZEMBRO = replace(
    NOVEMBRO, mes_referencia=date(2026, 12, 1), divulgado_em=datetime(2027, 1, 12, 12, tzinfo=UTC)
)
PROXIMO = ProximoIpca(date(2026, 12, 1), DEZEMBRO.divulgado_em, date(2026, 12, 11), 0.7)
DOLAR = Dolar(date(2026, 12, 18), 5.6807, -0.784, -1.05, -2.23, 5.72, 93, 3.3)
ANTES = Indicadores([NOVEMBRO], PROXIMO, DOLAR, Selic(13.75, date(2026, 9, 17), 14.0))
DEPOIS = replace(ANTES, surpresas=[NOVEMBRO, DEZEMBRO], proximo=None)
SEM_NUMERO = replace(DEPOIS, surpresas=[NOVEMBRO, replace(DEZEMBRO, realizado=None)])
HORARIOS_DO_ROBO = ((7, 17), (9, 23), (10, 23), (11, 23), (15, 43))


@pytest.fixture
def conexao():
    with abrir_banco(":memory:") as c:
        yield c


def em(dia, mes, ano, hora, minuto=0):
    return datetime(ano, mes, dia, hora, minuto, tzinfo=BRASILIA)


def rodar_robo(conexao, inicio, fim, sem_cotacao=(), numero_sai_em=DEZEMBRO.divulgado_em):
    """Repete as execuções agendadas e devolve os e-mails que sairiam."""
    enviados, dia = [], inicio
    while dia <= fim:
        if dia.weekday() < 5:
            for hora, minuto in HORARIOS_DO_ROBO:
                agora = datetime(dia.year, dia.month, dia.day, hora, minuto, tzinfo=BRASILIA)
                if hora == 15 and dia not in sem_cotacao:  # a PTAX do dia sai no começo da tarde
                    salvar_observacoes(conexao, 1, [Observacao(dia, 5.7)], agora)
                if agora >= numero_sai_em:
                    dados = DEPOIS
                else:
                    dados = SEM_NUMERO if agora >= DEZEMBRO.divulgado_em else ANTES
                envio, _ = decidir_envio(conexao, dados, CONFIG, agora)
                if envio:
                    registrar_envio(conexao, envio, agora)
                    enviados.append((f"{agora:%d/%m %Hh%M}", envio.tipo))
        dia += timedelta(days=1)
    return enviados


def test_semanas_de_robo_com_feriados_e_ipca(conexao):
    salvar_observacoes(conexao, 1, [Observacao(date(2026, 12, 18), 5.68)], em(18, 12, 2026, 16))

    enviados = rodar_robo(
        conexao,
        date(2026, 12, 19),
        date(2027, 1, 14),
        sem_cotacao=(date(2026, 12, 25), date(2027, 1, 1)),
    )

    # 28/12 e 04/01 são as segundas depois do Natal e do Ano-Novo: não há cotação da sexta.
    dias = "21/12 22/12 23/12 24/12 25/12 29/12 30/12 31/12 01/01 05/01 06/01 07/01 08/01 11/01"
    curtos = [(f"{dia} 07h17", "curto") for dia in dias.split()]
    assert enviados == [
        *curtos,
        ("12/01 09h23", "completo"),
        ("13/01 07h17", "curto"),
        ("14/01 07h17", "curto"),
    ]


@pytest.mark.parametrize(
    ("numero_sai_em", "esperado"),
    [
        (em(12, 1, 2027, 10), [("12/01 10h23", "completo"), ("13/01 07h17", "curto")]),
        (em(12, 1, 2027, 18), [("12/01 15h43", "curto"), ("13/01 07h17", "completo")]),
    ],
)
def test_atraso_no_numero_do_ipca(conexao, numero_sai_em, esperado):
    salvar_observacoes(conexao, 1, [Observacao(date(2027, 1, 11), 5.68)], em(11, 1, 2027, 16))

    assert rodar_robo(conexao, date(2027, 1, 12), date(2027, 1, 13), (), numero_sai_em) == esperado


def test_ipca_antigo_nao_vira_email_novo(conexao):
    assert decidir_envio(conexao, ANTES, CONFIG, em(19, 12, 2026, 16))[0] is None


def resposta(status, corpo=""):
    r = requests.Response()
    r.status_code, r._content = status, corpo.encode()
    return r


@pytest.fixture
def principal(tmp_path, monkeypatch):
    """Roda o programa inteiro sem internet e devolve (pedidos ao Brevo, envios no banco)."""
    caminho, pedidos = tmp_path / "teste.db", []
    config = CONFIG | {"banco": {"caminho": str(caminho)}}
    monkeypatch.setattr(enviar, "carregar_config", lambda: config)
    monkeypatch.setattr(enviar, "calcular_indicadores", lambda *_: ANTES)
    monkeypatch.setattr(enviar, "esperar_imagem", lambda url: True)
    for nome, valor in zip(enviar.VARIAVEIS, ("chave", "de@x.com", "para@x.com"), strict=True):
        monkeypatch.setenv(nome, valor)

    def rodar(*argumentos, status=201, decisao=None, corpo="unauthorized"):
        def post(url, json, headers, timeout):
            pedidos.append((url, json, headers))
            return resposta(status, corpo)

        monkeypatch.setattr(enviar.requests, "post", post)
        if decisao:
            monkeypatch.setattr(enviar, "decidir_envio", lambda *_: (decisao, "motivo"))
        try:
            enviar.main(list(argumentos))
        finally:
            with abrir_banco(caminho) as c:
                envios = [tuple(x) for x in c.execute("SELECT chave, tipo FROM envios")]
        return pedidos, envios

    return rodar


def test_teste_completo_envia_com_a_imagem_publicada_e_nao_registra(principal):
    [(url, mensagem, cabecalhos)], envios = principal("--teste", "completo")

    assert url == "https://api.brevo.com/v3/smtp/email"
    assert cabecalhos == {"api-key": "chave"}
    assert mensagem["sender"] == {"name": "MacroBrief", "email": "de@x.com"}
    assert mensagem["replyTo"] == {"email": "de@x.com"}
    assert mensagem["messageVersions"] == [{"to": [{"email": "para@x.com"}]}]
    assert "to" not in mensagem
    assert mensagem["subject"] == (
        "[Teste] O IPCA de novembro veio em linha com o que o mercado esperava"
    )
    assert (
        'src="https://exemplo.github.io/repo/surpresa-ipca-2026-11.png"'
        in (mensagem["htmlContent"])
    )
    assert envios == []


def test_email_curto_abre_com_o_dolar_e_nao_tem_grafico(principal):
    envio = Envio("curto", "diario:2026-12-21")

    [(_, mensagem, _)], envios = principal(decisao=envio)

    assert mensagem["subject"] == "Dólar a R$ 5,68, com queda de 0,78% no dia"
    html = mensagem["htmlContent"]
    assert "<img" not in html
    assert html.count("O próximo IPCA, de dezembro de 2026, sai em 12/01/2027") == 1
    assert "None" not in html
    assert envios == [("diario:2026-12-21", "curto")]


def test_envio_recusado_gera_erro_e_fica_para_a_proxima_execucao(principal, tmp_path):
    with pytest.raises(ErroDeEnvio, match="HTTP 401.*unauthorized"):
        principal(decisao=Envio("curto", "diario:2026-12-21"), status=401)

    with abrir_banco(tmp_path / "teste.db") as c:
        assert c.execute("SELECT COUNT(*) FROM envios").fetchone()[0] == 0


def test_sem_configuracao_avisa_e_nao_envia(principal, monkeypatch, capsys):
    monkeypatch.delenv("EMAIL_REMETENTE")

    assert principal() == ([], [])
    assert "Falta: EMAIL_REMETENTE" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="EMAIL_REMETENTE"):
        principal("--teste", "curto")


def test_banco_publico_nao_guarda_o_endereco(principal, tmp_path):
    principal(decisao=Envio("curto", "diario:2026-12-21"))

    assert b"x.com" not in (tmp_path / "teste.db").read_bytes()


def test_espera_a_imagem_aparecer(monkeypatch):
    respostas = [resposta(404), requests.Timeout(), resposta(200)]

    def head(url, timeout):
        item = respostas.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(enviar.requests, "head", head)
    assert enviar.esperar_imagem("https://x", dormir=lambda s: None) is True

    respostas = [resposta(404)] * 2
    assert enviar.esperar_imagem("https://x", tentativas=2, dormir=lambda s: None) is False


DUAS_PESSOAS = " para@x.com, Outra@y.com.br,\npara@X.com "


def test_cada_pessoa_recebe_uma_mensagem_separada(principal, monkeypatch, capsys):
    monkeypatch.setenv("EMAIL_DESTINATARIO", DUAS_PESSOAS)

    [(_, mensagem, _)], _ = principal(decisao=Envio("curto", "diario:2026-12-21"))

    assert mensagem["messageVersions"] == [
        {"to": [{"email": "para@x.com"}]},
        {"to": [{"email": "Outra@y.com.br"}]},
    ]
    assert "responda a este e-mail" in mensagem["htmlContent"]
    saida = capsys.readouterr().out
    assert "Destinatários: 2." in saida
    assert "@" not in saida


def test_o_teste_vai_so_para_o_primeiro_endereco(principal, monkeypatch):
    monkeypatch.setenv("EMAIL_DESTINATARIO", DUAS_PESSOAS)

    [(_, mensagem, _)], _ = principal("--teste", "curto")

    assert mensagem["messageVersions"] == [{"to": [{"email": "para@x.com"}]}]


def test_endereco_invalido_e_ignorado_sem_aparecer_no_registro(capsys):
    assert enviar.separar_enderecos("a@x.com, errado.com, b@y, c@z.com;") == ["a@x.com", "c@z.com"]

    saida = capsys.readouterr().out
    assert "número 2" in saida and "número 3" in saida
    assert "errado" not in saida


def test_so_enderecos_invalidos_nao_envia(principal, monkeypatch):
    monkeypatch.setenv("EMAIL_DESTINATARIO", "errado.com")

    with pytest.raises(SystemExit, match="nenhum endereço válido"):
        principal("--teste", "curto")


def test_erro_do_brevo_nao_mostra_enderecos_nem_a_chave(principal, monkeypatch):
    monkeypatch.setenv("EMAIL_DESTINATARIO", DUAS_PESSOAS)
    corpo = "chave DE@x.com para@x.com outra@Y.com.br invalid"

    with pytest.raises(ErroDeEnvio) as erro:
        principal(decisao=Envio("curto", "diario:2026-12-21"), status=400, corpo=corpo)

    assert str(erro.value).endswith("(HTTP 400): *** *** *** *** invalid")
