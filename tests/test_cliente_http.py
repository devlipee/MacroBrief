import pytest
import requests

from macrobrief import cliente_http
from macrobrief.cliente_http import ErroDeColeta, ErroHttp, buscar_json


def resposta(status: int, corpo: str) -> requests.Response:
    r = requests.Response()
    r.status_code = status
    r._content = corpo.encode()
    return r


@pytest.fixture
def simular(monkeypatch):
    """Troca a internet por uma sequência de respostas e registra as URLs."""

    def _simular(*respostas):
        fila, urls = list(respostas), []

        def get(url, timeout):
            urls.append(url)
            item = fila.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        monkeypatch.setattr(cliente_http.requests, "get", get)
        return urls

    return _simular


def test_tenta_de_novo_em_falhas_temporarias(simular):
    urls = simular(
        requests.Timeout("demorou"),
        resposta(503, "fora do ar"),
        resposta(200, "<html>manutenção</html>"),
        resposta(200, '{"ok": true}'),
    )
    esperas = []

    assert buscar_json("https://x", dormir=esperas.append) == {"ok": True}
    assert len(urls) == 4
    assert esperas == [2, 4, 8]


def test_erro_definitivo_nao_tenta_de_novo(simular):
    urls = simular(resposta(400, "filtro inválido"))

    with pytest.raises(ErroHttp) as erro:
        buscar_json("https://x")

    assert erro.value.status == 400
    assert len(urls) == 1


@pytest.mark.parametrize("falha", [requests.ConnectionError("sem rede"), resposta(500, "erro")])
def test_desiste_depois_do_limite(simular, falha):
    urls = simular(*[falha] * 3)

    with pytest.raises(ErroDeColeta):
        buscar_json("https://x", tentativas=3, dormir=lambda _: None)

    assert len(urls) == 3


def test_parametros_usam_espaco_como_porcento_20(simular):
    urls = simular(resposta(200, "[]"))

    buscar_json("https://x", {"$filter": "a eq 1"})

    assert urls == ["https://x?$filter=a%20eq%201"]
