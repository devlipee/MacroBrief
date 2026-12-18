# MacroBrief

Boletim econômico automático que compara o IPCA com o que o mercado esperava (Boletim Focus), usando dados públicos do Banco Central e do IBGE.

> Em construção.

## Preparar o ambiente (Windows)

Requer Python 3.13 ou mais recente.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

## Atualizar os dados

Busca o IPCA, o Focus e o calendário do IBGE e grava tudo em `dados/macrobrief.db`:

```powershell
.venv\Scripts\python -m macrobrief.atualizar
```

## Ver as surpresas do IPCA

Mostra o IPCA realizado, o que o mercado esperava e a diferença, nos últimos 24 meses:

```powershell
.venv\Scripts\python -m macrobrief.indicadores
```

As regras de cálculo estão no [dicionário de indicadores](docs/indicadores.md).

## Rodar os testes

```powershell
.venv\Scripts\python -m pytest
```

Para conferir se as APIs do Banco Central e do IBGE ainda respondem no formato esperado (usa a internet):

```powershell
.venv\Scripts\python -m pytest -m api
```

Conteúdo informativo; não é recomendação de investimento.
