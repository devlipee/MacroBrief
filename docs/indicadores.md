# Dicionário de indicadores

Os parâmetros ficam em [`config.yaml`](../config.yaml). Dado ausente aparece como "indisponível" e nunca é estimado.

## Surpresa do IPCA

Mostra quanto a inflação do mês fugiu do que o mercado esperava. A consulta está em [`sql/surpresa_ipca.sql`](../sql/surpresa_ipca.sql).

| Indicador | Cálculo | Fonte |
|---|---|---|
| IPCA realizado | Variação mensal, em % | Banco Central, SGS, série 433 |
| Data de divulgação | Data oficial, sem aproximação | IBGE, calendário de divulgações, produto 9256 |
| Expectativa | Mediana do Focus para o mesmo mês, com as respostas dos últimos 30 dias (`baseCalculo = 0`) | Banco Central, Expectativas de Mercado |
| Surpresa | IPCA realizado − expectativa, em pontos percentuais (p.p.) | Calculado |
| Surpresa padronizada | Surpresa ÷ desvio-padrão das projeções do Focus | Calculado |
| Classificação | "Em linha" até 0,05 p.p. para mais ou para menos; fora disso, "acima" ou "abaixo" | Calculado |
| Histórico | Últimos 24 meses divulgados | Calculado |

### Por que a mediana

Ela sofre menos que a média com projeções extremas.

### Por que a base de 30 dias

Ela reúne mais instituições. A base de 5 dias úteis é mais recente, mas tem menos respostas, e o resultado pode mudar bastante. Em março de 2026, usando a pesquisa da véspera, a surpresa seria de +0,28 p.p. com a base de 30 dias e de +0,14 p.p. com a de 5 dias.

### Qual pesquisa do Focus é usada

O Focus é publicado às segundas-feiras, com as respostas até a sexta-feira anterior. A pesquisa usada é a última da semana anterior à divulgação do IPCA, ou seja, a mais recente que já era pública naquele momento.

Exemplo: o IPCA de novembro de 2026 saiu na sexta-feira, 11/12. A pesquisa usada é a de 04/12. A de 10/12 já tinha sido respondida, mas ainda não estava publicada.

Como a regra depende só das datas, o resultado é o mesmo se o banco for recriado do zero. Se não houver pesquisa naquela semana, a expectativa fica indisponível.

Comparação com a pesquisa da véspera, de dezembro de 2024 a novembro de 2026: a mediana muda em no máximo 0,05 p.p., e nenhuma classificação muda.

### Limites

- A surpresa mostra quanto o resultado fugiu do esperado, não o motivo.
- A tolerância de 0,05 p.p. é uma escolha do projeto, não um padrão oficial.

## Dólar

Mostra o movimento recente da cotação e se ela está alta ou baixa para o período. Os prazos são contados em dias com cotação, ou seja, dias úteis.

| Indicador | Cálculo | Fonte |
|---|---|---|
| Cotação | Última taxa PTAX de venda, em R$ | Banco Central, SGS, série 1 |
| Variação no dia | Contra a cotação anterior, em % | Calculado |
| Variação em 5 e em 21 dias úteis | Contra a cotação de 5 e de 21 dias úteis antes, em % | Calculado |
| Média móvel | Média simples das últimas 20 cotações | Calculado |
| Posição em 12 meses | Quantos % das outras cotações, entre as últimas 252, são menores que a atual | Calculado |
| Alerta de movimento incomum | Variação do dia maior que 2 desvios-padrão, para cima ou para baixo | Calculado |

O desvio-padrão do alerta usa as variações dos 60 dias úteis **anteriores**. O próprio dia fica de fora: um salto grande aumentaria o limite e poderia esconder a si mesmo.

Sem histórico suficiente para um indicador, ele fica indisponível.

### Limites

- O alerta descreve um movimento fora do comum. Não explica o motivo nem prevê o que vem depois.
- A PTAX é uma média do dia calculada pelo Banco Central. Ela difere do dólar de casas de câmbio e do dólar negociado a cada instante.

## Selic

A consulta está em [`sql/selic.sql`](../sql/selic.sql).

| Indicador | Cálculo | Fonte |
|---|---|---|
| Meta em vigor | Meta válida hoje, em % ao ano | Banco Central, SGS, série 432 |
| Em vigor desde | Primeiro dia com a meta atual | Calculado |
| Meta anterior | Valor antes da última mudança | Calculado |

A data é a de início da vigência, que vem depois da reunião do Copom. O Banco Central também publica a meta para datas futuras, e o boletim as ignora. Se não houver mudança nos últimos dois anos, aparece só a meta.

## Resumo escrito por IA

Três frases escritas pelo Gemini a partir dos indicadores já calculados. O modelo fica em `config.yaml`.

| Etapa | O que acontece |
|---|---|
| Entrada | A IA recebe só marcadores e o trecho que cada um representa, como `{dolar_dia}` = "queda de 0,78% no dia" |
| Conferência | O texto é recusado se faltar um marcador obrigatório ou se houver, fora dos marcadores, números, palavras de direção ("subiu", "acima"), negação, causa, previsão ou recomendação |
| Valores | O programa troca os marcadores pelos trechos calculados |
| Nova tentativa | Até 3 tentativas. Depois de uma recusa, a IA recebe o motivo |
| Texto padrão | Se nada passar, entra um texto montado sem IA, identificado na página e no e-mail |

Cada conjunto de dados gera um só texto. A tabela `resumos` guarda quem escreveu (`gemini` ou `padrao`) e, em caso de falha, o motivo.

### Limites

- A IA não calcula, não busca dados e não escolhe os números.
- A conferência usa uma lista de palavras. Ela reduz o risco de uma afirmação errada, mas não cobre todas as formas de dizer algo.
- No plano gratuito do Gemini, o Google pode usar o conteúdo enviado para melhorar seus produtos. Só são enviados dados públicos.
