-- Banco do MacroBrief (SQLite).
-- Datas em texto ISO (AAAA-MM-DD); horários em UTC.
-- O mês de referência é sempre o primeiro dia do mês.

-- Séries do Banco Central (SGS): dólar, Selic e IPCA.
CREATE TABLE IF NOT EXISTS observacoes (
    serie           INTEGER NOT NULL,   -- código no SGS
    data            TEXT    NOT NULL,
    valor           REAL    NOT NULL,
    primeira_coleta TEXT    NOT NULL,   -- quando o dado apareceu para o sistema
    PRIMARY KEY (serie, data)
) STRICT;

-- Projeções do Focus para o IPCA mensal.
CREATE TABLE IF NOT EXISTS expectativas_ipca (
    mes_referencia  TEXT    NOT NULL,
    data_pesquisa   TEXT    NOT NULL,
    base_calculo    INTEGER NOT NULL CHECK (base_calculo IN (0, 1)),  -- 0 = 30 dias; 1 = 5 dias úteis
    mediana         REAL    NOT NULL,
    desvio_padrao   REAL    NOT NULL CHECK (desvio_padrao >= 0),
    minimo          REAL    NOT NULL,
    maximo          REAL    NOT NULL,
    respondentes    INTEGER NOT NULL,
    primeira_coleta TEXT    NOT NULL,
    PRIMARY KEY (mes_referencia, base_calculo, data_pesquisa),
    CHECK (mediana BETWEEN minimo AND maximo)
) STRICT;

-- Calendário do IBGE: quando o IPCA de cada mês é divulgado.
CREATE TABLE IF NOT EXISTS divulgacoes_ipca (
    mes_referencia  TEXT    NOT NULL PRIMARY KEY,
    divulgado_em    TEXT    NOT NULL
) STRICT;

-- Resumos do boletim: um por conjunto de dados, com a origem do texto.
CREATE TABLE IF NOT EXISTS resumos (
    fatos           TEXT    NOT NULL PRIMARY KEY,   -- código dos dados usados no texto
    origem          TEXT    NOT NULL CHECK (origem IN ('gemini', 'padrao')),
    texto           TEXT    NOT NULL,
    modelo          TEXT    NOT NULL,
    motivo          TEXT,                           -- por que o texto da IA não foi usado
    criado_em       TEXT    NOT NULL
) STRICT;

-- E-mails enviados. O endereço do destinatário não é guardado, porque o banco é público.
CREATE TABLE IF NOT EXISTS envios (
    chave           TEXT    NOT NULL PRIMARY KEY,   -- ipca:AAAA-MM ou diario:AAAA-MM-DD
    tipo            TEXT    NOT NULL CHECK (tipo IN ('completo', 'curto')),
    data            TEXT    NOT NULL,               -- dia do envio, em Brasília
    enviado_em      TEXT    NOT NULL
) STRICT;
