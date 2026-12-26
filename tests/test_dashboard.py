"""Execute the application, manipulate filters and verify the visible KPI values."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest
from src.data_loader import ROOT,PROCESSED,REPORTS

pytestmark=pytest.mark.integration
PAGES=["Overview","Unit economics","Data quality","12 business questions","Experiment",
       "Customer behaviour","Demand forecast","Profitability simulator","Ask the data"]

def healthy(at):
    assert not at.exception,[str(x.value) for x in at.exception]
    assert not at.error,[str(x.value) for x in at.error]

def values(at):
    return {m.label:m.value for m in at.metric}

def number(s):
    return float(s.replace("₹","").replace(",","").replace("%","").replace("−","-"))

def assert_metrics(at,expected):
    visible=values(at)
    for label,value in expected.items():
        v=visible[label]
        if pd.isna(value):
            assert v=="—",(label,v)
        else:
            assert number(v)==pytest.approx(value,abs=.011),(label,v,value)

def expected_for_filter(city=None,periods=None,weeks=(9,16),groups=None,hours=None):
    # Independent KPI recomputation, not app helper functions or display outputs.
    a=pd.read_parquet(PROCESSED/"orders_economics.parquet")
    l=pd.read_parquet(PROCESSED/"store_cost_allocations.parquet")
    def mask(frame):
        m=frame.week.ge(weeks[0])&frame.week.le(weeks[1])
        if city is not None: m &= frame.city.isin(city)
        if periods is not None: m &= frame.period.isin(periods)
        if groups is not None: m &= frame.experiment_group.isin(groups)
        if hours is not None: m &= frame.hour.isin(hours)
        return frame.loc[m]
    a=mask(a); l=mask(l)
    return {"Delivered orders":len(a),"Net GMV":a.net_gmv.sum(),
        "Average order value":a.gmv.mean(),"Contribution / order":(a.variable_margin.sum()-l.fixed_cost.sum())/len(a) if len(a) else np.nan,
        "Repeat rate (selected orders)":100*a.customer_id.value_counts().ge(2).mean(),
        "On-time delivery":100*a.on_time.mean()}

@pytest.fixture(scope="module")
def app():
    at=AppTest.from_file(str(ROOT/"dashboard"/"app.py"),default_timeout=120).run()
    healthy(at)
    return at

def test_overview_default_and_combined_filters(app):
    at=app
    at.sidebar.radio[0].set_value("Overview").run(); healthy(at)
    assert_metrics(at,expected_for_filter())
    baseline=json.loads((REPORTS/"official_answers.json").read_text())
    assert number(values(at)["Delivered orders"])==baseline["Q3"][0]["total_orders"]
    at.sidebar.multiselect(key="filter_city").set_value(["Bengaluru"])
    at.sidebar.multiselect(key="filter_period").set_value(["Night"])
    at.sidebar.slider(key="filter_week").set_value((12,14))
    at.sidebar.multiselect(key="filter_group").set_value(["free_delivery"])
    at.sidebar.multiselect(key="filter_hour").set_value([0,1])
    at.run(); healthy(at)
    assert_metrics(at,expected_for_filter(["Bengaluru"],["Night"],(12,14),["free_delivery"],[0,1]))
    at.sidebar.multiselect(key="filter_city").set_value([]).run(); healthy(at)
    assert_metrics(at,expected_for_filter([],["Night"],(12,14),["free_delivery"],[0,1]))

def test_all_pages_and_interactive_controls(app):
    at=app
    at.sidebar.radio[0].set_value("Overview").run()
    at.sidebar.multiselect(key="filter_city").set_value(["Bengaluru","Gurugram","Hyderabad","Mumbai"])
    at.sidebar.multiselect(key="filter_period").set_value(["Day","Night"])
    at.sidebar.slider(key="filter_week").set_value((9,16))
    at.sidebar.multiselect(key="filter_group").set_value(["control","free_delivery"])
    at.sidebar.multiselect(key="filter_hour").set_value(list(range(24)))
    at.run()
    for page in PAGES:
        at.sidebar.radio[0].set_value(page).run()
        healthy(at)
    at.sidebar.radio[0].set_value("Customer behaviour").run()
    at.selectbox(key="retention_group").set_value("control").run(); healthy(at)
    at.sidebar.radio[0].set_value("Profitability simulator").run()
    base=pd.read_csv(REPORTS/"operating_scenarios.csv").iloc[0]
    assert number(values(at)["Scenario contribution"])==pytest.approx(base.contribution,abs=.01)
    at.multiselect(key="pause_cities").set_value(["Hyderabad","Gurugram"])
    at.slider(key="avoidability").set_value(50)
    at.run(); healthy(at)
    expected=pd.read_csv(REPORTS/"operating_scenarios.csv")
    expected=expected[expected.scenario.str.contains("50% cost avoided",regex=False)].iloc[0]
    assert number(values(at)["Scenario contribution"])==pytest.approx(expected.contribution,abs=.01)
    at.sidebar.radio[0].set_value("Ask the data").run(); healthy(at)
    next(b for b in at.button if b.label=="Ask suggested question").click().run()
    healthy(at)
    assert len(at.chat_message)>=2
