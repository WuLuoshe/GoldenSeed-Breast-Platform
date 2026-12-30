"""Loopback benchmark using only the manifest's synthetic fixtures."""
import argparse
import asyncio
import json
import math
import os
import socket
import statistics
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import httpx
import uvicorn

from run_eval import API, BACKEND, HERE, P, environment, llm_env, migrate, require

sys.path[:0] = [str(BACKEND), str(BACKEND / "tests")]
from fake_sglang_server import FakeSGLangServer


@contextmanager
def deployment(api):
    from app.breast_agent import llm
    from app.db import engine
    from app.event_loop import new_loop

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        api.base = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config("app.main:app", log_level="error", access_log=False))

        async def serve():
            try:
                await server.serve(sockets=[sock])
            finally:
                await llm.close_clients()
                await engine.dispose()

        thread = threading.Thread(target=asyncio.run, args=(serve(),), kwargs={"loop_factory": new_loop},
                                  daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started:
                require(thread.is_alive() and time.monotonic() < deadline, "uvicorn startup failed")
                time.sleep(.02)
            yield
        finally:
            server.should_exit = True
            thread.join(15)
            require(not thread.is_alive(), "uvicorn shutdown failed")


QUESTION = "术后随访复查间隔"


def measure(api, ns):
    from app.breast_agent.cache import cache_stats, reset_cache
    from app.breast_kb.retriever import clear_index_cache

    reset_cache()
    clear_index_cache()
    snapshot = api.status(P)["snapshot_id"]
    def ask():
        _, meta, reply = api.ask(P, ns, QUESTION, snap=snapshot)
        require(meta["status"] == 200 and reply["mode"] != "refusal", str(reply))
        return meta["latency_ms"]

    cold = ask()
    before = cache_stats()[ns]
    warm = [ask() for _ in range(20)]
    after = cache_stats()[ns]
    hits = after["hits"] - before["hits"]
    require(before["misses"] == 1 and hits > 0, f"{ns} cache failed")
    return dict(cold_ms=cold, warm_mean_ms=round(statistics.mean(warm), 3),
                cold_hit_rate=before["hits"], warm_hit_rate=hits/len(warm), warm_requests=len(warm),
                stats=after)


async def stress(api, fake):
    samples = []
    errors = []
    async with httpx.AsyncClient(trust_env=False, timeout=30, headers=api.tokens[P]) as client:
        async def worker(w):
            for i in range(40):
                start = time.perf_counter()
                try:
                    res = await client.post(api.base + "/v1/agent/query", json=dict(
                        request_id=f"stress-{w}-{i}", query_mode="kb", question=QUESTION))
                    if res.status_code != 200 or res.json().get("source") != "llm":
                        errors.append(res.status_code)
                except (httpx.HTTPError, ValueError) as exc:
                    errors.append(type(exc).__name__)
                samples.append((time.perf_counter()-start)*1000)
        start = time.perf_counter()
        await asyncio.gather(*(worker(w) for w in range(8)))
        elapsed = time.perf_counter()-start
    samples.sort()
    n = len(samples)
    result = {f"p{p}_ms": round(samples[math.ceil(p*n/100)-1], 3) for p in (50, 95, 99)}
    result.update(workers=8, requests=n, qps=round(n/elapsed, 3), error_rate=len(errors)/n,
                  peak_concurrency=fake.peak_concurrency, distinct_ports=len(fake.client_ports),
                  provider_requests=len(fake.requests), prefix_variants=fake.prefix_variants)
    require(not errors and n == len(fake.requests) == 320 and fake.peak_concurrency >= 2
            and len(fake.client_ports) < n, str((result, errors[:5])))
    return result


def benchmark(api):
    report = {ns: measure(api, ns) for ns in ("kb", "patient")}
    os.environ.update(AGENT_LLM_STRUCTURED_MODE="json_schema", AGENT_CACHE_ENABLED="0")
    for scenario in ("ok", "unsupported_json_schema", "slow"):
        with FakeSGLangServer(scenario) as fake:
            os.environ.update(llm_env(fake.base_url, "demo", "fake", True))
            if scenario == "slow":
                report["concurrency"] = asyncio.run(stress(api, fake))
                continue
            _, _, reply = api.ask(P, "kb", QUESTION)
            statuses = [r["status"] for r in fake.requests]
            require(reply.get("source") == "llm" and fake.structured_attempts == 1
                    and statuses == ([200] if scenario == "ok" else [400, 200]), str((reply, statuses)))
            report[scenario] = dict(structured=fake.structured_attempts, plain=fake.plain_attempts,
                                    statuses=statuses, source=reply["source"])
    return dict(report, assertions_passed=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    manifest = json.loads((HERE / "dataset_manifest.json").read_text("utf8"))
    with tempfile.TemporaryDirectory() as folder, httpx.Client(trust_env=False, timeout=30) as client:
        tmp = Path(folder)
        env = environment(tmp)
        migrate(tmp, env)
        api = API(client, tmp, manifest)
        with patch.dict(os.environ, env, clear=True), deployment(api):
            api.seed(env)
            report = benchmark(api)
    output = json.dumps(report, indent=2)
    print(output)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(output + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
