-- IPCA realizado × mediana do Focus, para os últimos meses divulgados.
--
-- O Focus é publicado às segundas, com as respostas até a sexta anterior.
-- Por isso a pesquisa usada é a última da semana anterior à divulgação: é a
-- mais recente que já era pública quando o IPCA saiu. Se não houver pesquisa
-- naquela semana, o valor fica vazio em vez de usar uma mais antiga.
--
-- Parâmetros: :serie_ipca, :base_calculo, :agora (UTC), :meses

WITH divulgados AS (
    SELECT
        mes_referencia,
        divulgado_em,
        -- strftime('%w') vai de 0 (domingo) a 6 (sábado); a conta volta até a segunda.
        date(divulgado_em, '-' || ((strftime('%w', divulgado_em) + 6) % 7) || ' days') AS segunda
    FROM divulgacoes_ipca
    WHERE divulgado_em <= :agora
    ORDER BY mes_referencia DESC
    LIMIT :meses
),
pesquisas AS (
    SELECT
        d.mes_referencia,
        MAX(e.data_pesquisa) AS data_pesquisa
    FROM divulgados AS d
    JOIN expectativas_ipca AS e
        ON e.mes_referencia = d.mes_referencia
        AND e.base_calculo = :base_calculo
        AND e.data_pesquisa >= date(d.segunda, '-7 days')
        AND e.data_pesquisa < d.segunda
    GROUP BY d.mes_referencia
)
SELECT
    d.mes_referencia,
    d.divulgado_em,
    o.valor AS realizado,
    e.data_pesquisa,
    e.mediana AS esperado,
    e.desvio_padrao,
    ROUND(o.valor - e.mediana, 4) AS surpresa
FROM divulgados AS d
LEFT JOIN observacoes AS o
    ON o.serie = :serie_ipca
    AND o.data = d.mes_referencia
LEFT JOIN pesquisas AS p
    ON p.mes_referencia = d.mes_referencia
LEFT JOIN expectativas_ipca AS e
    ON e.mes_referencia = p.mes_referencia
    AND e.data_pesquisa = p.data_pesquisa
    AND e.base_calculo = :base_calculo
ORDER BY d.mes_referencia;
