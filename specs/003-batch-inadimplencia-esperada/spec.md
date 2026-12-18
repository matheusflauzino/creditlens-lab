# Feature Specification: Batch da Carteira e Relatório de Inadimplência Esperada

**Feature Branch**: `003-batch-inadimplencia-esperada`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "etapa 3: batch PySpark e relatório de inadimplência esperada"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Recalcular a carteira inteira e guardar o resultado (Priority: P1)

Um analista de risco dispara o recálculo da carteira de clientes avaliados, informando uma data de
referência. O sistema relê a carteira inteira, calcula de novo score, faixa e PD de cada cliente
com a versão do modelo em vigor e grava o resultado, sem tocar na carteira nem no histórico.

**Why this priority**: é o núcleo da etapa; sem o recálculo em lote não há relatório e não se
mede o efeito de uma nova versão do modelo sobre a carteira.

**Independent Test**: com a carteira sintética populada, rodar o lote para uma data e conferir que
existe um resultado por cliente, com score, faixa, PD, versão do modelo e hash dos dados.

**Acceptance Scenarios**:

1. **Given** uma carteira com N clientes válidos, **When** o lote roda para uma data de
   referência, **Then** o resultado tem N linhas, cada uma com score, faixa, PD, versão do modelo,
   hash dos dados e o identificador da execução.
2. **Given** um cliente da carteira, **When** o lote o recalcula, **Then** score, faixa, PD e hash
   são idênticos aos que a API de avaliação daria para os mesmos dados.
3. **Given** a execução concluída, **When** se consulta o seu registro, **Then** ele traz o
   identificador, a data de referência, a versão do modelo, as contagens de linhas lidas, gravadas
   e rejeitadas e o motivo de cada rejeição.
4. **Given** uma execução, **When** ela termina, **Then** a carteira e o histórico de decisões
   continuam exatamente como estavam.

---

### User Story 2 - Relatório de inadimplência esperada (Priority: P1)

Ao fim do lote, o analista recebe um relatório legível com a inadimplência esperada da carteira:
quantos clientes há em cada faixa, a exposição, a PD média e o valor esperado de inadimplência,
por faixa e no total.

**Why this priority**: é o produto que o lote entrega ao negócio; sem ele o recálculo não tem
destino.

**Independent Test**: rodar o lote sobre uma carteira pequena de valores conhecidos e comparar o
relatório com os totais calculados à mão.

**Acceptance Scenarios**:

1. **Given** uma carteira conhecida, **When** o relatório é gerado, **Then** para cada faixa de A a
   E ele mostra número de clientes, exposição total, PD média e inadimplência esperada, e a soma
   das faixas é igual ao total.
2. **Given** uma faixa sem clientes, **When** o relatório é gerado, **Then** a faixa aparece com
   zeros, e não desaparece.
3. **Given** a execução com a versão do modelo atual e a carteira gravada com outra versão, **When**
   o relatório é gerado, **Then** ele mostra quantos clientes mudaram de faixa e de qual para qual.
4. **Given** o relatório, **When** é lido, **Then** ele declara que os dados são sintéticos e o
   resultado é ilustrativo.

---

### User Story 3 - Reexecutar e reprocessar com segurança (Priority: P2)

O analista pode rodar o lote de novo para a mesma data e versão do modelo, ou reprocessar uma data
passada, sem duplicar nem alterar resultados. Uma execução interrompida no meio pode ser repetida
sem nenhuma limpeza manual.

**Why this priority**: reprocessar é rotina em carteira; sem essa garantia o lote não é confiável
(princípio IV da constituição).

**Independent Test**: rodar duas vezes para a mesma data e comparar os resultados; interromper uma
execução no meio, rodar de novo e comparar com uma execução limpa.

**Acceptance Scenarios**:

1. **Given** uma execução concluída para uma data e versão do modelo, **When** o lote roda de novo
   com os mesmos dados, **Then** o resultado e o relatório são idênticos e não há linhas duplicadas.
2. **Given** uma execução que falhou no meio, **When** o lote roda de novo para a mesma data,
   **Then** termina com o mesmo resultado de uma execução limpa e sem sobras da falha.
3. **Given** uma data passada já processada, **When** ela é reprocessada, **Then** só o resultado
   dessa data é substituído; as demais datas permanecem intactas.
4. **Given** duas datas de referência diferentes, **When** ambas são processadas, **Then** os
   resultados convivem lado a lado e podem ser comparados.

---

### User Story 4 - Rejeitar dados ruins sem derrubar o lote (Priority: P2)

