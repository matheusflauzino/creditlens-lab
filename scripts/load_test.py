"""Teste de carga do SC-001: 20 solicitações simultâneas, p95 abaixo de 1 segundo.

Uso: uv run python scripts/load_test.py [URL_BASE]   (padrão: http://localhost:8000)
Só usa a biblioteca padrão e propostas sintéticas com semente fixa.
"""

import json
import statistics
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from creditlens.synthetic.generator import generate_proposals, to_payload

CONCURRENCY = 20
REQUESTS = 400
SEED = 20261217
LIMIT_SECONDS = 1.0


def _call(url: str, body: bytes) -> float:
    request = urllib.request.Request(
        url, data=body, headers={"content-type": "application/json"}, method="POST"
    )
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=10) as response:
        response.read()
    return time.perf_counter() - start


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
    bodies = [json.dumps(to_payload(data)).encode() for data in generate_proposals(REQUESTS, SEED)]
    with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        latencies = sorted(pool.map(lambda b: _call(f"{base}/v1/evaluations", b), bodies))
    p95 = latencies[int(len(latencies) * 0.95) - 1]
    print(f"{REQUESTS} solicitações, {CONCURRENCY} simultâneas")
    print(f"mediana {statistics.median(latencies) * 1000:.1f} ms, p95 {p95 * 1000:.1f} ms")
    ok = p95 < LIMIT_SECONDS
    print("OK" if ok else f"FALHOU: p95 acima de {LIMIT_SECONDS} s")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
