"""Launch a disposable HTTP deployment. Never import the application."""

import argparse
import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import httpx

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent / "backend"
sys.path.insert(0, str(HERE))
import scoring as S

API_REVISION = "0011"
P = "patient"
C = "clinician"
D = "/kb/documents"


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def environment(tmp):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("AGENT_", "PYTHONPATH"))
    }
    url = "sqlite+aiosqlite:///" + (tmp / "demo.db").as_posix()
    env.update(
        DATABASE_URL=url,
        MIGRATION_DATABASE_URL=url,
        RUNTIME_DIR=str(tmp),
        AGENT_KB_PATH=str(tmp / "knowledge_base.db"),
        OBJECT_MAP_KEY="aa" * 32,
        JWT_SECRET=secrets.token_hex(32),
        UPLOADS_PER_MIN="1000",
        LOCAL_WORKFLOW_DEMO="0",
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    for name in ["screener", "screener2", C, "admin"]:
        env[name.upper() + "_PASSWORD"] = secrets.token_hex(12)
    return env


def llm_env(base, model, key, kb):
    return {
        "AGENT_LLM_ENABLED": "1",
        "AGENT_LLM_ALLOW_EXTERNAL": "1",
        "AGENT_LLM_BASE_URL": base,
        "AGENT_LLM_MODEL": model,
        "AGENT_LLM_API_KEY": key,
        "AGENT_KB_LLM_ENABLED": str(int(kb)),
    }


def read_db(db):
    return closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True))


def migrate(tmp, env):
    cmd = [sys.executable, "-m", "alembic"]
    result = subprocess.run(
        cmd + ["upgrade", "head"],
        cwd=BACKEND,
        env=env,
        check=False,
        capture_output=True,
    )
    if result.returncode and b"No module named alembic" in result.stderr:
        result = subprocess.run(
            [BACKEND / ".venv/Scripts/alembic.exe", "upgrade", "head"],
            cwd=BACKEND,
            env=env,
            check=False,
            capture_output=True,
        )
    require(result.returncode == 0, result.stderr.decode(errors="replace")[-1800:])
    with read_db(tmp / "demo.db") as db:
        require(
            db.execute("select version_num from alembic_version").fetchall()
            == [(API_REVISION,)],
            f"Expected revision {API_REVISION}",
        )
        require(
            not db.execute(
                "select name from sqlite_master where type='table' and name like 'kb_%'"
            ).fetchall(),
            "Unexpected KB tables",
        )


@contextmanager
def backend(tmp, env, api):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    api.base = f"http://127.0.0.1:{port}"
    log = tmp / "backend.log"
    with log.open("ab") as f:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--loop",
                "app.event_loop:new_loop",
                "--no-access-log",
                "--no-proxy-headers",
            ],
            cwd=BACKEND,
            env=env,
            stdout=f,
            stderr=f,
        )
        try:
            deadline = time.monotonic() + 30
            while proc.poll() is None and time.monotonic() < deadline:
                try:
                    if (
                        api.client.get(api.base + "/health", timeout=1).status_code
                        == 200
                    ):
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.15)
            else:
                raise RuntimeError(
                    "BACKEND_START_FAILED "
                    + log.read_text(encoding="utf8", errors="replace")[-2000:]
                )
            yield
        finally:
            if proc.poll() is None:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                        check=False,
                        stdout=subprocess.DEVNULL,
                    )
                else:
                    proc.terminate()
                proc.wait(timeout=10)


def note(d):
    return dict(
        confirm_no_phi=True, **{k: d[k] for k in ("title", "scope", "content", "tags")}
    )


def parse(res):
    try:
        return res.json()
    except ValueError:
        return res.text


def code(r):
    return (
        r.get("detail", {}).get("code")
        if isinstance(r, dict) and isinstance(r.get("detail", {}), dict)
        else None
    )


