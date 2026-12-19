import json
import threading
from dataclasses import replace
from datetime import UTC, date, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from macrobrief import ia
from macrobrief.banco import abrir_banco
from macrobrief.ia import Frases, escrever_instrucoes, gerar_texto
from macrobrief.indicadores import Dolar, Indicadores, ProximoIpca, Selic, Surpresa
from macrobrief.resumo import (
    GEMINI,
    OBRIGATORIOS,
    PADRAO,
    Resumo,
    TextoRecusado,
    buscar_resumo,
    conferir,
    escrever_padrao,
    montar_fatos,
    salvar_resumo,
)

AGORA = datetime(2026, 12, 18, 10, tzinfo=UTC)
CONFIG = {"dolar": {"semana_dias": 5, "mes_dias": 21}}
MARCO = Surpresa(
    mes_referencia=date(2026, 3, 1),
    divulgado_em=datetime(2026, 4, 10, 12, tzinfo=UTC),
    realizado=0.88,
    data_pesquisa=date(2026, 4, 2),
    esperado=0.55,
    surpresa=0.33,
    surpresa_padronizada=1.8,
    classificacao="acima",
)
DADOS = Indicadores(
    surpresas=[MARCO],
    proximo=ProximoIpca(
        date(2026, 4, 1), datetime(2026, 5, 12, 12, tzinfo=UTC), date(2026, 4, 2), 0.7
    ),
    dolar=Dolar(
        data=date(2026, 4, 10),
        cotacao=5.6807,
        variacao_dia=-0.784,
        variacao_semana=1.2,
        variacao_mes=0.001,
        media_movel=5.7,
        percentil=93,
        limite_alerta=3.3,
    ),
    selic=Selic(13.75, date(2026, 3, 19), 14.0),
)
FATOS = montar_fatos(DADOS, CONFIG)
BOAS = {
    "inflacao": "O mês fechou com {ipca}, {resultado}.",
    "dolar": "No câmbio, o {dolar} teve {dolar_dia}.",
    "juros": "Com a {selic}, o próximo dado é o {proximo_ipca}.",
}


def test_fatos_dizem_a_direcao_certa():
    assert FATOS["resultado"] == "acima do esperado pelo mercado"
    assert FATOS["dolar_dia"] == "queda de 0,78% no dia"
    assert FATOS["dolar_semana"] == "alta de 1,20% em 5 dias úteis"
    assert FATOS["dolar_mes"] == "estabilidade em 21 dias úteis"
    assert "dolar_incomum" not in FATOS


def test_movimento_incomum_so_vira_fato_quando_acontece():
    salto = replace(DADOS, dolar=replace(DADOS.dolar, variacao_dia=-4.0))

    assert "dolar_incomum" in montar_fatos(salto, CONFIG)


@pytest.mark.parametrize(
    "falta",
    [
        {"surpresas": [replace(MARCO, classificacao=None)]},
        {"dolar": None},
        {"dolar": replace(DADOS.dolar, variacao_mes=None)},
        {"selic": None},
    ],
)
def test_com_dado_faltando_nao_chama_a_ia_e_o_padrao_funciona(falta):
    dados = replace(DADOS, **falta)

    assert montar_fatos(dados, CONFIG) is None
    assert "None" not in escrever_padrao(dados)


def test_resumo_da_ia_funciona_sem_a_data_do_proximo_ipca():
    fatos = montar_fatos(replace(DADOS, proximo=None), CONFIG)
    frases = BOAS | {"juros": "Nos juros, a {selic} segue em vigor."}

    assert "{proximo" not in escrever_instrucoes(fatos)
    assert conferir(frases, fatos).endswith("a Selic em 13,75% ao ano segue em vigor.")
    with pytest.raises(TextoRecusado, match="não permitido: proximo_ipca"):
        conferir(BOAS, fatos)


def test_proximo_ipca_sem_projecao_ainda_entra_no_resumo():
    sem_projecao = replace(DADOS, proximo=replace(DADOS.proximo, esperado=None))
    fatos = montar_fatos(sem_projecao, CONFIG)

    assert "proximo_ipca" in fatos
    assert "proximo_esperado" not in fatos


