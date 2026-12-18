# Pesquisa: Batch da Carteira

Fontes: documentação do Apache Spark (Context7, `/websites/spark_apache`), consultada em
2026-12-18, e o `uv`/Maven Central para as versões.

## 1. Versões e Java

- **Decisão**: PySpark 4.3.0 (traz `py4j` 0.10.9.9) com Python 3.12 e o JDK 25.0.5 instalado.
- **Por quê**: a documentação diz que o Spark roda em Java 17/21/25, exige Python 3.11+ e que o
  Java 25 anterior ao 25.0.3 é obsoleto desde o 4.2.0; o instalado é 25.0.5.
- **Alternativas**: Spark 3.5 (Java 8 a 17, sem ganho); fixar JDK 21 (exigiria instalar outro).

## 2. Leitura da carteira

- **Decisão**: `spark.read.format("jdbc")` com a opção `query`, **sem** `partitionColumn`, o que
  gera uma única consulta e, portanto, uma fotografia consistente (cada comando vê um estado único
  no Postgres). Driver `org.postgresql:postgresql:42.7.15` via `spark.jars.packages`.
- **Por quê**: `query` e particionamento não se combinam na documentação; uma só partição para até
  centenas de milhares de linhas é rápida e evita misturar estados da carteira durante a leitura.
  `numeric` vira `DecimalType`, sem `float`.
- **Alternativas**: leitura particionada (várias conexões, sem fotografia única); ler com psycopg
  e `createDataFrame` (sem jar, mas tira o Spark da leitura e carrega tudo no driver).
- **Custo**: a primeira execução baixa o jar (cache em `~/.ivy2`); precisa de rede uma vez.

## 3. Cálculo idêntico ao da API

- **Decisão**: `DataFrame.mapInArrow(func, schema)`; a função recebe lotes `pyarrow.RecordBatch`,
  monta `ProposalData` com `Decimal`, valida, chama `creditlens.scoring.evaluate()` e devolve lotes
  com colunas decimais e uma coluna `status` (`ok` ou `rejeitada`) e `reason`.
- **Por quê**: reaproveita o código único (constituição, III) e mantém `Decimal` exato via Arrow
  `decimal128`. O lote Arrow evita o custo linha a linha de UDFs comuns.
- **Alternativas**: UDF Python escalar (mais lenta); `mapInPandas` (traria pandas e converteria
  decimais); reimplementar em expressões Spark (duas fontes de verdade, risco de divergência).
- **Nota**: PyArrow não traz tipos para o mypy; entra uma exceção só para `pyarrow.*`, com o motivo
  ao lado.
- **Descoberto na implementação**: no PySpark 4.3, `mapInArrow` passa por `pandas_udf` e exige o
  pandas 2.2 (o 3.x ainda não é suportado, daí o `<3`) instalado, mesmo sem usá-lo no código. Ele entra no grupo `batch` só por
  isso; as linhas continuam sendo processadas como lotes Arrow, não como DataFrames pandas.

## 4. Escrita idempotente

- **Decisão**: escrever em um diretório de preparo `.staging/<execução>-<uuid>` no mesmo volume e
  publicar com `os.replace`. Se o destino existir, ele vai antes para `.trash/` e é apagado só
  depois da troca. O arquivo `manifest.json` é o último a ser escrito: **o resultado é válido se,
  e somente se, o manifesto existe**. Ao iniciar, o lote apaga preparos antigos e recupera
  `.trash/` se o destino sumiu.
- **Por quê**: a documentação mostra que a sobrescrita dinâmica de partições do Spark
  (`partitionOverwriteMode=dynamic`) apaga e regrava arquivos, sem troca atômica, e depende do
  committer; uma falha no meio deixaria a data pela metade. A troca de diretório dá "tudo ou nada"
  no sistema de arquivos local.
- **Alternativas**: Delta Lake (transações, mas exige jars e mais configuração); sobrescrita
  dinâmica (não atômica).

## 5. Identidade e determinismo

- **Decisão**: o identificador da execução é determinístico:
  `<data>_<versão>_<12 primeiros hex da impressão da fotografia>`. A impressão da fotografia é o
  SHA-256 das linhas `customer_id:decision_id` ordenadas, calculada no Spark. Resultados e
  relatório não contêm horário; início e fim só aparecem no manifesto.