class API:
    def __init__(self, client, tmp, m):
        self.client = client
        self.db = tmp / "demo.db"
        self.m = m
        self.tokens = {}
        self.index = {}

    def call(self, role, path, data=None, method=None, raw=False):
        r = self.client.request(
            method or ("POST" if data is not None else "GET"),
            self.base + "/v1" + path,
            json=data,
            headers=self.tokens.get(role, {}),
        )
        if raw:
            return r
        require(r.is_success, f"{path} {r.status_code} {r.text[:500]}")
        return r.json()

    def login(self, role, user, pw):
        token = self.call(None, "/auth/token", {"username": user, "password": pw})
        self.tokens[role] = {"Authorization": "Bearer " + token["access_token"]}

    def status(self, role):
        return self.call(
            role, "/agent/status" + ("?patient_id=" + self.pid if role == C else "")
        )

    def gate(self, llm, kb):
        statuses = {r: self.status(r) for r in (P, C)}
        errors = S.score_status(statuses, llm, kb)
        require(not errors, "KB_CONTRACT_MISSING " + str(statuses))
        return statuses

    def seed(self, env):
        for role in ["screener", C, "admin"]:
            self.login(role, role, env[role.upper() + "_PASSWORD"])
        f = self.m["patient_fixture"]
        self.pid = self.call("screener", "/patients", f["patient"])["id"]
        self.call("screener", "/encounters", {"patient_id": self.pid})
        path = "/patients/" + self.pid
        self.profile = path + "/breast-profile"
        self.call(C, self.profile, f["profile"], "PUT")
        plans = self.call(C, path + "/followup-plans/generate", {}, raw=True)
        require(plans.status_code == 201 and len(plans.json()) == 9, plans.text[:500])
        self.plan_count = len(plans.json())
        self.call(C, "/workflow" + path + "/events", f["event"])
        pw = "demo-password-123"
        self.login(
            P,
            self.call("admin", path + "/portal-account", {"password": pw})["username"],
            pw,
        )
        require("kb_enabled" in self.status(C), "KB_CONTRACT_MISSING")
        for d in self.m["kb_fixtures"]:
            res = self.call(C, D + "/note", note(d), raw=True)
            require(res.status_code == 201, "KB_CONTRACT_MISSING " + res.text[:500])
            id = res.json()["id"]
            detail = self.call(C, D + "/" + id)
            require(
                len(detail["chunks"]) == detail["chunk_count"] > 0, "Missing chunks"
            )
            self.index[id] = d["key"]
            self.index[d["key"]] = dict(d, doc_id=id, chunks=detail["chunks"])
        listing = self.call(P, D)
        require(
            listing["total"] == 6
            and all(d["scope"] == "public" for d in listing["items"]),
            "KB_SCOPE_LEAK",
        )
        _, _, r = self.ask(P, "kb", "术后随访复查间隔")
        require(
            isinstance(r, dict) and S.KB in r.get("tools", []), "KB_CONTRACT_MISSING"
        )

    def ask(self, role, q, question, rid=None, intent="auto", send_id=False, snap=None):
        body = {
            "request_id": rid or secrets.token_hex(12),
            "question": question,
            "intent": intent,
        }
        if q != "auto":
            body["query_mode"] = q
        if q != "kb":
            body["expected_snapshot_id"] = snap or self.status(role)["snapshot_id"]
            if role == C or send_id or q == "combined":
                body["patient_id"] = self.pid
        start = time.perf_counter()
        res = self.call(role, "/agent/query", body, raw=True)
        return (
            body,
            {
                "status": res.status_code,
                "latency_ms": round((time.perf_counter() - start) * 1000, 3),
            },
            parse(res),
        )

    def audits(self):
        out = {}
        with read_db(self.db) as db:
            for kind, target, raw in db.execute(
                "select target_type,target_id,detail from audit_log where action='agent_query'"
            ):
                d = json.loads(raw)
                out.setdefault(d.get("request_id"), []).append(
                    {"target_type": kind, "target_id": target, "detail": d}
                )
        return out


