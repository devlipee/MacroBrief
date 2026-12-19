-- Meta da Selic em vigor, desde quando vale e qual era a anterior.
--
-- O Banco Central publica a meta também para datas futuras, por isso o corte em :hoje.
-- Se não houver mudança no histórico guardado, a data e a meta anterior ficam vazias.
--
-- Parâmetros: :serie_selic, :hoje

WITH dias AS (
    SELECT
        data,
        valor,
        LAG(valor) OVER (ORDER BY data) AS anterior
    FROM observacoes
    WHERE serie = :serie_selic
        AND data <= :hoje
),
atual AS (
    SELECT valor AS meta FROM dias ORDER BY data DESC LIMIT 1
),
mudanca AS (
    SELECT data AS vigente_desde, anterior FROM dias WHERE valor <> anterior ORDER BY data DESC LIMIT 1
)
SELECT atual.meta, mudanca.vigente_desde, mudanca.anterior
FROM atual
LEFT JOIN mudanca ON TRUE;
