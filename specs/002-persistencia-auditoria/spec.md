# Feature Specification: Persistência e Auditoria

**Feature Branch**: `002-persistencia-auditoria`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "Persistência e auditoria: gravar cada proposta e cada decisão de scoring, com histórico imutável (quem pediu, quando, versão do modelo e hash dos dados), e permitir consultar uma decisão pelo seu identificador e listar o histórico de uma proposta. Propostas e decisões ficam em MongoDB. A carteira de clientes avaliados fica em tabelas relacionais no Postgres, preparada para o batch da etapa 3"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Registrar cada avaliação de forma auditável (Priority: P1)

Quando um solicitante avalia uma proposta, o sistema grava a proposta e a decisão antes de
devolver o resultado. O registro guarda quem pediu, quando, a versão do modelo e o hash dos
dados, e nunca é alterado nem apagado.

**Why this priority**: sem registro não há rastreabilidade; é o que fecha o princípio III da
constituição e o que as demais histórias consultam.

**Independent Test**: avaliar uma proposta, reiniciar o sistema e conferir que a proposta e a
decisão continuam registradas, com os mesmos valores devolvidos na resposta.

**Acceptance Scenarios**:

1. **Given** uma proposta válida, **When** ela é avaliada, **Then** a resposta traz o
   identificador da proposta e o da decisão, e ambas ficam registradas com o conteúdo devolvido.
2. **Given** uma avaliação concluída, **When** o sistema é reiniciado, **Then** a proposta e a
   decisão continuam registradas, sem alteração.
3. **Given** que o registro não pode ser gravado, **When** uma proposta é avaliada, **Then** o
   solicitante recebe um erro de indisponibilidade e nenhuma decisão é devolvida.
4. **Given** uma proposta inválida, **When** ela é enviada, **Then** é rejeitada como antes e
   nada é registrado.
5. **Given** registros existentes, **When** se procura alguma forma de alterá-los ou apagá-los
   pelo sistema, **Then** ela não existe.

---

### User Story 2 - Consultar uma decisão pelo identificador (Priority: P2)

Um analista informa o identificador de uma decisão e vê exatamente o que foi decidido, com a
proposta que a originou, quem pediu, quando, a versão do modelo e o hash dos dados.

**Why this priority**: é como a rastreabilidade vira útil na prática: explicar uma decisão
passada.

**Independent Test**: avaliar uma proposta e consultar a decisão pelo identificador devolvido;
o conteúdo deve ser idêntico ao da avaliação.

**Acceptance Scenarios**:

1. **Given** uma decisão registrada, **When** ela é consultada pelo identificador, **Then** são
   devolvidos score, faixa, PD, fatores, solicitante, data, versão do modelo, hash e os dados da
   proposta de origem.
2. **Given** um identificador que não existe, **When** é consultado, **Then** o resultado é
   "não encontrado".
3. **Given** um identificador em formato inválido, **When** é consultado, **Then** o pedido é
   rejeitado com a explicação do problema.

---

### User Story 3 - Listar o histórico de uma proposta (Priority: P2)

O analista informa o identificador de uma proposta e vê todas as decisões tomadas sobre ela, da
mais antiga para a mais recente.

**Why this priority**: mostra como a decisão evoluiu e permite comparar versões do modelo.

**Independent Test**: avaliar uma proposta, pedir uma nova avaliação (história 4) e listar o
histórico; as duas decisões devem aparecer em ordem.

**Acceptance Scenarios**:

1. **Given** uma proposta com duas decisões, **When** o histórico é listado, **Then** as duas
   aparecem, da mais antiga para a mais recente, com solicitante, data e versão do modelo.
2. **Given** uma proposta que nunca foi registrada, **When** o histórico é pedido, **Then** o
   resultado é "não encontrado".

---

### User Story 4 - Reavaliar uma proposta registrada (Priority: P3)

O solicitante pede uma nova avaliação de uma proposta já registrada, com os dados originais e o
modelo em vigor. Isso cria uma nova decisão no histórico, sem tocar nas anteriores.

**Why this priority**: é o que dá sentido ao histórico e prepara a comparação entre versões do
modelo, mas a base funciona sem isso.

**Independent Test**: reavaliar uma proposta e conferir que há uma nova decisão, que as
anteriores seguem iguais e que, com o mesmo modelo, o resultado se repete.

