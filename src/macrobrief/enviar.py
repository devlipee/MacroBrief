"""Envia o boletim por e-mail, pelo Brevo: python -m macrobrief.enviar

Usa as variáveis de ambiente BREVO_API_KEY, EMAIL_REMETENTE e EMAIL_DESTINATARIO.
EMAIL_DESTINATARIO aceita vários endereços, separados por vírgula. Pode rodar várias
vezes por dia: o banco registra o que já foi enviado.

Para testar sem esperar o dia certo: python -m macrobrief.enviar --teste completo
O teste vai só para o primeiro endereço.
"""

import argparse
import os
import re
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import requests

from macrobrief.banco import abrir_banco
from macrobrief.boletim import (
    escrever_manchete,
    escrever_manchete_do_dolar,
    montar_email,
    nome_da_imagem,
)
from macrobrief.config import RAIZ, carregar_config
from macrobrief.formatos import BRASILIA
from macrobrief.indicadores import Indicadores, calcular_indicadores
from macrobrief.resumo import buscar_resumo

URL_BREVO = "https://api.brevo.com/v3/smtp/email"
VARIAVEIS = ("BREVO_API_KEY", "EMAIL_REMETENTE", "EMAIL_DESTINATARIO")
COMPLETO, CURTO = "completo", "curto"

# Um IPCA mais antigo que isso não é mais novidade.
DIAS_DE_NOVIDADE = 3
# No dia do IPCA, se o número não aparecer até esta hora, vai o e-mail curto.
HORA_LIMITE_DO_IPCA = 15


class ErroDeEnvio(Exception):
    """O Brevo não aceitou o e-mail."""


@dataclass(frozen=True)
class Envio:
    """Um e-mail a enviar. A chave impede que ele saia duas vezes."""

    tipo: str
    chave: str


def decidir_envio(
    conexao: sqlite3.Connection, indicadores: Indicadores, config: dict[str, Any], agora: datetime
) -> tuple[Envio | None, str]:
    """Diz o que enviar agora e o motivo. Devolve None quando não há nada a enviar."""
    local = agora.astimezone(BRASILIA)
    hoje = local.date()
    ultima, proximo = indicadores.surpresas[-1], indicadores.proximo
    divulgacao = ultima.divulgado_em.astimezone(BRASILIA).date()

    ipca = Envio(COMPLETO, f"ipca:{ultima.mes_referencia:%Y-%m}")
    recente = (hoje - divulgacao).days <= DIAS_DE_NOVIDADE
    if ultima.realizado is not None and recente and not _ja_enviado(conexao, "chave", ipca.chave):
        return ipca, "IPCA novo"

    if hoje.weekday() >= 5:
        return None, "Fim de semana."
    if _ja_enviado(conexao, "data", hoje.isoformat()):
        return None, "O e-mail de hoje já foi enviado."

    sai_hoje = proximo is not None and proximo.divulgado_em.astimezone(BRASILIA).date() == hoje
    falta_o_numero = divulgacao == hoje and ultima.realizado is None
    if (sai_hoje or falta_o_numero) and local.hour < HORA_LIMITE_DO_IPCA:
        return None, "Hoje tem IPCA. O e-mail sai depois que o número for publicado."

    # Às segundas, o dia útil anterior é a sexta.
    anterior = hoje - timedelta(days=3 if hoje.weekday() == 0 else 1)
    if not _tem_cotacao(conexao, config["series_sgs"]["dolar"], anterior):
        return None, f"Sem cotação do dólar em {anterior:%d/%m/%Y} (feriado?)."
    return Envio(CURTO, f"diario:{hoje.isoformat()}"), "Boletim do dia"


def _ja_enviado(conexao: sqlite3.Connection, coluna: str, valor: str) -> bool:
    consulta = f"SELECT 1 FROM envios WHERE {coluna} = ?"
    return conexao.execute(consulta, (valor,)).fetchone() is not None


def _tem_cotacao(conexao: sqlite3.Connection, serie: int, dia: date) -> bool:
    consulta = "SELECT 1 FROM observacoes WHERE serie = ? AND data = ?"
    return conexao.execute(consulta, (serie, dia.isoformat())).fetchone() is not None


def registrar_envio(conexao: sqlite3.Connection, envio: Envio, agora: datetime) -> None:
    """Anota o envio. O endereço não é guardado, porque o banco é público."""
    with conexao:
        conexao.execute(
            "INSERT INTO envios (chave, tipo, data, enviado_em) VALUES (?, ?, ?, ?)",
            (
                envio.chave,
                envio.tipo,
                agora.astimezone(BRASILIA).date().isoformat(),
                agora.isoformat(timespec="seconds"),
            ),
        )


