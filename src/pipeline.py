"""One reproducible build for notebooks, SQL, dashboard and tomorrow's report."""
from pathlib import Path
import argparse
import hashlib
import json
import pandas as pd
from src.data_loader import ROOT, RAW, PROCESSED, REPORTS, download_dataset, load_data
from src.cleaning import clean_orders
from src.economics import build_economics, summarize
from src.business_analysis import answer_questions
from src.experiment import analyze_experiment
from src.bonus_analysis import customer_behaviour, simulator_baseline
from src.forecasting import forecast_demand
from src.decision_support import analyze_decisions
from src.reconcile import calculate_reference, verify_questions

def build_analysis():
    """Single source of truth. Pure in-memory build shared with Streamlit."""
    data=load_data()
    clean,refunds,audit=clean_orders(data)
    orders,calendar,ledger=build_economics(clean,data)
    answers,questions=answer_questions(orders,ledger,data["experiment_assignment"],audit)
    experiment=analyze_experiment(orders,ledger,data)
    behaviour=customer_behaviour(orders,data["experiment_assignment"])
    forecast=forecast_demand(orders)
    decision=analyze_decisions(orders,calendar,ledger,experiment,forecast,data["cost_sheet"])
    reconciliation=verify_questions(calculate_reference(RAW),questions)
    return dict(clean=clean,refunds=refunds,audit=audit,orders=orders,calendar=calendar,
                ledger=ledger,answers=answers,questions=questions,experiment=experiment,
                behaviour=behaviour,forecast=forecast,decision=decision,
                reconciliation=reconciliation,cost_sheet=data["cost_sheet"])

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()

def build_manifest(files):
    sources=sorted((ROOT/"src").glob("*.py"))+sorted((ROOT/"sql").glob("*.sql"))+[ROOT/"dashboard"/"app.py"]
    raw_files=sorted(p for p in RAW.iterdir() if p.suffix in (".csv",".json"))
    return dict(dataset={p.name:sha(p) for p in raw_files},
                sources={str(p.relative_to(ROOT)).replace("\\","/"):sha(p) for p in sources},
                outputs={str(p.relative_to(ROOT)).replace("\\","/"):sha(p) for p in files})

def verify_artifacts():
    manifest=json.loads((REPORTS/"analysis_manifest.json").read_text(encoding="utf-8"))
    for group in ("sources","outputs"):
        for name,want in manifest[group].items():
            path=ROOT/name
            if not path.exists() or sha(path)!=want:
                raise AssertionError(f"Stale {group} file: {name}. Rerun python -m src.pipeline.")
    for name,want in manifest["dataset"].items():
        if sha(RAW/name)!=want:
            raise AssertionError(f"Dataset changed: {name}")
    print(f"PASS: {len(manifest['outputs'])} generated output artifacts match the build manifest.")
    return manifest

def write_facts(bundle,path):
    """Generated evidence for the full report; no manually transcribed numbers."""
    q=bundle["questions"]
    d=bundle["decision"]
    lines=["# Zippto Night Owl — verified report evidence",
           "", "Generated from the same analysis as the dashboard. Rebuild instead of manually editing.",
           "", "## Official answers and SQL", ""]
    for _,row in bundle["answers"].iterrows():
        n=int(row.question_id[1:])
        lines += [f"### {row.question_id} — {row.question}","", "```text",
                  q[n].to_string(index=False),"```","","```sql",row.sql_query,"```",""]
    for key in ["city_break_even","store_profitability","operating_scenarios","retention_followup",
                "experiment_value","forecast_financial_plan"]:
        # Select focused columns for the narrative evidence file; full tables are CSVs.
        cols={
            "city_break_even":["city","orders","total_margin","cm_per_order","orders_per_store_night","whole_order_hurdle","density_gap"],
            "store_profitability":["city","store_id","orders","total_margin","cm_per_order","whole_order_hurdle"],
            "operating_scenarios":["scenario","projected_orders","contribution","change_vs_baseline"],
            "retention_followup":["group","followup_days","eligible_users","repeat_users","repeat_pct"],
            "experiment_value":["metric","estimate","ci_low","ci_high","unit"],
            "forecast_financial_plan":["forecast_week","forecast_orders","break_even_orders","projected_contribution","required_extra_vm_per_order"]
        }[key]
        lines += ["## "+key.replace("_"," ").title(),"","```text",
                  d[key][cols].round(4).to_string(index=False),"```",""]
    lines += ["## Verification", "", f"Independent raw CSV/Decimal checks: {len(bundle['reconciliation'])} passed across 12 questions.",
              "", "Scenario results are conditional, not predictions. Cohorts are descriptive; forecast bands are not calibrated intervals.",
              "The supplied contribution formula and refund-adjusted sensitivity are separate."]
    path.write_text("\n".join(lines)+"\n",encoding="utf-8")

def export(bundle):
    PROCESSED.mkdir(parents=True,exist_ok=True)
    (REPORTS/"data_quality").mkdir(parents=True,exist_ok=True)
    for key,name in [("clean","clean_orders"),("refunds","refunds"),("orders","orders_economics"),
                     ("calendar","store_night_calendar"),("ledger","store_cost_allocations")]:
        bundle[key].to_parquet(PROCESSED/f"{name}.parquet",index=False)
    paths=[]
    def write(df,name):
        path=REPORTS/name
        df.to_csv(path,index=False,encoding="utf-8",lineterminator="\n")
        paths.append(path)
    write(bundle["audit"],"data_quality/cleaning_audit.csv")
    write(bundle["answers"],"answer_table.csv")
    write(bundle["reconciliation"],"independent_reconciliation.csv")
    orders=bundle["orders"]; calendar=bundle["calendar"]; ledger=bundle["ledger"]
    write(summarize(orders[orders.since_launch],ledger,["city","period"]),"unit_economics_by_city.csv")
    write(summarize(orders[orders.since_launch],ledger,["hour","period","city"]),"unit_economics_by_hour.csv")
    for key in ["experiment","behaviour","forecast","decision"]:
        for name,frame in bundle[key].items():
            if isinstance(frame,pd.DataFrame):
                write(frame,f"{name}.csv")
    write(pd.DataFrame([simulator_baseline(orders,calendar,c) for c in
            ["All cities",*sorted(orders.city.unique())]]),"night_simulator_baseline.csv")
    qpath=REPORTS/"official_answers.json"
    qpath.write_text(json.dumps({f"Q{k}":json.loads(v.to_json(orient="records"))
        for k,v in bundle["questions"].items()},indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    paths.append(qpath)
    facts=REPORTS/"generated_facts.md"
    write_facts(bundle,facts); paths.append(facts)
    (REPORTS/"analysis_manifest.json").write_text(json.dumps(build_manifest(paths),indent=2)+"\n",encoding="utf-8")
    verify_artifacts()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--download",action="store_true",help="Fetch the official ZIP only if raw files are missing")
    parser.add_argument("--verify-only",action="store_true",help="Check manifest without recomputing")
    args=parser.parse_args()
    if args.download:
        download_dataset()
    if args.verify_only:
        verify_artifacts()
        return
    bundle=build_analysis()
    export(bundle)
    print(f"PASS: 12 questions independently checked ({len(bundle['reconciliation'])} cells).")
    print(bundle["decision"]["city_break_even"][["city","total_margin","cm_per_order","whole_order_hurdle"]].round(2).to_string(index=False))
    print("Report evidence: reports/generated_facts.md")
    return bundle

if __name__=="__main__":
    main()
