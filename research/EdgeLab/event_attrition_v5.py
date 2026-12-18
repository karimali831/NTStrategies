"""Audit v4's complete training-rule funnel without new selection or test replay."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import time
import uuid

from event_discovery_v4 import (RULES,FAMILIES,EventAccount,describe,build_contract,
    CONTRACTS,FEATURES,ACTIONS,CENSORED,digest,load_contract,SECOND,EXITS)

GATES=("min_10_closed_each","min_60_closed_total","zero_stress_censors",
       "positive_stress_each_contract","min_100_stress_closed",
       "stress_survives","min_100_baseline_closed","baseline_survives",
       "baseline_dd_le_1500","baseline_positive")


def contract_step(book,data,rule,slip):
    before=book.balance
    counts=book.counts.copy()
    book.run_rule(data,rule,slip)
    delta=book.counts-counts
    return {"contract":data["contract"],"attempts":delta["attempts"],
            "closed":delta["closed"],"no_entry":delta["NO_ENTRY"],
            "censored_boundary":delta["CENSORED_BOUNDARY"],
            "censored_gap":delta["CENSORED_GAP"],
            "censored_end":delta["CENSORED_END"],
            "censored":sum(delta[k] for k in CENSORED),
            "observed_shadow_net_cents":book.balance-before,
            "observed_shadow_cumulative_dd_cents":book.dd,
            "first_invalid":book.first_invalid,
            "path_valid":book.first_invalid is None}


def gates(base,stress):
    b=base[-1]
    s=stress[-1]
    return dict(zip(GATES,(
        all(d["closed"]>=10 for d in stress),
        sum(d["closed"] for d in stress)>=60,
        all(d["censored"]==0 for d in stress),
        all(d["observed_shadow_net_cents"]>0 and d["attempts"]>0 for d in stress),
        sum(d["closed"] for d in stress)>=100,
        s["path_valid"],
        sum(d["closed"] for d in base)>=100,
        b["path_valid"],
        b["observed_shadow_cumulative_dd_cents"]<=150000,
        sum(d["observed_shadow_net_cents"] for d in base)>0)))


def funnel(rows,k):
    """Marginal and cumulative counts; gate order is reporting only."""
    marginal=Counter()
    cumulative=Counter()
    first_failure=Counter()
    family= {n:Counter() for n in FAMILIES}
    only_failure=Counter()
    for r in rows:
        flags=gates(r["baseline"][:k],r["stress"][:k])
        failed=[n for n in GATES if not flags[n]]
        f=family[r["rule"]["family"]]
        f["rules"]+=1
        for n in GATES:
            if flags[n]:
                marginal[n]+=1
        for n in GATES:
            if not flags[n]:
                first_failure[n]+=1
                break
            cumulative[n]+=1
        if len(failed)==1:
            only_failure[failed[0]]+=1
        if all(flags[n] for n in GATES[:4]):
            f["signal_pass"]+=1
        if all(flags.values()):
            f["risk_pass"]+=1
        if flags["min_10_closed_each"] and flags["min_60_closed_total"]:
            f["sample_pass"]+=1
            if flags["positive_stress_each_contract"]:
                f["positive_each_with_sample_before_censor_gate"]+=1
            if sum(d["observed_shadow_net_cents"] for d in r["stress"][:k])>0:
                f["positive_pooled_with_sample_shadow"]+=1
        if all(flags[n] for n in GATES[:4] if n!="zero_stress_censors") and not flags["zero_stress_censors"]:
            f["signal_blocked_only_by_censor"]+=1
    return {"rules":len(rows),"marginal_pass":{n:marginal[n] for n in GATES},
            "cumulative_pass":{n:cumulative[n] for n in GATES},
            "first_failure":{n:first_failure[n] for n in GATES},
            "only_failure_all_gates":{n:only_failure[n] for n in GATES},
            "signal_pass":cumulative[GATES[3]],"risk_pass":cumulative[GATES[-1]],
            "by_family":{n:dict(c) for n,c in family.items()}}


def run(report_path,manifest_path,audit_path,v3_path,v4_path,output_dir):
    report=json.loads(report_path.read_text(encoding="utf-8"))
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    audit=json.loads(audit_path.read_text(encoding="utf-8"))
    v3=json.loads(v3_path.read_text(encoding="utf-8"))
    mh=digest(manifest_path)
    if (report.get("schema")!="edgelab-outcome-batch-v1" or report.get("status")!="TRAINING_LABELS_ONLY_NO_MODEL" or
        not report.get("training_only") or report.get("quote_features_allowed") or report.get("discovery_enabled") or
        report["feature_columns"]!=FEATURES or report["action_grid"]!=[list(a) for a in ACTIONS] or
        report["commission_round_trip_cents"]!=500 or
        [s["contract"] for s in report["sources"]]!=CONTRACTS or
        [s["contract"] for s in manifest["sources"]]!=CONTRACTS or
        [s["contract"] for s in audit["sources"]]!=CONTRACTS or
        report["manifest_sha256"]!=mh or report["audit_sha256"]!=digest(audit_path) or audit.get("manifest_sha256")!=mh or
        manifest.get("schema")!="edgelab-tick-store-v1" or not manifest.get("training_only") or manifest.get("quote_features_allowed") or manifest.get("discovery_enabled") or
        audit.get("schema")!="edgelab-store-audit-v1" or audit.get("status")!="READBACK_MATCHED_CALENDAR_REVIEW_REQUIRED" or audit.get("quote_features_allowed") or
        v3.get("schema")!="edgelab-structure-discovery-v3" or v3.get("outcome_report_sha256")!=digest(report_path) or
        v3.get("reserved_contract_not_evaluated")!="ES 09-25" or any(r["screen"]!="REJECT" for r in v3["results"])):
        raise ValueError("matched audited training reports and rejected v3 required")
    for name in ("features.parquet","outcomes.parquet"):
        if digest(report_path.parent/name)!=report["outputs"][name]["sha256"]:
            raise ValueError("outcome hash mismatch")
    v4=json.loads(v4_path.read_text(encoding="utf-8"))
    if (v4.get("schema")!="edgelab-event-discovery-v4" or
        v4.get("status")!="DEVELOPMENT_ONLY_NO_PROMOTION" or
        v4.get("outcome_report_sha256")!=digest(report_path) or
        v4.get("v3_report_sha256")!=digest(v3_path) or
        v4.get("reserved_contract_not_evaluated")!="ES 09-25" or
        v4.get("budget",{}).get("training_rule_candidates_per_fold")!=len(RULES) or
        len(v4["folds"])!=4 or
        any(f["selected_rules"]!={"signal":None,"risk":None} for f in v4["folds"])):
        raise ValueError("expected matched abstaining v4 report")
    begin=time.perf_counter()
    data=[]
    # Only contracts ever used for v4 training; ES 06-25 test and ES 09-25 reserve
    # are not decoded into this diagnostic. No new outer-test policy ranking.
    for s,m,v,old in zip(report["sources"][:6],manifest["sources"][:6],
                         audit["sources"][:6],v4["event_diagnostics"][:6],strict=True):
        d=build_contract(load_contract(report_path.parent,s["contract"],s["counts"]),
                         m,v,manifest_path.parent)
        if d["diagnostic"]!=old:
            raise ValueError("v4 event/label reproduction mismatch: "+s["contract"])
        data.append(d)
        print("Reproduced v4 events:",s["contract"],flush=True)
    if len(data)!=6 or any(not len(d["ts"]) for d in data) or any(
        a["ts"][-1]+max(e[2] for e in EXITS)*SECOND>=b["ts"][0] for a,b in zip(data,data[1:])):
        raise ValueError("invalid training order")
    rows=[]
    for rule in RULES:
        b=EventAccount()
        s=EventAccount()
        rows.append({"rule":describe(rule),
                     "baseline":[contract_step(b,d,rule,1) for d in data],
                     "stress":[contract_step(s,d,rule,2) for d in data]})
    folds=[]
    for k,old in zip(range(3,7),v4["folds"],strict=True):
        names=[d["contract"] for d in data[:k]]
        if old["training_contracts"]!=names:
            raise ValueError("fold training mismatch")
        f=funnel(rows,k)
        if f["signal_pass"]!=old["training_rule_counts"].get("positive_every_training_contract",0) or f["risk_pass"]!=old["training_rule_counts"].get("risk_qualified_training",0):
            raise ValueError("v4 training gate reproduction mismatch")
        folds.append({"test_contract_not_evaluated":old["test_contract"],
                      "training_contracts":names,**f})
        print("Training funnel",old["test_contract"],f["cumulative_pass"],flush=True)
    result={"schema":"edgelab-event-attrition-v5","status":"TRAINING_DIAGNOSTICS_NO_PROMOTION",
            "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
            "outcome_report_sha256":digest(report_path),"v4_report_sha256":digest(v4_path),
            "reserved_contract_not_evaluated":"ES 09-25","last_test_contract_not_evaluated":"ES 06-25",
            "live_trading_enabled":False,"budget":{"existing_rules":len(RULES),"new_policy_searches":0},
            "gate_order":list(GATES),"folds":folds,"rule_training_diagnostics":rows,
            "elapsed_seconds":round(time.perf_counter()-begin,3),
            "notes":["Exact v4 event/label counts and training eligibility reproduced; unchanged fill and censor assumptions.",
                     "Individual gate counts overlap; cumulative counts follow documented order.",
                     "Positive pooled shadow counts are diagnostic only, including after invalid paths; never promotion.",
                     "Censor-only signal count measures sample and positive-per-contract gates without the censor gate; not evidence censored outcomes would be profitable.",
                     "No new policy selection, threshold tuning, test replay or reserve use.",
                     "Conservative full-horizon boundary censoring retained. A future gap can preclude even an otherwise observable early exit; assess path-aware censoring separately."]}
    output_dir.mkdir(parents=True,exist_ok=True)
    dest=output_dir/("edgelab-event-attrition-v5-"+uuid.uuid4().hex[:12]+".json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
    print("Attrition report:",dest)
    return dest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("report","manifest","audit","v3-report","v4-report","output-dir"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    run(a.report,a.manifest,a.audit,a.v3_report,a.v4_report,a.output_dir)


if __name__=="__main__":
    main()
