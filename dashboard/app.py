"""M5: Streamlit dashboard. Run from project root: streamlit run dashboard/app.py"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
import plotly.express as px
import streamlit as st
from src.data_loader import load_data, download_dataset, RAW, PROCESSED, REPORTS
from src.cleaning import clean_orders
from src.economics import build_economics, summarize
from src.business_analysis import answer_questions
from src.experiment import analyze_experiment

st.set_page_config(page_title="Zippto | Night Owl",page_icon="🌙",layout="wide")
st.markdown("""<style>
.block-container {max-width: 1450px; padding-top: 2rem;}
[data-testid="stMetric"] {border:1px solid rgba(128,128,128,.22);border-radius:12px;padding:15px;}
</style>""", unsafe_allow_html=True)

@st.cache_data(show_spinner="Preparing the validated Zippto dataset…")
def get_data():
    # Use local raw files if present; otherwise the official competition download.
    download_dataset()
    data=load_data()
    a, r, audit=clean_orders(data)
    orders, calendar, ledger=build_economics(a,data)
    answers, tables=answer_questions(orders,ledger,data["experiment_assignment"],audit)
    return orders,calendar,ledger,audit,answers,tables,data["experiment_assignment"]

try:
    orders,calendar,ledger,audit,answers,tables,assignments=get_data()
except Exception as e:
    st.error(f"Dataset preparation failed: {e}")
    st.info("Place the original seven files in data/raw/ or check access to the official competition download.")
    st.stop()

st.title("Zippto | Night Owl")
st.caption("Delivery profitability and randomized experiment • 3 Aug–22 Nov 2026 • IST")
page=st.sidebar.radio("Analysis",["Overview","Unit economics","Data quality","12 business questions","Experiment"])
st.sidebar.caption("Business questions and experiment use the official, fixed analysis cohort.")
cities=sorted(orders.city.unique())
groups=sorted(orders.experiment_group.unique())

def format_inr(x):
    return f"₹{x:,.2f}" if pd.notna(x) else "—"

def format_num(x,fmt):
    return format(x,fmt) if pd.notna(x) else "—"

def show_table(x):
    st.dataframe(x,hide_index=True,use_container_width=True)

if page in ["Overview","Unit economics"]:
    st.sidebar.subheader("Filters")
    selected_cities=st.sidebar.multiselect("City",cities,default=cities)
    selected_periods=st.sidebar.multiselect("Hour band",["Day","Night"],default=["Day","Night"])
    weeks=st.sidebar.slider("Week",1,16,(9,16))
    selected_groups=st.sidebar.multiselect("Experiment group",groups,default=groups)
    selected_hours=st.sidebar.multiselect("Hour (IST)",list(range(24)),default=list(range(24)))
    def filtered(df):
        return df[df.city.isin(selected_cities)&df.period.isin(selected_periods)
                  &df.week.between(*weeks)&df.experiment_group.isin(selected_groups)
                  &df.hour.isin(selected_hours)]
    o=filtered(orders)
    l=filtered(ledger)
    count=len(o)
    repeat=o.groupby("customer_id").size()
    total_cm=o.variable_margin.sum()-l.fixed_cost.sum()
    c=st.columns(3)
    c[0].metric("Delivered orders",f"{count:,}")
    c[1].metric("Net GMV",format_inr(o.net_gmv.sum()))
    c[2].metric("Average order value",format_inr(o.gmv.mean()))
    c=st.columns(3)
    c[0].metric("Contribution / order",format_inr(total_cm/count if count else float("nan")))
    c[1].metric("Repeat rate (selected orders)",format_num(repeat.ge(2).mean(),".2%"))
    c[2].metric("On-time delivery",format_num(o.on_time.mean(),".2%"))
    st.caption("Repeat rate = customers with ≥2 selected orders ÷ customers with ≥1 selected order. "
               "AOV uses gross GMV. Fixed costs included independently of order rows.")
    if not count:
        st.warning("No delivered orders match these filters. Any fixed operating costs remain in the cost tables.")
    if page=="Overview":
        left,right=st.columns(2)
        daily=summarize(o,l,["week","period"])
        with left:
            st.subheader("Weekly order volume")
            st.plotly_chart(px.line(daily,x="week",y="orders",color="period",markers=True,
                                   color_discrete_map={"Day":"#20877f","Night":"#8874bd"}),
                            use_container_width=True)
        with right:
            st.subheader("Margin by city and hour band")
            city=summarize(o,l,["city","period"])
            st.plotly_chart(px.bar(city,x="city",y="cm_per_order",color="period",barmode="group",
                                  color_discrete_map={"Day":"#20877f","Night":"#8874bd"}),
                            use_container_width=True)
        st.subheader("Drill down")
        grain=st.radio("Group results by",["City → store","Week → date","Hour"],horizontal=True)
        by={"City → store":["city","store_id"],"Week → date":["week","date"],"Hour":["hour"]}[grain]
        detail=summarize(o,l,by)
        show_table(detail[by+["orders","net_gmv","aov","total_margin","cm_per_order","on_time_pct"]].round(2))
        st.download_button("Download filtered summary",detail.to_csv(index=False),"filtered_summary.csv","text/csv")
    else:
        st.subheader("Contribution margin bridge")
        bridge=pd.DataFrame({"component":["Net revenue","Rider cost","Packaging","Night store cost"],
                             "INR":[o.net_revenue.sum(),-o.rider_cost.sum(),-o.packaging_cost.sum(),-l.fixed_cost.sum()]})
        import plotly.graph_objects as go
        fig=go.Figure(go.Waterfall(x=bridge.component.tolist()+["Contribution"],
                     y=bridge.INR.tolist()+[0],
                     measure=["relative"]*4+["total"]))
        st.plotly_chart(fig,use_container_width=True)
        st.subheader("Hour and city profitability")
        result=summarize(o,l,["city","hour","period"])
        st.plotly_chart(px.line(result.sort_values("hour"),x="hour",y="cm_per_order",color="city",markers=True),
                        use_container_width=True)
        show_table(result.round(2))
        st.caption("Revenue follows the supplied cost sheet: 22% × (GMV − discount) + fee. "
                   "The refund-adjusted margin column is a sensitivity, not the primary answer.")
        st.subheader("Store-night calendar")
        cal=calendar[calendar.city.isin(selected_cities)&calendar.week.between(*weeks)]
        st.caption("Physical operating calendar shown by city/week; hour and assignment filters do not change which stores opened.")
        show_table(cal.groupby(["city","store_id"],as_index=False).agg(
            nights=("date","size"),night_orders=("night_orders","sum"),
            empty_nights=("night_orders",lambda x:int(x.eq(0).sum())),
            store_cost=("store_cost","sum")))
elif page=="Data quality":
    st.subheader("Cleaning audit")
    show_table(audit)
    st.caption("Affected-row counts for raw UTC/city normalization overlap with removals. "
               "The all-duplicates row is a subtotal. Reconcile removed records using the mutually exclusive steps.")
    st.download_button("Download audit",audit.to_csv(index=False),"cleaning_audit.csv","text/csv")
elif page=="12 business questions":
    st.subheader("Official answer table")
    st.caption("All 16 weeks for Q1; post-launch for Q2–Q9 and Q12; raw cleaning counts for Q10–Q11.")
    for idx,row in answers.iterrows():
        with st.expander(f"{row.question_id} — {row.question}",expanded=idx==0):
            show_table(tables[int(row.question_id[1:])])
            st.code(row.sql_query,language="sql")
    st.download_button("Download all answers with SQL",answers.to_csv(index=False),"answer_table.csv","text/csv")
else:
    st.subheader("Free-delivery experiment")
    st.caption("Full post-launch intent-to-treat analysis; all assigned users, including non-orderers. "
               "Dashboard filters intentionally do not subset the randomized cohort.")
    @st.cache_data
    def get_experiment():
        data=load_data()
        return analyze_experiment(orders,ledger,data)
    e=get_experiment()
    show_table(e["experiment_totals"].round(2))
    st.subheader("Randomization and pre-launch balance")
    show_table(e["experiment_balance"])
    show_table(e["experiment_city_balance"])
    show_table(e["experiment_baseline"])
    show_table(e["experiment_compliance"])
    st.subheader("Treatment effects and 95% confidence intervals")
    st.caption("Difference = free delivery minus control. Conversion is a fraction (0.01 = 1 percentage point). "
               "Confidence intervals use user-level delta-method standard errors; p-values are nominal.")
    show_table(e["experiment_metrics"])
    st.subheader("Pre-launch adjusted sensitivity")
    st.caption("User-level regression adjusts for prior order count, prior activity and city; robust standard errors.")
    show_table(e["experiment_adjusted"])
    st.subheader("Novelty effect")
    w=e["experiment_weekly"]
    st.plotly_chart(px.line(w,x="week",y=["free_delivery","control"],markers=True,
                            labels={"value":"Night orders per assigned user","variable":"Group"}),
                    use_container_width=True)
    st.plotly_chart(px.bar(w,x="week",y="lift_pct",labels={"lift_pct":"Relative lift (%)"}),use_container_width=True)
    show_table(w)
    show_table(e["experiment_novelty"])
    st.info("AOV is conditional on orders and allocated fixed costs are shared-accounting measures. "
            "Treat these as descriptive contrasts, not standalone causal estimates. "
            "The unadjusted ITT frequency and variable contribution/user are primary experiment outcomes.")
