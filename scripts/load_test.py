# Нагрузочный тест прокси. Сценарии: simple, burst, sustained, mixed, chaos.
# Запуск: python scripts/load_test.py --scenario sustained --rps 20 --duration 30 --token $TOK

import argparse
import asyncio
import json
import random
import statistics
import time

import httpx


MODELS = ["minimax/minimax-m2.5", "deepseek-chat", "GigaChat"]


def _pick_model(weights: dict[str, float] | None) -> str:
    if not weights:
        return random.choice(MODELS)
    items = list(weights.items())
    total = sum(w for _, w in items)
    r = random.random() * total
    acc = 0.0
    for name, w in items:
        acc += w
        if r <= acc:
            return name
    return items[-1][0]


def _parse_mix(s: str | None) -> dict[str, float] | None:
    if not s:
        return None
    out: dict[str, float] = {}
    for kv in s.split(","):
        kv = kv.strip()
        if not kv:
            continue
        k, v = kv.split(":")
        out[k.strip()] = float(v)
    return out


async def _send(
    client: httpx.AsyncClient, url: str, token: str, model: str, i: int, stream: bool
) -> dict:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": f"Load test #{i}"}],
        "stream": stream,
    }
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    t0 = time.time()
    try:
        if stream:
            async with client.stream(
                "POST",
                f"{url}/v1/chat/completions",
                json=body,
                headers=headers,
                timeout=60.0,
            ) as r:
                status = r.status_code
                first_byte = None
                async for _line in r.aiter_lines():
                    if first_byte is None:
                        first_byte = time.time() - t0
                return {
                    "status_code": status,
                    "duration": time.time() - t0,
                    "model": model,
                    "success": status == 200,
                    "ttft": first_byte,
                }
        else:
            r = await client.post(
                f"{url}/v1/chat/completions", json=body, headers=headers, timeout=60.0
            )
            return {
                "status_code": r.status_code,
                "duration": time.time() - t0,
                "model": model,
                "success": r.status_code == 200,
                "ttft": None,
            }
    except Exception as e:
        return {
            "status_code": 0,
            "duration": time.time() - t0,
            "model": model,
            "success": False,
            "error": str(e),
            "ttft": None,
        }


async def _chaos_toggle(target: str, on: bool) -> None:
    error_rate = 0.9 if on else 0.0
    try:
        async with httpx.AsyncClient(timeout=5.0) as c:
            await c.post(f"{target}/admin/chaos", json={"error_rate": error_rate})
    except Exception as e:
        print(f"[chaos] toggle error: {e}")


async def scenario_burst(args) -> list[dict]:
    barrier = asyncio.Event()
    weights = _parse_mix(args.mix_models)

    async def one(client, i):
        await barrier.wait()
        return await _send(
            client, args.url, args.token, _pick_model(weights), i, stream=args.stream
        )

    async with httpx.AsyncClient(timeout=60.0) as client:
        tasks = [asyncio.create_task(one(client, i)) for i in range(args.requests)]
        await asyncio.sleep(0.2)
        barrier.set()
        return await asyncio.gather(*tasks)


async def scenario_sustained(args, mixed: bool = False) -> list[dict]:
    weights = _parse_mix(args.mix_models)
    interval = 1.0 / args.rps
    deadline = time.time() + args.duration
    results: list[dict] = []

    async with httpx.AsyncClient(timeout=60.0) as client:
        pending: list[asyncio.Task] = []
        i = 0
        next_fire = time.time()
        while time.time() < deadline:
            now = time.time()
            if now >= next_fire:
                stream = (i % 2 == 0) if mixed else args.stream
                pending.append(
                    asyncio.create_task(
                        _send(
                            client,
                            args.url,
                            args.token,
                            _pick_model(weights),
                            i,
                            stream,
                        )
                    )
                )
                i += 1
                next_fire += interval
            else:
                await asyncio.sleep(min(0.005, next_fire - now))
            for t in [t for t in pending if t.done()]:
                results.append(t.result())
                pending.remove(t)
        if pending:
            results.extend(await asyncio.gather(*pending, return_exceptions=False))
    return results


