"""Customer cohorts, scenario economics and safe query-based data chat."""
import math
import re
import numpy as np
import pandas as pd
import duckdb
from src.data_loader import PROCESSED, REPORTS, load_data
from src.experiment import compare

def customer_behaviour(orders, assignments):
    """Include every assigned customer in equal-length pre/post windows."""
    users=assignments[["customer_id","experiment_group"]].copy()
    assert users.customer_id.is_unique
    subsets={
        "pre_day":orders[~orders.since_launch & orders.period.eq("Day")],
        "post_day":orders[orders.since_launch & orders.period.eq("Day")],
        "post_night":orders[orders.since_launch & orders.period.eq("Night")]
    }
    for key,frame in subsets.items():
        counts=frame.groupby("customer_id").size()
        users[key]=users.customer_id.map(counts).fillna(0).astype(int)
    users["cohort"]=np.where(users.post_night.gt(0),"Night users","Non-night users")
    users["day_change"]=users.post_day-users.pre_day
    cohort=users.groupby("cohort",as_index=False).agg(
        customers=("customer_id","size"),
        pre_day_orders=("pre_day","sum"),post_day_orders=("post_day","sum"),
        pre_day_active_pct=("pre_day",lambda s:100*s.gt(0).mean()),
        post_day_active_pct=("post_day",lambda s:100*s.gt(0).mean()),
        post_night_orders=("post_night","sum"))
    cohort["pre_day_per_user"]=cohort.pre_day_orders/cohort.customers
    cohort["post_day_per_user"]=cohort.post_day_orders/cohort.customers
    cohort["change_per_user"]=cohort.post_day_per_user-cohort.pre_day_per_user
    itt=pd.DataFrame([
        compare(users,"Post-launch day orders / assigned user","post_day",None,"orders/user"),
        compare(users,"Pre-to-post change in daytime orders / assigned user","day_change",None,"orders/user")])
    # Relative lift is not interpretable for a signed change.
    itt.loc[1,"lift_pct"]=np.nan
    assert cohort.customers.sum()==len(assignments)
    assert cohort.post_night_orders.sum()==len(subsets["post_night"])
    assert cohort.post_day_orders.sum()==len(subsets["post_day"])
    return {"daytime_cohorts":cohort,"daytime_experiment":itt}

def simulator_baseline(orders,calendar,city="All cities"):
    night=orders[orders.since_launch & orders.period.eq("Night")]
    cal=calendar
    if city!="All cities":
        night=night[night.city.eq(city)]
        cal=cal[cal.city.eq(city)]
    n=len(night)
    store_nights=len(cal)
    if not n or not store_nights:
        raise ValueError("No night data at selected scope")
    return dict(city=city,orders=n,store_nights=store_nights,
        orders_per_store_night=n/store_nights,
        variable_margin_per_order=night.variable_margin.sum()/n,
        avg_delivery_fee=night.delivery_fee.mean(),
        avg_rider_cost=night.rider_cost.mean(),
        store_cost_per_night=cal.store_cost.sum()/store_nights,
        total_margin=night.variable_margin.sum()-cal.store_cost.sum())

def simulate(baseline,demand_change_pct=0,delivery_fee_change=0,rider_cost_change=0,store_cost_change_pct=0):
    """One-at-a-time accounting scenario; demand response is user-assumed."""
    n=baseline["orders"]*(1+demand_change_pct/100)
    variable=baseline["variable_margin_per_order"]+delivery_fee_change-rider_cost_change
    fixed=baseline["store_cost_per_night"]*(1+store_cost_change_pct/100)
    total=n*variable-baseline["store_nights"]*fixed
    return dict(orders=n,variable_margin_per_order=variable,
        orders_per_store_night=n/baseline["store_nights"],
        store_cost_per_night=fixed,total_margin=total,
        cm_per_order=total/n if n>0 else np.nan,
        break_even_orders=math.ceil(fixed/variable) if variable>0 else None)

CITY_WORDS={"bengaluru":"Bengaluru","bangalore":"Bengaluru","blr":"Bengaluru",
    "mumbai":"Mumbai","bombay":"Mumbai","gurugram":"Gurugram","gurgaon":"Gurugram",
    "hyderabad":"Hyderabad","hyd":"Hyderabad"}