**Acceptance Scenarios**:

1. **Given** uma proposta registrada, **When** é reavaliada, **Then** nasce uma decisão nova,
   com novo identificador, solicitante e data, e as anteriores permanecem intactas.
2. **Given** a mesma versão do modelo, **When** a proposta é reavaliada, **Then** score, faixa,
   PD, fatores e hash coincidem com os da decisão anterior.
3. **Given** uma proposta que não existe, **When** a reavaliação é pedida, **Then** o resultado
   é "não encontrado" e nada é registrado.

---

### User Story 5 - Manter a carteira de clientes avaliados (Priority: P2)

Cada cliente avaliado tem uma posição na carteira com seus dados financeiros mais recentes e a
decisão mais recente. A posição acompanha cada nova decisão, e a carteira pode ser lida em
conjunto pelo processamento em lote da próxima etapa.

**Why this priority**: sem a carteira o recálculo em lote não tem o que ler; é a ponte para a
etapa 3.

**Independent Test**: avaliar duas propostas do mesmo cliente e uma de outro; a carteira deve
ter duas posições, e a do primeiro cliente deve refletir a segunda avaliação.

**Acceptance Scenarios**:

1. **Given** um cliente nunca avaliado, **When** uma proposta dele é avaliada, **Then** ele passa
   a ter uma posição na carteira com os dados e a decisão dessa avaliação.
2. **Given** um cliente já na carteira, **When** ele é avaliado de novo, **Then** a posição passa
   a refletir a decisão mais recente, sem criar uma segunda posição.
3. **Given** a posição de um cliente, **When** ela é consultada, **Then** traz faixa, score, PD,
   versão do modelo, data e identificador da decisão mais recente.
4. **Given** um cliente que nunca foi avaliado, **When** sua posição é consultada, **Then** o
   resultado é "não encontrado".
5. **Given** o histórico de decisões, **When** a carteira é refeita só a partir dele, **Then** o
   resultado é igual à carteira existente.

### Edge Cases

- Duas avaliações simultâneas do mesmo cliente: a posição final reflete a decisão de data mais
  recente, nunca uma mistura das duas.
- Falha ao atualizar a carteira depois de registrar a decisão: a decisão permanece registrada e
  é devolvida; a carteira fica desatualizada para aquele cliente até a próxima avaliação ou
  reconstrução.
- Proposta sem identificador de cliente: rejeitada na validação.
- Identificador de cliente fora do formato permitido (vazio, longo demais ou com caracteres
  como pontos e barras, comuns em documentos pessoais): rejeitado na validação.
- Reavaliação de uma proposta com versão de modelo diferente da original: gera nova decisão com
  a versão em vigor; a decisão antiga mantém a sua.
- Histórico muito longo: a listagem devolve todas as decisões, em ordem estável.
- Mesmo conteúdo enviado duas vezes como propostas novas: são duas propostas distintas, com o
  mesmo hash de dados.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A proposta MUST incluir um identificador de cliente opaco e fictício (1 a 64
  caracteres: letras, números, hífen e sublinhado), além dos campos já existentes.
- **FR-002**: Toda avaliação bem-sucedida MUST registrar a proposta recebida e a decisão
  correspondente antes de devolver o resultado.
- **FR-003**: Cada proposta registrada MUST ter identificador único, e a resposta da avaliação
  MUST informá-lo junto com o identificador da decisão.
- **FR-004**: Cada decisão registrada MUST guardar identificador, proposta de origem, cliente,
  solicitante, data e hora (UTC), versão do modelo, hash dos dados, score, faixa, PD e fatores.
- **FR-005**: O sistema MUST NOT oferecer qualquer operação que altere ou apague propostas ou
  decisões registradas.
- **FR-006**: Se a decisão não puder ser registrada, o sistema MUST responder com erro de
  indisponibilidade e MUST NOT devolver decisão.
- **FR-007**: Propostas rejeitadas na validação MUST NOT ser registradas.
- **FR-008**: O sistema MUST permitir consultar uma decisão pelo identificador, devolvendo o seu
  registro completo e os dados da proposta de origem, ou "não encontrado".
- **FR-009**: O sistema MUST permitir listar as decisões de uma proposta, da mais antiga para a
  mais recente, ou "não encontrado" se a proposta não existir.