async def scenario_chaos(args) -> list[dict]:
    """sustained + chaos-toggle на середине."""
    target = args.chaos_target
    if not target:
        raise SystemExit("--chaos-target required")

    async def chaos_driver():
        await asyncio.sleep(args.duration / 3)
        print(f"[chaos] enabling error_rate=0.9 on {target}")
        await _chaos_toggle(target, True)
        await asyncio.sleep(args.duration / 3)
        print(f"[chaos] restoring {target}")
        await _chaos_toggle(target, False)

    driver = asyncio.create_task(chaos_driver())
    try:
        return await scenario_sustained(args)
    finally:
        await driver


async def scenario_simple(args) -> list[dict]:
    weights = _parse_mix(args.mix_models)
    sem = asyncio.Semaphore(args.concurrency)

    async def one(client, i):
        async with sem:
            return await _send(
                client,
                args.url,
                args.token,
                _pick_model(weights),
                i,
                stream=args.stream,
            )

    async with httpx.AsyncClient(timeout=60.0) as client:
        tasks = [one(client, i) for i in range(args.requests)]
        return await asyncio.gather(*tasks)


def _report(results: list[dict], total_time: float, out_path: str | None) -> dict:
    successes = [r for r in results if r["success"]]
    durations = sorted(r["duration"] for r in successes)
    n = len(results)

    def pct(p):
        if not durations:
            return 0.0
        k = max(0, min(len(durations) - 1, int(len(durations) * p)))
        return durations[k]

    summary = {
        "total": n,
        "success": len(successes),
        "errors": n - len(successes),
        "duration_s": round(total_time, 3),
        "throughput_rps": round(n / total_time, 2) if total_time else 0.0,
        "latency": {
            "p50": round(pct(0.50), 3),
            "p95": round(pct(0.95), 3),
            "p99": round(pct(0.99), 3),
            "avg": round(statistics.mean(durations), 3) if durations else 0.0,
            "max": round(max(durations), 3) if durations else 0.0,
        },
        "per_model": {},
        "status_codes": {},
    }

    for m in MODELS:
        mr = [r for r in results if r["model"] == m]
        if not mr:
            continue
        ok = [r for r in mr if r["success"]]
        summary["per_model"][m] = {
            "total": len(mr),
            "ok": len(ok),
            "avg_latency": round(statistics.mean([r["duration"] for r in ok]), 3)
            if ok
            else 0.0,
        }
    for r in results:
        c = str(r["status_code"])
        summary["status_codes"][c] = summary["status_codes"].get(c, 0) + 1

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if out_path:
        with open(out_path, "w") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
    return summary


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--token", default="")
    p.add_argument(
        "--scenario",
        choices=["simple", "burst", "sustained", "chaos", "mixed"],
        default="simple",
    )
    p.add_argument("--requests", type=int, default=100)
    p.add_argument("--concurrency", type=int, default=10)
    p.add_argument("--rps", type=float, default=10.0)
    p.add_argument("--duration", type=float, default=20.0)
    p.add_argument("--stream", action="store_true")
    p.add_argument(
        "--mix-models",
        default=None,
    )
    p.add_argument("--chaos-target", default=None, help="URL mock-llm для /admin/chaos")
    p.add_argument("--out", default=None)
    args = p.parse_args()

    t0 = time.time()
    if args.scenario == "simple":
        results = await scenario_simple(args)
    elif args.scenario == "burst":
        results = await scenario_burst(args)
    elif args.scenario == "sustained":
        results = await scenario_sustained(args)
    elif args.scenario == "mixed":
        results = await scenario_sustained(args, mixed=True)
    elif args.scenario == "chaos":
        results = await scenario_chaos(args)
    _report(results, time.time() - t0, args.out)


if __name__ == "__main__":
    asyncio.run(main())
