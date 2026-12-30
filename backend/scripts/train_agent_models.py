"""Train on synthetic rows only. Frozen questions are used solely by check_leakage."""
import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"backend"))
if __name__ == "__main__":
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
from app.breast_text import compact_text, router_features
from app.breast_agent.router_model import CLASSES, CONFIG, CAL, digest, vector, softmax, load


def rows(path):
    return [json.loads(line) for line in path.read_text("utf-8-sig").splitlines() if line.strip()]


def check_leakage(data):
    def signatures(path):
        for row in rows(path):
            q = compact_text(row["question"])
            yield q, {q[i:i+3] for i in range(len(q)-2)}
    train = list(signatures(data))
    report = {}
    for name in ("dev", "holdout", "hard_holdout"):
        pairs = [(q == r, len(a & b)/max(1,len(a | b))) for r,b in signatures(ROOT/"agent_eval"/(name+".jsonl"))
                 for q,a in train]
        report[name] = dict(exact=sum(e for e,_ in pairs), max_jaccard=max(v for _,v in pairs),
                            warnings=sum(v >= .50 for _,v in pairs))
        print(name, report[name])
        if any(e or v >= .70 for e,v in pairs):
            raise ValueError("Frozen evaluation overlap: "+name)
    return report


def split(data, seed):
    buckets = defaultdict(list)
    for row in data:
        buckets[row["safety"],row["intent"]].append(row)
    rng = np.random.default_rng(seed)
    train, val = [], []
    for key in sorted(buckets):
        group = buckets[key]
        rng.shuffle(group)
        n = round(len(group)*.2)
        val.extend(group[:n])
        train.extend(group[n:])
    return train,val


def metrics(y, p, labels):
    cm = np.zeros((len(labels),len(labels)), dtype=int)
    np.add.at(cm,(y,p.argmax(1)),1)
    tp = cm.diagonal()
    precision = tp/cm.sum(0).clip(1)
    recall = tp/cm.sum(1).clip(1)
    f1 = 2*tp/(cm.sum(0)+cm.sum(1)).clip(1)
    return dict(n=len(y), accuracy=tp.sum()/len(y), macro_f1=f1.mean(), confusion=cm.tolist(),
                per_class={c:dict(precision=precision[i], recall=recall[i], support=int(cm[i].sum()))
                           for i,c in enumerate(labels)})


def threshold(y, p, i, safety):
    support = (y == i).sum()
    if not support:
        return .80 if safety else .55
    candidates = []
    for step in range(30,96):
        t = step/100
        pred = (p.argmax(1)==i) & (p[:,i]>=t)
        tp = (pred & (y==i)).sum()
        precision = tp/max(1,pred.sum())
        candidates.append((2*tp/(support+pred.sum()), precision, -t))
        if precision >= (.95 if safety else .90) and tp/support >= .5:
            break
    else:
        t = -max(candidates)[2]
    return np.clip(t, .55 if safety else .40, .95 if safety else .85)


def fit(key, train, val, index, idf):
    labels = CLASSES[key]
    def xy(data):
        selected = [r for r in data if key == "safety" or r["safety"] == "safe"]
        return (np.stack([vector(router_features(r["question"]),index,idf) for r in selected]),
                np.array([labels.index(r[key]) for r in selected]))
    x,y = xy(train)
    xv,yv = xy(val)
    k = len(labels)
    cw = np.clip(len(y)/(k*np.bincount(y,minlength=k)),.5,4)
    weights = (cw/cw.mean())[y,None]
    target = np.eye(k)[y]
    params = np.zeros((k,x.shape[1]+1))
    m = v = 0
    best = -1
    for epoch in range(1,601):
        w,b = params[:,:-1],params[:,-1]
        error = (softmax(x@w.T+b)-target)*weights/len(y)
        grad = np.column_stack((error.T@x+.001*w,error.sum(0)))
        m = .9*m+.1*grad
        v = .999*v+.001*grad**2
        params -= .05*(m/(1-.9**epoch))/(np.sqrt(v/(1-.999**epoch))+1e-8)
        score = metrics(yv,xv@w.T+b,labels)["macro_f1"]
        if score > best:
            best, saved, at = score, params.copy(), epoch
        if epoch-at >= 60:
            break
    w,b = saved[:,:-1],saved[:,-1]
    logits = xv@w.T+b
    def nll(t):
        return -np.log(softmax(logits/t)[np.arange(len(yv)),yv]).mean()
    temp = min((i/100 for i in range(50,301,5)),key=nll)
    p = softmax(logits/temp)
    stats = dict(train=metrics(y,x@w.T+b,labels), val=metrics(yv,p,labels), best_epoch=at,
                 nll_before=nll(1), nll_after=nll(temp))
    return dict(classes=labels,weights=w.tolist(),bias=b.tolist(),temperature=temp,metrics=stats,
                thresholds={c:threshold(yv,p,i,key=="safety") for i,c in enumerate(labels) if c!="safe"})


def rounded(x):
    if isinstance(x,dict):
        return {k:rounded(v) for k,v in x.items()}
    if isinstance(x,list):
        return list(map(rounded,x))
    return round(float(x),6) if isinstance(x,float) else x


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--seed",type=int,default=20261222)
    args = parser.parse_args()
    leakage = check_leakage(args.data)
    train,val = split(rows(args.data),args.seed)
    df = Counter(t for row in train for t in set(router_features(row["question"])))
    vocab = sorted(t for t in df if df[t]>=2 or t.startswith("cue:"))
    index = {t:i for i,t in enumerate(vocab)}
    idf = np.array([1+np.log((1+len(train))/(1+df[t])) for t in vocab])
    a = dict(schema_version=1,model_version="router_safety_v1",seed=args.seed,
             trained_at=datetime.now(timezone.utc).isoformat(),feature_config=CONFIG,calibration=CAL,
             corpus_sha256=hashlib.sha256(args.data.read_bytes()).hexdigest(),vocab=vocab,idf=idf.tolist())
    for key in CLASSES:
        a[key] = fit(key,train,val,index,idf)
    a["intent"].update(secondary_threshold=.35,max_margin_for_multi=.15)
    a = rounded(a)
    a["sha256"] = digest(a)
    args.out.parent.mkdir(exist_ok=True,parents=True)
    args.out.write_text(json.dumps(a,ensure_ascii=False,separators=(",",":")),encoding="utf8")
    load(args.out)
    summary = dict(leakage=leakage,sha256=a["sha256"])
    for key in CLASSES:
        summary[key] = {k:a[key][k] for k in ("metrics","thresholds","temperature")}
        print(key,summary[key])
    args.data.with_name("training_metrics_v1.json").write_text(json.dumps(summary,indent=2),encoding="utf8")


if __name__ == "__main__":
    main()
