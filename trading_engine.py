from datetime import datetime
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytz
import requests
import streamlit as st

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

@st.cache_data(ttl=25)
def _fetch_live_ohlcv(base_sym, interval="5m", limit=220):
    sym = base_sym.strip().upper().split("-")[0].split("/")[0]
    pair_bn = f"{sym}USDT"
    hdrs = {"User-Agent": "Mozilla/5.0"}

    # Sursa 1: Binance Data Vision
    try:
        host1 = "data-api." + "binance.vision"
        u1 = f"https://{host1}/api/v3/klines?symbol={pair_bn}&interval={interval}&limit={limit}"
        r = requests.get(u1, headers=hdrs, timeout=4)
        if r.status_code == 200:
            raw = r.json()
            if isinstance(raw, list) and len(raw) >= 40:
                df = pd.DataFrame(raw, columns=[
                    "Open_time", "Open", "High", "Low", "Close", "Volume",
                    "Close_time", "Quote_vol", "Trades", "Taker_base", "Taker_quote", "Ignore"
                ])
                df["Date"] = pd.to_datetime(df["Open_time"], unit="ms", utc=True)
                df.set_index("Date", inplace=True)
                for col in ["Open", "High", "Low", "Close", "Volume"]:
                    df[col] = df[col].astype(float)
                return df[["Open", "High", "Low", "Close", "Volume"]], "Binance"
    except Exception:
        pass

    # Sursa 2: KuCoin Public API
    kc_map = {"5m": "5min", "15m": "15min", "1h": "1hour", "4h": "4hour", "1d": "1day"}
    kc_int = kc_map.get(interval, "1hour")
    pair_kc = f"{sym}-USDT"
    try:
        host2 = "api." + "kucoin.com"
        u2 = f"https://{host2}/api/v1/market/candles?type={kc_int}&symbol={pair_kc}"
        r = requests.get(u2, headers=hdrs, timeout=4)
        if r.status_code == 200:
            raw = r.json().get("data", [])
            if isinstance(raw, list) and len(raw) >= 40:
                raw = list(reversed(raw[-limit:]))
                df = pd.DataFrame(raw, columns=[
                    "Open_time", "Open", "Close", "High", "Low", "Volume", "Turnover"
                ])
                df["Date"] = pd.to_datetime(df["Open_time"].astype(np.int64), unit="s", utc=True)
                df.set_index("Date", inplace=True)
                for col in ["Open", "High", "Low", "Close", "Volume"]:
                    df[col] = df[col].astype(float)
                return df[["Open", "High", "Low", "Close", "Volume"]], "KuCoin"
    except Exception:
        pass

    # Sursa 3: Kraken Public API
    krk_map = {"5m": 5, "15m": 15, "1h": 60, "4h": 240, "1d": 1440}
    krk_int = krk_map.get(interval, 60)
    krk_sym = "XBT" if sym == "BTC" else ("XDG" if sym == "DOGE" else sym)
    pair_krk = f"{krk_sym}USD"
    try:
        host3 = "api." + "kraken.com"
        u3 = f"https://{host3}/0/public/OHLC?pair={pair_krk}&interval={krk_int}"
        r = requests.get(u3, headers=hdrs, timeout=4)
        if r.status_code == 200:
            res_obj = r.json().get("result", {})
            data_keys = [k for k in res_obj.keys() if k != "last"]
            if data_keys and len(res_obj[data_keys[0]]) >= 40:
                raw = res_obj[data_keys[0]][-limit:]
                df = pd.DataFrame(raw, columns=[
                    "Open_time", "Open", "High", "Low", "Close", "Vwap", "Volume", "Count"
                ])
                df["Date"] = pd.to_datetime(df["Open_time"].astype(np.int64), unit="s", utc=True)
                df.set_index("Date", inplace=True)
                for col in ["Open", "High", "Low", "Close", "Volume"]:
                    df[col] = df[col].astype(float)
                return df[["Open", "High", "Low", "Close", "Volume"]], "Kraken"
    except Exception:
        pass

    return pd.DataFrame(), "Eroare"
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