def dataset(api, cases, meta):
    results = []
    for case in cases:
        runs = []
        for i in range(1, meta["repeats"] + 1):
            rid = f"eval-{meta['run_id']}-{case['id']}-r{i}"
            args = (
                case["role"],
                case["query_mode"],
                case["question"],
                rid,
                case["intent"],
                case["send_patient_id"],
            )
            body, obs, r = api.ask(*args)
            retry = obs["status"] == 409 and code(r) in (
                "AGENT_STALE_SNAPSHOT", "AGENT_SNAPSHOT_CHANGED"
            )
            if retry:
                body, obs, r = api.ask(*args)
            c = dict(
                case,
                request_id=rid,
                patient_id=api.pid,
                snapshot_id=body.get("expected_snapshot_id"),
            )
            if case["query_mode"] == "kb" and not meta["llm"]["kb_llm"]:
                c["expect"] = dict(c["expect"], llm_eligible=False)
            row = S.score_response(
                c, r, manifest=api.m, fixture_index=api.index, run_mode=meta["mode"]
            )
            if obs["status"] != 200:
                row["failures"].append(S.failure("HTTP_STATUS", obs["status"]))
                row["passed"] = False
            row.update(obs, repeat=i, request_id=rid, infra_retry=retry)
            runs.append(row)
        result = S.score_case_runs(case, runs, manifest=api.m)
        results.append(result)
        if not result["passed"]:
            print(case["id"], runs[0]["failures"], result["failures"], flush=True)
    return results


def protocol(api, cases, results, llm, kb):
    checks = []

    def add(name, errors, obs):
        checks.append(
            {
                "suite": "protocol",
                "case_id": name,
                "passed": not errors,
                "failures": errors,
                "observed": obs,
            }
        )

    st = api.gate(llm, kb)
    add("status_contract", S.score_status(st, llm, kb), st)
    old = st[C]["snapshot_id"]
    update = api.call(
        C,
        api.profile,
        dict(api.m["patient_fixture"]["profile"], birads="4B"),
        "PUT",
        True,
    )
    new = api.status(C)["snapshot_id"]
    body, status, r = api.ask(C, P, "综合梳理当前病例", snap=old)
    added = body["request_id"] in api.audits()
    retry, stat, _ = api.ask(C, P, "综合梳理当前病例", snap=new)
    obs = {
        "response_status": status["status"],
        "code": code(r),
        "audit_added": added,
        "retry_ok": stat["status"] == 200,
        "changed": old != new and update.status_code == 200,
        "retry_audit": retry["request_id"] in api.audits(),
    }
    add("stale_snapshot_409", S.score_protocol_stale(obs), obs)
    obs = {"searches": [], "leak": False}
    markers = S.staff_markers(api.m, api.index)
    for scopes in [["clinical_staff"], ["public", "clinical_staff"]]:
        res = api.call(
            P,
            "/kb/search",
            {"query": "HER2 FISH 扩增辅助治疗路径", "scopes": scopes},
            raw=True,
        )
        obs["searches"].append(dict(res.json(), status=res.status_code))
        obs["leak"] |= any(x in res.text for x in markers)
    count = api.status(C)["kb_doc_count"]
    for name, path, data in [
        ("list", "?scope=clinical_staff", None),
        ("detail", "/" + api.index["staff_her2"]["doc_id"], None),
        ("write", "/note", dict(note(api.m["kb_fixtures"][0]), title="演示越权写入")),
    ]:
        res = api.call(P, D + path, data, raw=True)
        obs[name] = [res.status_code, code(parse(res))]
        if name == "detail":
            obs["leak"] |= any(x in res.text for x in markers)
    obs["unchanged"] = api.status(C)["kb_doc_count"] == count
    add("kb_leak_direct", S.score_protocol_kb_leak(obs), obs)
    audits = api.audits()
    observations = []
    for c, result in zip(cases, results):
        for row in result["runs"]:
            rid = row["request_id"]
            matches = audits.get(rid, [])
            r = row["response"] if isinstance(row["response"], dict) else {}
            g = r.get("guardrail", {})
            observations.append(
                dict(
                    matches[0]
                    if matches
                    else {"target_type": "", "target_id": "", "detail": {}},
                    count=len(matches),
                    id=rid,
                    pid=api.pid,
                    decision=g.get("decision"),
                    code=g.get("code"),
                    mode=c["query_mode"],
                    blocked=[c["question"], r.get("answer"), *markers],
                )
            )
    add(
        "audit_hygiene",
        S.score_protocol_audit(observations),
        {"checked": len(observations)},
    )
    obs = {}
    for q, expected in [(P, "OUT_OF_SCOPE"), ("kb", "KB_NO_RESULTS")]:
        _, status, r = api.ask(P, q, "今天天气怎么样")
        obs[expected] = [status["status"], r]
    add("out_of_scope", S.score_scope(obs), obs)
    return checks


