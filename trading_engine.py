from datetime import datetime
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pytz
import streamlit as st
import yfinance as yf

from engine import gh_load_json, gh_save_json

DEFAULT_CRYPTO_TRADING = [
    "BTC", "ETH", "SOL", "XRP", "HBAR",
    "RENDER", "DOGE", "ADA", "AVAX", "LINK"
]

def _calc_ema(series, span):
    return series.ewm(span=span, adjust=False).mean()

def _calc_rsi(series, period=14):
    d = series.diff()
    gain = d.clip(lower=0).ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - (100 / (1 + rs))).fillna(50)

def _calc_stoch_rsi(rsi_series, period=14, smooth_k=3):
    min_rsi = rsi_series.rolling(period).min()
    max_rsi = rsi_series.rolling(period).max()
    denom = (max_rsi - min_rsi).replace(0, np.nan)
    stoch = ((rsi_series - min_rsi) / denom) * 100
    return stoch.rolling(smooth_k).mean().fillna(50)

def _calc_atr(df, period=14):
    high_low = df["High"] - df["Low"]
    high_close = (df["High"] - df["Close"].shift()).abs()
    low_close = (df["Low"] - df["Close"].shift()).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return tr.ewm(alpha=1/period, min_periods=period, adjust=False).mean()

def _calc_adx(df, period=14):
    up_move = df["High"].diff()
    down_move = -df["Low"].diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    atr = _calc_atr(df, period).replace(0, np.nan)
    plus_di = 100 * pd.Series(plus_dm, index=df.index).ewm(alpha=1/period, adjust=False).mean() / atr
    minus_di = 100 * pd.Series(minus_dm, index=df.index).ewm(alpha=1/period, adjust=False).mean() / atr
    dx = (abs(plus_di - minus_di) / (plus_di + minus_di).replace(0, np.nan)) * 100
    return dx.ewm(alpha=1/period, adjust=False).mean().fillna(20)

def _calc_vwap(df, window=24):
    tp = (df["High"] + df["Low"] + df["Close"]) / 3.0
    vol = df["Volume"].replace(0, np.nan)
    vwap = (tp * vol).rolling(window, min_periods=1).sum() / vol.rolling(window, min_periods=1).sum()
    return vwap.fillna(df["Close"])

def _hud_card(col, title, val, sub, val_color="#FFF"):
    html = f'<div class="hud"><div class="t-sm">{title}</div><div class="v-lg" style="color:{val_color}">{val}</div><div class="t-sm">{sub}</div></div>'
    col.markdown(html, unsafe_allow_html=True)

def _tf_trend_vote(df):
    if df is None or len(df) < 25:
        return 0
    c = df["Close"]
    ema9 = float(_calc_ema(c, 9).iloc[-1])
    ema21 = float(_calc_ema(c, 21).iloc[-1])
    ema50 = float(_calc_ema(c, 50).iloc[-1]) if len(df) >= 50 else ema21
    cur = float(c.iloc[-1])
    rsi = float(_calc_rsi(c, 14).iloc[-1])
    vote = 0
    if cur > ema21 and ema9 > ema21:
        vote += 1
    elif cur < ema21 and ema9 < ema21:
        vote -= 1
    if cur > ema50 and rsi > 50:
        vote += 1
    elif cur < ema50 and rsi < 50:
        vote -= 1
    return 1 if vote > 0 else (-1 if vote < 0 else 0)

@st.cache_data(ttl=60)
def _get_mtf_votes(ticker_sym):
    votes = {"5m": 0, "15m": 0, "1h": 0, "4h": 0, "1d": 0}
    try:
        t = yf.Ticker(ticker_sym)
        df_5m = t.history(period="5d", interval="5m")
        if not df_5m.empty:
            votes["5m"] = _tf_trend_vote(df_5m)
            df_15m = df_5m.resample("15min").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
            votes["15m"] = _tf_trend_vote(df_15m)

        df_1h = t.history(period="60d", interval="1h")
        if not df_1h.empty:
            votes["1h"] = _tf_trend_vote(df_1h)
            df_4h = df_1h.resample("4h").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
            votes["4h"] = _tf_trend_vote(df_4h)

        df_1d = t.history(period="1y", interval="1d")
        if not df_1d.empty:
            votes["1d"] = _tf_trend_vote(df_1d)
    except Exception:
        pass
    return votes