Linhas da carteira que não podem ser calculadas (por exemplo, valores fora das regras) não
interrompem o lote: ficam fora do resultado, são contadas e explicadas no registro da execução.

**Why this priority**: carteiras reais têm sujeira; o lote precisa ser resiliente e transparente
sobre o que deixou de fora.

**Independent Test**: inserir linhas inválidas na carteira sintética e conferir que o lote
termina, rejeita exatamente essas linhas e informa o motivo de cada uma.

**Acceptance Scenarios**:

1. **Given** uma carteira com linhas inválidas, **When** o lote roda, **Then** termina, calcula as
   válidas e rejeita as inválidas.
2. **Given** linhas rejeitadas, **When** se consulta a execução, **Then** lidas = gravadas +
   rejeitadas, e cada rejeição traz o identificador do cliente e o motivo.
3. **Given** uma carteira inteira inválida ou vazia, **When** o lote roda, **Then** termina com
   resultado vazio e relatório zerado, sem erro, e isso fica registrado.
4. **Given** clientes cuja versão do modelo gravada é a mesma da execução, **When** o lote os
   recalcula, **Then** qualquer divergência entre o recalculado e o gravado é contada e listada
   como alerta de consistência.

---

### User Story 5 - Consultas analíticas da carteira com plano de execução medido (Priority: P3)

O analista consulta a carteira diretamente por perguntas de negócio (por exemplo, os piores
clientes de cada faixa e a exposição acumulada por faixa) e a equipe documenta o plano de
execução e o tempo de uma delas antes e depois de otimizada.

**Why this priority**: demonstra o ajuste de consultas, mas o negócio funciona sem isso.

**Independent Test**: rodar a consulta na carteira grande sintética, registrar plano e tempo,
aplicar a otimização e registrar de novo.

**Acceptance Scenarios**:

1. **Given** uma carteira sintética grande, **When** a consulta de ranking por faixa roda, **Then**
   devolve o mesmo resultado antes e depois da otimização.
2. **Given** as duas medições, **When** são comparadas, **Then** o documento mostra plano e tempo
   de cada uma e a melhora medida.

---

### Edge Cases

- Carteira vazia: o lote termina, o relatório vem zerado e o registro da execução diz que não havia
  linhas.
- Cliente com dívida zero: tem exposição zero e contribui zero para a inadimplência esperada, mas
  conta como cliente da faixa.
- Execução concorrente para a mesma data: a segunda não pode misturar resultados com a primeira;
  ou espera, ou é recusada com mensagem clara.
- Carteira alterada durante a execução (a API continua avaliando): o lote trabalha sobre uma
  fotografia única, tirada no início, e o registro diz qual foi.
- Falha ao gravar o resultado: a execução termina como falha, o resultado anterior da data
  continua válido e nenhum resultado parcial fica visível.
- Data de referência no futuro ou em formato inválido: o lote recusa com a explicação.
- Arredondamento: valores monetários e PD seguem as mesmas regras de precisão da API; nenhum
  total muda por ordem de soma.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: O sistema MUST permitir disparar o recálculo da carteira inteira informando uma data
  de referência.
- **FR-002**: O recálculo MUST usar a mesma implementação de score, faixa, PD, fatores e hash que
  a API de avaliação, de modo que o mesmo dado dê o mesmo resultado nos dois caminhos.
- **FR-003**: O recálculo MUST trabalhar sobre uma fotografia da carteira tirada no início da
  execução, e o registro da execução MUST dizer qual foi.
- **FR-004**: O lote MUST NOT alterar a carteira nem o histórico de decisões; só lê.
- **FR-005**: Cada linha do resultado MUST trazer cliente, score, faixa, PD, versão do modelo, hash
  dos dados, data de referência e identificador da execução.
- **FR-006**: O sistema MUST gerar o relatório de inadimplência esperada, por faixa de A a E e no
  total, com número de clientes, exposição, PD média e inadimplência esperada.
- **FR-007**: A inadimplência esperada de um cliente MUST ser a PD multiplicada pela sua exposição,
  e a exposição MUST ser a dívida total registrada; a soma por faixa MUST igualar o total.
- **FR-008**: O relatório MUST mostrar a migração de faixas entre a posição gravada na carteira e
  o recálculo, quando as versões do modelo diferirem.
- **FR-009**: O relatório MUST declarar que os dados são sintéticos e o resultado é ilustrativo.
- **FR-010**: Reexecutar o lote para a mesma data de referência, versão do modelo e fotografia
  MUST produzir o mesmo resultado, sem duplicar nem alterar linhas.