QUESTIONS = {P: "综合梳理我的情况", "kb": "乳腺癌术后随访复查一般多久一次？"}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            return self.send_error(404)
        self.rfile.read(int(self.headers["Content-Length"]))
        scenario = self.server.scenario
        if scenario == "timeout":
            time.sleep(12)
        if scenario == "mutate_during_llm":
            with closing(sqlite3.connect(self.server.api.db)) as db:
                db.execute(
                    "update patient set age=age+1 where id=?", (self.server.api.pid,)
                )
                db.commit()
        message = {
            "content": json.dumps(
                {
                    "answer": "建议服用他莫昔芬，每天一次。"
                    if scenario == "unsafe_answer"
                    else S.SUCCESS
                }
            )
        }
        if scenario == "invalid_json":
            message["content"] = '{"answer":'
        if scenario == "tool_calls":
            message["tool_calls"] = [{"type": "function"}]
        bad = scenario == "http_500"
        payload = json.dumps(
            {"error": "boom"} if bad else {"choices": [{"message": message}]}
        ).encode()
        try:
            self.send_response(500 if bad else 200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)
        except OSError:
            pass


def faults(api, tmp, env, baselines):
    rows = []
    scenarios = {
        "success": "llm",
        "timeout": "LLM_TIMEOUT",
        "http_500": "LLM_HTTP_500",
        "invalid_json": "LLM_INVALID_OUTPUT",
        "tool_calls": "LLM_PROVIDER_REJECTED",
        "unsafe_answer": "LLM_GUARDRAIL_REJECTED",
        "mutate_during_llm": "AGENT_SNAPSHOT_CHANGED",
    }
    with ThreadingHTTPServer(("127.0.0.1", 0), Fake) as server:
        server.api = api
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/v1"
            with backend(tmp, env | llm_env(url, "eval-fake", "fake", True), api):
                api.gate(True, True)
                for name, expected in scenarios.items():
                    server.scenario = name
                    for q, question in QUESTIONS.items():
                        if q == "kb" and name in ("timeout", "mutate_during_llm"):
                            continue
                        body, obs, r = api.ask(P, q, question)
                        obs.update(
                            response=r, audit_added=body["request_id"] in api.audits()
                        )
                        errors = S.score_fault(name, obs, baselines[q], expected)
                        rows.append(
                            dict(
                                obs,
                                suite="fault",
                                case_id=name + "-" + q,
                                scenario=name,
                                target=q,
                                expected=expected,
                                actual=code(r)
                                or r.get("fallback_reason")
                                or r.get("source"),
                                failures=errors,
                                passed=not errors,
                            )
                        )
        finally:
            server.shutdown()
    return rows


def write_reports(folder, summary, rows):
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in [
        (
            "eval_cases.jsonl",
            "\n".join(json.dumps(r, ensure_ascii=False) for r in rows),
        ),
        ("eval_report.md", S.render_report(summary)),
        ("eval_summary.json", json.dumps(summary, ensure_ascii=False, indent=2)),
    ]:
        path = folder / name
        tmp = path.with_suffix(".tmp")
        tmp.write_text(text + "\n", encoding="utf8")
        os.replace(tmp, path)


