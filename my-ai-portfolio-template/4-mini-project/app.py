from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st


DATA_FILE = Path(__file__).resolve().with_name("stock_prices.csv")
REQUIRED_COLUMNS = {"date", "symbol", "open", "high", "low", "close", "volume"}


st.set_page_config(page_title="Stock Prices Dashboard", page_icon="📈", layout="wide")


@st.cache_data
def load_stock_data(file_path: str) -> tuple[pd.DataFrame, int]:
    data = pd.read_csv(file_path)
    missing_columns = REQUIRED_COLUMNS.difference(data.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"The CSV is missing required columns: {missing}")

    data = data.copy()
    original_row_count = len(data)
    data["date"] = pd.to_datetime(data["date"], errors="coerce")
    data["symbol"] = data["symbol"].astype("string").str.strip()

    numeric_columns = ["open", "high", "low", "close", "volume"]
    for column in numeric_columns:
        data[column] = pd.to_numeric(data[column], errors="coerce")

    data = data.dropna(subset=["date", "symbol", *numeric_columns])
    cleaned_data = data.sort_values(["symbol", "date"]).reset_index(drop=True)
    return cleaned_data, original_row_count - len(cleaned_data)


def summarize_period(data: pd.DataFrame) -> dict[str, object]:
    ordered = data.sort_values("date")
    first_close = ordered["close"].iloc[0]
    last_close = ordered["close"].iloc[-1]
    daily_returns = ordered["close"].pct_change().dropna()
    daily_volatility = daily_returns.std() * 100 if len(daily_returns) > 1 else None

    return {
        "symbol": str(ordered["symbol"].iloc[0]),
        "start_date": ordered["date"].iloc[0].date(),
        "end_date": ordered["date"].iloc[-1].date(),
        "start_close": first_close,
        "latest_close": last_close,
        "change_percent": ((last_close / first_close) - 1) * 100
        if first_close
        else 0.0,
        "period_high": ordered["high"].max(),
        "period_low": ordered["low"].min(),
        "average_volume": ordered["volume"].mean(),
        "daily_volatility": daily_volatility,
    }


def describe_trend(summary: dict[str, object]) -> str:
    change = float(summary["change_percent"])
    if change > 1:
        direction = "trended upward"
    elif change < -1:
        direction = "trended downward"
    else:
        direction = "was broadly flat"

    volatility = summary["daily_volatility"]
    if volatility is None or pd.isna(volatility):
        volatility_text = "There is not enough data to estimate daily volatility."
    else:
        volatility = float(volatility)
        if volatility < 1:
            volatility_level = "low"
        elif volatility < 2.5:
            volatility_level = "moderate"
        else:
            volatility_level = "high"
        volatility_description = {
            "low": "smaller daily price changes",
            "moderate": "medium-sized daily price changes",
            "high": "larger daily price changes",
        }[volatility_level]
        volatility_text = (
            f"Daily volatility was {volatility:.2f}% ({volatility_level}), "
            f"indicating {volatility_description}."
        )

    return (
        f"From {summary['start_date']} to {summary['end_date']}, "
        f"{summary['symbol']} {direction}, changing "
        f"{change:+.2f}% from ${float(summary['start_close']):,.2f} to "
        f"${float(summary['latest_close']):,.2f}. The period high was "
        f"${float(summary['period_high']):,.2f} and the low was "
        f"${float(summary['period_low']):,.2f}. {volatility_text}"
    )


st.title("Stock Prices Dashboard")
st.caption("Explore prices, trends, and trading volume from stock_prices.csv.")

if not DATA_FILE.is_file():
    st.error(f"Could not find the data file: {DATA_FILE}")
    st.stop()

try:
    stock_data, invalid_row_count = load_stock_data(str(DATA_FILE))
except (OSError, pd.errors.ParserError, ValueError) as error:
    st.error(f"Could not load the stock data: {error}")
    st.stop()

