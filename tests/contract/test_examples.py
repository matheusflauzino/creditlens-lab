"""Os exemplos do Swagger precisam continuar dando o resultado que o título promete."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from creditlens.api.examples import PROPOSAL_EXAMPLES

EXPECTED = {
    "bom_pagador": (1000, "A"),
    "renda_media_com_atrasos": (696, "B"),
    "alto_comprometimento": (568, "C"),
    "risco_elevado": (412, "D"),
    "sem_historico": (900, "A"),
    "parcelas_acima_da_renda": (185, "E"),
    "inadimplente_em_aberto": (349, "E"),
}


def test_every_example_is_covered() -> None:
    assert set(PROPOSAL_EXAMPLES) == {*EXPECTED, "proposta_invalida"}


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_example_result(client: TestClient, name: str) -> None:
    response = client.post("/v1/evaluations", json=PROPOSAL_EXAMPLES[name]["value"])
    assert response.status_code == 200
    body = response.json()
    assert (body["score"], body["band"]) == EXPECTED[name]


def test_invalid_example_lists_all_problems(client: TestClient) -> None:
    response = client.post("/v1/evaluations", json=PROPOSAL_EXAMPLES["proposta_invalida"]["value"])
    assert response.status_code == 422
    fields = {e["field"] for e in response.json()["errors"]}
    assert fields == {"monthly_income", "past_defaults", "worst_delay_days_24m"}


def test_examples_are_published_in_openapi(client: TestClient) -> None:
    spec: dict[str, Any] = client.get("/openapi.json").json()
    content = spec["paths"]["/v1/evaluations"]["post"]["requestBody"]["content"]
    assert set(content["application/json"]["examples"]) == set(PROPOSAL_EXAMPLES)
