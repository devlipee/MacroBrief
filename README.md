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

Todas as execuções fazem o mesmo trabalho, então uma corrige a falha da outra. O GitHub pode atrasar ou descartar execuções agendadas quando há muita fila. Se uma fonte sair do ar, a página continua com os últimos dados e a data da última atualização.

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

Cria a página em `site/index.html` e uma prévia do e-mail em `dados/previa_email.html`. Os dois podem ser abertos direto no navegador:

```powershell
.venv\Scripts\python -m macrobrief.boletim
```

## Rodar os testes

```powershell
.venv\Scripts\python -m pytest
```

Para conferir se as APIs do Banco Central e do IBGE ainda respondem no formato esperado (usa a internet):

```powershell
.venv\Scripts\python -m pytest -m api
```

Conteúdo informativo; não é recomendação de investimento.
