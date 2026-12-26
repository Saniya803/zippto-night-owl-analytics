"""Real-dataset regression and publication checks."""
import json
import numpy as np
import pandas as pd
import pytest
from src.data_loader import ROOT,RAW,PROCESSED,REPORTS
from src.pipeline import verify_artifacts
from src.reconcile import calculate_reference
from src.business_analysis import answer_questions
from src.reconcile import verify_questions

pytestmark=pytest.mark.integration

def test_manifest_and_all_official_answers():
    verify_artifacts()
    raw=pd.read_csv(RAW/"experiment_assignment.csv")
    a=pd.read_parquet(PROCESSED/"orders_economics.parquet")
    l=pd.read_parquet(PROCESSED/"store_cost_allocations.parquet")
    audit=pd.read_csv(REPORTS/"data_quality"/"cleaning_audit.csv")
    answers,q=answer_questions(a,l,raw,audit)
    checks=verify_questions(calculate_reference(RAW),q)
    assert checks.passed.all() and checks.question.nunique()==12
    published=json.loads((REPORTS/"official_answers.json").read_text())
    assert all(json.loads(q[n].to_json(orient="records"))==published[f"Q{n}"] for n in q)
    pd.testing.assert_frame_equal(pd.read_csv(REPORTS/"answer_table.csv"),answers,check_dtype=False)
    assert q[12].free_users.item()+q[12].control_users.item()==len(raw)
    # Keep the public executive summary aligned with the generated evidence.
    readme=(ROOT/"README.md").read_text(encoding="utf-8")
    metrics=pd.read_csv(REPORTS/"experiment_metrics.csv").set_index("metric")
    tokens=[f"{int(q[1].delivered_orders.item()):,}",f"{int(q[3].night_orders.item()):,}",
        f"−₹{abs(q[6].loc[q[6].period.eq('Night'),'contribution_per_order_inr'].item()):.2f}",
        f"₹{q[6].loc[q[6].period.eq('Day'),'contribution_per_order_inr'].item():.2f}",
        f"+{q[12].lift_pct.item():.4f}%",
        f"−₹{abs(metrics.loc['Variable margin / assigned user','difference']):.2f}"]
    assert all(x in readme for x in tokens), "README result summary is stale"

def test_operating_economics_and_retention_reconcile():
    s=pd.read_csv(REPORTS/"store_profitability.csv")
    w=pd.read_csv(REPORTS/"store_weekly.csv")
    city=pd.read_csv(REPORTS/"city_break_even.csv")
    h=pd.read_csv(REPORTS/"hourly_operations.csv")
    q=json.loads((REPORTS/"official_answers.json").read_text())
    n=q["Q3"][0]["night_orders"]
    assert s.orders.sum()==w.orders.sum()==city.orders.sum()==h.orders.sum()==n
    assert s.store_nights.sum()==w.store_nights.sum()==896
    assert s.fixed_cost.sum()==pytest.approx(h.fixed_cost.sum())
    assert s.total_margin.sum()==pytest.approx(w.total_margin.sum())
    assert s.total_margin.sum()==pytest.approx(city.total_margin.sum())
    assert s.total_margin.sum()==pytest.approx(h.total_margin.sum())
    assert s.total_margin.sum()/n==pytest.approx(q["Q6"][1]["contribution_per_order_inr"],abs=.005)
    scenario=pd.read_csv(REPORTS/"operating_scenarios.csv")
    assert scenario.iloc[0].contribution==pytest.approx(s.total_margin.sum())
    c=pd.read_csv(REPORTS/"retention_cohorts.csv")
    zero=c[(c.group=="All night users")&(c.weeks_since_first==0)]
    assert zero.cohort_users.sum()==q["Q8"][0]["night_customers"]
    assert zero.retention_pct.eq(100).all()
    assert c.loc[~c.observable,"retention_pct"].isna().all()
    follow=pd.read_csv(REPORTS/"retention_followup.csv")
    assert follow.repeat_users.le(follow.eligible_users).all()
    f=pd.read_csv(REPORTS/"forecast_financial_plan.csv")
    assert len(f)==4 and np.isclose(f.projected_contribution.sum(),
        f.projected_variable_margin.sum()-f.fixed_cost.sum())