- **Por quê**: o princípio IV pede um identificador por execução, e a SC-003 pede resultado
  idêntico ao reexecutar. Mesmos dados dão mesmo id; carteira que mudou dá id novo e substitui o
  resultado da chave `(data, versão)`.
- **Limite**: a impressão junta as linhas em uma cadeia no driver; serve até centenas de milhares
  de clientes.

## 6. Ordem e arredondamento

- **Decisão**: somas em `DecimalType` (exatas, sem depender da ordem). PD média = soma das PD ÷
  clientes, arredondada a 4 casas com meio para cima. Inadimplência esperada por cliente =
  `pd_12m * total_debt`, guardada com 6 casas (4 da PD + 2 do dinheiro, sem perda); total e faixas
  somam esses valores exatos. Arquivos ordenados por `customer_id` antes de gravar, uma partição.
- **Por quê**: SC-003 e SC-005 exigem totais idênticos e conciliados; `float` quebraria isso.

## 7. Concorrência

- **Decisão**: trava `flock` não bloqueante em `.locks/<data>_<versão>.lock`; se ocupada, o lote
  recusa com código de saída 2 e mensagem clara.
- **Por quê**: duas execuções da mesma chave não podem misturar preparos nem trocar o diretório ao
  mesmo tempo. Locais e simples; um orquestrador não se justifica aqui.

## 8. Validação das linhas

- **Decisão**: `validate.py` reaplica as regras de `specs/001-api-scoring-credito/data-model.md`
  (faixas dos inteiros, dinheiro com no máximo 12 inteiros e 2 casas, pagamento só com dívida,
  relação entre atrasos e pior atraso). O banco só garante os `CHECK` da etapa 2 (não negativos),
  então estas regras ainda podem falhar em linhas reais e geram rejeições.
- **Por quê**: o recálculo não pode confiar em dados que a API nunca aceitaria. A fonte das regras
  continua sendo o `data-model.md` da etapa 1; o teste compara o validador do lote com o da API
  em propostas geradas.

## 9. Divergência contra a carteira

- **Decisão**: para linhas com `model_version` igual à do lote, comparar score, faixa, PD e hash
  recalculados com os gravados; diferenças vão para `divergences/` e para a contagem do relatório.
  Linhas de outra versão entram só na matriz de migração de faixas.
- **Por quê**: é a verificação de rastreabilidade do lote (FR-015); com o mesmo modelo, qualquer
  diferença é erro de dados ou de código.

## 10. Consultas analíticas e ajuste

- **Decisão**: consulta de referência "10 maiores perdas esperadas por faixa". Antes:
  `ROW_NUMBER() OVER (PARTITION BY band ORDER BY pd_12m * total_debt DESC)` filtrando `<= 10`,
  que varre e ordena a tabela inteira. Depois: índice em `(band, (pd_12m * total_debt) DESC)` e
  `LATERAL` com `LIMIT 10` por faixa, que lê só 50 entradas do índice. A exposição acumulada por
  faixa usa CTE e `SUM() OVER`.
- **Por quê**: mostra janela, CTE, `LATERAL`, índice de expressão e `EXPLAIN (ANALYZE, BUFFERS)`
  antes e depois, com ganho esperado bem acima de 5 vezes a 100 mil linhas. O índice é criado só
  pelo script de ajuste, não pelo esquema da aplicação.
- **Ajuste ao spec**: a carteira guarda só a posição atual, então "evolução ao longo do tempo" não
  existe; a história 5 passou a pedir exposição **acumulada** por faixa.

## 11. Carga sintética

- **Decisão**: `python -m creditlens.synthetic.portfolio --customers N --seed S`, que gera
  propostas com o gerador existente, calcula com `evaluate()` e carrega a tabela com `COPY`.
  Opção `--invalid-rate` injeta linhas que passam nos `CHECK` mas violam as regras cruzadas, e
  `--model-version` grava uma versão antiga para exercitar a migração de faixas.
- **Por quê**: SC-001 e SC-006 precisam de volume e de dados ruins controlados; `INSERT` linha a
  linha seria lento para 100 mil linhas.