- **FR-010**: O sistema MUST permitir reavaliar uma proposta registrada, informando o
  solicitante, criando uma nova decisão com os dados originais e o modelo em vigor.
- **FR-011**: Uma reavaliação com a mesma versão do modelo MUST produzir o mesmo score, faixa,
  PD, fatores e hash da decisão anterior.
- **FR-012**: O sistema MUST manter uma carteira com uma posição por cliente avaliado, guardando
  os dados financeiros da proposta mais recente e a decisão mais recente (identificador, score,
  faixa, PD, versão do modelo e data).
- **FR-013**: Cada nova decisão MUST atualizar a posição do cliente correspondente, sem duplicá-la.
- **FR-014**: Em avaliações simultâneas do mesmo cliente, a posição MUST refletir a decisão de
  data mais recente.
- **FR-015**: O sistema MUST permitir consultar a posição de um cliente na carteira, ou "não
  encontrado".
- **FR-016**: A carteira MUST poder ser reconstruída apenas a partir do histórico de decisões e
  propostas, com resultado igual ao da carteira existente.
- **FR-017**: A carteira MUST ser organizada de forma que o processamento em lote da etapa 3
  consiga ler todos os clientes, com dados financeiros e decisão atual, sem depender de consultas
  individuais por cliente.
- **FR-018**: Toda a informação registrada MUST ser fictícia, sem dados pessoais reais.
- **FR-019**: O hash dos dados MUST continuar não dependendo do solicitante, do cliente nem do
  horário, e as regras de validação e de cálculo da etapa 1 MUST permanecer iguais.

### Key Entities

- **Proposta registrada**: dados financeiros recebidos, mais identificador da proposta, cliente,
  solicitante da primeira avaliação, data de recebimento e hash dos dados. Imutável.
- **Decisão registrada**: resultado de uma avaliação, ligada a uma proposta e a um cliente, com
  solicitante, data, versão do modelo e hash. Imutável; uma proposta tem uma ou mais decisões.
- **Posição na carteira**: situação atual de um cliente: dados financeiros da proposta mais
  recente e dados da decisão mais recente. É derivada do histórico e se atualiza a cada decisão.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Em 1.000 avaliações sintéticas, 100% das decisões devolvidas podem ser consultadas
  depois pelo identificador, com conteúdo idêntico ao devolvido.
- **SC-002**: Após reiniciar o sistema, 100% das propostas e decisões registradas continuam
  disponíveis e inalteradas.
- **SC-003**: Em testes com falha injetada no registro, 0 decisões são devolvidas sem terem sido
  registradas.
- **SC-004**: 95% das avaliações respondem em menos de 1 segundo com 20 solicitações simultâneas,
  mesmo com o registro ativo.
- **SC-005**: 95% das consultas de decisão, de histórico e de posição respondem em menos de 1
  segundo.
- **SC-006**: Em 1.000 clientes sintéticos com várias avaliações cada, a carteira reflete a decisão
  mais recente de 100% deles, e a carteira reconstruída só pelo histórico é idêntica.
- **SC-007**: Em 100 reavaliações com o mesmo modelo, 100% repetem score, faixa, PD, fatores e hash.
- **SC-008**: Uma pessoa nova no projeto consegue avaliar uma proposta, achar a decisão e ver o
  histórico em menos de 10 minutos usando só a documentação.

## Assumptions

- A constituição já define a tecnologia: MongoDB guarda as propostas e as decisões (registro
  auditável) e Postgres guarda a carteira. A escolha de estrutura interna fica para o plano.
- O identificador de cliente é um campo novo e obrigatório da proposta. Isso altera o contrato
  da etapa 1; como ainda não há consumidores, não há compatibilidade a preservar, mas testes e
  exemplos do Swagger precisam ser atualizados.
- O valor e o prazo do crédito pedido continuam fora da proposta.
- O solicitante é identificado, não autenticado, como na etapa 1.
- Cada envio de proposta cria uma nova proposta registrada; só a reavaliação acrescenta decisões
  a uma proposta existente.
- O registro auditável é a fonte da verdade, e a carteira é uma projeção dele.
- Fora do escopo: o recálculo em lote e o relatório (etapa 3), CI, Terraform e observabilidade
  (etapa 4), autenticação, paginação avançada, busca por filtros e exclusão de dados.
- O ambiente local passa a precisar dos dois bancos, subidos junto com a API pelo Docker Compose.
