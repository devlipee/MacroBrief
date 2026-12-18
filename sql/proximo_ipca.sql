-- Próximo IPCA a ser divulgado e a pesquisa mais recente do Focus para ele.
--
-- Parâmetros: :base_calculo, :agora (UTC)

SELECT
    d.mes_referencia,
    d.divulgado_em,
    e.data_pesquisa,
    e.mediana AS esperado
FROM divulgacoes_ipca AS d
LEFT JOIN expectativas_ipca AS e
    ON e.mes_referencia = d.mes_referencia
    AND e.base_calculo = :base_calculo
WHERE d.divulgado_em > :agora
ORDER BY d.divulgado_em, e.data_pesquisa DESC
LIMIT 1;
