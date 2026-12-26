"""Independent raw CSV + Decimal reference for all twelve official questions.

No imports from cleaning, economics, or SQL. The reference uses the store master
for city, event IDs for deduplication, Python datetime, and a store-night cost grid.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal as D
from pathlib import Path
import csv
import json
import math

LAUNCH = datetime(2026, 9, 28)
END = datetime(2026, 11, 23)
IST_OFFSET = timedelta(hours=5, minutes=30)

def rows(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as file:
        yield from csv.DictReader(file)

def is_true(value):
    return str(value).strip().lower() in ("true", "1")

def local_time(stamp):
    parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    # Naive stamps are already local IST; aware stamps get converted first.
    if parsed.tzinfo is not None:
        from datetime import timezone
        parsed = parsed.astimezone(timezone(IST_OFFSET)).replace(tzinfo=None)
    return parsed

def calculate_reference(raw_dir):
    raw_dir = Path(raw_dir)
    stores = {r["store_id"]: r for r in rows(raw_dir/"stores.csv")}
    assignments = {r["customer_id"]:r["experiment_group"]
                   for r in rows(raw_dir/"experiment_assignment.csv")}
    riders = {int(r["hour"]):D(r["rider_cost_per_order"])
              for r in rows(raw_dir/"cost_rider_by_hour.csv")}
    cost = json.loads((raw_dir/"cost_sheet.json").read_text(), parse_float=D)
    rate = D(str(cost["gross_margin_on_goods"]))
    packaging = D(str(cost["packaging_cost_per_order"]))
    fixed_night = D(str(cost["night_store_cost_per_store_per_night_inr"]))
    enabled = Counter(v["city"] for v in stores.values() if is_true(v["night_enabled"]))
    seen, delivered, refunds = set(), {}, defaultdict(D)
    raw_count = duplicate_count = utc_count = 0
    for r in rows(raw_dir/"orders.csv"):
        raw_count += 1
        utc_count += r["created_at"].endswith(("Z", "+00:00"))
        oid = r["order_id"]
        if oid in seen:
            duplicate_count += 1
            continue
        seen.add(oid)
        if is_true(r["is_test"]) or oid.startswith("T"):
            continue
        if r["status"] == "REFUNDED":
            if not oid.endswith("-R") or D(r["gmv"]) >= 0:
                raise ValueError("Invalid refund event")
            refunds[oid[:-2]] += -D(r["gmv"])
            continue
        if r["status"] != "DELIVERED":
            continue
        t = local_time(r["created_at"])
        city = stores[r["store_id"]]["city"]
        gmv, discount, fee = (D(r[k]) for k in ("gmv", "discount", "delivery_fee"))
        revenue = rate*(gmv-discount)+fee
        delivered[oid] = (t,city,r["customer_id"], r["store_id"],gmv,revenue,
            riders[t.hour]+packaging,D(r["delivered_minutes"])<=D(r["promised_minutes"]))
    if not set(refunds).issubset(delivered):
        raise ValueError("Orphan refund")
    period = {name:defaultdict(D) for name in ("Day","Night")}
    city_gmv, night_city_vm, night_city_orders, by_user = defaultdict(D),defaultdict(D),Counter(),Counter()
    group_orders, group_users = Counter(), Counter(assignments.values())
    for oid,(t,city,customer,store,gmv,revenue,var_cost,on_time) in delivered.items():
        if not LAUNCH <= t < END:
            continue
        refund = refunds[oid]
        if refund>gmv:
            raise ValueError("Refund greater than GMV")
        name = "Night" if t.hour<4 else "Day"
        a = period[name]
        for key,value in (("n",1),("gmv",gmv),("refund",refund),("revenue",revenue),
                          ("var_cost",var_cost),("on_time",int(on_time))):
            a[key] += value
        city_gmv[city] += gmv-refund
        if name=="Night":
            night_city_vm[city] += revenue-var_cost
            night_city_orders[city] += 1
            by_user[customer] += 1
            group_orders[assignments[customer]] += 1
    days=(END-LAUNCH).days
    fixed={city:fixed_night*n*days for city,n in enabled.items()}
    fixed_total=sum(fixed.values(),D(0))
    def div(n,d):
        return n/d if d else None
    q={}
    q[1]=[dict(delivered_orders=len(delivered))]
    q[2]=[dict(city=c,net_gmv_inr=value,city_rank=1+sum(v>value for v in city_gmv.values()))
          for c,value in sorted(city_gmv.items(),key=lambda x:-x[1])]
    total=sum(a["n"] for a in period.values())
    n=period["Night"]["n"]
    q[3]=[dict(total_orders=total,night_orders=n,night_share_pct=100*div(n,total))]
    q[4]=[dict(period=p,aov_inr=div(a["gmv"],a["n"])) for p,a in period.items()]
    q[5]=[dict(period=p,on_time_pct=100*div(a["on_time"],a["n"])) for p,a in period.items()]
    q[6]=[]
    for p,a in period.items():
        f=fixed_total if p=="Night" else D(0)
        q[6].append(dict(period=p,orders=a["n"],net_revenue_inr=a["revenue"],
            rider_packaging_inr=a["var_cost"],store_cost_inr=f,
            contribution_per_order_inr=div(a["revenue"]-a["var_cost"]-f,a["n"])))
    worst=min(night_city_orders,key=lambda c:(night_city_vm[c]-fixed[c])/night_city_orders[c])
    q[7]=[dict(city=worst,orders=night_city_orders[worst],
               cm_per_order_inr=(night_city_vm[worst]-fixed[worst])/night_city_orders[worst])]
    repeat=sum(n>=2 for n in by_user.values())
    q[8]=[dict(night_customers=len(by_user),repeat_customers=repeat,
               night_repeat_pct=D(100)*D(repeat)/D(len(by_user)))]
    q[9]=[dict(period=p,refunded_gmv_inr=a["refund"],refund_rate_pct=100*div(a["refund"],a["gmv"])) for p,a in period.items()]
    q[10]=[dict(duplicates_removed=duplicate_count)]
    q[11]=[dict(raw_utc_rows=utc_count)]
    free,control="free_delivery","control"
    fr=D(group_orders[free])/D(group_users[free])
    cr=D(group_orders[control])/D(group_users[control])
    q[12]=[dict(free_users=group_users[free],control_users=group_users[control],
         free_orders=group_orders[free],control_orders=group_orders[control],
         free_orders_per_user=fr,control_orders_per_user=cr,lift_pct=100*(fr/cr-1))]
    return q

def verify_questions(reference, sql_tables):
    """Compare every cell; tolerate only the explicit SQL display rounding."""
    import pandas as pd
    checks=[]
    for number, expected in reference.items():
        actual=sql_tables[number].to_dict("records")
        if len(actual)!=len(expected):
            raise AssertionError(f"Q{number}: row count {len(actual)} != {len(expected)}")
        for i,(a,e) in enumerate(zip(actual,expected)):
            if set(a)!=set(e):
                raise AssertionError(f"Q{number}: columns differ")
            for field,want in e.items():
                got=a[field]
                if isinstance(want,str):
                    ok=got==want
                elif want is None:
                    ok=pd.isna(got)
                else:
                    tol=(0.00500001 if field.endswith("_inr") else
                         0.00000050001 if field.endswith("_per_user") else
                         0.000050001 if field.endswith("_pct") else 1e-9)
                    ok=math.isclose(float(got),float(want),abs_tol=tol,rel_tol=0)
                checks.append(dict(question=f"Q{number}",row=i+1,field=field,
                    independently_calculated=str(want),sql_result=str(got),passed=bool(ok)))
    result=pd.DataFrame(checks)
    if not result.passed.all():
        raise AssertionError("Independent reconciliation failed:\n"+result.loc[~result.passed].to_string(index=False))
    return result

def main():
    import pandas as pd
    from src.data_loader import RAW, PROCESSED, REPORTS, load_data
    from src.business_analysis import answer_questions
    data=load_data()
    _,q=answer_questions(pd.read_parquet(PROCESSED/"orders_economics.parquet"),
        pd.read_parquet(PROCESSED/"store_cost_allocations.parquet"),
        data["experiment_assignment"],pd.read_csv(REPORTS/"data_quality"/"cleaning_audit.csv"))
    checks=verify_questions(calculate_reference(RAW),q)
    checks.to_csv(REPORTS/"independent_reconciliation.csv",index=False)
    print(f"PASS: {checks.question.nunique()} questions, {len(checks)} independent cell checks.")
    return checks

if __name__=="__main__":
    main()