def ask_data(question,orders,ledger,answers,tables):
    """Route supported natural language into fixed, read-only, aggregate SQL.

    No external LLM, no execution of user-supplied SQL, and no exposed raw rows.
    Values are bound parameters. Unknown or ambiguous requests get a clear fallback.
    """
    q=" ".join(question.lower().strip().split())
    def official(n):
        row=answers.loc[answers.question_id.eq(f"Q{n}")].iloc[0]
        return {"title":f"Q{n}: {row.question}","table":tables[n].copy(),
                "sql":row.sql_query,"params":[],"scope":"Official competition question"}
    number=re.fullmatch(r"(?:q(?:uestion)?\s*)?(1[0-2]|[1-9])\??",q)
    if number:
        return official(int(number.group(1)))
    if not q or len(q)>350:
        return {"error":"Enter a question up to 350 characters."}
    # Defend against ambiguous requests, arbitrary SQL and row-level information.
    if re.search(r"\b(customer_id|order_id|rider_id|select|drop|insert|delete|update|alter|show all rows|raw rows|individual|phone|email)\b",q):
        if "raw" in q and ("utc" in q or "timestamp" in q):
            return official(11)
        return {"error":"Only aggregate business questions are supported. Try Q1–Q12 or a KPI and city."}
    city=next((v for k,v in CITY_WORDS.items() if re.search(r"\b"+k+r"\b",q)),None)
    period="Night" if re.search(r"\bnight\b",q) and not re.search(r"\bday\b",q) else (
        "Day" if re.search(r"\bday(?:time)?\b",q) and not re.search(r"\bnight\b",q) else None)
    by_period=bool(re.search(r"\b(night vs day|day vs night|night and day|day and night|compare day|compare night)\b",q))
    all_weeks=any(s in q for s in ["all 16 weeks","all weeks","entire dataset","all time"])
    week_match=re.search(r"\bweek\s+(\d{1,2})\b",q)
    week=int(week_match.group(1)) if week_match else None
    if week is not None and not 1<=week<=16:
        return {"error":"Week must be between 1 and 16."}
    if re.search(r"\bweek\s+\d{1,2}\s*(?:-|to|through)\s*\d{1,2}\b",q):
        return {"error":"Use one week, all 16 weeks, or the default post-launch window."}
    if re.search(r"\b(?:last|next|yesterday|today|tomorrow)\b",q):
        return {"error":"Use the study weeks (1–16); the dataset ends on 22 Nov 2026."}
    if "duplicate" in q: return official(10) if not city and week is None else {"error":"Duplicate audit is available for all raw records only."}
    if "utc" in q: return official(11) if not city and week is None else {"error":"Raw UTC audit is available for all raw records only."}
    if "lift" in q or "free delivery" in q or "free-delivery" in q:
        if any(t in q for t in ["conversion","aov","margin","profit","refund","daytime","significance"]):
            return {"error":"See the Experiment page for conversion, AOV, margin, statistical significance and daytime effects. Q12 is frequency lift."}
        return official(12) if not city and week is None and not all_weeks else {"error":"Use Q12 for the full post-launch randomized cohort."}
    if ("worst" in q or "most negative" in q or "least profitable" in q) and ("margin" in q or "profit" in q) and not city and week is None and not all_weeks:
        return official(7)
    if ("rank" in q or "by city" in q) and "net gmv" in q and not city and week is None and not all_weeks:
        return official(2)
    if ("by city" in q or "rank" in q or "which city" in q) and not city:
        return {"error":"Use Q2 for net GMV rankings, Q7 for worst night contribution or the dashboard for other city comparisons."}
    if not city and re.search(r"\bin\s+(?!week\b|all\b|the\b|this\b|total\b|both\b)[a-z]+",q):
        return {"error":"Specify a supported city (Bengaluru, Mumbai, Gurugram, Hyderabad), or a study week."}
    if "share" in q or ("percent" in q and "night" in q and "order" in q):
        metric="share"
        period=None
    elif "repeat" in q or "retention" in q: metric="repeat"
    elif "refund" in q and "rate" in q: metric="refund"
    elif "refund" in q: metric="refund_value"
    elif "on-time" in q or "on time" in q: metric="ontime"
    elif "aov" in q or "average order value" in q: metric="aov"
    elif "margin" in q or "profit" in q: metric="margin"
    elif "gmv" in q: metric="net_gmv" if "net" in q else "gmv"
    elif "orders" in q or "order count" in q or "order volume" in q: metric="orders"
    else: return {"error":"I can answer Q1–Q12 and aggregate orders, GMV, AOV, refund rate, repeat rate, on-time rate or contribution margin. Try one of the suggested questions."}
    # explicit limitations: don't silently ignore unsupported dimensions/requests
    if any(s in q for s in ["store ","rider ","promo ","discount ","customer segment","treatment group","control group","experiment group"]):
        return {"error":"This chat supports city, day/night and one study week, not arbitrary segment or store queries. Use the dashboard drill-down for stores."}
    if re.search(r"\b(?:delivered orders after cleaning|all delivered orders|total delivered orders)\b",q) and not any([city,period,week,all_weeks,by_period]) and "since launch" not in q:
        return official(1)
    clauses=["TRUE" if all_weeks or week is not None else "since_launch"]
    ledger_clauses=["TRUE"]
    params=[]; ledger_params=[]
    for key,value in [("city",city),("period",period),("week",week)]:
        if value is not None:
            clauses.append(f"{key} = ?"); ledger_clauses.append(f"{key} = ?")
            params.append(value); ledger_params.append(value)
    where=" AND ".join(clauses)
    lwhere=" AND ".join(ledger_clauses)
    group="period, " if by_period else ""
    grouped=" GROUP BY period" if by_period else ""
    formulas={
        "orders":"COUNT(*) AS delivered_orders",
        "gmv":"ROUND(SUM(gmv),2) AS gross_gmv_inr",
        "net_gmv":"ROUND(SUM(net_gmv),2) AS net_gmv_inr",
        "aov":"ROUND(AVG(gmv),2) AS aov_inr",
        "refund":"ROUND(100*SUM(refund_gmv)/NULLIF(SUM(gmv),0),4) AS refund_rate_pct",
        "refund_value":"ROUND(SUM(refund_gmv),2) AS refunded_gmv_inr",
        "ontime":"ROUND(100.0*AVG(CAST(on_time AS DOUBLE)),4) AS on_time_pct",
        "share":"ROUND(100.0*SUM(CASE WHEN period='Night' THEN 1 ELSE 0 END)/NULLIF(COUNT(*),0),4) AS night_share_pct"}
    if metric=="margin":
        if by_period:
            sql=f"""WITH o AS (SELECT period,COUNT(*) n,SUM(variable_margin) vm FROM orders WHERE {where} GROUP BY period),
            f AS (SELECT period,SUM(fixed_cost) cost FROM store_costs WHERE {lwhere} GROUP BY period)
            SELECT COALESCE(o.period,f.period) period,COALESCE(n,0) orders,
            ROUND(COALESCE(vm,0)-COALESCE(cost,0),2) contribution_inr,
            ROUND((COALESCE(vm,0)-COALESCE(cost,0))/NULLIF(n,0),2) cm_per_order_inr
            FROM o FULL OUTER JOIN f USING(period) ORDER BY period"""
        else:
            sql=f"""WITH o AS (SELECT COUNT(*) n,COALESCE(SUM(variable_margin),0) vm FROM orders WHERE {where}),
            f AS (SELECT COALESCE(SUM(fixed_cost),0) cost FROM store_costs WHERE {lwhere})
            SELECT n AS orders,ROUND(vm-cost,2) contribution_inr,
            ROUND((vm-cost)/NULLIF(n,0),2) cm_per_order_inr FROM o CROSS JOIN f"""
        params+=ledger_params
    elif metric=="repeat":
        sql=f"""WITH u AS (SELECT {group}customer_id,COUNT(*) n FROM orders WHERE {where} GROUP BY {group}customer_id)
        SELECT {group}COUNT(*) customers, SUM(CASE WHEN n>=2 THEN 1 ELSE 0 END) repeat_customers,
        ROUND(100.0*AVG(CASE WHEN n>=2 THEN 1.0 ELSE 0.0 END),4) repeat_rate_pct
        FROM u{grouped}"""
    else:
        if metric=="share":
            group=""; grouped=""
        sql=f"SELECT {group}{formulas[metric]} FROM orders WHERE {where}{grouped}"
    with duckdb.connect() as con:
        con.register("orders",orders)
        con.register("store_costs",ledger)
        table=con.execute(sql,params).df()
    scope=f"{'All 16 weeks' if all_weeks else ('Week '+str(week) if week else 'Since launch')} · {city or 'All cities'} · {period or ('By period' if by_period else 'All periods')}"
    return {"title":"Calculated "+metric.replace("_"," "),"table":table,
            "sql":sql,"params":params,"scope":scope}

def main():
    data=load_data()
    orders=pd.read_parquet(PROCESSED/"orders_economics.parquet")
    calendar=pd.read_parquet(PROCESSED/"store_night_calendar.parquet")
    result=customer_behaviour(orders,data["experiment_assignment"])
    for name,frame in result.items():
        frame.to_csv(REPORTS/f"{name}.csv",index=False)
        print(name,"\n",frame.round(4).to_string(index=False))
    baseline=pd.DataFrame([simulator_baseline(orders,calendar,c) for c in
        ["All cities", *sorted(orders.city.unique())]])
    baseline.to_csv(REPORTS/"night_simulator_baseline.csv",index=False)
    result["night_simulator_baseline"]=baseline
    return result

if __name__=="__main__":
    main()