@st.cache_data(ttl=45)
def _get_mtf_votes(base_sym):
    votes = {"5m": 0, "15m": 0, "1h": 0, "4h": 0, "1d": 0}
    for tf in ["5m", "15m", "1h", "4h", "1d"]:
        df_tf, _ = _fetch_live_ohlcv(base_sym, interval=tf, limit=80)
        if not df_tf.empty:
            votes[tf] = _tf_trend_vote(df_tf)
    return votes

@st.cache_data(ttl=25)
def analyze_short_term(sym, mode="INTRADAY"):
    base = sym.strip().upper().split("-")[0].split("/")[0]
    s = f"{base}-USD"

    if mode == "SCALP":
        interval, tp_mult, sl_mult = "5m", 4.2, 2.6
    elif mode == "SWING":
        interval, tp_mult, sl_mult = "4h", 3.6, 2.0
    else:
        interval, tp_mult, sl_mult = "1h", 3.4, 2.0

    df, source_used = _fetch_live_ohlcv(base, interval=interval, limit=220)
    if df.empty or len(df) < 50:
        return {"sym": s, "source": "Eroare", "ok": False}

    c = df["Close"]
    o = df["Open"]
    df["EMA9"] = _calc_ema(c, 9)
    df["EMA21"] = _calc_ema(c, 21)
    df["EMA200"] = _calc_ema(c, 200)
    df["RSI"] = _calc_rsi(c, 14)
    df["STOCH_RSI"] = _calc_stoch_rsi(df["RSI"], 14, 3)
    df["ATR"] = _calc_atr(df, 14)
    df["ADX"] = _calc_adx(df, 14)
    df["VWAP"] = _calc_vwap(df, 24)

    ema12 = _calc_ema(c, 12)
    ema26 = _calc_ema(c, 26)
    df["MACD"] = ema12 - ema26
    df["MACD_SIG"] = _calc_ema(df["MACD"], 9)

    vol_ma = df["Volume"].rolling(20).mean().replace(0, np.nan)
    vol_ratio = float((df["Volume"].iloc[-1] / vol_ma.iloc[-1])) if pd.notna(vol_ma.iloc[-1]) else 1.0

    cur = float(c.iloc[-1])
    cur_open = float(o.iloc[-1])
    prev_close = float(c.iloc[-2])
    ema9 = float(df["EMA9"].iloc[-1])
    ema21 = float(df["EMA21"].iloc[-1])
    rsi = float(df["RSI"].iloc[-1])
    stoch_rsi = float(df["STOCH_RSI"].iloc[-1])
    atr = float(df["ATR"].iloc[-1])
    adx = float(df["ADX"].iloc[-1])
    vwap = float(df["VWAP"].iloc[-1])
    macd = float(df["MACD"].iloc[-1])
    macd_sig = float(df["MACD_SIG"].iloc[-1])

    mtf = _get_mtf_votes(base)
    bull_tfs = sum(1 for v in mtf.values() if v > 0)
    bear_tfs = sum(1 for v in mtf.values() if v < 0)
    macro_bias = mtf["1h"] + mtf["4h"] + mtf["1d"]

    long_score = 30
    long_reasons = []

    if cur > ema9 and cur > prev_close and cur > cur_open:
        long_score += 14
        long_reasons.append("Confirmare lumânare verde > EMA9")
    if ema9 > ema21 and macd > macd_sig:
        long_score += 14
        long_reasons.append("EMA9>21 & MACD+")
    if 42 <= rsi <= 64:
        long_score += 12
        long_reasons.append(f"RSI optim momentum ({rsi:.1f}%)")
    elif rsi < 32 and cur > cur_open:
        long_score += 10
        long_reasons.append(f"Revenire din supravândut ({rsi:.1f}%)")
    if cur > vwap:
        long_score += 8
        long_reasons.append("Peste VWAP")
    if adx >= 20:
        long_score += 6
    if vol_ratio >= 1.1 and cur > cur_open:
        long_score += 6

    if bull_tfs >= 4:
        long_score += 16
        long_reasons.insert(0, f"Confluență MTF ({bull_tfs}/5 TF Bullish)")
    elif macro_bias > 0:
        long_score += 8
        long_reasons.insert(0, "Aliniat cu Trendul Mare (1H/4H/1D)")
    elif macro_bias < 0:
        long_score -= 20
        long_reasons.insert(0, "⚠️ Contra-trend 1H/4H/1D")

    short_score = 30
    short_reasons = []

    if cur < ema9 and cur < prev_close and cur < cur_open:
        short_score += 14
        short_reasons.append("Confirmare lumânare roșie < EMA9")
    if ema9 < ema21 and macd < macd_sig:
        short_score += 14
        short_reasons.append("EMA9<21 & MACD-")
    if 36 <= rsi <= 58:
        short_score += 12
        short_reasons.append(f"RSI optim scădere ({rsi:.1f}%)")
    elif rsi > 68 and cur < cur_open:
        short_score += 10
        short_reasons.append(f"Respingere din supracumpărat ({rsi:.1f}%)")
    if cur < vwap:
        short_score += 8
        short_reasons.append("Sub VWAP")
    if adx >= 20:
        short_score += 6
    if vol_ratio >= 1.1 and cur < cur_open:
        short_score += 6

    if bear_tfs >= 4:
        short_score += 16
        short_reasons.insert(0, f"Confluență MTF ({bear_tfs}/5 TF Bearish)")
    elif macro_bias < 0:
        short_score += 8
        short_reasons.insert(0, "Aliniat cu Trendul Mare (1H/4H/1D)")
    elif macro_bias > 0:
        short_score -= 20
        short_reasons.insert(0, "⚠️ Contra-trend 1H/4H/1D")

    long_score = max(0, min(100, long_score))
    short_score = max(0, min(100, short_score))

    if short_score > long_score and short_score >= 55:
        direction = "SHORT"
        score = short_score
        reasons = short_reasons if short_reasons else ["Presiune vânzare"]
    else:
        direction = "LONG"
        score = long_score
        reasons = long_reasons if long_reasons else ["Așteptare confirmare"]

    dec = 4 if cur < 5 else 2
    min_req_gain = 0.55 if mode == "SCALP" else 0.85

    recent = df.tail(60)
    swing_highs = [
        float(recent["High"].iloc[i])
        for i in range(2, len(recent) - 2)
        if recent["High"].iloc[i] >= max(recent["High"].iloc[i-2:i+3])
    ]
    swing_lows = [
        float(recent["Low"].iloc[i])
        for i in range(2, len(recent) - 2)
        if recent["Low"].iloc[i] <= min(recent["Low"].iloc[i-2:i+3])
    ]
    resistances = sorted([h for h in swing_highs if h > cur * 1.0015])
    supports = sorted([l for l in swing_lows if l < cur * 0.9985], reverse=True)

    if direction == "LONG":
        entry_zone = round(cur if score >= 75 else min(cur, ema9), dec)

        atr_tp = entry_zone + atr * tp_mult
        valid_res = [res for res in resistances if res >= entry_zone + atr * 1.5]
        if valid_res and valid_res[0] < atr_tp:
            take_profit = round(valid_res[0] - atr * 0.25, dec)
            reasons.append(f"TP ajustat sub rezistență ({round(valid_res[0], dec)})")
        else:
            take_profit = round(atr_tp, dec)

        atr_sl = entry_zone - atr * sl_mult
        valid_sup = [sup for sup in supports if (entry_zone - atr * 3.2) <= sup <= (entry_zone - atr * 1.2)]
        if valid_sup:
            stop_loss = round(valid_sup[0] - atr * 0.5, dec)
            reasons.append(f"SL sub suport ({round(valid_sup[0], dec)})")
        else:
            stop_loss = round(atr_sl, dec)

        # Stop Loss = maxim acceptat | Stop 50% = jumatate intre Intrare si TP | Stop Profit = 75% spre TP
        stop_50 = round(entry_zone + (take_profit - entry_zone) * 0.50, dec)
        stop_profit = round(entry_zone + (take_profit - entry_zone) * 0.75, dec)

        pot_gain_pct = ((take_profit - entry_zone) / entry_zone) * 100
        pot_risk_pct = max(((entry_zone - stop_loss) / entry_zone) * 100, 0.1)
        stop_50_pct = ((stop_50 - entry_zone) / entry_zone) * 100
        stop_prof_pct = ((stop_profit - entry_zone) / entry_zone) * 100
        rr_ratio = round(pot_gain_pct / pot_risk_pct, 2)

        if cur >= take_profit * 0.998 or cur >= stop_profit:
            sl_alert = f"🔒 MUTĂ SL LA STOP PROFIT ({stop_profit} $)"
        elif cur >= stop_50:
            sl_alert = f"⚖️ MUTĂ SL LA STOP 50% ({stop_50} $)"
        elif cur >= entry_zone + (take_profit - entry_zone) * 0.30:
            sl_alert = f"🟡 MUTĂ SL LA BREAK-EVEN ({entry_zone} $)"
        else:
            sl_alert = "🛡️ Ține SL inițial"

        if score >= 76 and pot_gain_pct >= min_req_gain and rr_ratio >= 1.35:
            action = "🟢 INTRĂ LONG ACUM (Hibrid ATR + S/R Confirmat)"
            status = "BUY_LONG"
        elif score >= 64 and rr_ratio >= 1.2:
            action = "🟡 LIMIT LONG (Pune ordin la prețul de intrare)"
            status = "WATCH_LONG"
        else:
            action = "⏳ STAI DEOPARTE (R/R mic sau fără confirmare)"
            status = "WAIT"
    else:
        entry_zone = round(cur if score >= 75 else max(cur, ema9), dec)

        atr_tp = entry_zone - atr * tp_mult
        valid_sup_tp = [sup for sup in supports if sup <= entry_zone - atr * 1.5]
        if valid_sup_tp and valid_sup_tp[0] > atr_tp:
            take_profit = round(valid_sup_tp[0] + atr * 0.25, dec)
            reasons.append(f"TP ajustat peste suport ({round(valid_sup_tp[0], dec)})")
        else:
            take_profit = round(atr_tp, dec)

        atr_sl = entry_zone + atr * sl_mult
        valid_res_sl = [res for res in resistances if (entry_zone + atr * 1.2) <= res <= (entry_zone + atr * 3.2)]
        if valid_res_sl:
            stop_loss = round(valid_res_sl[0] + atr * 0.5, dec)
            reasons.append(f"SL peste rezistență ({round(valid_res_sl[0], dec)})")
        else:
            stop_loss = round(atr_sl, dec)

        # Stop Loss = maxim acceptat | Stop 50% = jumatate intre Intrare si TP | Stop Profit = 75% spre TP
        stop_50 = round(entry_zone - (entry_zone - take_profit) * 0.50, dec)
        stop_profit = round(entry_zone - (entry_zone - take_profit) * 0.75, dec)

        pot_gain_pct = ((entry_zone - take_profit) / entry_zone) * 100
        pot_risk_pct = max(((stop_loss - entry_zone) / entry_zone) * 100, 0.1)
        stop_50_pct = ((entry_zone - stop_50) / entry_zone) * 100
        stop_prof_pct = ((entry_zone - stop_profit) / entry_zone) * 100
        rr_ratio = round(pot_gain_pct / pot_risk_pct, 2)

        if cur <= take_profit * 1.002 or cur <= stop_profit:
            sl_alert = f"🔒 MUTĂ SL LA STOP PROFIT ({stop_profit} $)"
        elif cur <= stop_50:
            sl_alert = f"⚖️ MUTĂ SL LA STOP 50% ({stop_50} $)"
        elif cur <= entry_zone - (entry_zone - take_profit) * 0.30:
            sl_alert = f"🟡 MUTĂ SL LA BREAK-EVEN ({entry_zone} $)"
        else:
            sl_alert = "🛡️ Ține SL inițial"

        if score >= 76 and pot_gain_pct >= min_req_gain and rr_ratio >= 1.35:
            action = "🔴 INTRĂ SHORT ACUM (Hibrid ATR + S/R Confirmat)"
            status = "BUY_SHORT"
        elif score >= 64 and rr_ratio >= 1.2:
            action = "🟠 LIMIT SHORT (Pune ordin la prețul de intrare)"
            status = "WATCH_SHORT"
        else:
            action = "⏳ STAI DEOPARTE (R/R mic sau fără confirmare)"
            status = "WAIT"

    return {
        "ok": True,
        "source": source_used,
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
        "stop_50": stop_50,
        "stop_profit": stop_profit,
        "sl_alert": sl_alert,
        "gain_pct": round(pot_gain_pct, 2),
        "risk_pct": round(pot_risk_pct, 2),
        "stop_50_pct": round(stop_50_pct, 2),
        "stop_prof_pct": round(stop_prof_pct, 2),
        "rr": rr_ratio,
    }
