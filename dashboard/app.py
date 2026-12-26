"""Zippto Night Owl — interactive business intelligence dashboard."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from src.data_loader import load_data, download_dataset
from src.cleaning import clean_orders
from src.economics import build_economics, summarize
from src.business_analysis import answer_questions
from src.experiment import analyze_experiment
from src.forecasting import forecast_demand
from src.bonus_analysis import simulator_baseline, simulate, ask_data
from src.pipeline import build_analysis
from src.decision_support import operating_scenario

st.set_page_config(page_title="Zippto | Night Owl",page_icon="🌙",layout="wide")
TEAL,AMBER,CORAL,BLUE,MUTED="#36D6BD","#FFC66A","#FF8290","#83A7FF","#A9BBCF"
PERIOD_COLORS={"Day":TEAL,"Night":AMBER}
GROUP_COLORS={"free_delivery":AMBER,"control":TEAL,"Free delivery":AMBER,"Control":TEAL}
CITY_COLORS={"Bengaluru":TEAL,"Mumbai":BLUE,"Gurugram":AMBER,"Hyderabad":CORAL}
st.markdown("""<style>
.block-container{max-width:1480px;padding-top:2rem;padding-bottom:3rem}
[data-testid="stSidebar"]{border-right:1px solid #23344B}
[data-testid="stMetric"]{border:1px solid #30445F;background:linear-gradient(135deg,#18283D,#111D30);border-radius:14px;padding:16px 18px;min-height:108px}
[data-testid="stMetricLabel"]{color:#B7C8D9;font-weight:600}
[data-testid="stMetricValue"]{font-size:clamp(1.15rem,2vw,2rem);font-weight:750}
[data-testid="stMetricDelta"]{font-size:.78rem}
h1,h2,h3{letter-spacing:-.025em}
.nightowl-brand{font-size:24px;font-weight:800;line-height:1.15;color:#36D6BD}
.nightowl-sub{font-size:12px;color:#A9BBCF;line-height:1.4;margin-top:5px}
.nightowl-header{border:1px solid #30445F;padding:20px 24px;border-radius:16px;background:linear-gradient(115deg,#142B40,#1C2440);margin-bottom:18px}
.nightowl-header h1{font-size:clamp(1.7rem,3vw,2.5rem);margin:0 0 5px;color:#E8EFF7}
.nightowl-header p{margin:0;color:#A9BBCF}
.nightowl-kicker{font-size:12px;font-weight:700;color:#36D6BD;letter-spacing:.1em;text-transform:uppercase;margin-bottom:6px}
[data-testid="stDataFrame"]{border-radius:10px}
</style>""",unsafe_allow_html=True)

@st.cache_resource(show_spinner="Preparing data and independently validating the 12 answers…")
def get_data():
    download_dataset()
    result=build_analysis()
    # Omit raw cleaned copies from the UI cache. No row-level display.
    return {k:v for k,v in result.items() if k not in ("clean","refunds")}

try:
    bundle=get_data()
    orders,calendar,ledger,audit,answers,tables,e,behaviour,forecast,decision,reconciliation=(
        bundle[k] for k in ("orders","calendar","ledger","audit","answers","questions",
                            "experiment","behaviour","forecast","decision","reconciliation"))
except Exception as exc:
    st.error(f"Dataset preparation failed: {exc}")
    st.info("Place the seven organizer files in data/raw/ locally, or check that the official dataset ZIP is accessible to the cloud server.")
    st.stop()

st.sidebar.markdown('<div class="nightowl-brand">🌙 Zippto<br>Night Owl</div><div class="nightowl-sub">Delivery analytics • 16-week study</div>',unsafe_allow_html=True)
PAGES=["Overview","Unit economics","Data quality","12 business questions","Experiment",
       "Customer behaviour","Demand forecast","Profitability simulator","Ask the data"]
page=st.sidebar.radio("Analysis",PAGES)
st.sidebar.divider()
st.sidebar.caption("Study: 3 Aug–22 Nov 2026\n\nLaunch: 28 Sep 2026 · IST")
st.sidebar.caption("Night is 00:00–03:59 IST. Official questions and experiment use the defined cohorts.")
st.sidebar.success(f"Validated: {len(reconciliation)} independent result checks")
cities=sorted(orders.city.unique())
groups=sorted(orders.experiment_group.unique())

def money(value):
    return f"{'-' if value<0 else ''}₹{abs(value):,.2f}" if pd.notna(value) else "—"

def percent(value):
    return f"{value:.2%}" if pd.notna(value) else "—"

def header(title,description):
    st.markdown(f'<div class="nightowl-header"><div class="nightowl-kicker">Zippto | Night Owl</div><h1>{title}</h1><p>{description}</p></div>',unsafe_allow_html=True)

def draw(fig,height=350):
    fig.update_layout(template="plotly_dark",height=height,
        paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",
        font={"color":"#DCE8F5","size":12},margin={"l":15,"r":15,"t":25,"b":45},
        legend={"orientation":"h","y":1.08,"x":0,"title_text":""},
        hoverlabel={"bgcolor":"#1C2940","font_color":"#F2F7FC"})
    fig.update_xaxes(gridcolor="#23344B",zeroline=False)
    fig.update_yaxes(gridcolor="#23344B",zerolinecolor="#6B829B")
    st.plotly_chart(fig,use_container_width=True,theme=None)

def table(frame):
    st.dataframe(frame,hide_index=True,use_container_width=True)

def download(frame,name,label="Download CSV"):
    st.download_button(label,frame.to_csv(index=False),name,"text/csv")

def metric_row(values):
    cols=st.columns(len(values))
    for col,(name,value) in zip(cols,values):
        col.metric(name,value)

if page in ["Overview","Unit economics"]:
    st.sidebar.subheader("Filters")
    selected_cities=st.sidebar.multiselect("City",cities,default=cities,key="filter_city")
    selected_periods=st.sidebar.multiselect("Hour band",["Day","Night"],default=["Day","Night"],key="filter_period")
    weeks=st.sidebar.slider("Week",1,16,(9,16),key="filter_week")
    selected_groups=st.sidebar.multiselect("Experiment group",groups,default=groups,key="filter_group")
    selected_hours=st.sidebar.multiselect("Hour (IST)",list(range(24)),default=list(range(24)),key="filter_hour")
    def filtered(df):
        return df[df.city.isin(selected_cities)&df.period.isin(selected_periods)&
            df.week.between(*weeks)&df.experiment_group.isin(selected_groups)&df.hour.isin(selected_hours)]
    o=filtered(orders)
    l=filtered(ledger)
    n=len(o)
    repeat=o.groupby("customer_id").size()
    total_cm=o.variable_margin.sum()-l.fixed_cost.sum()
    header("Executive overview" if page=="Overview" else "Unit economics",
           f"Orders and modeled contribution | Weeks {weeks[0]}–{weeks[1]} | All amounts INR")
    metric_row([("Delivered orders",f"{n:,}"),("Net GMV",money(o.net_gmv.sum())),
                ("Average order value",money(o.gmv.mean()))])
    metric_row([("Contribution / order",money(total_cm/n if n else np.nan)),
                ("Repeat rate (selected orders)",percent(repeat.ge(2).mean())),
                ("On-time delivery",percent(o.on_time.mean()))])
    st.caption("AOV uses gross GMV. Repeat rate uses the selected cohort. Contribution includes an independent store-cost ledger.")
    if not n:
        st.warning("No delivered orders match the selected filters. Fixed operating costs are still counted where applicable.")
    if o.empty and l.empty:
        st.stop()
    if page=="Overview":
        if weeks==(9,16) and set(selected_cities)==set(cities) and set(selected_periods)=={"Day","Night"} and set(selected_groups)==set(groups) and len(selected_hours)==24:
            ss=decision["store_profitability"]
            cc=decision["city_break_even"]
            night_loss=ss.total_margin.sum()
            concentration=cc.nsmallest(2,"total_margin").total_margin.sum()/night_loss*100 if night_loss<0 else np.nan
            st.subheader("Decision: restructure, do not expand blanket free delivery")
            st.write(f"Night orders contribute {money(ss.variable_margin.sum()/ss.orders.sum())} before fixed costs, "
                     f"but lose {money(night_loss)} after the complete night-store calendar. "
                     f"The two largest-loss cities account for {concentration:.1f}% of net night loss.")
            st.caption("Fixed launch-period evidence; changing the filters displays sectional KPIs rather than this network-level verdict.")
        summary=summarize(o,l,["period"])
        if not summary.empty:
            st.subheader("Day vs night")
            tab=summary[["period","orders","net_gmv","aov","cm_per_order","on_time_pct","total_margin"]].copy()
            table(tab.round(2))
        left,right=st.columns(2)
        with left:
            st.subheader("Weekly order volume")
            weekly=summarize(o,l,["week","period"])
            draw(px.line(weekly.sort_values("week"),x="week",y="orders",color="period",
                markers=True,color_discrete_map=PERIOD_COLORS,labels={"week":"Study week","orders":"Delivered orders"}))
        with right:
            st.subheader("Contribution by city")
            city=summarize(o,l,["city","period"])
            draw(px.bar(city,x="city",y="cm_per_order",color="period",barmode="group",
                color_discrete_map=PERIOD_COLORS,labels={"city":"City","cm_per_order":"INR / order"}))
        left,right=st.columns(2)
        with left:
            st.subheader("Hourly demand")
            hourly=summarize(o,l,["hour","period"])
            draw(px.bar(hourly,x="hour",y="orders",color="period",color_discrete_map=PERIOD_COLORS,
                labels={"hour":"Hour (IST)","orders":"Orders"}))
        with right:
            st.subheader("Service performance")
            service=summarize(o,l,["city","period"])
            draw(px.bar(service,x="city",y="on_time_pct",color="period",barmode="group",
                color_discrete_map=PERIOD_COLORS,labels={"city":"City","on_time_pct":"On-time (%)"}))
        st.subheader("Drill down")
        grain=st.radio("Group results by",["City → store","Week → date","Hour"],horizontal=True)
        by={"City → store":["city","store_id"],"Week → date":["week","date"],"Hour":["hour"]}[grain]
        detail=summarize(o,l,by)
        table(detail[by+["orders","net_gmv","aov","total_margin","cm_per_order","on_time_pct"]].round(2))
        download(detail,"filtered_summary.csv","Download filtered summary")
    else:
        st.subheader("Contribution margin bridge")
        draw(go.Figure(go.Waterfall(x=["Net revenue","Rider cost","Packaging","Night store cost","Contribution"],
            y=[o.net_revenue.sum(),-o.rider_cost.sum(),-o.packaging_cost.sum(),-l.fixed_cost.sum(),0],
            measure=["relative"]*4+["total"],increasing={"marker":{"color":TEAL}},
            decreasing={"marker":{"color":CORAL}},totals={"marker":{"color":BLUE}})))
        st.subheader("Hourly profitability")
        result=summarize(o,l,["city","hour","period"])
        draw(px.line(result.sort_values("hour"),x="hour",y="cm_per_order",color="city",markers=True,
            color_discrete_map=CITY_COLORS,labels={"hour":"Hour (IST)","cm_per_order":"INR / order"}))
        table(result.round(2))
        download(result,"hourly_unit_economics.csv")
        st.caption("Revenue follows 22% × (GMV − discount) + delivery fee. Refund-adjusted contribution is an additional sensitivity.")
        st.subheader("Complete store-night calendar")
        cal=calendar[calendar.city.isin(selected_cities)&calendar.week.between(*weeks)]
        st.caption("Physical operating days are filtered by city/week only; experiment and hour filters do not change when stores opened.")
        table(cal.groupby(["city","store_id"],as_index=False).agg(
            nights=("date","size"),night_orders=("night_orders","sum"),
            empty_nights=("night_orders",lambda s:int(s.eq(0).sum())),store_cost=("store_cost","sum")))
        st.subheader("Store operating decisions")
        st.caption("Night-only physical economics by selected cities and post-launch weeks. Hour and experiment filters do not imply avoidable store costs.")
        sw=decision["store_weekly"]
        sw=sw[sw.city.isin(selected_cities)&sw.week.between(*weeks)]
        if sw.empty:
            st.info("No post-launch store-nights in this city/week selection.")
        else:
            z=sw.groupby(["city","store_id"],as_index=False).agg(
                orders=("orders","sum"),store_nights=("store_nights","sum"),
                variable_margin=("variable_margin","sum"),fixed_cost=("fixed_cost","sum"),
                total_margin=("total_margin","sum"))
            z["actual_density"]=z.orders/z.store_nights
            z["variable_cm"]=z.variable_margin/z.orders.replace(0,np.nan)
            z["break_even_density"]=np.where(z.variable_cm.gt(0),z.fixed_cost/z.store_nights/z.variable_cm,np.nan)
            z["gap"]=z.break_even_density-z.actual_density
            draw(px.scatter(z,x="actual_density",y="break_even_density",color="city",size="store_nights",
                hover_name="store_id",color_discrete_map=CITY_COLORS,labels={"actual_density":"Actual orders/store-night","break_even_density":"Break-even orders/store-night"}))
            table(z.sort_values("total_margin").round(2))
            download(z,"selected_store_economics.csv","Download store operating economics")
        st.subheader("Night-hour profitability heatmap")
        st.caption("Post-launch city/hour allocated contribution per order; use variable contribution to assess dropping an hour. Fixed costs are not automatically saved.")
        hh=decision["hourly_operations"]
        hh=hh[hh.city.isin(selected_cities)]
        if not hh.empty:
            matrix=hh.pivot(index="city",columns="hour",values="cm_per_order")
            draw(go.Figure(go.Heatmap(z=matrix.values,x=[f"{h:02d}:00" for h in matrix.columns],y=matrix.index,
                colorscale="RdYlGn",zmid=0,colorbar={"title":"₹/order"},text=matrix.round(1).values,texttemplate="%{text}")),280)
            table(hh[["city","hour","orders","variable_margin","fixed_cost","total_margin","minimum_cost_saving_to_drop_hour","refund_rate_pct","on_time_pct"]].round(2))
            download(hh,"hourly_operations.csv","Download night-hour economics")
        with st.expander("Service fairness and promotion economics"):
            st.write("Common delivery thresholds distinguish actual speed from the official SLA, which differs by day/night.")
            table(decision["service_comparison"].round(2))
            st.write("Promotional performance (descriptive; no causal effect inferred for non-randomized promos)")
            table(decision["promo_economics"].round(2))
            st.caption("All-city post-launch comparison, not scoped to the filters above. Contribution here excludes shared fixed store costs.")
elif page=="Data quality":
    header("Data quality & audit","Raw-to-cleaned reconciliation, timestamp normalization and refund linkage")
    def affected(issue):
        return int(audit.loc[audit.issue.eq(issue),"rows_affected"].iloc[0])
    raw=int(audit.before_rows.iloc[0])
    metric_row([("Raw rows",f"{raw:,}"),("Delivered orders",f"{len(orders):,}"),
                ("Duplicate rows removed",f"{affected('All duplicates removed'):,}")])
    metric_row([("Raw UTC timestamps",f"{affected('UTC timestamps (raw)'):,}"),
                ("Unique test events",f"{affected('Test orders after deduplication'):,}"),
                ("Linked refund events",f"{affected('Refund rows'):,}")])
    steps=["Exact duplicate rows","Additional duplicate IDs","Test orders after deduplication","Cancelled orders","Refund rows"]
    draw(go.Figure(go.Waterfall(x=["Raw rows"]+steps+["Delivered"],
        y=[raw]+[-affected(s) for s in steps]+[0],measure=["absolute"]+["relative"]*5+["total"],
        increasing={"marker":{"color":TEAL}},decreasing={"marker":{"color":CORAL}},totals={"marker":{"color":BLUE}})),390)
    st.subheader("Independent analytical validation")
    st.success(f"All 12 SQL questions independently reconciled: {int(reconciliation.passed.sum())}/{len(reconciliation)} cells.")
    with st.expander("View raw-CSV reference checks"):
        table(reconciliation)
        download(reconciliation,"independent_reconciliation.csv")
    st.subheader("Why timezone normalization matters")
    table(decision["timestamp_impact"])
    st.caption("Among retained delivered rows only: compares literal clock strings with corrected IST. This is the impact of neglecting time-zone conversion, not additional removal counts.")
    st.subheader("Issue-by-issue audit")
    table(audit)
    st.caption("Raw UTC/city diagnostics can overlap removals. The all-duplicates row is a subtotal.")
    download(audit,"cleaning_audit.csv","Download data-quality audit")
elif page=="12 business questions":
    header("12 business questions","Reproducible SQL results using the official definitions")
    st.caption("Q1 uses all 16 weeks; Q2–Q9 and Q12 are post-launch; Q10–Q11 are raw-quality counts.")
    for idx,row in answers.iterrows():
        with st.expander(f"{row.question_id} — {row.question}",expanded=idx==0):
            table(tables[int(row.question_id[1:])])
            st.code(row.sql_query,language="sql")
    download(answers,"answer_table.csv","Download answer table with queries")
elif page=="Experiment":
    header("Free-delivery experiment","Randomized intent-to-treat readout • all assigned users, including zero orders")
    m=e["experiment_metrics"].set_index("metric")
    frequency=m.loc["Night orders / assigned user"]
    variable=m.loc["Variable margin / assigned user"]
    conversion=m.loc["Night conversion"]
    metric_row([("Frequency lift",f"{frequency.lift_pct:+.2f}%"),
        ("Conversion difference",f"{100*conversion.difference:+.2f} pp"),
        ("Variable margin / user change",money(variable.difference))])
    st.subheader("Profitable growth scorecard")
    value=decision["experiment_value"]
    st.write("Primary commercial metric: variable contribution per assigned user. Positive frequency lift does not justify a promotion if it reduces contribution.")
    table(value.round(4))
    st.caption("Scaled differences apply the randomized ITT estimate to the actual treatment population; not a realized cash-flow ledger or a full-rollout forecast.")
    st.subheader("Frequency and novelty")
    w=e["experiment_weekly"]
    left,right=st.columns(2)
    with left: draw(px.line(w,x="week",y=["free_delivery","control"],markers=True,
        color_discrete_map=GROUP_COLORS,labels={"value":"Night orders per assigned user","week":"Study week","variable":"Group"}))
    with right: draw(px.bar(w,x="week",y="lift_pct",color_discrete_sequence=[AMBER],
        labels={"week":"Study week","lift_pct":"Relative lift (%)"}))
    st.subheader("Treatment effects & uncertainty")
    table(e["experiment_metrics"])
    st.caption("Difference = free delivery − control. User-level 95% CIs and nominal two-sided p-values. Conversion is a fraction. Allocated margin is accounting-based.")
    with st.expander("Randomization, baseline balance and compliance",expanded=True):
        table(e["experiment_balance"]); table(e["experiment_city_balance"])
        table(e["experiment_baseline"]); table(e["experiment_compliance"])
    with st.expander("Adjusted estimates and novelty test"):
        table(e["experiment_adjusted"]); table(w); table(e["experiment_novelty"])
    download(e["experiment_metrics"],"experiment_metrics.csv")
elif page=="Customer behaviour":
    header("Daytime customer behaviour","Compare equal 8-week pre- and post-launch windows; keep zero-order assigned users")
    c=behaviour["daytime_cohorts"]
    night=c[c.cohort.eq("Night users")].iloc[0]
    other=c[c.cohort.eq("Non-night users")].iloc[0]
    metric_row([("Night users",f"{int(night.customers):,}"),
        ("Night users: day orders / user change",f"{night.change_per_user:+.3f}"),
        ("Non-night users: day orders / user change",f"{other.change_per_user:+.3f}")])
    long=c.melt(id_vars="cohort",value_vars=["pre_day_per_user","post_day_per_user"],
        var_name="window",value_name="orders_per_user")
    long["window"]=long.window.map({"pre_day_per_user":"Before launch","post_day_per_user":"After launch"})
    draw(px.bar(long,x="cohort",y="orders_per_user",color="window",barmode="group",
        color_discrete_map={"Before launch":BLUE,"After launch":TEAL},
        labels={"cohort":"Customer cohort","orders_per_user":"Day orders per assigned user"}))
    table(c.round(4))
    st.subheader("Randomized daytime effect")
    table(behaviour["daytime_experiment"])
    st.info("Night users are defined by observed post-launch adoption; their pre/post comparison is descriptive, not causal. The randomized free-delivery contrast is the more defensible causal estimate for the promotion, not for the launch itself.")
    download(c,"daytime_cohorts.csv")
    st.subheader("Night customer cohort retention")
    choice=st.selectbox("Cohort population",["All night users","free_delivery","control"],key="retention_group")
    cohort=decision["retention_cohorts"]
    cohort=cohort[cohort.group.eq(choice)]
    matrix=cohort.pivot(index="cohort_week",columns="weeks_since_first",values="retention_pct")
    draw(go.Figure(go.Heatmap(z=matrix.values,x=[f"+{int(w)} week" for w in matrix.columns],
        y=[f"Week {int(w)}" for w in matrix.index],colorscale="Teal",zmin=0,zmax=100,
        text=matrix.round(1).values,texttemplate="%{text}%",colorbar={"title":"Return %"})),390)
    st.caption("Week 0 is 100% by cohort definition. A later cell measures ordering in that specific week, not cumulative retention. Blank cells are unobserved, not zero.")
    follow=decision["retention_followup"]
    table(follow[follow.group.eq(choice)].round(2))
    st.caption("Fixed 7/14/28-day follow-up includes only customers with complete observation windows. Treatment/control comparisons here condition on adoption and are descriptive, not ITT.")
    download(decision["retention_cohorts"],"retention_cohorts.csv","Download retention cohorts")
elif page=="Demand forecast":
    header("Four-week night demand forecast","Daily demand after the last observed date; comparison against a 28-day holdout")
    f=forecast["forecast_daily"]; h=forecast["forecast_history"]
    comp=forecast["forecast_model_comparison"]
    metric_row([("Selected model",forecast["winner"]),("Next 28 days",f"{f.forecast_orders.sum():,.0f}"),
        ("Holdout MAE",f"{comp.holdout_mae.iloc[0]:.2f} orders/day")])
    fig=go.Figure()
    fig.add_trace(go.Scatter(x=h.date,y=h.actual_orders,mode="lines",name="Observed",line={"color":TEAL,"width":2}))
    fig.add_trace(go.Scatter(x=f.date,y=f.upper_error_band,mode="lines",line={"width":0},showlegend=False,hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=f.date,y=f.lower_error_band,mode="lines",line={"width":0},
        fill="tonexty",fillcolor="rgba(255,198,106,.18)",name="Empirical error envelope"))
    fig.add_trace(go.Scatter(x=f.date,y=f.forecast_orders,mode="lines+markers",name="Forecast",line={"color":AMBER,"dash":"dash"}))
    fig.update_yaxes(title_text="Night orders / day")
    draw(fig,420)
    st.caption("Forecast 23 Nov–20 Dec 2026, relative to the dataset end. The shaded band uses the holdout absolute-error 90th percentile; it is not a calibrated prediction interval.")
    left,right=st.columns(2)
    with left:
        st.subheader("Model comparison")
        table(comp.round(2))
    with right:
        st.subheader("Weekly forecast")
        table(forecast["forecast_weekly"])
    with st.expander("Holdout: actual vs predicted"):
        bt=forecast["forecast_backtest"]
        draw(px.line(bt,x="date",y=["actual","predicted"],color_discrete_sequence=[TEAL,AMBER],
            labels={"value":"Night orders"}))
    download(f,"forecast_daily.csv","Download daily forecast")
    st.subheader("Forecast-to-profit plan")
    fp=decision["forecast_financial_plan"]
    chart=go.Figure()
    chart.add_bar(x=fp.forecast_week,y=fp.forecast_orders,name="Expected orders",marker_color=AMBER)
    chart.add_scatter(x=fp.forecast_week,y=fp.break_even_orders,name="Break-even volume",mode="lines+markers",line={"color":TEAL,"dash":"dash"})
    chart.update_layout(xaxis_title="Forecast week",yaxis_title="Network night orders / week")
    draw(chart)
    metric_row([("Projected 4-week contribution",money(fp.projected_contribution.sum())),
                ("Projected orders below break-even",f"{fp.orders_gap_to_break_even.sum():,.0f}"),
                ("Required extra variable margin/order",money(fp.fixed_cost.sum()/fp.forecast_orders.sum()-decision["store_profitability"].variable_margin.sum()/decision["store_profitability"].orders.sum()))])
    table(fp.round(2))
    st.caption("Illustrative projection holds the full store network and historical variable contribution/order constant. No scenario effect or calibrated probability of profit is assumed.")
    download(fp,"forecast_financial_plan.csv","Download financial forecast")
elif page=="Profitability simulator":
    header("Operating strategy simulator","Compare explicitly assumed fee, demand, basket and fixed-cost scenarios")
    ss=decision["store_profitability"]
    st.caption("Baseline: all 16 enabled stores across 56 launch nights. Pausing a store loses its orders; no unverified capacity or transfer is assumed.")
    presets=decision["operating_scenarios"]
    st.subheader("Scenario comparison")
    draw(px.bar(presets,x="contribution",y="scenario",orientation="h",
        color="contribution",color_continuous_scale="RdYlGn",color_continuous_midpoint=0,
        labels={"contribution":"8-week contribution (₹)","scenario":""}),420)
    table(presets[["scenario","projected_orders","contribution","change_vs_baseline"]].round(2))
    st.subheader("Pilot break-even decision map")
    frontier=decision["decision_frontier"]
    matrix=frontier.pivot(index="avoidable_pct",columns="free_demand_change_pct",values="contribution")/100000
    draw(go.Figure(go.Heatmap(z=matrix.values,x=matrix.columns,y=matrix.index,colorscale="RdYlGn",zmid=0,
        colorbar={"title":"₹ lakh"},hovertemplate="Free-arm demand change %{x}%<br>Cost avoided %{y}%<br>Contribution ₹%{z:.2f}L<extra></extra>")),390)
    st.caption("Pilot map: pause the two cities with the largest total loss and restore the observed control fee to the original free arm. All paused demand is lost; the axes are assumptions, not predictions.")
    st.subheader("Build your own scenario")
    cities_to_pause=st.multiselect("Pause entire cities",cities,key="pause_cities")
    store_options=ss.loc[~ss.city.isin(cities_to_pause),"store_id"].tolist()
    stores_to_pause=st.multiselect("Additional stores to pause",store_options,key="pause_stores")
    paused=ss.loc[ss.city.isin(cities_to_pause),"store_id"].tolist()+stores_to_pause
    left,right=st.columns(2)
    with left:
        avoid=st.slider("Paused-store fixed costs actually avoidable (%)",0,100,75,5,key="avoidability")
        fee=st.slider("Fee increase on original free-delivery orders (₹)",0,40,0,key="fee_increase")
        demand=st.slider("Demand change in original free-delivery arm (%)",-100,100,0,5,key="free_demand")
    with right:
        overall=st.slider("Demand change across both arms (%)",-100,100,0,5,key="overall_demand")
        rider=st.slider("Rider cost saving per order (₹)",0,25,0,key="rider_saving")
        basket=st.slider("Basket GMV increase per order (₹)",0,200,0,10,key="basket_increase")
    scenario=operating_scenario(ss,paused,avoid,fee,demand,overall,rider,basket,
                                float(bundle["cost_sheet"]["gross_margin_on_goods"]))
    metric_row([("Scenario contribution",money(scenario["contribution"])),
                ("Contribution / order",money(scenario["cm_per_order"])),
                ("Change vs baseline",money(scenario["change_vs_baseline"]))])
    metric_row([("Projected orders",f"{scenario['projected_orders']:,.0f}"),
                ("Active stores",str(scenario["active_stores"])),
                ("Remaining cost of paused stores",money(scenario["unavoidable_paused_cost"]))])
    draw(go.Figure(go.Waterfall(x=["Variable contribution","Fixed store costs","Modeled contribution"],
        y=[scenario["variable_margin"],-scenario["fixed_cost"],0],measure=["relative","relative","total"],
        increasing={"marker":{"color":TEAL}},decreasing={"marker":{"color":CORAL}},totals={"marker":{"color":BLUE}})))
    if scenario["contribution"]>=0: st.success("This assumption set reaches positive or zero modeled contribution.")
    else: st.warning("Under these assumptions, the network remains contribution-negative.")
    if paused:
        p=ss[ss.store_id.isin(paused)]
        hurdle=100*p.variable_margin.sum()/p.fixed_cost.sum()
        st.write(f"At unchanged original demand and other economics, closing these stores improves contribution only if more than {hurdle:.1f}% of their fixed cost is avoided.")
    st.caption("This is accounting sensitivity, not estimated price elasticity. Basket uplift holds discount and merchandise contribution rate constant; no new costs or customer transfers are predicted. All effects are conditional.")
    table(pd.DataFrame([scenario]).round(2))
    download(pd.DataFrame([scenario]),"custom_scenario.csv","Download scenario")
    download(presets,"operating_scenarios.csv","Download scenario comparison")
elif page=="Ask the data":
    header("Ask the data","SQL-backed natural-language analytics • no API key needed")
    st.caption("This is a deterministic question router, not an unrestricted LLM. It answers the official questions and supported aggregate KPIs using fixed parameterized SQL. It does not expose individual records.")
    examples=["Q7","What is the night repeat rate in Mumbai?",
        "Compare day and night contribution margin","How many orders in week 12?",
        "What is the night refund rate in Hyderabad?","What is the experiment lift?"]
    selected=st.selectbox("Suggested question",examples)
    use_example=st.button("Ask suggested question",type="secondary")
    typed=st.chat_input("Ask a business question, e.g. night AOV in Bengaluru")
    question=typed or (selected if use_example else None)
    if "qa_history" not in st.session_state:
        st.session_state.qa_history=[]
    if question:
        answer=ask_data(question,orders,ledger,answers,tables)
        st.session_state.qa_history=(st.session_state.qa_history+[(question,answer)])[-10:]
    for question,answer in st.session_state.qa_history:
        with st.chat_message("user"): st.write(question)
        with st.chat_message("assistant"):
            if "error" in answer: st.warning(answer["error"])
            else:
                st.write("**"+answer["title"]+"**"); st.caption(answer["scope"]); table(answer["table"])
                with st.expander("SQL and parameters"):
                    st.code(answer["sql"],language="sql")
                    if answer["params"]: st.write("Bound parameters:",answer["params"])
    if st.session_state.qa_history and st.button("Clear conversation"):
        st.session_state.qa_history=[]
        st.rerun()

st.divider()
st.caption("Data source: organizer-provided Zippto Night Owl v1.1 dataset • All calculations are reproducible from the repository.")
