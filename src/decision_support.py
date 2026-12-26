"""Business decision support built from the validated order and full cost ledgers."""
import numpy as np
import pandas as pd
from src.data_loader import END, PROCESSED, REPORTS

def night_slice(orders):
    return orders.loc[orders.since_launch & orders.period.eq("Night")].copy()

def store_economics(orders, calendar, by=("city","store_id")):
    """Calendar first: retain stores and weeks with zero orders."""
    by=list(by)
    n=night_slice(orders)
    physical=calendar.groupby(by,as_index=False).agg(
        store_nights=("date","size"),fixed_cost=("store_cost","sum"),
        empty_nights=("night_orders",lambda s:int(s.eq(0).sum())))
    observed=n.groupby(by,as_index=False).agg(
        orders=("order_id","size"),gmv=("gmv","sum"),net_gmv=("net_gmv","sum"),
        refunds=("refund_gmv","sum"),net_revenue=("net_revenue","sum"),
        rider_cost=("rider_cost","sum"),packaging_cost=("packaging_cost","sum"),
        variable_margin=("variable_margin","sum"),
        refund_adjusted_variable_margin=("refund_adjusted_variable_margin","sum"),
        on_time=("on_time","sum"))
    result=physical.merge(observed,how="left",on=by,validate="one_to_one")
    nums=result.columns.difference(by)
    result[nums]=result[nums].fillna(0)
    for group in ("free_delivery","control"):
        g=n[n.experiment_group.eq(group)].groupby(by,as_index=False).agg(
            **{group+"_orders":("order_id","size"),group+"_vm":("variable_margin","sum")})
        result=result.merge(g,how="left",on=by,validate="one_to_one")
        result[[group+"_orders",group+"_vm"]]=result[[group+"_orders",group+"_vm"]].fillna(0)
    result["orders_per_store_night"]=result.orders/result.store_nights
    result["variable_cm_per_order"]=result.variable_margin/result.orders.replace(0,np.nan)
    result["fixed_per_store_night"]=result.fixed_cost/result.store_nights
    result["cm_per_order"]=(result.variable_margin-result.fixed_cost)/result.orders.replace(0,np.nan)
    result["total_margin"]=result.variable_margin-result.fixed_cost
    result["refund_adjusted_total_margin"]=result.refund_adjusted_variable_margin-result.fixed_cost
    result["break_even_orders_per_store_night"]=np.where(result.variable_cm_per_order.gt(0),
        result.fixed_per_store_night/result.variable_cm_per_order,np.nan)
    result["whole_order_hurdle"]=np.ceil(result.break_even_orders_per_store_night)
    result["density_gap"]=result.break_even_orders_per_store_night-result.orders_per_store_night
    result["required_volume_increase_pct"]=100*(result.break_even_orders_per_store_night/
        result.orders_per_store_night.replace(0,np.nan)-1)
    result["aov"]=result.gmv/result.orders.replace(0,np.nan)
    result["refund_rate_pct"]=100*result.refunds/result.gmv.replace(0,np.nan)
    result["on_time_pct"]=100*result.on_time/result.orders.replace(0,np.nan)
    result["avoidability_threshold_pct"]=100*result.variable_margin/result.fixed_cost.replace(0,np.nan)
    assert np.isclose(result.fixed_cost.sum(),calendar.store_cost.sum())
    assert np.isclose(result.total_margin.sum(),n.variable_margin.sum()-calendar.store_cost.sum())
    assert np.isclose(result.orders.sum(),len(n))
    return result.sort_values("total_margin").reset_index(drop=True)

