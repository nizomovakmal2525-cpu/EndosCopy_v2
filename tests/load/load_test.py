from __future__ import annotations

import argparse
import asyncio
import statistics
import time

import httpx


async def request(client: httpx.AsyncClient, url: str) -> tuple[int, float]:
    started = time.perf_counter()
    response = await client.get(url)
    return response.status_code, (time.perf_counter() - started) * 1000


async def run(base_url: str, concurrency: int, total: int) -> None:
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
    async with httpx.AsyncClient(limits=limits, timeout=20) as client:
        semaphore = asyncio.Semaphore(concurrency)

        async def bounded():
            async with semaphore:
                return await request(client, f"{base_url}/health/ready")

        results = await asyncio.gather(*(bounded() for _ in range(total)))
    statuses = [status for status, _ in results]
    latencies = sorted(latency for _, latency in results)
    print(
        {
            "requests": total,
            "concurrency": concurrency,
            "success": sum(status == 200 for status in statuses),
            "p50_ms": statistics.median(latencies),
            "p95_ms": latencies[int(len(latencies) * 0.95) - 1],
            "max_ms": max(latencies),
        }
    )
    if any(status != 200 for status in statuses):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--concurrency", type=int, default=100)
    parser.add_argument("--total", type=int, default=1000)
    args = parser.parse_args()
    asyncio.run(run(args.base_url, args.concurrency, args.total))
