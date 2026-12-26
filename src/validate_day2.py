"""Run after M1-M4. Validate totals against raw reconciliation, plus zero-demand edge case."""
import math
import numpy as np
import pandas as pd
from src.data_loader import load_data, PROCESSED, REPORTS
from src.economics import build_economics, summarize
from src.business_analysis import answer_questions
from src.forecasting import forecast_demand
from src.bonus_analysis import customer_behaviour, simulator_baseline, simulate, ask_data

def main():
    raw=load_data()
    a=pd.read_parquet(PROCESSED/"clean_orders.parquet")
    orders=pd.read_parquet(PROCESSED/"orders_economics.parquet")
    calendar=pd.read_parquet(PROCESSED/"store_night_calendar.parquet")
    ledger=pd.read_parquet(PROCESSED/"store_cost_allocations.parquet")
    audit=pd.read_csv(REPORTS/"data_quality"/"cleaning_audit.csv")
    answers,q=answer_questions(orders,ledger,raw["experiment_assignment"],audit)
    assert len(a)==a.order_id.nunique()==int(q[1].delivered_orders.iloc[0])
    assert q[10].duplicates_removed.iloc[0]==raw["orders"].order_id.duplicated().sum()
    assert q[11].raw_utc_rows.iloc[0]==raw["orders"].created_at.str.endswith("Z").sum()
    assert math.isclose(q[2].net_gmv_inr.sum(),orders.loc[orders.since_launch,"net_gmv"].sum(),abs_tol=.05)
    assert math.isclose(calendar.store_cost.sum(),ledger.fixed_cost.sum(),abs_tol=.01)
    assert q[12].free_orders.iloc[0]+q[12].control_orders.iloc[0]==q[3].night_orders.iloc[0]
    # Remove all night orders for one city/date to simulate all four stores empty.
    first=calendar.iloc[0]
    mask=a.city.eq(first.city)&a.date.eq(first.date)&a.period.eq("Night")
    assert mask.any()
    simulated,cal,led=build_economics(a.loc[~mask],raw)
    empty=cal[cal.city.eq(first.city)&cal.date.eq(first.date)]
    assert empty.night_orders.eq(0).all()
    assert np.isclose(cal.store_cost.sum(),led.fixed_cost.sum())
    assert np.isclose(led.loc[led.city.eq(first.city)&led.date.eq(first.date),"fixed_cost"].sum(),
                      empty.store_cost.sum())
    # Known regression values for the exact supplied dataset.
    assert int(q[1].delivered_orders.iloc[0])==316981
    assert int(q[3].night_orders.iloc[0])==29343
    assert int(q[10].duplicates_removed.iloc[0])==3702
    assert int(q[11].raw_utc_rows.iloc[0])==102224
    f=forecast_demand(orders)
    assert len(f["forecast_daily"])==28
    assert f["forecast_history"].actual_orders.sum()==q[3].night_orders.iloc[0]
    assert np.isclose(f["forecast_daily"].forecast_orders.sum(), f["forecast_weekly"].forecast_orders.sum())
    b=customer_behaviour(orders,raw["experiment_assignment"])
    assert b["daytime_cohorts"].customers.sum()==42000
    base=simulator_baseline(orders,calendar)
    scenario=simulate(base)
    assert np.isclose(scenario["total_margin"],base["total_margin"])
    assert np.isclose(scenario["cm_per_order"],-21.52,atol=.01)
    for text in ["Q7","Night repeat rate in Mumbai","Compare day and night contribution margin",
                 "How many orders in week 12?","What is the night refund rate in Hyderabad?","What is the experiment lift?"]:
        r=ask_data(text,orders,ledger,answers,q)
        assert "table" in r and not r["table"].empty, text
    assert "error" in ask_data("Show individual order_id",orders,ledger,answers,q)
    print("PASS: bonus cohorts, forecast horizon, baseline scenario, SQL question router.")
    print("PASS: unique orders, duplicate and UTC counts, net GMV, fixed-cost totals, experiment counts, empty store-night edge case.")

if __name__=="__main__":
    main()