if stock_data.empty:
    st.error("The CSV does not contain any valid stock price rows.")
    st.stop()

if invalid_row_count:
    st.warning(f"Skipped {invalid_row_count} row(s) with missing or invalid values.")

symbols = sorted(stock_data["symbol"].dropna().unique().tolist())
with st.sidebar:
    st.header("Filters")
    selected_symbol = st.selectbox("Stock symbol", symbols)
    comparison_options = ["No comparison"] + [
        symbol for symbol in symbols if symbol != selected_symbol
    ]
    comparison_symbol = st.selectbox("Compare with", comparison_options)

symbol_data = stock_data.loc[stock_data["symbol"] == selected_symbol].copy()
symbol_data["moving_average"] = symbol_data["close"].rolling(
    window=20, min_periods=1
).mean()
minimum_date = symbol_data["date"].min().date()
maximum_date = symbol_data["date"].max().date()

with st.sidebar:
    selected_dates = st.date_input(
        "Date range",
        value=(minimum_date, maximum_date),
        min_value=minimum_date,
        max_value=maximum_date,
    )
    chart_type = st.radio("Price chart", ["Line", "Candlestick"])
    show_moving_average = st.checkbox("Show 20-day moving average", value=True)

if isinstance(selected_dates, (tuple, list)) and len(selected_dates) == 2:
    start_date, end_date = selected_dates
else:
    start_date = end_date = selected_dates

filtered_data = symbol_data.loc[
    symbol_data["date"].dt.date.between(start_date, end_date)
].copy()

if filtered_data.empty:
    st.info("No data is available for the selected date range.")
    st.stop()

selected_summary = summarize_period(filtered_data)
comparison_data = pd.DataFrame()
comparison_summary = None
if comparison_symbol != "No comparison":
    comparison_data = stock_data.loc[
        (stock_data["symbol"] == comparison_symbol)
        & stock_data["date"].dt.date.between(start_date, end_date)
    ].copy()
    if comparison_data.empty:
        st.warning(
            f"No {comparison_symbol} data is available in the selected date range."
        )
    else:
        comparison_summary = summarize_period(comparison_data)

metric_columns = st.columns(4)
metric_columns[0].metric(
    "Latest close", f"${float(selected_summary['latest_close']):,.2f}"
)
metric_columns[1].metric(
    "Change in selected range",
    f"{float(selected_summary['change_percent']):+.2f}%",
    delta=f"${float(selected_summary['latest_close']) - float(selected_summary['start_close']):+.2f}",
)
metric_columns[2].metric("Period high", f"${float(selected_summary['period_high']):,.2f}")
metric_columns[3].metric(
    "Average daily volume", f"{float(selected_summary['average_volume']):,.0f}"
)

st.subheader("Trend narrative")
narrative = describe_trend(selected_summary)
if comparison_summary is not None:
    selected_change = float(selected_summary["change_percent"])
    comparison_change = float(comparison_summary["change_percent"])
    relative_result = (
        "outperformed"
        if selected_change > comparison_change
        else "underperformed"
        if selected_change < comparison_change
        else "matched"
    )
    narrative += (
        f" Over the same selected period, {selected_symbol} {relative_result} "
        f"{comparison_symbol} ({selected_change:+.2f}% vs. "
        f"{comparison_change:+.2f}%)."
    )
st.info(narrative)

st.subheader(f"{selected_symbol} price")
if chart_type == "Line":
    line_data = filtered_data[["date", "close", "moving_average"]].rename(
        columns={
            "close": "Close",
            "moving_average": "20-day moving average",
        }
    ).melt(
        id_vars="date", var_name="Series", value_name="Price"
    )
    if not show_moving_average:
        line_data = line_data.loc[line_data["Series"] == "Close"]
    line_chart = (
        alt.Chart(line_data)
        .mark_line()
        .encode(
            x=alt.X("date:T", title="Date"),
            y=alt.Y("Price:Q", title="Price"),
            color=alt.Color("Series:N", title=""),
            tooltip=["date:T", "Series:N", alt.Tooltip("Price:Q", format=".2f")],
        )
        .interactive()
    )
    st.altair_chart(line_chart, width="stretch")
