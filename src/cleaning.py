"""M1: validate, normalize, deduplicate, link refunds, and enrich orders."""
import pandas as pd
from src.data_loader import load_data, PROCESSED, REPORTS, START, LAUNCH, END

CITY_MAP = {
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

def clean_orders(data):
    raw = data["orders"].copy()
    audit = []
    def record(issue, affected, before, after, fix):
        audit.append(dict(issue=issue, rows_affected=int(affected),
                          before_rows=int(before), after_rows=int(after), fix=fix))

    n = len(raw)
    utc = raw["created_at"].str.endswith("Z", na=False)
    assert (utc == raw["source_system"].eq("legacy_pos")).all()
    record("UTC timestamps (raw)", utc.sum(), n, n,
           "Convert Z-suffixed UTC timestamps to Asia/Kolkata; app timestamps already IST")
    city = raw["city"].str.strip().str.lower().map(CITY_MAP)
    assert city.notna().all(), "Unmapped city"
    record("Test flags (raw)", raw.is_test.sum(), n, n,
           "Raw diagnostic before deduplication; not an additional removal")
    record("City spelling (raw)", city.ne(raw.city).sum(), n, n,
           f"Standardize {raw.city.nunique()} labels to {city.nunique()} canonical cities")
    # Exact matches are only a subset of duplicate order IDs.
    d = raw.drop_duplicates().copy()
    record("Exact duplicate rows", n-len(d), n, len(d), "Drop identical rows")

    utc = d.created_at.str.endswith("Z")
    # Parse UTC values separately; naive app values are already local time.
    d["created_ist"] = pd.to_datetime(d.created_at.where(~utc),
                                      format="%Y-%m-%d %H:%M:%S", errors="raise")
    d.loc[utc, "created_ist"] = (
        pd.to_datetime(d.loc[utc, "created_at"], utc=True, errors="raise")
        .dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    )
    d["city"] = d.city.str.strip().str.lower().map(CITY_MAP)
    assert d.created_ist.notna().all()
    # All business columns must agree within repeated event IDs after normalization.
    # Do NOT simply deduplicate the base ID after stripping refund suffixes.
    business_cols = [c for c in d.columns if c not in
                     ["order_id", "created_at", "source_system"]]
    repeated = d[d.duplicated("order_id", keep=False)]
    conflicts = repeated.groupby("order_id")[business_cols].nunique(dropna=False).gt(1)
    assert not conflicts.any().any(), "Conflicting duplicate IDs need review"
    before = len(d)
    d = d.drop_duplicates("order_id").copy()
    record("Additional duplicate IDs", before-len(d), before, len(d),
           "After city/IST normalization, identical business events share raw order_id")
    duplicates = n-len(d)
    record("All duplicates removed", duplicates, n, len(d),
           "Exact plus equivalent ID duplicates; subtotal, not an additional removal")

    before = len(d)
    tests = d.is_test | d.order_id.str.startswith("T")
    d = d[~tests].copy()
    record("Test orders after deduplication", tests.sum(), before, len(d),
           "Exclude test flag or test ID prefix")
    assert set(d.status.unique()) == {"DELIVERED", "REFUNDED", "CANCELLED"}
    r = d[d.status.eq("REFUNDED")].copy()
    a = d[d.status.eq("DELIVERED")].copy()
    record("Cancelled orders", d.status.eq("CANCELLED").sum(), len(d),
           len(d)-d.status.eq("CANCELLED").sum(), "Exclude cancellations")
    record("Refund rows", len(r), len(a)+len(r), len(a),
           "Keep in separate linked table, never count as delivered orders")
    assert r.order_id.str.endswith("-R").all() and r.gmv.lt(0).all()
    r["original_order_id"] = r.order_id.str.removesuffix("-R")
    r["refund_gmv"] = -r.gmv
    assert r.original_order_id.isin(a.order_id).all(), "Unmatched refund"
    assert a.order_id.is_unique
    refunds = r.groupby("original_order_id", as_index=False).refund_gmv.sum()
    a = a.merge(refunds, left_on="order_id", right_on="original_order_id",
                how="left", validate="one_to_one").drop(columns="original_order_id")
    a["refund_gmv"] = a.refund_gmv.fillna(0.0)
    assert a.refund_gmv.le(a.gmv + 0.01).all(), "Refund exceeds original GMV"
    a["net_gmv"] = a.gmv-a.refund_gmv
    a["date"] = a.created_ist.dt.normalize()
    a["hour"] = a.created_ist.dt.hour
    a["period"] = a.hour.lt(4).map({True:"Night", False:"Day"})
    a["week"] = ((a.date-START).dt.days // 7 + 1).astype(int)
    a["since_launch"] = a.created_ist.ge(LAUNCH)
    a["on_time"] = a.delivered_minutes.le(a.promised_minutes)
    assert a.created_ist.ge(START).all() and a.created_ist.lt(END).all()
    assert a.delivered_minutes.notna().all() and a.delivered_minutes.ge(0).all()
    assert a.gmv.gt(0).all() and a.discount.ge(0).all() and a.discount.le(a.gmv).all()

    for dim, key in [("customers","customer_id"),("stores","store_id"),("riders","rider_id")]:
        table = data[dim]
        assert table[key].is_unique and a[key].isin(table[key]).all()
        match = a[key].map(table.set_index(key).city)
        assert match.eq(a.city).all(), f"City conflict: {dim}"
    a = a.merge(data["stores"][["store_id","night_enabled"]], on="store_id",
                validate="many_to_one")
    exp = data["experiment_assignment"]
    assert exp.customer_id.is_unique and exp.customer_id.isin(data["customers"].customer_id).all()
    a = a.merge(exp[["customer_id", "experiment_group"]], on="customer_id",
                how="left", validate="many_to_one")
    assert a.experiment_group.notna().all()
    assert a.loc[a.period.eq("Night") & a.since_launch, "night_enabled"].all()
    record("Missing promo codes (raw)", raw.promo_code.isna().sum(), n, n,
           "No promotion recorded; preserve nulls instead of imputing")
    record("Missing delivery duration (raw)", raw.delivered_minutes.isna().sum(), n, n,
           "Expected on cancelled/refunded events; validate delivered records separately")
    record("Delivered missing durations", 0, len(a), len(a), "Validated no missing durations")
    record("Unmatched refund IDs", 0, len(a), len(a), "Every -R refund links to a delivered original")
    record("Delivered orders (final)", len(a), len(a), len(a), "One unique delivered order per row")
    # Reconciliation: duplicate + tests + cancellations + refund events + delivered = raw.
    assert n == duplicates + tests.sum() + d.status.eq("CANCELLED").sum() + len(r) + len(a)
    return a, r, pd.DataFrame(audit)

def main():
    data = load_data()
    orders, refunds, audit = clean_orders(data)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    (REPORTS/"data_quality").mkdir(parents=True, exist_ok=True)
    orders.to_parquet(PROCESSED/"clean_orders.parquet", index=False)
    refunds.to_parquet(PROCESSED/"refunds.parquet", index=False)
    audit.to_csv(REPORTS/"data_quality"/"cleaning_audit.csv", index=False)
    print(audit.to_string(index=False))
    return orders, refunds, audit

if __name__ == "__main__":
    main()
