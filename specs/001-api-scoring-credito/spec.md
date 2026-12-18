# Feature Specification: API de Scoring de Crédito

**Feature Branch**: `001-api-scoring-credito`

**Created**: 2026-12-17

**Status**: Draft

**Input**: User description: "API de scoring de crédito: recebe uma proposta fictícia (renda, dívidas, histórico) e devolve score, faixa de A a E e PD estimada."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Avaliar uma proposta (Priority: P1)

Um sistema solicitante (ou um analista, por meio dele) envia uma proposta fictícia e recebe na
mesma resposta o score, a faixa de risco (A a E) e a probabilidade de inadimplência (PD) estimada.

**Why this priority**: é o produto mínimo; sem a avaliação não há nada a auditar nem a recalcular.

**Independent Test**: enviar uma proposta válida e conferir que score, faixa e PD voltam dentro
dos intervalos definidos e coerentes entre si.

**Acceptance Scenarios**:

1. **Given** uma proposta válida, **When** ela é enviada, **Then** a resposta traz score de 0 a
   1000, a faixa correspondente ao score e uma PD entre 0 e 1.
2. **Given** a mesma proposta enviada duas vezes com a mesma versão do modelo, **When** as
   respostas são comparadas, **Then** score, faixa, PD e hash dos dados são idênticos.
3. **Given** duas propostas iguais exceto por mais dívida na segunda, **When** ambas são
   avaliadas, **Then** o score da segunda não é maior que o da primeira.
4. **Given** uma proposta com inadimplência em aberto, **When** ela é avaliada, **Then** a faixa
   é E, qualquer que seja a renda.

---

### User Story 2 - Recusar dados inválidos com clareza (Priority: P2)

Quando a proposta está incompleta ou incoerente, o solicitante recebe a lista do que corrigir, e
nenhum score é calculado.

**Why this priority**: um score sobre dado ruim é pior que nenhum score.

**Independent Test**: enviar propostas com um defeito cada e conferir o erro indicado.

**Acceptance Scenarios**:

1. **Given** uma proposta sem um campo obrigatório, **When** ela é enviada, **Then** o erro
   nomeia o campo e nenhuma decisão é gerada.
2. **Given** uma proposta com vários campos inválidos, **When** ela é enviada, **Then** todos os
   problemas são listados na mesma resposta.

---

### User Story 3 - Entender e rastrear a decisão (Priority: P3)

O analista vê quais fatores mais pesaram no score e consegue identificar qual modelo e quais
dados produziram o resultado.

**Why this priority**: torna a decisão explicável e prepara a auditoria da próxima etapa.

**Independent Test**: avaliar uma proposta e conferir os fatores e os dados de rastreio.

**Acceptance Scenarios**:

1. **Given** uma avaliação concluída, **When** o analista lê a resposta, **Then** vê o
   identificador da decisão, quem pediu, quando, a versão do modelo e o hash dos dados.
2. **Given** uma proposta com atrasos recentes, **When** ela é avaliada, **Then** os atrasos
   aparecem entre os fatores que reduziram o score.

### Edge Cases

- Renda zero ou negativa: proposta rejeitada.
- Valores negativos em dívidas, parcelas ou contagens de atraso: proposta rejeitada.
- Parcelas mensais maiores que a renda: proposta aceita e avaliada como risco alto.
- Cliente sem histórico (zero meses de relacionamento e nenhum atraso): avaliado, com o fator
  "histórico curto".
- Histórico incoerente (maior atraso acima de zero com nenhum atraso registrado): rejeitado.
- Parcelas mensais maiores que zero com saldo devedor zero: rejeitado.
- Campos não previstos, como nome ou documento: proposta rejeitada.
- Scores exatamente nos limites de faixa (349/350, 499/500, 649/650, 799/800): cada um pertence a
  uma única faixa.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: O sistema MUST aceitar uma proposta com: renda mensal; saldo devedor total; soma
  das parcelas mensais de dívidas; meses de histórico de crédito; número de atrasos acima de 30
  dias nos últimos 24 meses; maior atraso em dias nos últimos 24 meses; número de inadimplências
  anteriores já quitadas; e se há inadimplência em aberto.
- **FR-002**: Toda proposta MUST identificar o solicitante.
- **FR-003**: O sistema MUST validar a proposta antes de calcular, rejeitar as inválidas
  (incluindo os casos de Edge Cases) e informar todos os campos com problema e o motivo.
- **FR-004**: O sistema MUST devolver um score inteiro de 0 a 1000, em que maior significa menor
  risco.
- **FR-005**: O sistema MUST derivar a faixa do score: A de 800 a 1000; B de 650 a 799; C de 500
  a 649; D de 350 a 499; E de 0 a 349.
- **FR-006**: O sistema MUST devolver uma PD de 12 meses entre 0 e 1 que nunca aumenta quando o
  score aumenta.
- **FR-007**: Mantidos os demais dados, mais dívida, mais parcela, mais atraso ou mais
  inadimplências MUST NOT aumentar o score; mais renda ou mais histórico MUST NOT reduzi-lo.
- **FR-008**: Uma proposta com inadimplência em aberto MUST resultar em faixa E.
- **FR-009**: Os mesmos dados com a mesma versão do modelo MUST produzir o mesmo score, faixa,
  PD, fatores e hash.
- **FR-010**: Cada decisão MUST informar identificador único, solicitante, data e hora, versão do
  modelo e hash dos dados de entrada. O hash MUST NOT depender do solicitante nem do momento.
- **FR-011**: Cada decisão MUST listar até 3 fatores que mais reduziram o score, em linguagem
  compreensível; sem fatores de redução, a lista vem vazia.
- **FR-012**: Cada resposta MUST indicar que o resultado é ilustrativo e não serve para decisão
  real de crédito.

### Key Entities

- **Proposta**: dados financeiros e de histórico informados para avaliação, sem identificação
  pessoal.
- **Decisão**: resultado de uma avaliação: score, faixa, PD, fatores e dados de rastreio; ligada
  a uma proposta e a uma versão do modelo.
- **Versão do modelo**: conjunto identificado de regras de score e de conversão em PD.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 95% das avaliações respondem em menos de 1 segundo com 20 solicitações simultâneas.
- **SC-002**: Em 1.000 propostas sintéticas reavaliadas, 100% repetem score, faixa, PD, fatores
  e hash.
- **SC-003**: 100% dos casos inválidos listados são rejeitados com o campo e o motivo, sem gerar
  decisão.
- **SC-004**: Nenhuma violação das regras de FR-007 em 1.000 pares de propostas sintéticas.
- **SC-005**: Uma pessoa nova no projeto consegue enviar uma proposta e interpretar a resposta em
  menos de 10 minutos usando só a documentação.

## Assumptions

- O modelo é um conjunto de regras transparente, com parâmetros arbitrários; não é treinado nem
  calibrado com dados reais.
- Há uma única versão de modelo ativa nesta entrega.
- Valores em uma única moeda (BRL).
- Valor e prazo do crédito pedido não fazem parte da proposta nesta versão.
- O solicitante é apenas identificado, não autenticado; o uso é local.
- Fora do escopo: guardar e consultar propostas e decisões (etapa 2), recálculo em lote
  (etapa 3), interface gráfica e aprovação ou recusa automática.
- A constituição exige registrar decisões; nesta etapa elas trazem os dados de rastreio, e a
  gravação durável chega com a persistência.
