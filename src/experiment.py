"""M4: randomized experiment, user-level ITT and ratio confidence intervals."""
import numpy as np
import pandas as pd
from scipy import stats
from src.data_loader import load_data, PROCESSED, REPORTS

def ratio_stats(numerator, denominator):
    """Ratio of sums and user-cluster delta-method variance of the estimate."""
    num, den = np.asarray(numerator,dtype=float), np.asarray(denominator,dtype=float)
    if not len(den) or den.mean()==0:
        return np.nan, np.nan
    value = num.sum()/den.sum()
    # Each user contributes one linearized residual, retaining within-user dependence.
    influence = (num-value*den)/den.mean()
    return value, influence.var(ddof=1)/len(den)

def compare(users, metric, numerator, denominator, unit):
    out = {}
    for group in ["free_delivery","control"]:
        g=users[users.experiment_group.eq(group)]
        den = g[denominator] if denominator else np.ones(len(g))
        out[group], out[group+"_var"] = ratio_stats(g[numerator],den)
    t,c=out["free_delivery"],out["control"]
    se=np.sqrt(out["free_delivery_var"]+out["control_var"])
    diff=t-c
    return dict(metric=metric, unit=unit, free_delivery=t, control=c,
                difference=diff, lift_pct=(t/c-1)*100 if c>0 and t>=0 else np.nan,
                ci_low=diff-1.96*se, ci_high=diff+1.96*se,
                p_value=2*stats.norm.sf(abs(diff/se)) if se>0 else np.nan)

def adjusted_effect(users, outcome):
    """Sensitivity: OLS difference adjusted for pre-activity, pre-frequency and city.
    HC1 heteroskedasticity-robust standard errors; one row per assigned user.
    """
    treatment=users.experiment_group.eq("free_delivery").astype(float)
    city=pd.get_dummies(users.city,drop_first=True,dtype=float)
    X=np.column_stack([np.ones(len(users)),treatment,users.pre_orders,
                       users.pre_active,city])
    y=users[outcome].to_numpy(dtype=float)
    beta=np.linalg.lstsq(X,y,rcond=None)[0]
    residual=y-X@beta
    bread=np.linalg.inv(X.T@X)
    meat=X.T@((residual**2)[:,None]*X)
    variance=bread@meat@bread*len(y)/(len(y)-X.shape[1])
    se=np.sqrt(variance[1,1])
    return dict(outcome=outcome,adjusted_difference=beta[1],
                ci_low=beta[1]-1.96*se,ci_high=beta[1]+1.96*se,
                p_value=2*stats.norm.sf(abs(beta[1]/se)))

