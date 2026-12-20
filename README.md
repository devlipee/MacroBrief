# MacroBrief

[![Testes](https://github.com/devlipee/MacroBrief/actions/workflows/testes.yml/badge.svg)](https://github.com/devlipee/MacroBrief/actions/workflows/testes.yml)
[![Boletim](https://github.com/devlipee/MacroBrief/actions/workflows/boletim.yml/badge.svg)](https://github.com/devlipee/MacroBrief/actions/workflows/boletim.yml)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-1f6fb2)](LICENSE)

Boletim econômico automático que responde a uma pergunta: **a inflação veio acima, abaixo ou em linha com o que o mercado esperava?**

Ele compara o IPCA com as projeções do Boletim Focus, acompanha o dólar e a Selic, publica uma página e envia um e-mail nos dias úteis. Tudo com dados públicos e sem passos manuais.

### [Ver o boletim no ar →](https://devlipee.github.io/MacroBrief/)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/imagens/boletim-escuro.png">
  <img src="docs/imagens/boletim-claro.png" alt="Página do boletim: o IPCA de novembro de 2026 foi de 0,36%, em linha com o esperado. Abaixo, o gráfico com as surpresas dos últimos 24 meses, o resumo do dia, a data do próximo IPCA, o dólar e a Selic">
</picture>

*Captura de 20/12/2026.*

## O que o boletim mostra

- **Surpresa do IPCA:** diferença entre o resultado e a projeção do mercado, com o histórico de 24 meses.
- **Próximo IPCA:** data da divulgação e projeção atual.
- **Dólar:** variação em 1, 5 e 21 dias úteis, posição em 12 meses e aviso de movimento incomum.
- **Selic:** meta em vigor e data da última mudança.
- **Resumo:** três frases escritas por IA e conferidas por código.

As fórmulas, as fontes e os limites de cada indicador estão no [dicionário de indicadores](docs/indicadores.md).

## Como funciona

```mermaid
flowchart LR
    A[Banco Central<br>e IBGE] --> B[Coleta<br>com validação]
    B --> C[(SQLite)]
    C --> D[Indicadores<br>SQL e pandas]
    D --> E[Resumo com IA<br>e conferência]
    E --> F[Página]
    E --> G[E-mail]
    F --> H[Monitor<br>de falhas]
    G --> H
```

O GitHub Actions executa esse caminho de segunda a sexta:

| Horário de Brasília | Para quê |
|---|---|
| 7h17 | Boletim da manhã |
| 9h23, 10h23 e 11h23 | Pegar o IPCA, que o IBGE divulga às 9h |
| 15h43 | Checagem da tarde |

Todas as execuções fazem o mesmo trabalho, então uma corrige a falha da outra. Repetir não duplica dados nem e-mails.

## Decisões do projeto

| Problema | Solução |
|---|---|
| Comparar o IPCA com uma projeção feita depois do resultado distorceria a análise | Usa a última pesquisa do Focus que já era pública no dia da divulgação |
| Uma IA pode errar números ou trocar "alta" por "queda" | A IA escreve só com marcadores, como `{dolar_dia}`. O código recusa números e palavras de direção escritos por ela e insere os valores calculados |
| O Gemini pode falhar ou ficar lento | Tentativas e tempo limitados. Depois disso, entra um texto padrão, identificado na página |
| O IBGE às vezes recusa os servidores do GitHub | O boletim segue com o calendário guardado, enquanto ele for válido |
| O computador do GitHub Actions é apagado a cada execução | O banco fica na branch [`dados`](https://github.com/devlipee/MacroBrief/tree/dados), com um único commit, sem poluir o histórico do código |
| Um robô parado não consegue avisar que parou | Um monitor externo avisa quando o sinal esperado não chega |

## Limites

- A surpresa mostra quanto o resultado fugiu do esperado, não o motivo.
- A conferência do texto da IA usa uma lista de palavras. Ela reduz o risco de erro, mas não cobre tudo.
- O GitHub pode atrasar ou descartar execuções agendadas.
- Se o Banco Central sair do ar, a página mantém os últimos dados e mostra a data da atualização.

## Tecnologias

| Área | Ferramentas |
|---|---|
| Linguagem e análise | Python 3.13, pandas |
| Banco de dados | SQLite, com as principais consultas em [`sql/`](sql) |
| Página, gráfico e e-mail | Jinja2 e SVG gerado em Python, sem JavaScript |
| IA | Gemini, com saída estruturada validada por Pydantic |
| Automação | GitHub Actions e GitHub Pages |
| E-mail e monitoramento | Brevo e Healthchecks.io |
| Qualidade | pytest e Ruff, executados a cada push |

## Estrutura

```text
.github/          fluxos do GitHub Actions
docs/             indicadores e configuração
sql/              tabelas e consultas
src/macrobrief/
  coleta.py       APIs do Banco Central e do IBGE
  banco.py        gravação no SQLite
  atualizar.py    atualização dos dados
  indicadores.py  surpresa do IPCA, dólar e Selic
  grafico.py      gráfico em SVG e PNG
  ia.py           pedido ao Gemini
  resumo.py       conferência do texto e texto padrão
  boletim.py      página e modelos de e-mail
  enviar.py       envio pelo Brevo
tests/            testes automatizados
config.yaml       séries, janelas e limites dos indicadores
```

## Como rodar

Requer Python 3.13 ou mais recente. Não precisa de nenhuma chave para gerar a página no seu computador.

```powershell
git clone https://github.com/devlipee/MacroBrief.git
cd MacroBrief
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"

.venv\Scripts\python -m macrobrief.atualizar   # busca os dados
.venv\Scripts\python -m macrobrief.boletim     # cria site/index.html
```

No Linux e no macOS, crie o ambiente com `python3.13 -m venv .venv` e troque `.venv\Scripts\python` por `.venv/bin/python`.

Outros comandos, com o mesmo início:

| Comando | O que faz |
|---|---|
| `-m macrobrief.indicadores` | Mostra os indicadores no terminal |
| `-m pytest` | Roda os testes, sem internet |
| `-m pytest -m api` | Confere se as APIs reais mantêm o formato |

Para ativar a IA, o e-mail e os alertas, veja o [guia de configuração](docs/configuracao.md).

## Fontes e licença

Dados do [Banco Central do Brasil](https://dadosabertos.bcb.gov.br/) (SGS e Expectativas de Mercado) e do [IBGE](https://servicodados.ibge.gov.br/api/docs/) (calendário de divulgações).

Código sob a [licença MIT](LICENSE). A fonte Schibsted Grotesk usa a [licença OFL](src/macrobrief/fontes/OFL.txt).

Conteúdo informativo. Não é recomendação de investimento.
