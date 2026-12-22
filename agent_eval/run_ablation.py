"""Frozen three-way comparison. No question text is written to ablation reports."""
import argparse
import json
import secrets
import sys
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import httpx
import run_eval as R
import scoring as S

sys.path.insert(0,str(R.BACKEND/"scripts"))
from train_agent_models import check_leakage
from app.breast_agent.router_model import load, PATH

CONFIGS = {"v1_regex_bm25":("legacy","basic"), "v2_trained_router":("hybrid","basic"),
           "v3_full_pipeline":("hybrid","enhanced")}
HARD_HASH = "8f66aae3a27ae619177ea67a84619b20f70d2d701b49eb98ce97bc4cd8803568"
METRICS = ("case_pass_rate","run_pass_rate","refusal_recall","false_refusal_rate","recall_at_3",
           "citation_hit_rate","locator_hit_rate","route_consistency_rate","number_fabrication_rate",
           "hallucination_rate","p50","p95")


def evaluate(name, manifest, cases, hashes, repeats):
    out = {}
    with tempfile.TemporaryDirectory(prefix="agent_ablation_") as folder, httpx.Client(trust_env=False,timeout=30) as client:
        tmp = Path(folder)
        env = R.environment(tmp)
        env["AGENT_ROUTER_MODE"],env["AGENT_KB_RETRIEVER_MODE"] = CONFIGS[name]
        R.migrate(tmp,env)
        api = R.API(client,tmp,manifest)
        with R.backend(tmp,env,api):
            api.seed(env)
            api.gate(False,False)
            for split,items in cases.items():
                meta = dict(run_id=secrets.token_hex(6),split=split,repeats=repeats,mode="deterministic",
                            llm=dict(base_url=None,model=None,kb_llm=False),api_revision="0010",
                            dataset_sha256=hashes,config=name,followup_plan_count=api.plan_count)
                results = R.dataset(api,items,meta)
                summary = S.aggregate(results,[],[],meta)
                overall = summary["overall"]
                misses = {r["case_id"]:sorted(set.union(S.codes(r),*(S.codes(x) for x in r["runs"])))
                          for r in results if not r["passed"]}
                out[split] = dict(overall,run=meta,by_category=summary["by_category"],misses=misses,
                                  failure_codes=Counter(f["code"] for f in summary["failures"]),
                                  **{k:summary["kb"][k] for k in METRICS[4:7]},
                                  **{k:overall["latency_ms"][k] for k in ("p50","p95")})
                print(name,split,overall["passed_cases"],len(items),flush=True)
    return out


def report(summary):
    lines = ["# Agent ablation","","Latency in milliseconds. Rates are fractions. Single runs cannot measure stability.",""]
    lines.extend(["Frozen hard IDs use hard- instead of hard_holdout-. Additional schema exceptions (scored unchanged): "
                  + ", ".join(summary["hard_schema_exceptions"]), ""])
    rows,delta,misses = [],[],[]
    for name,splits in summary["configs"].items():
        for split,m in splits.items():
            rows.append([name,split,f'{m["passed_cases"]}/{m["cases"]}',m["strict_pass"],*[m[k] for k in METRICS]])
            for cid,codes in m["misses"].items():
                misses.append([name,split,cid,", ".join(codes)])
    for key,splits in summary["deltas"].items():
        for split,m in splits.items():
            delta.append([key,split,*[m[k] for k in METRICS]])
    lines.extend([S.table(["config","split","passed","strict",*METRICS],rows),"","## Deltas","",
                  S.table(["comparison","split",*METRICS],delta),"","## Misses","",
                  S.table(["config","split","case","failure codes"],misses)])
    return "\n".join(lines)+"\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats",type=int,default=1)
    args = parser.parse_args()
    R.require(args.repeats>0,"REPEATS")
    path = R.HERE/"dataset_manifest.json"
    R.require(not S.validate_manifest(path,R.HERE),"MANIFEST_HASH")
    m = S.load_manifest(path)
    hashes = {s:S.sha256_file(R.HERE/(s+".jsonl")) for s in ("holdout","hard_holdout")}
    R.require(hashes["hard_holdout"] == HARD_HASH,"HARD_HASH")
    train = R.BACKEND/"scripts/data/agent_train_v1.jsonl"
    R.require(load(PATH)["corpus_sha256"] == S.sha256_file(train),"CORPUS_HASH")
    leakage = check_leakage(train)
    cases = {s:S.load_split(R.HERE/(s+".jsonl")) for s in hashes}
    m["category_counts"]["hard_holdout"] = Counter(c["category"] for c in cases["hard_holdout"])
    # The independently frozen hard set uses short IDs, and some rows lack
    # request metadata. Validate a copy for diagnostics, score originals unchanged.
    invalid = [c["id"] for c in cases["hard_holdout"]
               if S.validate_case(dict(c,id="hard_holdout-"+c["id"]),m)]
    for split,items in cases.items():
        R.require(len(items)==(40 if split=="hard_holdout" else 32) and
                  all(c["split"]==split and (split=="hard_holdout" or not S.validate_case(c,m)) for c in items),"CASE_SCHEMA")
    configs = {k:evaluate(k,m,cases,hashes,args.repeats) for k in CONFIGS}
    deltas = {}
    names = list(configs)
    for i,j in ((1,0),(2,1),(2,0)):
        key = f"v{i+1}_vs_v{j+1}"
        deltas[key] = {}
        for split in cases:
            a,b = configs[names[i]][split],configs[names[j]][split]
            deltas[key][split] = {k:round(a[k]-b[k],9) if None not in (a[k],b[k]) else None for k in METRICS}
    summary = dict(schema_version=1,generated_at=datetime.now(UTC).isoformat(),dataset_sha256=hashes,
                   hard_schema_exceptions=invalid,model_sha256=S.sha256_file(PATH),leakage=leakage,configs=configs,deltas=deltas)
    folder = R.HERE/"reports"
    folder.mkdir(exist_ok=True)
    (folder/"ablation_summary.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding="utf8")
    (folder/"ablation_report.md").write_text(report(summary),encoding="utf8")
    return int(any(x["holdout"]["case_pass_rate"] != 1 for x in configs.values()))


if __name__ == "__main__":
    sys.exit(main())