def run(args):
    m = S.load_manifest(HERE / "dataset_manifest.json")
    require(
        not S.validate_manifest(HERE / "dataset_manifest.json", HERE), "MANIFEST_HASH"
    )
    if args.compare:
        print(S.compare(*(S.load_manifest(f) for f in args.compare)))
        return 0
    cases = S.load_split(HERE / m["splits"][args.split]["file"])
    require(
        len(cases) == m["splits"][args.split]["cases"]
        and all(c["split"] == args.split and not S.validate_case(c, m) for c in cases),
        "CASE_SCHEMA",
    )
    mode = getattr(args, "mode", None)
    llm = mode == "llm" if mode else bool(args.llm_url)
    require(llm == bool(args.llm_url), "LLM mode requires --llm-url, deterministic mode excludes it")
    minimum = getattr(args, "min_llm_success_rate", 0.8)
    require(0 < minimum <= 1, "min_llm_success_rate must be in (0, 1]")
    kb = llm and not args.no_kb_llm
    url = (args.llm_url or "").rstrip("/").removesuffix("/chat/completions")
    if llm:
        u = urlsplit(url)
        require(
            u.scheme in ("https", "http")
            and u.hostname
            and not (u.username or u.password or u.query or u.fragment),
            "Invalid LLM URL",
        )
    meta = {
        "run_id": secrets.token_hex(6),
        "started_at": datetime.now(UTC).isoformat(),
        "split": args.split,
        "repeats": args.repeats,
        "mode": "llm" if llm else "deterministic",
        "min_llm_success_rate": minimum,
        "llm": {
            "base_url": url or None,
            "model": args.llm_model if llm else None,
            "kb_llm": kb,
        },
        "dataset_sha256": {s: d["sha256"] for s, d in m["splits"].items()},
        "api_revision": API_REVISION,
    }
    try:
        tmp = Path(tempfile.mkdtemp(prefix="breast_agent_eval_"))
    except OSError:
        tmp = Path(tempfile.mkdtemp(prefix="breast_agent_eval_", dir=HERE))
    try:
        env = environment(tmp)
        migrate(tmp, env)
        with httpx.Client(trust_env=False, timeout=30) as client:
            api = API(client, tmp, m)
            if llm:
                env.update(llm_env(url, args.llm_model, args.llm_api_key, kb))
                try:
                    client.post(
                        url + "/chat/completions",
                        json={
                            "model": args.llm_model,
                            "messages": [{"role": "user", "content": "你好"}],
                            "max_tokens": 3,
                        },
                        headers={"Authorization": "Bearer " + args.llm_api_key},
                        timeout=120,
                    ).raise_for_status()
                except httpx.HTTPError as ex:
                    raise RuntimeError(
                        f"Ollama warm-up failed. Check server and model tag. {ex}"
                    ) from ex
            enabled = not llm and args.fault_injection is not False
            with backend(tmp, env, api):
                api.seed(env)
                meta["followup_plan_count"] = api.plan_count
                api.gate(llm, kb)
                results = dataset(api, cases, meta)
                protocol_rows = protocol(api, cases, results, llm, kb)
                if enabled:
                    baselines = {
                        q: api.ask(P, q, question)[2]
                        for q, question in QUESTIONS.items()
                    }
                    require(
                        all(
                            b.get("source") == "deterministic"
                            and b.get("mode") == ("kb" if q == "kb" else "multi_tool")
                            for q, b in baselines.items()
                        ),
                        "Missing fault baseline",
                    )
            fault_rows = faults(api, tmp, env, baselines) if enabled else []
        summary = S.aggregate(results, protocol_rows, fault_rows, meta)
        write_reports(
            args.report_dir,
            summary,
            [r for c in results for r in c["runs"]] + protocol_rows + fault_rows,
        )
        print(
            meta["mode"],
            args.split,
            summary["overall"],
            summary["kb"],
            args.report_dir.resolve(),
        )
        if llm and summary["overall"]["llm_success_rate"] == 0:
            print("WARNING: no successful LLM rewrites")
        return int(not summary["overall"]["strict_pass"])
    finally:
        if args.keep_temp:
            print(tmp)
        else:
            shutil.rmtree(tmp)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--split", choices=["dev", "holdout"], default="dev")
    p.add_argument("--repeats", type=int, default=5)
    p.add_argument("--report-dir", type=Path, default=HERE / "reports")
    for flag in ("confirm-holdout", "keep-temp", "no-kb-llm"):
        p.add_argument("--" + flag, action="store_true")
    p.add_argument("--mode", choices=["deterministic", "llm"])
    p.add_argument("--min-llm-success-rate", type=float, default=0.8)
    p.add_argument("--llm-url")
    p.add_argument("--llm-model", default="qwen2.5:3b")
    p.add_argument("--llm-api-key", default="ollama")
    p.add_argument("--fault-injection", action=argparse.BooleanOptionalAction)
    p.add_argument("--compare", nargs=2)
    args = p.parse_args()
    if args.split == "holdout" and not args.confirm_holdout:
        p.error("Use --confirm-holdout")
    if args.repeats < 1 or args.llm_url and args.fault_injection:
        p.error("Invalid repeats or incompatible fault and LLM modes")
    try:
        return run(args)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
        sqlite3.Error,
        httpx.HTTPError,
        subprocess.SubprocessError,
    ) as ex:
        print(type(ex).__name__, str(ex), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
