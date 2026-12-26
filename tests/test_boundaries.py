"""Synthetic edge cases, no organizer data required."""
import numpy as np
import pandas as pd
import pytest
from src.cleaning import clean_orders
from src.data_loader import LAUNCH
from src.economics import build_economics
from src.decision_support import operating_scenario, store_economics, retention_cohorts
from src.reconcile import local_time

def fixture_data():
    base=dict(customer_id="C1",store_id="S1",rider_id="R1",city="Bengaluru",
              created_at="2026-09-28 00:00:00",source_system="app",status="DELIVERED",
              gmv=100.,discount=0.,delivery_fee=25.,promo_code=None,
              promised_minutes=15,delivered_minutes=12.,is_test=False)
    def event(oid,**kw):
        return dict(base,order_id=oid,**{})|kw
    data=[
        event("O1"),event("O1",city="bangalore",created_at="2026-09-27T18:30:00Z",source_system="legacy_pos"),
        event("O2",created_at="2026-09-28 04:00:00",customer_id="C2",promised_minutes=10,delivered_minutes=11.),
        event("O3",created_at="2026-09-27 23:59:59"),
        event("O1-R",created_at="2026-09-29 10:00:00",status="REFUNDED",gmv=-40.,delivered_minutes=np.nan),
        event("O4",status="CANCELLED",delivered_minutes=np.nan),
        event("T1",is_test=True)]
    return dict(orders=pd.DataFrame(data),
        customers=pd.DataFrame({"customer_id":["C1","C2","C3"],"city":["Bengaluru"]*3}),
        stores=pd.DataFrame({"store_id":["S1","S2"],"city":["Bengaluru"]*2,"night_enabled":[True,True]}),
        riders=pd.DataFrame({"rider_id":["R1"],"city":["Bengaluru"]}),
        experiment_assignment=pd.DataFrame({"customer_id":["C1","C2","C3"],"experiment_group":["control","free_delivery","free_delivery"]}),
        cost_rider_by_hour=pd.DataFrame({"hour":range(24),"rider_cost_per_order":[10.]*24}),
        cost_sheet=dict(gross_margin_on_goods=.22,packaging_cost_per_order=7,
                        night_store_cost_per_store_per_night_inr=2300))

def test_timezone_refund_and_duplicate():
    d=fixture_data()
    a,r,audit=clean_orders(d)
    assert len(a)==3
    assert len(r)==1
    o=a.set_index("order_id")
    assert o.loc["O1","created_ist"]==LAUNCH
    assert local_time("2026-09-27T18:30:00Z")==LAUNCH.to_pydatetime()
    assert o.loc["O1","period"]=="Night"
    assert o.loc["O2","period"]=="Day"
    assert not bool(o.loc["O3","since_launch"])
    assert o.loc["O1","refund_gmv"]==40.
    assert o.loc["O1","net_gmv"]==60.
    assert not bool(o.loc["O2","on_time"])
    assert audit.loc[audit.issue.eq("All duplicates removed"),"rows_affected"].item()==1

def test_empty_store_nights_and_scenario():
    d=fixture_data()
    a,_,_=clean_orders(d)
    orders,cal,ledger=build_economics(a,d)
    assert len(cal)==112 and cal.night_orders.eq(0).sum()==111
    assert cal.store_cost.sum()==112*2300
    assert ledger.fixed_cost.sum()==pytest.approx(cal.store_cost.sum())
    stores=store_economics(orders,cal)
    assert len(stores)==2
    empty=stores[stores.store_id.eq("S2")].iloc[0]
    assert empty.orders==0 and empty.total_margin==-56*2300
    assert pd.isna(empty.cm_per_order)
    base=operating_scenario(stores)
    assert base["contribution"]==pytest.approx(stores.total_margin.sum())
    paused=operating_scenario(stores,["S2"],avoidable_pct=50)
    assert paused["change_vs_baseline"]==pytest.approx(56*2300*.5)
    assert paused["projected_orders"]==base["projected_orders"]
    all_paused=operating_scenario(stores,["S1","S2"],avoidable_pct=100)
    assert all_paused["contribution"]==0 and pd.isna(all_paused["cm_per_order"])

def test_negative_variable_margin_has_no_finite_break_even():
    d=fixture_data()
    a,_,_=clean_orders(d)
    orders,cal,_=build_economics(a,d)
    orders.loc[orders.period.eq("Night"),"variable_margin"]=-1
    result=store_economics(orders,cal)
    assert result.break_even_orders_per_store_night.isna().all()

def test_cohort_censoring_and_fixed_followup():
    d=pd.DataFrame([
      ("A","2026-09-28 00:10",9),("A","2026-10-01 00:10",9),
      ("A","2026-10-05 00:10",10),("B","2026-11-22 00:10",16)],
      columns=["customer_id","created_ist","week"])
    d["created_ist"]=pd.to_datetime(d.created_ist)
    d["order_id"]=["1","2","3","4"]; d["period"]="Night"; d["since_launch"]=True
    d["experiment_group"]="control"
    matrix,fixed=retention_cohorts(d)
    row=matrix[(matrix.group=="All night users")&(matrix.cohort_week==16)&(matrix.weeks_since_first==1)].iloc[0]
    assert not row.observable and pd.isna(row.retention_pct)
    row=fixed[(fixed.group=="All night users")&(fixed.followup_days==7)].iloc[0]
    assert row.eligible_users==1 and row.repeat_users==1 and row.repeat_pct==100
