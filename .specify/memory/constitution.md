# CreditLens Lab Constitution

## Core Principles

### I. Domínio Fictício e Dados Sintéticos (NÃO NEGOCIÁVEL)

- Todos os dados MUST ser sintéticos e gerados por código versionado, com semente fixa.
- Código, dados, regras de negócio, parâmetros de modelo ou documentos de qualquer empregador ou
  cliente MUST NOT entrar no repositório.
- O README MUST declarar que o score e a PD são ilustrativos e não servem para decisão real de
  crédito.

Justificativa: o projeto é um laboratório público de estudo e não pode se misturar com trabalho
profissional.

### II. Contratos Tipados e Validados

- Toda entrada e saída da API MUST ser descrita por modelos Pydantic v2.
- Entradas inválidas MUST ser rejeitadas na borda, com erro estruturado, antes do cálculo.
- Valores monetários MUST usar `Decimal`, nunca `float`.
- Todo o código Python MUST passar no mypy em modo estrito; cada supressão MUST ter o motivo
  escrito ao lado.

Justificativa: em crédito, um dado mal tipado vira uma decisão errada sem aviso.

### III. Rastreabilidade de Toda Decisão (NÃO NEGOCIÁVEL)

- Toda decisão MUST registrar quem pediu, quando, a versão do modelo e o hash dos dados de
  entrada, além do score, da faixa (A a E) e da PD.
- O histórico de decisões MUST ser somente de acréscimo: uma reavaliação cria um novo registro.
- A mesma entrada com a mesma versão de modelo MUST produzir o mesmo resultado.
- A API e o batch MUST usar a mesma implementação do cálculo de score.

Justificativa: uma decisão de risco precisa poder ser explicada e reproduzida depois.

### IV. Batch Idempotente e Reprocessável

- Reexecutar o job para a mesma data de referência e versão de modelo MUST NOT duplicar nem
  alterar resultados.
- Uma execução que falhe no meio MUST poder ser reexecutada sem limpeza manual.
- Cada execução MUST registrar um identificador, contagens de linhas lidas, gravadas e
  rejeitadas, e o motivo das rejeições.

Justificativa: reprocessar é rotina em pipelines de carteira e precisa ser seguro.

### V. Testes e Qualidade Automatizada

- Todo comportamento novo MUST chegar com testes pytest no mesmo conjunto de mudanças.
- Correção de bug MUST incluir um teste que falhava antes dela.
- Persistência MUST ser testada contra MongoDB e Postgres reais (em contêiner), não só mocks.
- pytest, Ruff e mypy MUST passar no CI antes de integrar qualquer mudança.

Justificativa: a confiança no projeto vem de verificações repetíveis.

### VI. Observabilidade desde o Início

- API e batch MUST emitir logs estruturados, métricas e traces via OpenTelemetry.
- Logs de uma mesma requisição ou execução MUST ser correlacionáveis por um identificador.
- Logs MUST NOT conter segredos nem o conteúdo completo de propostas.
- Pelo menos uma falha injetada MUST ser investigada e documentada com a telemetria usada.

Justificativa: diagnosticar problemas é uma das competências que o projeto quer demonstrar.

### VII. Simplicidade e Uso Transparente de IA

- Componentes fora da lista de Restrições Técnicas MUST ter justificativa escrita no plano.
- As partes feitas com IA MUST ser documentadas, junto com o que foi revisado e como.
- Todo código gerado por IA MUST ser lido e testado pelo autor antes de integrado.
- O agente que resume incidentes MUST ser apenas consultivo: lê logs e produz resumo, sem alterar
  dados, decisões ou infraestrutura.

Justificativa: o escopo é de cerca de duas semanas, e o autor precisa saber explicar tudo.

## Restrições Técnicas e Arquitetura

- **API**: FastAPI com Pydantic v2, REST/JSON.
- **Documentos**: MongoDB para propostas e histórico de decisões com auditoria.
- **Relacional**: Postgres para a carteira, com CTEs, funções de janela e índices. Otimizações
  MUST registrar o `EXPLAIN (ANALYZE, BUFFERS)` antes e depois, com o volume de dados usado.
- **Batch**: PySpark local, gravando em Parquet ou Delta.
- **Qualidade**: pytest, Ruff e mypy.
- **CI**: GitLab CI ou GitHub Actions (um só), com lint, testes e build.
- **Infraestrutura**: Terraform mínimo para AWS (S3 e ECR), apenas como código versionado. O
  projeto MUST NOT exigir conta AWS para rodar, e o CI MUST NOT aplicar infraestrutura.
- **Execução local**: Docker Compose MUST subir o ambiente com um único comando.
- **Segredos**: credenciais MUST NOT ser versionadas.

## Fluxo de Desenvolvimento e Portões de Qualidade

Ordem de entrega, em cerca de duas semanas, cada etapa funcionando antes da próxima:

1. API, testes e Docker.
2. Persistência (MongoDB e Postgres) e auditoria.
3. Pipeline PySpark e relatório de inadimplência esperada.
4. CI, Terraform e observabilidade.
5. README com diagrama e decisões de arquitetura.

Os requisitos de CI, auditoria e observabilidade valem a partir da etapa que os entrega. Depois
disso, o código anterior MUST estar em conformidade.

Uma etapa só termina quando testes, lint e tipagem passam e as decisões de arquitetura relevantes
estão registradas.

## Governance

- Esta constituição prevalece sobre outras práticas do projeto.
- Toda especificação e todo plano MUST ser verificados contra os princípios; desvios MUST ser
  justificados por escrito no plano. Princípios NÃO NEGOCIÁVEIS não admitem desvio.
- Emendas são feitas neste arquivo, com o motivo registrado no commit.
- Versionamento semântico: MAJOR remove ou redefine um princípio; MINOR adiciona ou amplia
  orientação; PATCH apenas esclarece.

**Version**: 1.0.0 | **Ratified**: 2026-12-17 | **Last Amended**: 2026-12-17