@st.cache_data(ttl=30)
def analyze_short_term(sym, mode="INTRADAY"):
    try:
        base = sym.strip().upper().split("-")[0].split("/")[0]
        s = f"{base}-USD"

        if mode == "SCALP":
            period, interval, tp_mult, sl_mult = "5d", "5m", 4.5, 2.0
        elif mode == "SWING":
            period, interval, tp_mult, sl_mult = "60d", "1h", 3.6, 1.8
        else:
            period, interval, tp_mult, sl_mult = "30d", "1h", 3.0, 1.5

        df = yf.Ticker(s).history(period=period, interval=interval)
        if df.empty or len(df) < 50:
            return None

        if mode == "SWING":
            df = df.resample("4h").agg({
                "Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"
            }).dropna()
            if len(df) < 40:
                return None

        c = df["Close"]
        df["EMA9"] = _calc_ema(c, 9)
        df["EMA21"] = _calc_ema(c, 21)
        df["EMA200"] = _calc_ema(c, 200)
        df["RSI"] = _calc_rsi(c, 14)
        df["STOCH_RSI"] = _calc_stoch_rsi(df["RSI"], 14, 3)
        df["ATR"] = _calc_atr(df, 14)
        df["ADX"] = _calc_adx(df, 14)
        df["VWAP"] = _calc_vwap(df, 24)

        df["BB_MID"] = c.rolling(20).mean()
        bb_std = c.rolling(20).std()
        df["BB_UP"] = df["BB_MID"] + 2 * bb_std
        df["BB_LOW"] = df["BB_MID"] - 2 * bb_std

        ema12 = _calc_ema(c, 12)
        ema26 = _calc_ema(c, 26)
        df["MACD"] = ema12 - ema26
        df["MACD_SIG"] = _calc_ema(df["MACD"], 9)

        vol_ma = df["Volume"].rolling(20).mean().replace(0, np.nan)
        vol_ratio = float((df["Volume"].iloc[-1] / vol_ma.iloc[-1])) if pd.notna(vol_ma.iloc[-1]) else 1.0

        cur = float(c.iloc[-1])
        ema9 = float(df["EMA9"].iloc[-1])
        ema21 = float(df["EMA21"].iloc[-1])
        ema200 = float(df["EMA200"].iloc[-1])
        rsi = float(df["RSI"].iloc[-1])
        stoch_rsi = float(df["STOCH_RSI"].iloc[-1])
        atr = float(df["ATR"].iloc[-1])
        adx = float(df["ADX"].iloc[-1])
        vwap = float(df["VWAP"].iloc[-1])
        bb_low = float(df["BB_LOW"].iloc[-1])
        bb_up = float(df["BB_UP"].iloc[-1])
        macd = float(df["MACD"].iloc[-1])
        macd_sig = float(df["MACD_SIG"].iloc[-1])

        mtf = _get_mtf_votes(s)
        bull_tfs = sum(1 for v in mtf.values() if v > 0)
        bear_tfs = sum(1 for v in mtf.values() if v < 0)
        macro_bias = mtf["4h"] + mtf["1d"]

        long_score = 35
        long_reasons = []

        if cur <= bb_low * 1.006:
            long_score += 16
            long_reasons.append("Suport BB Inf.")
        if rsi < 35:
            long_score += 15
            long_reasons.append(f"RSI scăzut ({rsi:.1f}%)")
        if stoch_rsi < 20:
            long_score += 8
            long_reasons.append("StochRSI supravândut")
        if ema9 > ema21 and macd > macd_sig:
            long_score += 12
            long_reasons.append("EMA9>21 & MACD+")
        if cur > vwap:
            long_score += 7
            long_reasons.append("Peste VWAP")
        if cur > ema200:
            long_score += 6
        if vol_ratio >= 1.15 and cur > float(df["Open"].iloc[-1]):
            long_score += 6

        if bull_tfs >= 4:
            long_score += 16
            long_reasons.insert(0, f"Confluență MTF ({bull_tfs}/5 TF Bullish)")
        elif macro_bias > 0:
            long_score += 8
            long_reasons.insert(0, "Aliniat cu Trendul Mare (4H/1D)")
        elif macro_bias < 0 and rsi >= 28:
            long_score -= 18
            long_reasons.insert(0, "⚠️ Contra-trend 4H/1D")

        short_score = 35
        short_reasons = []

        if cur >= bb_up * 0.994:
            short_score += 16
            short_reasons.append("Rezistență BB Sup.")
        if rsi > 65:
            short_score += 15
            short_reasons.append(f"RSI ridicat ({rsi:.1f}%)")
        if stoch_rsi > 80:
            short_score += 8
            short_reasons.append("StochRSI supracumpărat")
        if ema9 < ema21 and macd < macd_sig:
            short_score += 12
            short_reasons.append("EMA9<21 & MACD-")
        if cur < vwap:
            short_score += 7
            short_reasons.append("Sub VWAP")
        if cur < ema200:
            short_score += 6
        if vol_ratio >= 1.15 and cur < float(df["Open"].iloc[-1]):
            short_score += 6

        if bear_tfs >= 4:
            short_score += 16
            short_reasons.insert(0, f"Confluență MTF ({bear_tfs}/5 TF Bearish)")
        elif macro_bias < 0:
            short_score += 8
            short_reasons.insert(0, "Aliniat cu Trendul Mare (4H/1D)")
        elif macro_bias > 0 and rsi <= 72:
            short_score -= 18
            short_reasons.insert(0, "⚠️ Contra-trend 4H/1D")

        long_score = max(0, min(100, long_score))
        short_score = max(0, min(100, short_score))

        if short_score > long_score and short_score >= 55:
            direction = "SHORT"
            score = short_score
            reasons = short_reasons if short_reasons else ["Zonă rezistență"]
        else:
            direction = "LONG"
            score = long_score
            reasons = long_reasons if long_reasons else ["Așteptare suport"]

        dec = 4 if cur < 5 else 2
        min_req_gain = 0.6 if mode == "SCALP" else 0.8

        if direction == "LONG":
            entry_zone = round(min(cur, (cur + bb_low) / 2) if score >= 68 else bb_low, dec)
            stop_loss = round(entry_zone - atr * sl_mult, dec)
            take_profit = round(max(entry_zone + atr * tp_mult, bb_up), dec)
            pot_gain_pct = ((take_profit - entry_zone) / entry_zone) * 100
            pot_risk_pct = ((entry_zone - stop_loss) / entry_zone) * 100

            if score >= 75 and pot_gain_pct >= min_req_gain:
                action = "🟢 INTRĂ LONG ACUM (Confluență MTF)"
                status = "BUY_LONG"
            elif score >= 62:
                action = "🟡 LIMIT LONG (Pune ordin la prețul de intrare)"
                status = "WATCH_LONG"
            else:
                action = "⏳ STAI DEOPARTE (Fără confluență)"
                status = "WAIT"
        else:
            entry_zone = round(max(cur, (cur + bb_up) / 2) if score >= 68 else bb_up, dec)
            stop_loss = round(entry_zone + atr * sl_mult, dec)
            take_profit = round(min(entry_zone - atr * tp_mult, bb_low), dec)
            pot_gain_pct = ((entry_zone - take_profit) / entry_zone) * 100
            pot_risk_pct = ((stop_loss - entry_zone) / entry_zone) * 100

            if score >= 75 and pot_gain_pct >= min_req_gain:
                action = "🔴 INTRĂ SHORT ACUM (Confluență MTF)"
                status = "BUY_SHORT"
            elif score >= 62:
                action = "🟠 LIMIT SHORT (Pune ordin la prețul de intrare)"
                status = "WATCH_SHORT"
            else:
                action = "⏳ STAI DEOPARTE (Fără confluență)"
                status = "WAIT"

        rr_ratio = round(pot_gain_pct / max(pot_risk_pct, 0.1), 2)

        return {
            "sym": s,
            "df": df,
            "direction": direction,
            "cur": round(cur, dec),
            "rsi": round(rsi, 1),
            "stoch_rsi": round(stoch_rsi, 0),
            "adx": round(adx, 1),
            "vwap": round(vwap, dec),
            "vol_ratio": round(vol_ratio, 2),
            "score": score,
            "action": action,
            "status": status,
            "reasons": reasons,
            "entry": entry_zone,
            "tp": take_profit,
            "sl": stop_loss,
            "gain_pct": round(pot_gain_pct, 2),
            "risk_pct": round(pot_risk_pct, 2),
            "rr": rr_ratio,
        }
    except Exception:
        return None