def analyze_experiment(orders, ledger, data):
    assignment=data["experiment_assignment"].merge(
        data["customers"][["customer_id","city"]], on="customer_id",validate="one_to_one")
    night=orders[orders.since_launch & orders.period.eq("Night")].copy()
    postday=orders[orders.since_launch & orders.period.eq("Day")]
    pre=orders[~orders.since_launch]
    per=night.groupby("customer_id",as_index=False).agg(
        night_orders=("order_id","size"), night_gmv=("gmv","sum"),
        variable_margin=("variable_margin","sum"),
        occupied_margin=("margin","sum"))
    preagg=pre.groupby("customer_id").agg(
        pre_orders=("order_id","size"),pre_gmv=("gmv","sum")).reset_index()
    daytime=postday.groupby("customer_id").size().rename("post_day_orders").reset_index()
    users=assignment.merge(per,how="left",on="customer_id",validate="one_to_one")
    users=users.merge(preagg,how="left",on="customer_id",validate="one_to_one")
    users=users.merge(daytime,how="left",on="customer_id",validate="one_to_one")
    numeric=["night_orders","night_gmv","variable_margin","occupied_margin",
             "pre_orders","pre_gmv","post_day_orders"]
    users[numeric]=users[numeric].fillna(0)
    users["converted"]=(users.night_orders>0).astype(int)
    users["pre_active"]=(users.pre_orders>0).astype(int)
    # Account for any empty store-night charges by experiment group, spreading them over
    # assigned users; this is a shared accounting allocation, not a causal cost estimate.
    full=ledger.groupby("experiment_group").fixed_cost.sum()
    occupied=night.groupby("experiment_group").allocated_store_cost.sum()
    additional=(full-occupied).fillna(full).clip(lower=0)
    sizes=users.experiment_group.value_counts()
    users["allocated_margin"]=users.occupied_margin-users.experiment_group.map(
        (additional/sizes).fillna(0)).fillna(0)
    assert np.isclose(users.allocated_margin.sum(), night.variable_margin.sum()-ledger.fixed_cost.sum())

    totals=users.groupby("experiment_group",as_index=False).agg(
        assigned_users=("customer_id","size"),converters=("converted","sum"),
        orders=("night_orders","sum"),gmv=("night_gmv","sum"),
        variable_margin=("variable_margin","sum"),allocated_margin=("allocated_margin","sum"))
    observed=users.experiment_group.value_counts().reindex(["free_delivery","control"])
    srm=stats.chisquare(observed,f_exp=np.repeat(len(users)/2,2))
    city=pd.crosstab(users.city,users.experiment_group)
    citytest=stats.chi2_contingency(city)
    balance=pd.DataFrame([
        dict(check="50:50 sample ratio (chi-square)",statistic=srm.statistic,p_value=srm.pvalue),
        dict(check="City balance (chi-square)",statistic=citytest.statistic,p_value=citytest.pvalue)])
    baseline=pd.DataFrame([
        compare(users,"Pre-launch orders per user","pre_orders",None,"orders/user"),
        compare(users,"Pre-launch active rate","pre_active",None,"fraction"),
        compare(users,"Pre-launch AOV","pre_gmv","pre_orders","INR/order")])
    metrics=pd.DataFrame([
        compare(users,"Night conversion","converted",None,"fraction"),
        compare(users,"Night orders / assigned user","night_orders",None,"orders/user"),
        compare(users,"Night AOV","night_gmv","night_orders","INR/order"),
        compare(users,"Variable margin / assigned user","variable_margin",None,"INR/user"),
        compare(users,"Allocated margin / assigned user","allocated_margin",None,"INR/user"),
        compare(users,"Variable margin / night order","variable_margin","night_orders","INR/order"),
        compare(users,"Allocated margin / night order","allocated_margin","night_orders","INR/order"),
        compare(users,"Day orders / assigned user (post-launch)","post_day_orders",None,"orders/user")])
    weekly=[]
    pivot=night.groupby(["customer_id","week"]).size().unstack(fill_value=0)
    weekly_users=users[["customer_id","experiment_group"]].merge(
        pivot.reindex(columns=range(9,17),fill_value=0),
        left_on="customer_id",right_index=True,how="left").fillna(0)
    for week in range(9,17):
        m=compare(weekly_users,f"Week {week}",week,None,"orders/user")
        weekly.append(dict(week=week,**m))
    weekly=pd.DataFrame(weekly)
    weekly_users["late_minus_early"]=(weekly_users[[15,16]].mean(axis=1)
                                    -weekly_users[[9,10]].mean(axis=1))
    novelty=pd.DataFrame([compare(weekly_users,"Change in effect: last 2 vs first 2 weeks",
                                 "late_minus_early",None,"orders/user/week")])
    # Promo compliance is an implementation check, not a reason to remove assigned users.
    compliance=night.groupby("experiment_group",as_index=False).agg(
        orders=("order_id","size"), zero_fee_orders=("delivery_fee",lambda s:int(s.eq(0).sum())))
    compliance["zero_fee_pct"]=100*compliance.zero_fee_orders/compliance.orders
    adjusted=pd.DataFrame([adjusted_effect(users,m) for m in
                           ["converted","night_orders","variable_margin"]])
    city=city.reset_index()
    return dict(experiment_totals=totals,experiment_balance=balance,
                experiment_city_balance=city,experiment_baseline=baseline,
                experiment_metrics=metrics,experiment_weekly=weekly,
                experiment_novelty=novelty,experiment_compliance=compliance,
                experiment_adjusted=adjusted)

def main():
    data=load_data()
    orders=pd.read_parquet(PROCESSED/"orders_economics.parquet")
    ledger=pd.read_parquet(PROCESSED/"store_cost_allocations.parquet")
    results=analyze_experiment(orders,ledger,data)
    for name,frame in results.items():
        frame.to_csv(REPORTS/f"{name}.csv",index=False)
        print(f"\n{name}\n{frame.round(5).to_string(index=False)}")
    return results

if __name__=="__main__":
    main()