- **FR-011**: Uma execução interrompida MUST poder ser repetida sem limpeza manual, e o resultado
  MUST aparecer por inteiro ou não aparecer.
- **FR-012**: Reprocessar uma data MUST substituir apenas o resultado dessa data.
- **FR-013**: Cada execução MUST registrar identificador, data de referência, versão do modelo,
  início e fim, estado (sucesso ou falha) e as contagens de linhas lidas, gravadas e rejeitadas.
- **FR-014**: Linhas que não puderem ser calculadas MUST ser rejeitadas sem interromper o lote, com
  cliente e motivo registrados, e lidas MUST ser igual a gravadas mais rejeitadas.
- **FR-015**: O lote MUST comparar, para clientes com a mesma versão do modelo, o resultado
  recalculado com o gravado, e MUST contar e listar as divergências.
- **FR-016**: O lote MUST recusar data de referência inválida ou futura, e execução concorrente
  para a mesma data, com mensagem clara.
- **FR-017**: O sistema MUST fornecer consultas analíticas da carteira (ranking dentro da faixa e
  exposição acumulada por faixa) e um documento com plano e tempo de uma delas antes e depois da
  otimização.
- **FR-018**: Todos os dados MUST ser sintéticos, e o sistema MUST oferecer um gerador de carteira
  sintética em volume para testar o lote.
- **FR-019**: Credenciais e locais de saída MUST vir de configuração fora do código, e nada
  sensível pode ser versionado.

### Key Entities

- **Execução do lote**: uma rodada do recálculo, com identificador, data de referência, versão do
  modelo, fotografia usada, início, fim, estado e contagens de lidas, gravadas e rejeitadas.
- **Resultado do cliente**: o score, a faixa, a PD, o hash e a versão do modelo recalculados para
  um cliente em uma data de referência, ligados à execução que os produziu.
- **Rejeição**: uma linha da carteira que não pôde ser calculada, com cliente e motivo, ligada à
  execução.
- **Relatório de inadimplência esperada**: o resumo por faixa e total de uma execução (clientes,
  exposição, PD média, inadimplência esperada, migração de faixas e alertas de consistência).
- **Carteira (existente)**: a tabela de posições da etapa 2, lida pelo lote e nunca alterada por
  ele.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Uma carteira sintética de 100 mil clientes é recalculada e o relatório sai em até 5
  minutos em um computador comum de desenvolvimento.
- **SC-002**: Em 10 mil propostas sintéticas, o score, a faixa, a PD e o hash do lote são idênticos
  aos da avaliação individual em 100% dos casos.
- **SC-003**: Duas execuções para a mesma data, versão do modelo e fotografia produzem resultado e
  relatório idênticos em 100% das vezes, sem linhas duplicadas.
- **SC-004**: Uma execução interrompida e repetida termina com o mesmo resultado de uma execução
  limpa, sem nenhuma etapa manual.
- **SC-005**: Em toda execução, lidas é igual a gravadas mais rejeitadas, e a soma das faixas é
  igual ao total do relatório.
- **SC-006**: Com 1% de linhas inválidas injetadas, o lote termina, rejeita exatamente essas linhas
  e informa o motivo de cada uma.
- **SC-007**: A consulta analítica escolhida roda pelo menos 5 vezes mais rápido depois da
  otimização, medido sobre a carteira de 100 mil clientes, com o mesmo resultado.

## Assumptions

- Quem usa é um analista de risco ou operador em ambiente local; não há interface web nem
  agendamento nesta etapa, o disparo é manual.
- A exposição é a dívida total registrada na carteira, e a perda dado o inadimplemento é de 100%;
  por isso a inadimplência esperada é PD vezes dívida total. Outras definições ficam para depois.
- O horizonte da PD é de 12 meses, como na API.
- A carteira da etapa 2 (uma linha por cliente) é a única entrada; propostas e decisões do MongoDB
  não são lidas pelo lote.
- O resultado do lote fica em arquivos locais particionados por data de referência, fora do
  controle de versão; o formato e o local são decididos no plano.
- Cada data de referência tem no máximo um resultado válido por versão do modelo.
- O mesmo código de cálculo da API é reutilizado pelo lote, conforme o princípio III da
  constituição; mudar o modelo continua exigindo nova versão.
- CI, Terraform e observabilidade completa ficam para a etapa 4; aqui basta o registro da
  execução e logs estruturados simples.
- Os dados são exclusivamente sintéticos; nada vem de empregador ou cliente de ninguém.
