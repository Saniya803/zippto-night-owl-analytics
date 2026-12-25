"""Run after M1-M4. Validate totals against raw reconciliation, plus zero-demand edge case."""
import math
import numpy as np
import pandas as pd
from src.data_loader import load_data, PROCESSED, REPORTS
from src.economics import build_economics, summarize
from src.business_analysis import answer_questions

def main():
    raw=load_data()
    a=pd.read_parquet(PROCESSED/"clean_orders.parquet")
    orders=pd.read_parquet(PROCESSED/"orders_economics.parquet")
    calendar=pd.read_parquet(PROCESSED/"store_night_calendar.parquet")
    ledger=pd.read_parquet(PROCESSED/"store_cost_allocations.parquet")
    audit=pd.read_csv(REPORTS/"data_quality"/"cleaning_audit.csv")
    _,q=answer_questions(orders,ledger,raw["experiment_assignment"],audit)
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
    print("PASS: unique orders, duplicate and UTC counts, net GMV, fixed-cost totals, experiment counts, empty store-night edge case.")

if __name__=="__main__":
    main()