def operating_scenario(stores, paused=(), avoidable_pct=100, fee_increase=0,
                       free_demand_change_pct=0, all_demand_change_pct=0,
                       rider_saving=0, basket_increase=0, goods_margin_rate=.22):
    """Transparent sensitivity, not a causal forecast.
    Paused-store demand is lost, not shifted. Only specified fixed costs disappear.
    Fee increase applies exclusively to retained orders in the original free arm;
    demand changes are explicit assumptions, while the control arm is unchanged
    except for the all-demand assumption. Basket uplift holds discounts constant.
    """
    if not (0<=avoidable_pct<=100 and free_demand_change_pct>=-100 and all_demand_change_pct>=-100):
        raise ValueError("Invalid cost or demand assumption")
    if not set(paused).issubset(stores.store_id):
        raise ValueError("Unknown paused store")
    active=stores.loc[~stores.store_id.isin(paused)]
    inactive=stores.loc[stores.store_id.isin(paused)]
    common=1+all_demand_change_pct/100
    free_multiplier=common*(1+free_demand_change_pct/100)
    control_multiplier=common
    free=active.free_delivery_orders.sum()*free_multiplier
    control=active.control_orders.sum()*control_multiplier
    orders=free+control
    variable=(active.free_delivery_vm.sum()*free_multiplier+
              active.control_vm.sum()*control_multiplier+free*fee_increase+
              orders*(rider_saving+goods_margin_rate*basket_increase))
    fixed=active.fixed_cost.sum()+inactive.fixed_cost.sum()*(1-avoidable_pct/100)
    baseline=stores.total_margin.sum()
    margin=variable-fixed
    return dict(active_stores=len(active),paused_stores=len(inactive),
                projected_orders=orders,variable_margin=variable,fixed_cost=fixed,
                contribution=margin,cm_per_order=margin/orders if orders else np.nan,
                change_vs_baseline=margin-baseline,lost_observed_orders=inactive.orders.sum(),
                unavoidable_paused_cost=inactive.fixed_cost.sum()*(1-avoidable_pct/100),
                avoidable_pct=avoidable_pct,fee_increase=fee_increase,
                free_demand_change_pct=free_demand_change_pct,
                all_demand_change_pct=all_demand_change_pct,rider_saving=rider_saving,
                basket_increase=basket_increase)

def strategy_options(stores, observed_control_fee, goods_margin_rate=.22):
    low=stores.groupby("city").total_margin.sum().nsmallest(2).index
    paused=stores.loc[stores.city.isin(low),"store_id"].tolist()
    # These assumptions are explicit scenarios, not an estimate of price elasticity.
    cases=[
        ("Observed baseline",{}),
        ("Restore fee; unchanged demand",dict(fee_increase=observed_control_fee)),
        ("Restore fee; free-arm orders -15%",dict(fee_increase=observed_control_fee,free_demand_change_pct=-15)),
        ("Pause two largest-loss cities; 50% cost avoided",dict(paused=paused,avoidable_pct=50)),
        ("Pause two largest-loss cities; 100% cost avoided",dict(paused=paused,avoidable_pct=100)),
        ("Two-city pilot; restore fee; free demand -15%; 75% cost avoided",
         dict(paused=paused,avoidable_pct=75,fee_increase=observed_control_fee,free_demand_change_pct=-15)),
        ("Improve economics; rider -₹5, basket +₹50",dict(rider_saving=5,basket_increase=50))]
    return pd.DataFrame([dict(scenario=name,**operating_scenario(stores,goods_margin_rate=goods_margin_rate,**kw)) for name,kw in cases])

def retention_cohorts(orders):
    """First-night calendar-week cohorts plus equal 7/14-day observation windows."""
    n=night_slice(orders).sort_values(["customer_id","created_ist","order_id"])
    first=n.groupby("customer_id",as_index=False).first()[["customer_id","created_ist","week","experiment_group"]]
    first=first.rename(columns={"created_ist":"first_night","week":"cohort_week"})
    second=n.loc[n.groupby("customer_id").cumcount().eq(1),["customer_id","created_ist"]]
    second=second.rename(columns={"created_ist":"second_night"})
    users=first.merge(second,on="customer_id",how="left",validate="one_to_one")
    grid=[]
    active=n[["customer_id","week"]].drop_duplicates().merge(
        first[["customer_id","cohort_week","experiment_group"]],on="customer_id",validate="many_to_one")
    for name,sub in [("All night users",users),*list(users.groupby("experiment_group"))]:
        activity=active[active.customer_id.isin(sub.customer_id)]
        for week,cohort in sub.groupby("cohort_week"):
            for elapsed in range(8):
                observable=week+elapsed<=16
                count=activity.loc[activity.cohort_week.eq(week)&activity.week.eq(week+elapsed),"customer_id"].nunique() if observable else np.nan
                grid.append(dict(group=name,cohort_week=week,weeks_since_first=elapsed,
                    cohort_users=len(cohort),returning_users=count,
                    retention_pct=100*count/len(cohort) if observable else np.nan,
                    observable=observable))
    windows=[]
    for name,sub in [("All night users",users),*list(users.groupby("experiment_group"))]:
        for days in [7,14,28]:
            eligible=sub[sub.first_night+pd.Timedelta(days=days)<=END]
            repeat=(eligible.second_night-eligible.first_night).le(pd.Timedelta(days=days))
            windows.append(dict(group=name,followup_days=days,eligible_users=len(eligible),
                repeat_users=int(repeat.sum()),repeat_pct=100*repeat.mean() if len(eligible) else np.nan))
    return pd.DataFrame(grid),pd.DataFrame(windows)

