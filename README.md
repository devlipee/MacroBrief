# MacroBrief

[![Testes](https://github.com/devlipee/MacroBrief/actions/workflows/testes.yml/badge.svg)](https://github.com/devlipee/MacroBrief/actions/workflows/testes.yml)
[![Boletim](https://github.com/devlipee/MacroBrief/actions/workflows/boletim.yml/badge.svg)](https://github.com/devlipee/MacroBrief/actions/workflows/boletim.yml)

Boletim econômico automático que compara o IPCA com o que o mercado esperava (Boletim Focus) e acompanha o dólar e a Selic, usando dados públicos do Banco Central e do IBGE.

**Veja o boletim: <https://devlipee.github.io/MacroBrief/>**

> Em construção.

## Como roda sozinho

O GitHub Actions atualiza os dados e publica a página nos dias úteis, sem passos manuais:

| Horário de Brasília | Para quê |
|---|---|
| 7h17 | Boletim da manhã |
| 9h23, 10h23 e 11h23 | Pegar o IPCA, que o IBGE divulga às 9h |
| 15h43 | Checagem da tarde |

Todas as execuções fazem o mesmo trabalho, então uma corrige a falha da outra. O GitHub pode atrasar ou descartar execuções agendadas quando há muita fila. Se uma fonte sair do ar, a página continua com os últimos dados e a data da última atualização. Se for só o calendário do IBGE, o boletim segue com o calendário já guardado.

O banco fica na branch [`dados`](https://github.com/devlipee/MacroBrief/tree/dados), mantida pelo robô do GitHub.

## Preparar o ambiente (Windows)

Requer Python 3.13 ou mais recente.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

## Atualizar os dados

Busca o IPCA, o Focus, o dólar, a Selic e o calendário do IBGE e grava tudo em `dados/macrobrief.db`:

```powershell
.venv\Scripts\python -m macrobrief.atualizar
```

## Ver os indicadores

Mostra a surpresa do IPCA nos últimos 24 meses, o dólar e a Selic:

```powershell
.venv\Scripts\python -m macrobrief.indicadores
```

As regras de cálculo estão no [dicionário de indicadores](docs/indicadores.md).

## Escrever o resumo (opcional)

O Gemini escreve três frases com os dados já calculados, e o programa confere o texto antes de usar. Sem a chave, o boletim sai com um texto padrão:

```powershell
$env:GEMINI_API_KEY = "sua-chave"
.venv\Scripts\python -m macrobrief.ia
```

No GitHub, a chave fica em **Settings → Secrets and variables → Actions**, com o nome `GEMINI_API_KEY`. Nunca a coloque em um arquivo do projeto.

## Gerar a página

Cria a página em `site/index.html` e as prévias dos e-mails em `dados/previa_email.html` (completo) e `dados/previa_email_curto.html`. Todos podem ser abertos direto no navegador:

```powershell
.venv\Scripts\python -m macrobrief.boletim
```

## Enviar por e-mail (opcional)

O envio usa o [Brevo](https://www.brevo.com) e roda no GitHub Actions, depois que a página é publicada:

| E-mail | Quando sai |
|---|---|
| Completo, com a surpresa e o gráfico | No dia do IPCA, depois que o número é publicado |
| Curto, com o resumo, o dólar e a Selic | Nos outros dias úteis, se houve cotação no dia útil anterior |

Cadastre estes nomes em **Settings → Secrets and variables → Actions**:

| Nome | Valor |
|---|---|
| `BREVO_API_KEY` | Chave de API do Brevo, com acesso só a e-mails transacionais |
| `EMAIL_REMETENTE` | Endereço verificado no Brevo |
| `EMAIL_DESTINATARIO` | Quem recebe o boletim. Para mais de uma pessoa, separe por vírgula |

Para testar, use **Actions → Boletim → Run workflow** e escolha o tipo em "E-mail de teste". O teste vai só para o primeiro endereço. Sem os três nomes, o boletim funciona normalmente, só não envia e-mail.

Cada pessoa recebe uma mensagem separada, sem ver os outros endereços. Inclua só quem pediu para receber.

A chave do Brevo tem data de vencimento e também expira após 90 dias sem uso. Se os e-mails pararem, confira isso primeiro.

## Receber alertas (opcional)

No fim de cada execução agendada, o robô manda um sinal ao [Healthchecks.io](https://healthchecks.io). Ele avisa por e-mail em dois casos: se uma etapa falhar ou se nenhum sinal chegar no horário.

1. Crie um check do tipo **Cron**, com a expressão `17 7 * * 1-5`, o fuso `America/Sao_Paulo` e tolerância (grace time) de 4 horas.
2. Cadastre o endereço do check no GitHub, com o nome `HEALTHCHECKS_URL`.
3. Para testar, use **Actions → Boletim → Run workflow** e marque "Simular falha".

A tolerância de 4 horas dá tempo para as execuções seguintes da manhã corrigirem uma que falte. Sem o secret, o monitoramento fica desligado.

## Rodar os testes

```powershell
.venv\Scripts\python -m pytest
```

Para conferir se as APIs do Banco Central e do IBGE ainda respondem no formato esperado (usa a internet):

```powershell
.venv\Scripts\python -m pytest -m api
```

Conteúdo informativo; não é recomendação de investimento.