else:
    candle_base = alt.Chart(filtered_data).encode(
        x=alt.X("date:T", title="Date"),
        color=alt.condition(
            "datum.close >= datum.open",
            alt.value("#26a69a"),
            alt.value("#ef5350"),
        ),
    )
    wicks = candle_base.mark_rule().encode(
        y=alt.Y("low:Q", title="Price"),
        y2="high:Q",
        tooltip=["date:T", "open:Q", "high:Q", "low:Q", "close:Q"],
    )
    candles = candle_base.mark_bar(size=7).encode(y="open:Q", y2="close:Q")
    chart_layers = [wicks, candles]
    if show_moving_average:
        average_line = (
            alt.Chart(filtered_data)
            .mark_line(color="#2962ff", strokeWidth=2)
            .encode(x="date:T", y=alt.Y("moving_average:Q", title="Price"))
        )
        chart_layers.append(average_line)
    st.altair_chart(alt.layer(*chart_layers).interactive(), width="stretch")

if comparison_summary is not None:
    st.subheader("Performance comparison (same date range)")
    comparison_chart_data = pd.concat(
        [
            filtered_data[["date", "symbol", "close"]],
            comparison_data[["date", "symbol", "close"]],
        ],
        ignore_index=True,
    )
    comparison_chart_data["indexed_close"] = comparison_chart_data.groupby(
        "symbol"
    )["close"].transform(lambda prices: prices / prices.iloc[0] * 100)
    comparison_chart = (
        alt.Chart(comparison_chart_data)
        .mark_line()
        .encode(
            x=alt.X("date:T", title="Date"),
            y=alt.Y("indexed_close:Q", title="Indexed close (start = 100)"),
            color=alt.Color("symbol:N", title="Symbol"),
            tooltip=[
                "date:T",
                "symbol:N",
                alt.Tooltip("indexed_close:Q", title="Indexed close", format=".2f"),
            ],
        )
        .interactive()
    )
    st.altair_chart(comparison_chart, width="stretch")

st.subheader("Statistics")
statistics = [selected_summary]
if comparison_summary is not None:
    statistics.append(comparison_summary)
statistics_table = pd.DataFrame(statistics).rename(
    columns={
        "symbol": "Symbol",
        "start_date": "First date",
        "end_date": "Last date",
        "start_close": "Starting close",
        "latest_close": "Latest close",
        "change_percent": "Change (%)",
        "period_high": "Period high",
        "period_low": "Period low",
        "average_volume": "Average volume",
        "daily_volatility": "Daily volatility (%)",
    }
)
st.dataframe(statistics_table, width="stretch", hide_index=True)

with st.expander("Simple explanations of technical terms"):
    st.markdown(
        "- **Moving average:** the average closing price over the last 20 trading "
        "days. It smooths out daily ups and downs to make the broader direction "
        "easier to see.\n"
        "- **Volatility:** how much the price tends to move from day to day. "
        "Higher volatility means larger daily changes; it does not predict which "
        "way the price will move.\n"
        "- **Indexed close:** each stock starts at 100 on its first available "
        "date in the selected period, making percentage performance easier to "
        "compare across different share prices."
    )

st.subheader("Trading volume")
st.bar_chart(
    filtered_data.set_index("date")[["volume"]].rename(columns={"volume": "Volume"})
)

with st.expander("View data"):
    st.dataframe(filtered_data, width="stretch", hide_index=True)

download_data = filtered_data.to_csv(index=False).encode("utf-8")
st.download_button(
    "Download filtered data",
    data=download_data,
    file_name=f"{selected_symbol.lower()}_stock_prices.csv",
    mime="text/csv",
)