def hourly_operations(orders,ledger):
    from src.economics import summarize
    n=night_slice(orders)
    h=summarize(n,ledger,["city","hour"])
    h["refund_rate_pct"]=100*h.refunds/h.gmv.replace(0,np.nan)
    h["variable_cm_per_order"]=h.variable_margin/h.orders.replace(0,np.nan)
    # If an hour is removed and all demand is lost, avoidable saving must exceed
    # its variable margin; allocated fixed cost is NOT automatically avoidable.
    h["minimum_cost_saving_to_drop_hour"]=h.variable_margin.clip(lower=0)
    h["minimum_saving_pct_city_night_cost"]=100*h.minimum_cost_saving_to_drop_hour/h.city.map(
        ledger.groupby("city").fixed_cost.sum())
    return h

def experiment_value(experiment):
    m=experiment["experiment_metrics"].set_index("metric")
    users=experiment["experiment_totals"].set_index("experiment_group").loc["free_delivery","assigned_users"]
    freq=m.loc["Night orders / assigned user"]
    vm=m.loc["Variable margin / assigned user"]
    # Scaled ITT difference for observed treatment population, not a realized ledger delta.
    return pd.DataFrame([
        dict(metric="Incremental night orders per assigned user",estimate=freq.difference,ci_low=freq.ci_low,ci_high=freq.ci_high,unit="orders/user"),
        dict(metric="Incremental variable margin per assigned user",estimate=vm.difference,ci_low=vm.ci_low,ci_high=vm.ci_high,unit="INR/user"),
        dict(metric="Estimated incremental orders at treatment population size",estimate=freq.difference*users,ci_low=freq.ci_low*users,ci_high=freq.ci_high*users,unit="orders"),
        dict(metric="Estimated incremental variable margin at treatment population size",estimate=vm.difference*users,ci_low=vm.ci_low*users,ci_high=vm.ci_high*users,unit="INR"),
    ])

def financial_forecast(forecast,stores):
    out=forecast["forecast_weekly"].copy()
    vm=stores.variable_margin.sum()/stores.orders.sum()
    fixed_per_day=stores.fixed_cost.sum()/56
    out["break_even_orders"]=7*fixed_per_day/vm if vm>0 else np.nan
    out["projected_variable_margin"]=out.forecast_orders*vm
    out["fixed_cost"]=7*fixed_per_day
    out["projected_contribution"]=out.projected_variable_margin-out.fixed_cost
    out["orders_gap_to_break_even"]=out.break_even_orders-out.forecast_orders
    out["required_fixed_cost_reduction"]=(-out.projected_contribution).clip(lower=0)
    out["required_extra_vm_per_order"]=out.fixed_cost/out.forecast_orders.replace(0,np.nan)-vm
    return out


def timestamp_impact(orders):
    """Counterfactual naive reading of retained raw timestamps versus canonical IST."""
    literal=pd.to_datetime(orders.created_at.str.replace("T"," ",regex=False).str.removesuffix("Z"),
                           format="%Y-%m-%d %H:%M:%S")
    before=literal.dt.hour.lt(4)
    after=orders.period.eq("Night")
    naive_launch=literal.ge(pd.Timestamp("2026-09-28"))
    actual=orders.since_launch
    return pd.DataFrame([
        dict(metric="Retained delivered timestamps",count=len(orders)),
        dict(metric="Night/day classification would change",count=int(before.ne(after).sum())),
        dict(metric="Launch inclusion would change",count=int(naive_launch.ne(actual).sum())),
        dict(metric="Day to night after normalization",count=int((~before&after).sum())),
        dict(metric="Night to day after normalization",count=int((before&~after).sum()))
    ])

