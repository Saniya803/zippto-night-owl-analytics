"""M2: calculate order contribution and an independent full store-night cost ledger."""
import numpy as np
import pandas as pd
from src.data_loader import load_data, LAUNCH, END, START, PROCESSED, REPORTS

def build_economics(orders, data):
    a = orders.copy()
    cost = data["cost_sheet"]
    a = a.merge(data["cost_rider_by_hour"], on="hour", validate="many_to_one")
    a["net_revenue"] = cost["gross_margin_on_goods"]*(a.gmv-a.discount)+a.delivery_fee
    a["packaging_cost"] = cost["packaging_cost_per_order"]
    a["rider_cost"] = a.rider_cost_per_order
    a["variable_margin"] = a.net_revenue-a.rider_cost-a.packaging_cost
    # Optional sensitivity, not substituted for the explicitly supplied revenue formula.
    a["refund_adjusted_variable_margin"] = (
        a.variable_margin-cost["gross_margin_on_goods"]*a.refund_gmv
    )
    n = a[a.since_launch & a.period.eq("Night")].copy()
    enabled = data["stores"].loc[data["stores"].night_enabled, ["store_id","city"]]
    days = pd.DataFrame({"date":pd.date_range(LAUNCH, END-pd.Timedelta(days=1))})
    calendar = enabled.merge(days, how="cross")
    counts = n.groupby(["store_id","date"]).size().rename("night_orders").reset_index()
    calendar = calendar.merge(counts, how="left", on=["store_id","date"])
    calendar["night_orders"] = calendar.night_orders.fillna(0).astype(int)
    calendar["store_cost"] = cost["night_store_cost_per_store_per_night_inr"]
    calendar["week"] = ((calendar.date-START).dt.days//7+1).astype(int)
    # Occupied store-night costs allocated to its own orders.
    a = a.merge(calendar[["store_id","date","night_orders","store_cost"]],
                on=["store_id","date"], how="left", validate="many_to_one")
    eligible = a.since_launch & a.period.eq("Night")
    a["allocated_store_cost"] = np.where(eligible,
        a.store_cost / a.night_orders.replace(0, np.nan), 0.0)
    assert a.allocated_store_cost.notna().all()
    a["margin"] = a.variable_margin-a.allocated_store_cost
    a = a.drop(columns=["night_orders","store_cost"])

    # A separate ledger makes empty store-nights visible, even with no order row.
    # For hour/group filters, split each empty store's cost by city-night order mix;
    # if that entire city-night has zero orders, split evenly over 4 hours x groups.
    keys = ["store_id","city","date","week","hour","experiment_group"]
    ledger = a[eligible].groupby(keys, as_index=False).allocated_store_cost.sum()
    ledger = ledger.rename(columns={"allocated_store_cost":"fixed_cost"})
    city_mix = n.groupby(["city","date","hour","experiment_group"]).size().rename("n").reset_index()
    groups = sorted(data["experiment_assignment"].experiment_group.unique())
    extra = []
    for row in calendar[calendar.night_orders.eq(0)].itertuples(index=False):
        mix = city_mix[(city_mix.city==row.city)&(city_mix.date==row.date)]
        split = [(int(x.hour),x.experiment_group,x.n/mix.n.sum()) for x in mix.itertuples()]
        if not split:
            split = [(h,g,1/(4*len(groups))) for h in range(4) for g in groups]
        extra.extend(dict(store_id=row.store_id,city=row.city,date=row.date,
                          week=row.week,hour=h,experiment_group=g,
                          fixed_cost=row.store_cost*w) for h,g,w in split)
    if extra:
        ledger = pd.concat([ledger, pd.DataFrame(extra)], ignore_index=True)
    ledger["period"] = "Night"
    assert np.isclose(ledger.fixed_cost.sum(), calendar.store_cost.sum())
    assert len(calendar) == len(enabled)*len(days)
    assert int(calendar.night_orders.sum()) == len(n)
    return a, calendar, ledger

def summarize(orders, ledger, by):
    """Independent order and fixed-cost aggregations, combined at matching grain."""
    x = orders.groupby(by, as_index=False).agg(
        orders=("order_id","size"), gmv=("gmv","sum"),
        net_gmv=("net_gmv","sum"), refunds=("refund_gmv","sum"),
        discounts=("discount","sum"), fees=("delivery_fee","sum"),
        net_revenue=("net_revenue","sum"), rider_cost=("rider_cost","sum"),
        packaging_cost=("packaging_cost","sum"), variable_margin=("variable_margin","sum"),
        refund_adjusted_variable_margin=("refund_adjusted_variable_margin","sum"),
        on_time=("on_time","sum"))
    fixed = ledger.groupby(by, as_index=False).fixed_cost.sum()
    x = x.merge(fixed, on=by, how="outer")
    numeric = [c for c in x.columns if c not in by]
    x[numeric] = x[numeric].fillna(0)
    x["total_margin"] = x.variable_margin-x.fixed_cost
    x["cm_per_order"] = x.total_margin/x.orders.replace(0, np.nan)
    x["refund_adjusted_cm_per_order"] = (
        (x.refund_adjusted_variable_margin-x.fixed_cost)/x.orders.replace(0,np.nan)
    )
    x["aov"] = x.gmv/x.orders.replace(0,np.nan)
    x["on_time_pct"] = 100*x.on_time/x.orders.replace(0,np.nan)
    return x

def main():
    data = load_data()
    a = pd.read_parquet(PROCESSED/"clean_orders.parquet")
    orders, calendar, ledger = build_economics(a, data)
    orders.to_parquet(PROCESSED/"orders_economics.parquet", index=False)
    calendar.to_parquet(PROCESSED/"store_night_calendar.parquet", index=False)
    ledger.to_parquet(PROCESSED/"store_cost_allocations.parquet", index=False)
    x = orders[orders.since_launch]
    result = summarize(x, ledger, ["city","period"])
    result.to_csv(REPORTS/"unit_economics_by_city.csv", index=False)
    summarize(x, ledger, ["hour","period","city"]).to_csv(
        REPORTS/"unit_economics_by_hour.csv", index=False)
    print("Store-nights:", len(calendar), "Empty:", int(calendar.night_orders.eq(0).sum()),
          "Fixed costs:", calendar.store_cost.sum())
    print(summarize(x,ledger,["period"]).round(2).to_string(index=False))
    return orders, calendar, ledger

if __name__ == "__main__":
    main()