def test_texto_aprovado_recebe_os_valores():
    assert conferir(BOAS, FATOS) == (
        "O mês fechou com IPCA de 0,88% em março, acima do esperado pelo mercado."
        " No câmbio, o dólar a R$ 5,68 teve queda de 0,78% no dia."
        " Com a Selic em 13,75% ao ano, o próximo dado é o IPCA de abril,"
        " com divulgação em 12/05/2026."
    )


@pytest.mark.parametrize(
    ("campo", "frase", "motivo"),
    [
        ("inflacao", "O mês fechou com {ipca}.", "faltou usar resultado"),
        ("inflacao", "Saiu o {ipca}, {resultado}, com {dolar}.", "não permitido: dolar"),
        ("inflacao", "Saiu o {ipca}, {resultado}, {inventado}.", "não permitido: inventado"),
        ("inflacao", "Saiu o {ipca}, {resultado}, {resultado}.", "repetido"),
        ("inflacao", "Saiu o {ipca}, {resultado}, e não 0,50.", "número"),
        ("inflacao", "Saiu o {ipca}, {resultado}, o dobro de antes.", "número"),
        ("inflacao", "Saiu o {ipca}, {resultado}, ABAIXO do previsto.", "direção"),
        ("inflacao", "A inflação subiu: {ipca}, {resultado}.", "direção"),
        ("inflacao", "Saiu o {ipca}, que não ficou {resultado}.", "negação"),
        ("inflacao", "Saiu o {ipca}, {resultado}, por causa dos alimentos.", "causa"),
        ("inflacao", "Saiu o {ipca}, {resultado}, e os juros devem seguir.", "previsão"),
        ("dolar", "Com {dolar} e {dolar_dia}, é hora de comprar.", "recomendação"),
        ("dolar", "Com {dolar} e {dolar_dia}, veja <b>isto</b>.", "símbolo"),
        ("dolar", "Com {dolar} e {dolar_dia}, veja {isto aqui}.", "símbolo"),
        ("dolar", "Com {dolar} e {dolar_dia}", "ponto"),
        ("dolar", "Com {dolar} e {dolar_dia}, " + "e assim " * 40 + "foi.", "longa"),
    ],
)
def test_texto_fora_das_regras_e_recusado(campo, frase, motivo):
    with pytest.raises(TextoRecusado, match=motivo):
        conferir(BOAS | {campo: frase}, FATOS)


def test_resposta_da_ia_tem_os_mesmos_campos_da_conferencia():
    assert set(Frases.model_fields) == set(OBRIGATORIOS)


def test_instrucoes_trazem_todos_os_fatos():
    instrucoes = escrever_instrucoes(FATOS)

    assert all(f"{{{nome}}}" in instrucoes and texto in instrucoes for nome, texto in FATOS.items())


def test_texto_recusado_volta_para_a_ia_com_o_motivo():
    respostas, pedidos = [BOAS | {"dolar": "O {dolar} subiu: {dolar_dia}."}, BOAS], []

    def pedir(pedido):
        pedidos.append(pedido)
        return Frases(**respostas.pop(0))

    texto, motivo = gerar_texto(FATOS, pedir, dormir=lambda s: None)

    assert (texto, motivo) == (conferir(BOAS, FATOS), None)
    assert len(pedidos) == 2
    assert "“subiu”" in pedidos[1]


def test_falha_da_ia_vira_motivo_e_nao_erro():
    esperas = []

    def pedir(pedido):
        raise TimeoutError("demorou")

    assert gerar_texto(FATOS, pedir, dormir=esperas.append) == (None, "TimeoutError: demorou")
    assert esperas == [10, 20]


def test_resumo_salvo_so_vale_para_os_mesmos_dados():
    outros = replace(DADOS, selic=Selic(13.5, None, None))
    with abrir_banco(":memory:") as c:
        assert buscar_resumo(c, DADOS, CONFIG).origem == PADRAO
        salvar_resumo(c, FATOS, Resumo("Da IA.", GEMINI), "modelo", None, AGORA)

        assert buscar_resumo(c, DADOS, CONFIG) == Resumo("Da IA.", GEMINI)
        assert buscar_resumo(c, outros, CONFIG) == Resumo(escrever_padrao(outros), PADRAO)


