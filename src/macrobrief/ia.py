"""Pede o resumo do boletim ao Gemini: python -m macrobrief.ia

Usa a chave da variável de ambiente GEMINI_API_KEY. Sem chave, ou se o Gemini
falhar, o boletim sai com o texto padrão.
"""

import os
import time
from collections.abc import Callable
from datetime import UTC, datetime

from google import genai
from google.genai import types
from pydantic import BaseModel

from macrobrief.banco import abrir_banco
from macrobrief.config import RAIZ, carregar_config
from macrobrief.indicadores import calcular_indicadores
from macrobrief.resumo import (
    GEMINI,
    OBRIGATORIOS,
    OPCIONAIS,
    PADRAO,
    Resumo,
    TextoRecusado,
    buscar_resumo,
    conferir,
    escrever_padrao,
    montar_fatos,
    salvar_resumo,
)

TENTATIVAS = 3
ESPERA_S = 10
TEMPO_LIMITE_MS = 60_000

INSTRUCOES = """\
Você escreve o resumo de um boletim econômico brasileiro, para leitores sem formação em economia.
Escreva três frases em português do Brasil, claras e diretas, uma para cada campo do JSON.

Os dados entram por marcadores entre chaves. O programa troca cada marcador pelo trecho mostrado
abaixo, então a frase precisa ler bem, com concordância certa, depois da troca.

{marcadores}

Regras:
- Use todos os marcadores obrigatórios do campo. Use os opcionais só se a frase continuar curta.
- Use cada marcador no máximo uma vez e só no campo dele.
- Não escreva nenhum número, data ou porcentagem fora dos marcadores.
- Não diga, com suas palavras, se algo subiu, caiu, foi alto, baixo, maior ou menor.
  Os marcadores já dizem isso.
- Não use negação, como "não" ou "sem".
- Não explique causas, não faça previsões, não dê opinião nem recomendação.
- Termine cada frase com ponto. Não use listas, títulos nem formatação.

Exemplo de estilo para o campo inflacao: "O mês fechou com {{ipca}}, {{resultado}}."
"""


class Frases(BaseModel):
    """Formato da resposta: os campos são os mesmos de resumo.OBRIGATORIOS."""

    inflacao: str
    dolar: str
    juros: str


def escrever_instrucoes(fatos: dict[str, str]) -> str:
    linhas = []
    for campo, obrigatorios in OBRIGATORIOS.items():
        linhas.append(f"Campo {campo}:")
        for tipo, nomes in (("obrigatório", obrigatorios), ("opcional", OPCIONAIS[campo])):
            linhas += [f"- {{{n}}} ({tipo}) = {fatos[n]}" for n in nomes if n in fatos]
    return INSTRUCOES.format(marcadores="\n".join(linhas))


def pedir_ao_gemini(instrucoes: str, modelo: str, chave: str) -> Frases:
    opcoes = types.HttpOptions(
        timeout=TEMPO_LIMITE_MS,
        # A biblioteca repetiria cada chamada 5 vezes; quem repete é gerar_texto.
        retry_options=types.HttpRetryOptions(attempts=1),
    )
    cliente = genai.Client(api_key=chave, http_options=opcoes)
    resposta = cliente.interactions.create(
        model=modelo,
        input=instrucoes,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": Frases.model_json_schema(),
        },
        store=False,
    )
    return Frases.model_validate_json(resposta.output_text)


def gerar_texto(
    fatos: dict[str, str],
    pedir: Callable[[str], Frases],
    dormir: Callable[[float], None] = time.sleep,
) -> tuple[str | None, str | None]:
    """Devolve (texto aprovado, None) ou (None, motivo da última falha)."""
    instrucoes, motivo = escrever_instrucoes(fatos), None
    pedido = instrucoes
    for tentativa in range(TENTATIVAS):
        try:
            return conferir(pedir(pedido).model_dump(), fatos), None
        except TextoRecusado as erro:
            motivo = f"Texto recusado: {erro}"
            print(f"Tentativa {tentativa + 1}: {motivo}")
            pedido = f"{instrucoes}\nA resposta anterior foi recusada. Motivo: {erro}. Corrija."
        except Exception as erro:  # a IA é opcional: nenhuma falha dela pode parar o boletim
            motivo = f"{type(erro).__name__}: {erro}"
            # Só o tipo: a mensagem completa ainda não passou pelo filtro da chave.
            print(f"Tentativa {tentativa + 1}: {type(erro).__name__}")
            if tentativa < TENTATIVAS - 1:
                dormir(ESPERA_S * 2**tentativa)
    return None, motivo


def main() -> None:
    config, agora = carregar_config(), datetime.now(UTC)
    modelo, chave = config["ia"]["modelo"], os.environ.get("GEMINI_API_KEY", "").strip()
    with abrir_banco(RAIZ / config["banco"]["caminho"]) as conexao:
        indicadores = calcular_indicadores(conexao, config, agora)
        fatos = montar_fatos(indicadores, config)
        if fatos is None:
            print("Faltam dados para o resumo da IA. O boletim usará o texto padrão.")
            return
        if buscar_resumo(conexao, indicadores, config).origem == GEMINI:
            print("O resumo destes dados já foi escrito.")
            return
        if not chave:
            print("GEMINI_API_KEY não definida. O boletim usará o texto padrão.")
            return

        texto, motivo = gerar_texto(fatos, lambda pedido: pedir_ao_gemini(pedido, modelo, chave))
        if motivo:
            # O banco é público: a chave não pode aparecer nem em uma mensagem de erro.
            motivo = " ".join(motivo.replace(chave, "***").split())[:300]
            print(f"::warning title=Resumo da IA::Texto padrão no lugar da IA. {motivo}")
        resumo = Resumo(texto, GEMINI) if texto else Resumo(escrever_padrao(indicadores), PADRAO)
        salvar_resumo(conexao, fatos, resumo, modelo, motivo, agora)
        print(f"Resumo ({resumo.origem}): {resumo.texto}")


if __name__ == "__main__":
    main()
