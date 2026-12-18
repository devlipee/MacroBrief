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