def separar_enderecos(texto: str) -> list[str]:
    """Lê os endereços separados por vírgula, ponto e vírgula ou linha, sem repetir.

    Um endereço malformado é ignorado, para um erro de digitação não impedir o envio
    aos outros. O aviso não mostra o endereço, porque o registro do GitHub é público.
    """
    enderecos: list[str] = []
    for posicao, endereco in enumerate(re.split(r"[,;\s]+", texto.strip(" ,;\r\n\t")), start=1):
        if not re.fullmatch(r"[^@<>\"']+@[^@<>\"']+\.[^@<>\"'.]+", endereco):
            print(f"::warning::O endereço número {posicao} de EMAIL_DESTINATARIO é inválido.")
        elif endereco.lower() not in (e.lower() for e in enderecos):
            enderecos.append(endereco)
    return enderecos


def enviar(
    chave_api: str, remetente: str, destinatarios: list[str], assunto: str, html: str
) -> None:
    """Envia uma mensagem separada por pessoa, para ninguém ver o endereço dos outros.

    Faz uma única tentativa: repetir depois de uma falha de rede poderia duplicar o e-mail.
    """
    mensagem = {
        "sender": {"name": "MacroBrief", "email": remetente},
        "replyTo": {"email": remetente},
        "messageVersions": [{"to": [{"email": endereco}]} for endereco in destinatarios],
        "subject": assunto,
        "htmlContent": html,
    }
    try:
        resposta = requests.post(
            URL_BREVO, json=mensagem, headers={"api-key": chave_api}, timeout=30
        )
    except requests.RequestException as erro:
        raise ErroDeEnvio(f"Sem resposta do Brevo: {type(erro).__name__}") from erro
    if not resposta.ok:
        detalhe = resposta.text
        for privado in (chave_api, remetente, *destinatarios):
            detalhe = re.sub(re.escape(privado), "***", detalhe, flags=re.IGNORECASE)
        raise ErroDeEnvio(f"O Brevo recusou o e-mail (HTTP {resposta.status_code}): {detalhe}")


def esperar_imagem(
    url: str, *, tentativas: int = 10, dormir: Callable[[float], None] = time.sleep
) -> bool:
    """A página acabou de ser publicada; a imagem pode levar alguns segundos para aparecer."""
    for tentativa in range(tentativas):
        if tentativa:
            dormir(6)
        try:
            if requests.head(url, timeout=10).ok:
                return True
        except requests.RequestException:
            continue
    return False


def main(argumentos: list[str] | None = None) -> None:
    leitor = argparse.ArgumentParser(description="Envia o boletim por e-mail.")
    leitor.add_argument("--teste", choices=[COMPLETO, CURTO], help="envia agora, sem registrar")
    teste = leitor.parse_args(argumentos).teste

    valores = [os.environ.get(nome, "").strip() for nome in VARIAVEIS]
    if faltando := [nome for nome, valor in zip(VARIAVEIS, valores, strict=True) if not valor]:
        aviso = f"E-mail não configurado. Falta: {', '.join(faltando)}."
        if teste:
            raise SystemExit(aviso)
        print(aviso)
        return

    chave_api, remetente, lista = valores
    destinatarios = separar_enderecos(lista)
    if not destinatarios:
        raise SystemExit("EMAIL_DESTINATARIO não tem nenhum endereço válido.")
    if teste:
        destinatarios = destinatarios[:1]

    config, agora = carregar_config(), datetime.now(UTC)
    with abrir_banco(RAIZ / config["banco"]["caminho"]) as conexao:
        indicadores = calcular_indicadores(conexao, config, agora)
        if teste:
            envio, motivo = Envio(teste, "teste"), "Teste"
        else:
            envio, motivo = decidir_envio(conexao, indicadores, config, agora)
        print(motivo)
        if envio is None:
            return

        imagem = None
        if envio.tipo == COMPLETO:
            assunto = escrever_manchete(indicadores.surpresas[-1])
            imagem = config["site"]["endereco"] + nome_da_imagem(indicadores.surpresas)
            if not esperar_imagem(imagem):
                print(
                    "::warning::A imagem do gráfico ainda não está no ar. O e-mail vai assim mesmo."
                )
        else:
            assunto = escrever_manchete_do_dolar(indicadores.dolar)
        texto = buscar_resumo(conexao, indicadores, config)
        html = montar_email(indicadores, texto, config, url_imagem=imagem)

        if teste:
            assunto = f"[Teste] {assunto}"
        enviar(chave_api, remetente, destinatarios, assunto, html)
        if not teste:
            registrar_envio(conexao, envio, agora)
        print(f"E-mail {envio.tipo} enviado. Destinatários: {len(destinatarios)}.")


if __name__ == "__main__":
    main()
