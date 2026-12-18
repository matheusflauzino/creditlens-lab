"""Teste de carga: 20 solicitações simultâneas, p95 abaixo de 1 segundo (SC-001, SC-004, SC-005).

Mede o POST de avaliação e, com os ids devolvidos, o GET da decisão e o GET da carteira.
Uso: uv run python scripts/load_test.py [URL_BASE]   (padrão: http://localhost:8000)
Só usa a biblioteca padrão e propostas sintéticas com semente fixa.
"""

import json
import statistics
import sys
import time
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from creditlens.synthetic.generator import generate_proposals, to_payload

CONCURRENCY = 20
REQUESTS = 400
SEED = 20261217
LIMIT_SECONDS = 1.0


def _timed(request: urllib.request.Request, expected_status: int) -> tuple[float, Any]:
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=10) as response:
        body = json.loads(response.read())
        status = response.status
    elapsed = time.perf_counter() - start
    if status != expected_status:
        raise RuntimeError(f"esperava {expected_status}, veio {status}")
    return elapsed, body


def _post(url: str, body: bytes) -> tuple[float, Any]:
    request = urllib.request.Request(
        url, data=body, headers={"content-type": "application/json"}, method="POST"
    )
    return _timed(request, 201)


def _get(url: str) -> tuple[float, Any]:
    return _timed(urllib.request.Request(url), 200)


def _p95(latencies: list[float]) -> float:
    ordered = sorted(latencies)
    return ordered[int(len(ordered) * 0.95) - 1]


def _run[T](
    pool: ThreadPoolExecutor, call: Callable[[T], tuple[float, Any]], items: list[T]
) -> tuple[list[float], list[Any]]:
    results = list(pool.map(call, items))
    return [r[0] for r in results], [r[1] for r in results]


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
    bodies = [
        json.dumps(to_payload(data, customer_id=f"carga-{index:04d}")).encode()
        for index, data in enumerate(generate_proposals(REQUESTS, SEED))
    ]
    with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        post_times, decisions = _run(pool, lambda b: _post(f"{base}/v1/evaluations", b), bodies)
        get_times, _ = _run(
            pool, lambda d: _get(f"{base}/v1/decisions/{d['decision_id']}"), decisions
        )
        portfolio_times, _ = _run(
            pool, lambda d: _get(f"{base}/v1/customers/{d['customer_id']}/portfolio"), decisions
        )

    print(f"{REQUESTS} solicitações por rota, {CONCURRENCY} simultâneas")
    ok = True
    for name, times in (
        ("POST /v1/evaluations", post_times),
        ("GET  /v1/decisions/{id}", get_times),
        ("GET  /v1/customers/{id}/portfolio", portfolio_times),
    ):
        p95 = _p95(times)
        ok = ok and p95 < LIMIT_SECONDS
        print(f"{name}: mediana {statistics.median(times) * 1000:.1f} ms, p95 {p95 * 1000:.1f} ms")
    print("OK" if ok else f"FALHOU: p95 acima de {LIMIT_SECONDS} s")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
