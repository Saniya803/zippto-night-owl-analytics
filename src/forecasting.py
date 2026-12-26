"""Four-week demand forecast using a leak-free 28-day holdout."""
import numpy as np
import pandas as pd
from src.data_loader import LAUNCH, END, PROCESSED, REPORTS

def fit_predict(train, future_dates, model):
    """Fit only on supplied historical days, then forecast the requested dates."""
    if model == "Seasonal naive":
        return np.resize(train.tail(7).to_numpy(float), len(future_dates))
    if model == "Recent weekday average":
        means = train.tail(28).groupby(train.tail(28).index.dayofweek).mean()
        return np.array([means[d.dayofweek] for d in future_dates])
    if model == "Trend + weekday":
        origin = train.index[0]
        def design(dates):
            return np.column_stack([
                np.ones(len(dates)), (dates-origin).days / 7,
                *[(dates.dayofweek == d).astype(float) for d in range(1,7)]
            ])
        beta = np.linalg.lstsq(design(train.index),train.to_numpy(float),rcond=None)[0]
        return np.clip(design(future_dates)@beta,0,None)
    raise ValueError("Unknown forecast model")

def forecast_demand(orders):
    """Compare three methods on last four weeks; refit winner on all eight weeks."""
    night = orders[orders.since_launch & orders.period.eq("Night")]
    dates = pd.date_range(LAUNCH, END-pd.Timedelta(days=1),freq="D")
    history = night.groupby("date").size().reindex(dates,fill_value=0).astype(float)
    history.index.name = "date"
    assert len(history)==56 and history.sum()==len(night)
    train, test = history.iloc[:28], history.iloc[28:]
    models = ["Seasonal naive","Recent weekday average","Trend + weekday"]
    scores, predictions = [], {}
    for model in models:
        p=fit_predict(train,test.index,model)
        predictions[model]=p
        errors=test.to_numpy()-p
        # Weekly rolling-origin checks: every fit uses only days before that fold.
        weekly=[]
        for end in range(28,56,7):
            actual=history.iloc[end:end+7]
            pred=fit_predict(history.iloc[:end],actual.index,model)
            weekly.extend(np.abs(actual.to_numpy()-pred))
        scores.append({
            "model":model, "holdout_mae":np.mean(np.abs(errors)),
            "holdout_rmse":np.sqrt(np.mean(errors**2)),
            "holdout_wape_pct":100*np.abs(errors).sum()/test.sum(),
            "rolling_7d_mae":np.mean(weekly)
        })
    comparison=pd.DataFrame(scores).sort_values("holdout_mae").reset_index(drop=True)
    winner=comparison.loc[0,"model"]
    residual=test.to_numpy()-predictions[winner]
    # Empirical absolute-error envelope, not a calibrated prediction interval.
    typical_error=float(np.quantile(np.abs(residual),0.90))
    future_dates=pd.date_range(END,periods=28,freq="D")
    pred=fit_predict(history,future_dates,winner)
    future=pd.DataFrame({"date":future_dates,
        "forecast_orders":np.round(pred,1),
        "lower_error_band":np.round(np.maximum(0,pred-typical_error),1),
        "upper_error_band":np.round(pred+typical_error,1),
        "forecast_week":np.arange(28)//7+1})
    backtest=pd.DataFrame({"date":test.index,"actual":test.to_numpy(),
        "predicted":predictions[winner]})
    historical=history.rename("actual_orders").reset_index()
    weekly=future.groupby("forecast_week",as_index=False).agg(
        first_date=("date","min"),last_date=("date","max"),
        forecast_orders=("forecast_orders","sum"))
    assert future.date.min()==END and len(future)==28 and future.forecast_orders.ge(0).all()
    return dict(forecast_history=historical,forecast_backtest=backtest,
        forecast_model_comparison=comparison,forecast_daily=future,
        forecast_weekly=weekly,winner=winner,error_band=typical_error)

def main():
    orders=pd.read_parquet(PROCESSED/"orders_economics.parquet")
    result=forecast_demand(orders)
    for name, frame in result.items():
        if isinstance(frame,pd.DataFrame):
            frame.to_csv(REPORTS/f"{name}.csv",index=False)
    print("Selected model:",result["winner"])
    print(result["forecast_model_comparison"].round(2).to_string(index=False))
    print(result["forecast_weekly"].to_string(index=False))
    print("Total forecast orders:",round(result["forecast_daily"].forecast_orders.sum()))
    return result

if __name__=="__main__":
    main()