def render_quantfury_trading(get_logo_url_fn):
    if "trd_coins" not in st.session_state:
        raw_tc = gh_load_json("trading_coins.json", DEFAULT_CRYPTO_TRADING.copy())
        st.session_state.trd_coins = list(dict.fromkeys([
            x.strip().upper().split("-")[0].split("/")[0]
            for x in raw_tc if x.strip()
        ]))

    now_str = datetime.now(pytz.timezone("Europe/Madrid")).strftime("%H:%M:%S")
    h1, h2 = st.columns((3, 1))
    h1.caption(f"💎 **Quantfury Trading (USD • Long & Short • 0% Fee • Hibrid ATR + S/R)** | `{now_str}`")
    if h2.button("🔄 Actualizează Prețuri", use_container_width=True, key="qf_refresh_btn"):
        analyze_short_term.clear()
        _get_mtf_votes.clear()
        _fetch_live_ohlcv.clear()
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
    src_counts = {"Binance": 0, "KuCoin": 0, "Kraken": 0, "Eroare": 0}
    failed_syms = list()

    for c_sym in coins:
        res = analyze_short_term(c_sym, st.session_state.trd_mode)
        if res and res.get("ok"):
            results[res["sym"]] = res
            src = res.get("source", "Binance")
            src_counts[src] = src_counts.get(src, 0) + 1
        else:
            src_counts["Eroare"] += 1
            failed_syms.append(c_sym)

    tot_req = len(coins)
    pct_bn = (src_counts["Binance"] / tot_req * 100) if tot_req > 0 else 0.0
    pct_kc = (src_counts["KuCoin"] / tot_req * 100) if tot_req > 0 else 0.0
    pct_kr = (src_counts["Kraken"] / tot_req * 100) if tot_req > 0 else 0.0
    pct_err = (src_counts["Eroare"] / tot_req * 100) if tot_req > 0 else 0.0

    status_msg = (
        f"📡 **Status Feed Date ({tot_req} active):** "
        f"🟢 Binance (S1): **{pct_bn:.0f}%** ({src_counts['Binance']}) | "
        f"🟡 KuCoin (S2): **{pct_kc:.0f}%** ({src_counts['KuCoin']}) | "
        f"🔵 Kraken (S3): **{pct_kr:.0f}%** ({src_counts['Kraken']}) | "
        f"🔴 Eroare: **{pct_err:.0f}%** ({src_counts['Eroare']})"
    )

    if src_counts["Eroare"] == tot_req:
        st.error(f"🚨 EROARE CRITICĂ: Nu s-au putut prelua datele de la nicio sursă (0% succes)! Simboluri: {', '.join(failed_syms)}")
        return
    elif src_counts["Eroare"] > 0:
        st.warning(f"{status_msg} — ⚠️ Simboluri fără date: **{', '.join(failed_syms)}**")
    else:
        st.success(status_msg)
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
    stop_50_val = round(trade_budget * (r["stop_50_pct"] / 100), 2)
    stop_prof_val = round(trade_budget * (r["stop_prof_pct"] / 100), 2)

    is_short = r["direction"] == "SHORT"
    dir_badge = "🔴 SHORT (VENDER)" if is_short else "🟢 LONG (COMPRAR)"
    border_col = "#FF5722" if is_short else "#00FF66"

    st.markdown(
        f'<div class="hud" style="border-left:5px solid {border_col};">'
        f'<div class="t-sm">{r["sym"]} • <b>{dir_badge}</b> • Scor Confluență MTF: <b>{r["score"]}/100</b> • Sursă: <b>{r["source"]}</b> • <b>{r["sl_alert"]}</b></div>'
        f'<div style="font-size:1.15rem;font-weight:700;margin-top:3px;">{r["action"]}</div>'
        f'<div style="font-size:0.82rem;color:#CBD5E1;margin-top:3px;">{" | ".join(r["reasons"])}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    k1, k2, k3 = st.columns(3)
    _hud_card(k1, "PREȚ CURENT", f"{r['cur']} $", f"RSI: {r['rsi']}% • R/R: 1:{r['rr']}")
    dir_col = "#FF5722" if is_short else "#00FF66"
    _hud_card(k2, f"{'🔴' if is_short else '🟢'} PREȚ INTRARE ({r['direction']})", f"{r['entry']} $", "Ordin Limit / Market", dir_col)
    _hud_card(k3, "🎯 IEȘIRE PROFIT (TP)", f"{r['tp']} $", f"+{r['gain_pct']}% (+{net_profit_val} $)", "#00F3FF")

    s1, s2, s3 = st.columns(3)
    _hud_card(s1, "🛡️ STOP LOSS (MAXIM)", f"{r['sl']} $", f"-{r['risk_pct']}% (-{max_loss_val} $)", "#FF5722")
    _hud_card(s2, "⚖️ STOP 50% (JUMĂTATE TP)", f"{r['stop_50']} $", f"+{r['stop_50_pct']}% (+{stop_50_val} $)", "#F59E0B")
    _hud_card(s3, "🔒 STOP PROFIT (75% TP)", f"{r['stop_profit']} $", f"+{r['stop_prof_pct']}% (+{stop_prof_val} $)", "#00FF66")

    dfp = r["df"].tail(100)
    fig = go.Figure()
    fig.add_trace(
        go.Candlestick(
            x=dfp.index, open=dfp["Open"], high=dfp["High"], low=dfp["Low"], close=dfp["Close"],
            name="Preț", increasing_line_color="#00FF66", decreasing_line_color="#FF5722"
        )
    )
    fig.add_hline(y=r["tp"], line_color="#00F3FF", line_width=2.0, annotation_text=f"🎯 TP: {r['tp']} $", annotation_position="top left")
    fig.add_hline(y=r["stop_profit"], line_color="#00FF66", line_dash="dot", line_width=1.8, annotation_text=f"🔒 STOP PROFIT (75%): {r['stop_profit']} $", annotation_position="top left")
    fig.add_hline(y=r["stop_50"], line_color="#F59E0B", line_dash="dot", line_width=1.8, annotation_text=f"⚖️ STOP 50%: {r['stop_50']} $", annotation_position="top left")
    fig.add_hline(y=r["entry"], line_color=dir_col, line_dash="dash", line_width=1.8, annotation_text=f"⚡ INTRARE {r['direction']}: {r['entry']} $", annotation_position="bottom left")
    fig.add_hline(y=r["sl"], line_color="#FF5722", line_width=2.0, annotation_text=f"🛡️ STOP LOSS: {r['sl']} $", annotation_position="bottom left")

    fig.update_layout(
        paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14", font_color="#E2E8F0",
        height=430, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=20, b=10), showlegend=False
    )
    st.plotly_chart(fig, use_container_width=True)

    st.caption("📡 RADAR OPORTUNITĂȚI QUANTFURY (SORTAT DUPĂ CONFLUENȚĂ MTF)")
    sorted_res = sorted(results.values(), key=lambda item: item["score"], reverse=True)
    tbl_rows = list()
    for d in sorted_res:
        src_badge = {"Binance": "🟢 Binance", "KuCoin": "🟡 KuCoin", "Kraken": "🔵 Kraken"}.get(d["source"], d["source"])
        tbl_rows.append({
            "Logo": get_logo_url_fn(d["sym"]),
            "Activ": d["sym"],
            "Sursă": src_badge,
            "Direcție": "🔴 SHORT" if d["direction"] == "SHORT" else "🟢 LONG",
            "Scor MTF": f"{d['score']}/100",
            "Preț Acum": f"{d['cur']} $",
            "Intrare": f"{d['entry']} $",
            "Ieșire (TP)": f"{d['tp']} $ (+{d['gain_pct']}%)",
            "Stop Loss": f"{d['sl']} $ (-{d['risk_pct']}%)",
            "Stop 50%": f"{d['stop_50']} $ (+{d['stop_50_pct']}%)",
            "Stop Profit": f"{d['stop_profit']} $ (+{d['stop_prof_pct']}%)",
            "🔔 Acțiune SL": d["sl_alert"],
            "Decizie": d["action"],
        })
    st.dataframe(
        pd.DataFrame(tbl_rows),
        column_config={"Logo": st.column_config.ImageColumn("Logo", width="small", pinned=True)},
        use_container_width=True,
        hide_index=True,
    )