def render_quantfury_trading(get_logo_url_fn):
    if "trd_coins" not in st.session_state:
        raw_tc = gh_load_json("trading_coins.json", DEFAULT_CRYPTO_TRADING.copy())
        st.session_state.trd_coins = list(dict.fromkeys([
            x.strip().upper().split("-")[0].split("/")[0]
            for x in raw_tc if x.strip()
        ]))

    now_str = datetime.now(pytz.timezone("Europe/Madrid")).strftime("%H:%M:%S")
    h1, h2 = st.columns((3, 1))
    h1.caption(f"💎 **Quantfury Trading (USD • Long & Short • 0% Fee • Filtru MTF Activ)** | `{now_str}`")
    if h2.button("🔄 Actualizează Prețuri", use_container_width=True, key="qf_refresh_btn"):
        analyze_short_term.clear()
        _get_mtf_votes.clear()
        st.rerun()

    with st.expander("➕ Gestionează lista de active Quantfury", expanded=False):
        t1, t2, t3 = st.columns((2, 1, 1))
        new_c = t1.text_input("Adaugă simbol (ex: SUI, NEAR, PEPE, XRP):", "")
        if t2.button("➕ Adaugă", use_container_width=True) and new_c.strip():
            c_clean = new_c.strip().upper().split("-")[0].split("/")[0]
            if c_clean not in st.session_state.trd_coins and len(st.session_state.trd_coins) < 25:
                st.session_state.trd_coins.append(c_clean)
                gh_save_json("trading_coins.json", st.session_state.trd_coins)
                st.rerun()
        rem_c = t3.selectbox("Șterge simbol:", ["---"] + st.session_state.trd_coins)
        if rem_c != "---":
            st.session_state.trd_coins.remove(rem_c)
            gh_save_json("trading_coins.json", st.session_state.trd_coins)
            st.rerun()

    m1, m2, m3, m4 = st.columns((1.1, 1.1, 1.1, 1.2))
    if "trd_mode" not in st.session_state:
        st.session_state.trd_mode = "INTRADAY"

    if m1.button("⚡ Scalping (5m)", use_container_width=True):
        st.session_state.trd_mode = "SCALP"
    if m2.button("🔥 Intraday (1H)", use_container_width=True):
        st.session_state.trd_mode = "INTRADAY"
    if m3.button("🌊 Swing (4H)", use_container_width=True):
        st.session_state.trd_mode = "SWING"

    trade_budget = m4.number_input("Mărime Poziție ($):", 10.0, 50000.0, 50.0, 10.0)

    coins = st.session_state.trd_coins if st.session_state.trd_coins else DEFAULT_CRYPTO_TRADING

    results = {}
    for c_sym in coins:
        res = analyze_short_term(c_sym, st.session_state.trd_mode)
        if res:
            results[res["sym"]] = res

    if not results:
        st.error("Nu s-au putut încărca datele live de la Yahoo Finance.")
        return

    c_sel, c_filt = st.columns((2, 1))
    only_signals = c_filt.checkbox("🎯 Arată doar oportunități clare (LONG / SHORT)", value=False)
    filtered_coins = [
        k for k, v in results.items()
        if not only_signals or v["status"] in ("BUY_LONG", "BUY_SHORT", "WATCH_LONG", "WATCH_SHORT")
    ]
    if not filtered_coins:
        filtered_coins = list(results.keys())

    sel_coin = c_sel.selectbox("Selectează activul:", filtered_coins)
    r = results[sel_coin]

    net_profit_val = round(trade_budget * (r["gain_pct"] / 100), 2)
    max_loss_val = round(trade_budget * (r["risk_pct"] / 100), 2)

    is_short = r["direction"] == "SHORT"
    dir_badge = "🔴 SHORT (VENDER)" if is_short else "🟢 LONG (COMPRAR)"
    border_col = "#FF5722" if is_short else "#00FF66"

    st.markdown(
        f'<div class="hud" style="border-left:5px solid {border_col};">'
        f'<div class="t-sm">{r["sym"]} • <b>{dir_badge}</b> • Scor Confluență MTF: <b>{r["score"]}/100</b></div>'
        f'<div style="font-size:1.15rem;font-weight:700;margin-top:3px;">{r["action"]}</div>'
        f'<div style="font-size:0.82rem;color:#CBD5E1;margin-top:3px;">{" | ".join(r["reasons"])}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    _hud_card(k1, "PREȚ CURENT", f"{r['cur']} $", f"RSI: {r['rsi']}% • R/R: 1:{r['rr']}")
    dir_col = "#FF5722" if is_short else "#00FF66"
    _hud_card(k2, f"{'🔴' if is_short else '🟢'} PREȚ INTRARE ({r['direction']})", f"{r['entry']} $", "Ordin Limit / Market", dir_col)
    _hud_card(k3, "🎯 IEȘIRE PROFIT (TP)", f"{r['tp']} $", f"+{r['gain_pct']}% (+{net_profit_val} $)", "#00F3FF")
    _hud_card(k4, "🛡️ PROTECȚIE (SL)", f"{r['sl']} $", f"-{r['risk_pct']}% (-{max_loss_val} $)", "#F59E0B")

    dfp = r["df"].tail(100)
    fig = go.Figure()
    fig.add_trace(
        go.Candlestick(
            x=dfp.index, open=dfp["Open"], high=dfp["High"], low=dfp["Low"], close=dfp["Close"],
            name="Preț", increasing_line_color="#00FF66", decreasing_line_color="#FF5722"
        )
    )
    fig.add_hline(y=r["tp"], line_color="#00F3FF", line_width=2.0, annotation_text=f"🎯 IEȘIRE PROFIT (TP): {r['tp']} $")
    fig.add_hline(y=r["entry"], line_color=dir_col, line_dash="dash", line_width=1.8, annotation_text=f"⚡ INTRARE {r['direction']}: {r['entry']} $")
    fig.add_hline(y=r["sl"], line_color="#F59E0B", line_width=2.0, annotation_text=f"🛡️ STOP LOSS (SL): {r['sl']} $")

    fig.update_layout(
        paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14", font_color="#E2E8F0",
        height=400, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=20, b=10), showlegend=False
    )
    st.plotly_chart(fig, use_container_width=True)

    st.caption("📡 RADAR OPORTUNITĂȚI QUANTFURY (SORTAT DUPĂ CONFLUENȚĂ MTF)")
    sorted_res = sorted(results.values(), key=lambda item: item["score"], reverse=True)
    tbl_rows = []
    for d in sorted_res:
        tbl_rows.append({
            "Logo": get_logo_url_fn(d["sym"]),
            "Activ": d["sym"],
            "Direcție": "🔴 SHORT" if d["direction"] == "SHORT" else "🟢 LONG",
            "Scor MTF": f"{d['score']}/100",
            "Preț Acum": f"{d['cur']} $",
            "Intrare": f"{d['entry']} $",
            "Ieșire (TP)": f"{d['tp']} $ (+{d['gain_pct']}%)",
            "Stop Loss": f"{d['sl']} $ (-{d['risk_pct']}%)",
            "Decizie": d["action"],
        })
    st.dataframe(
        pd.DataFrame(tbl_rows),
        column_config={"Logo": st.column_config.ImageColumn("Logo", width="small", pinned=True)},
        use_container_width=True,
        hide_index=True,
    )
