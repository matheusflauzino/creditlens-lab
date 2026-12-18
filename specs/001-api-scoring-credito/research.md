# Research

## Modelo de score
- **Decision**: scorecard de penalidades lineares com tetos (detalhado em `data-model.md`).
- **Rationale**: transparente, monotônico por construção (FR-007) e gera os fatores direto.
- **Alternatives**: regressão logística treinada em dados sintéticos (coeficientes sem sentido
  real e monotonicidade a garantir à parte); tabela por faixas de valor (saltos nas bordas).

## Conversão em PD
- **Decision**: `PD = 1 / (1 + exp((score - 400) / 100))`, em `Decimal`, 4 casas.
- **Rationale**: decrescente, entre 0 e 1, determinística com `Decimal.exp`.
- **Alternatives**: PD fixa por faixa (menos informativa); `math.exp` (float).

## Dinheiro no JSON
- **Decision**: texto decimal (`"5000.00"`), até 2 casas; número JSON é rejeitado.
- **Rationale**: um número JSON vira `float` no parser, o que a constituição proíbe.
- **Alternatives**: aceitar os dois (mais cômodo, porém passa por `float`).

## Hash dos dados
- **Decision**: SHA-256 do JSON canônico dos dados da proposta (chaves ordenadas, dinheiro com
  2 casas), sem o solicitante.
- **Rationale**: `"5000"` e `"5000.00"` geram o mesmo hash (FR-009, FR-010).
- **Alternatives**: hash do corpo bruto (muda com espaços e ordem).

## Erros de validação
- **Decision**: HTTP 422 com `{"errors": [{"field", "reason"}]}`; validações cruzadas em
  `field_validator`.
- **Rationale**: um `model_validator` posterior não roda quando um campo já falhou, e o FR-003
  pede todos os problemas de uma vez. A validação cruzada roda quando os campos de que depende
  são válidos.
- **Alternatives**: formato padrão do FastAPI (verboso e em inglês).

## Idioma
- **Decision**: código e campos da API em inglês; mensagens e documentação em português.

## Dependências e ambiente
- **Decision**: `uv` com `uv.lock`; imagem `python:3.12-slim`.
- **Rationale**: build reproduzível. A compatibilidade com o PySpark será conferida na etapa 3.
- **Alternatives**: pip com `requirements.txt`; Poetry.

## Verificação na documentação (Pydantic 2.14, via Context7, 2026-12-17)
- **Dinheiro**: em modo estrito, `Decimal` aceita apenas instâncias de `Decimal`, então texto
  seria recusado. **Decision**: modo padrão com um `BeforeValidator` que exige `str` no formato
  `^\d{1,12}(\.\d{1,2})?$`, o mesmo do contrato. Isso também recusa notação como `"1e3"`.
- **Inteiros e booleanos**: **Decision**: `strict=True`, para que `"2"`, `true` como inteiro ou
  `"yes"` como booleano não sejam convertidos.
- **Validação cruzada**: `info.data` só contém campos já validados, na ordem de declaração.
  **Decision**: declarar antes os campos usados na comparação e conferir se estão presentes.
- **Erros no FastAPI**: substituir o tratador de `RequestValidationError` é o caminho documentado.