def service_comparison(orders):
    post=orders.loc[orders.since_launch].copy()
    return post.groupby("period",as_index=False).agg(
        orders=("order_id","size"),median_minutes=("delivered_minutes","median"),
        mean_minutes=("delivered_minutes","mean"),mean_promised_minutes=("promised_minutes","mean"),
        official_on_time_pct=("on_time",lambda s:100*s.mean()),
        within_10_min_pct=("delivered_minutes",lambda s:100*s.le(10).mean()),
        within_15_min_pct=("delivered_minutes",lambda s:100*s.le(15).mean()))

def promo_economics(orders):
    post=orders.loc[orders.since_launch].copy()
    post["promo_code"]=post.promo_code.fillna("No promo")
    out=post.groupby(["period","promo_code"],as_index=False).agg(
        orders=("order_id","size"),gmv=("gmv","sum"),discount=("discount","sum"),
        refunds=("refund_gmv","sum"),variable_margin=("variable_margin","sum"))
    out["aov"]=out.gmv/out.orders
    out["discount_per_order"]=out.discount/out.orders
    out["variable_cm_per_order"]=out.variable_margin/out.orders
    out["refund_rate_pct"]=100*out.refunds/out.gmv
    return out

def decision_frontier(stores, observed_control_fee, goods_margin_rate=.22):
    """Conditional pilot economics across cost avoidability and free-arm demand loss."""
    low=stores.groupby("city").total_margin.sum().nsmallest(2).index
    paused=stores.loc[stores.city.isin(low),"store_id"].tolist()
    result=[]
    for avoid in range(0,101,10):
        for demand in range(-50,11,5):
            outcome=operating_scenario(stores,paused,avoid,observed_control_fee,demand,
                                       goods_margin_rate=goods_margin_rate)
            result.append(dict(avoidable_pct=avoid,free_demand_change_pct=demand,
                contribution=outcome["contribution"],profitable=outcome["contribution"]>=0))
    return pd.DataFrame(result)

def analyze_decisions(orders,calendar,ledger,experiment,forecast,cost_sheet):
    stores=store_economics(orders,calendar)
    cities=store_economics(orders,calendar,("city",))
    weekly=store_economics(orders,calendar,("city","store_id","week"))
    cohort,followup=retention_cohorts(orders)
    n=night_slice(orders)
    fee=float(n.loc[n.experiment_group.eq("control"),"delivery_fee"].mean())
    rate=float(cost_sheet["gross_margin_on_goods"])
    result=dict(store_profitability=stores,city_break_even=cities,store_weekly=weekly,
        hourly_operations=hourly_operations(orders,ledger),retention_cohorts=cohort,
        retention_followup=followup,operating_scenarios=strategy_options(stores,fee,rate),
        experiment_value=experiment_value(experiment),forecast_financial_plan=financial_forecast(forecast,stores),
        timestamp_impact=timestamp_impact(orders),service_comparison=service_comparison(orders),
        promo_economics=promo_economics(orders),decision_frontier=decision_frontier(stores,fee,rate))
    base=result["operating_scenarios"].iloc[0]
    assert np.isclose(base.contribution,stores.total_margin.sum())
    return result

def main():
    from src.data_loader import load_data
    from src.experiment import analyze_experiment
    from src.forecasting import forecast_demand
    orders=pd.read_parquet(PROCESSED/"orders_economics.parquet")
    calendar=pd.read_parquet(PROCESSED/"store_night_calendar.parquet")
    ledger=pd.read_parquet(PROCESSED/"store_cost_allocations.parquet")
    data=load_data()
    result=analyze_decisions(orders,calendar,ledger,analyze_experiment(orders,ledger,data),
                             forecast_demand(orders),data["cost_sheet"])
    for key,frame in result.items():
        frame.to_csv(REPORTS/f"{key}.csv",index=False)
    print(result["city_break_even"][["city","orders","total_margin","orders_per_store_night","whole_order_hurdle"]].round(2).to_string(index=False))
    print(result["operating_scenarios"][["scenario","projected_orders","contribution","change_vs_baseline"]].round(2).to_string(index=False))
    return result

if __name__=="__main__":
    main()