def test_texto_da_ia_substitui_o_padrao_mas_nao_o_contrario():
    with abrir_banco(":memory:") as c:
        for resumo, motivo in [
            (Resumo("Padrão.", PADRAO), "sem cota"),
            (Resumo("Da IA.", GEMINI), None),
            (Resumo("Padrão.", PADRAO), "fora do ar"),
        ]:
            salvar_resumo(c, FATOS, resumo, "modelo", motivo, AGORA)
        linhas = [tuple(x) for x in c.execute("SELECT origem, texto, motivo FROM resumos")]

    assert linhas == [("gemini", "Da IA.", None)]


@pytest.fixture
def principal(tmp_path, monkeypatch):
    """Roda o programa inteiro com dados prontos e um banco temporário."""
    caminho = tmp_path / "teste.db"
    config = CONFIG | {"ia": {"modelo": "modelo-x"}, "banco": {"caminho": str(caminho)}}
    monkeypatch.setattr(ia, "carregar_config", lambda: config)
    monkeypatch.setattr(ia, "calcular_indicadores", lambda *_: DADOS)
    monkeypatch.setattr(ia, "ESPERA_S", 0)
    monkeypatch.setenv("GEMINI_API_KEY", "chave-secreta")

    def rodar(pedir):
        monkeypatch.setattr(ia, "pedir_ao_gemini", pedir)
        ia.main()
        with abrir_banco(caminho) as c:
            return [dict(x) for x in c.execute("SELECT * FROM resumos")]

    return rodar


def test_nao_pede_de_novo_o_texto_dos_mesmos_dados(principal):
    chamadas = []

    def pedir(*args):
        chamadas.append(args)
        return Frases(**BOAS)

    principal(pedir)
    [linha] = principal(pedir)

    assert len(chamadas) == 1
    assert chamadas[0][1:] == ("modelo-x", "chave-secreta")
    assert (linha["origem"], linha["texto"]) == ("gemini", conferir(BOAS, FATOS))


def test_a_chave_nunca_aparece_no_registro_nem_na_tela(principal, capsys):
    def pedir(*args):
        raise RuntimeError("falhou com a chave-secreta\nna linha 2")

    [linha] = principal(pedir)

    assert linha["origem"] == "padrao"
    assert linha["motivo"] == "RuntimeError: falhou com a *** na linha 2"
    assert "chave-secreta" not in capsys.readouterr().out


def test_sem_chave_nao_chama_a_ia(principal, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")

    assert principal(lambda *_: pytest.fail("não devia chamar")) == []


@pytest.fixture
def api_falsa(monkeypatch):
    """Servidor local que imita a API, para usar a biblioteca do Gemini de verdade."""
    pedidos = []

    class Servidor(BaseHTTPRequestHandler):
        status = 200

        def do_POST(self):
            corpo = self.rfile.read(int(self.headers["Content-Length"]))
            chave = self.headers["x-goog-api-key"]
            pedidos.append(json.loads(corpo) | {"url": self.path, "chave": chave})
            conteudo = [{"type": "text", "text": json.dumps(BOAS)}]
            resposta = {
                "id": "1",
                "status": "completed",
                "steps": [{"type": "model_output", "content": conteudo}],
            }
            self.send_response(self.status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(resposta).encode())

        def log_message(self, *_):
            pass

    servidor = HTTPServer(("127.0.0.1", 0), Servidor)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", f"http://127.0.0.1:{servidor.server_port}")
    yield Servidor, pedidos
    servidor.shutdown()
    servidor.server_close()


def test_biblioteca_do_gemini_envia_o_pedido_e_le_a_resposta(api_falsa):
    frases = ia.pedir_ao_gemini("instruções", "modelo-x", "chave-secreta")

    [recebido] = api_falsa[1]
    assert frases == Frases(**BOAS)
    assert recebido["url"].split("?")[0].endswith("/interactions")
    assert (recebido["model"], recebido["input"]) == ("modelo-x", "instruções")
    assert (recebido["store"], recebido["chave"]) == (False, "chave-secreta")
    assert set(recebido["response_format"]["schema"]["properties"]) == set(OBRIGATORIOS)


def test_biblioteca_nao_repete_a_chamada_por_conta_propria(api_falsa):
    """Repetir em dois lugares multiplicaria a espera e poderia estourar o tempo do robô."""
    servidor, pedidos = api_falsa
    servidor.status = 503

    with pytest.raises(Exception, match="503"):
        ia.pedir_ao_gemini("instruções", "modelo-x", "chave-secreta")

    assert len(pedidos) == 1
