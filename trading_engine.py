from datetime import datetime
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytz
import requests
import streamlit as st
from engine import gh_load_json, gh_save_json

DEFAULT_CRYPTO_TRADING = ["BTC", "ETH", "SOL", "XRP", "HBAR", "RENDER", "DOGE", "ADA", "AVAX", "LINK"]

def _calc_ema(s, span):
    return s.ewm(span=span, adjust=False).mean()

def _calc_rsi(s, period=14):
    d = s.diff()
    gain = d.clip(lower=0).ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    return (100 - (100 / (1 + (gain / loss.replace(0, np.nan))))).fillna(50)

def _calc_atr(df, period=14):
    tr = pd.concat([
        df["High"] - df["Low"],
        (df["High"] - df["Close"].shift()).abs(),
        (df["Low"] - df["Close"].shift()).abs()
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1/period, min_periods=period, adjust=False).mean()

def _calc_adx(df, period=14):
    up, dn = df["High"].diff(), -df["Low"].diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    atr = _calc_atr(df, period).replace(0, np.nan)
    pdi = 100 * pd.Series(pdm, index=df.index).ewm(alpha=1/period, adjust=False).mean() / atr
    mdi = 100 * pd.Series(mdm, index=df.index).ewm(alpha=1/period, adjust=False).mean() / atr
    dx = (abs(pdi - mdi) / (pdi + mdi).replace(0, np.nan)) * 100
    return dx.ewm(alpha=1/period, adjust=False).mean().fillna(20)

def _calc_vwap(df, window=24):
    tp = (df["High"] + df["Low"] + df["Close"]) / 3.0
    vol = df["Volume"].replace(0, np.nan)
    return ((tp * vol).rolling(window, min_periods=1).sum() / vol.rolling(window, min_periods=1).sum()).fillna(df["Close"])

def _hud_card(col, title, val, sub, val_color="#FFF"):
    col.markdown(f'<div class="hud"><div class="t-sm">{title}</div><div class="v-lg" style="color:{val_color}">{val}</div><div class="t-sm">{sub}</div></div>', unsafe_allow_html=True)

@st.cache_data(ttl=25)
def _fetch_live_ohlcv(base_sym, interval="5m", limit=220):
    sym = base_sym.strip().upper().split("-")[0].split("/")[0]
    hdrs = {"User-Agent": "Mozilla/5.0"}

    # 1. Binance Data Vision
    try:
        h1 = "data-api." + "binance.vision"
        r = requests.get(f"https://{h1}/api/v3/klines?symbol={sym}USDT&interval={interval}&limit={limit}", headers=hdrs, timeout=4)
        if r.status_code == 200 and isinstance(r.json(), list) and len(r.json()) >= 40:
            df = pd.DataFrame(r.json(), columns=["Open_time", "Open", "High", "Low", "Close", "Volume", "Ct", "Qv", "Tr", "Tb", "Tq", "Ig"])
            df["Date"] = pd.to_datetime(df["Open_time"], unit="ms", utc=True)
            df.set_index("Date", inplace=True)
            for col in ["Open", "High", "Low", "Close", "Volume"]:
                df[col] = df[col].astype(float)
            return df[["Open", "High", "Low", "Close", "Volume"]], "Binance"
    except Exception:
        pass

    # 2. KuCoin Public API
    kc_map = {"5m": "5min", "15m": "15min", "1h": "1hour", "4h": "4hour", "1d": "1day"}
    try:
        h2 = "api." + "kucoin.com"
        r = requests.get(f"https://{h2}/api/v1/market/candles?type={kc_map.get(interval, '1hour')}&symbol={sym}-USDT", headers=hdrs, timeout=4)
        if r.status_code == 200:
            raw = r.json().get("data", [])
            if isinstance(raw, list) and len(raw) >= 40:
                df = pd.DataFrame(list(reversed(raw[-limit:])), columns=["Open_time", "Open", "Close", "High", "Low", "Volume", "To"])
                df["Date"] = pd.to_datetime(df["Open_time"].astype(np.int64), unit="s", utc=True)
                df.set_index("Date", inplace=True)
                for col in ["Open", "High", "Low", "Close", "Volume"]:
                    df[col] = df[col].astype(float)
                return df[["Open", "High", "Low", "Close", "Volume"]], "KuCoin"
    except Exception:
        pass

    # 3. Kraken Public API
    krk_map = {"5m": 5, "15m": 15, "1h": 60, "4h": 240, "1d": 1440}
    krk_sym = "XBT" if sym == "BTC" else ("XDG" if sym == "DOGE" else sym)
    try:
        h3 = "api." + "kraken.com"
        r = requests.get(f"https://{h3}/0/public/OHLC?pair={krk_sym}USD&interval={krk_map.get(interval, 60)}", headers=hdrs, timeout=4)
        if r.status_code == 200:
            res_obj = r.json().get("result", {})
            keys = [k for k in res_obj.keys() if k != "last"]
            if keys and len(res_obj[keys[0]]) >= 40:
                df = pd.DataFrame(res_obj[keys[0]][-limit:], columns=["Open_time", "Open", "High", "Low", "Close", "Vw", "Volume", "Cn"])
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
    ema9, ema21 = float(_calc_ema(c, 9).iloc[-1]), float(_calc_ema(c, 21).iloc[-1])
    ema50 = float(_calc_ema(c, 50).iloc[-1]) if len(df) >= 50 else ema21
    cur, rsi = float(c.iloc[-1]), float(_calc_rsi(c, 14).iloc[-1])
    vote = (1 if cur > ema21 and ema9 > ema21 else (-1 if cur < ema21 and ema9 < ema21 else 0))
    vote += (1 if cur > ema50 and rsi > 50 else (-1 if cur < ema50 and rsi < 50 else 0))
    return 1 if vote > 0 else (-1 if vote < 0 else 0)

@st.cache_data(ttl=45)
def _get_mtf_votes(base_sym):
    return {tf: _tf_trend_vote(_fetch_live_ohlcv(base_sym, tf, 80)[0]) for tf in ["5m", "15m", "1h", "4h", "1d"]}

@st.cache_data(ttl=25)
def analyze_short_term(sym, mode="INTRADAY"):
    base = sym.strip().upper().split("-")[0].split("/")[0]
    s = f"{base}-USD"
    cfg = {"SCALP": ("5m", 4.2, 2.6, 0.55), "SWING": ("4h", 3.6, 2.0, 0.85)}.get(mode, ("1h", 3.4, 2.0, 0.85))
    interval, tp_mult, sl_mult, min_req_gain = cfg

    df, source_used = _fetch_live_ohlcv(base, interval=interval, limit=220)
    if df.empty or len(df) < 50:
        return {"sym": s, "source": "Eroare", "ok": False}

    c, o = df["Close"], df["Open"]
    ema9, ema21 = float(_calc_ema(c, 9).iloc[-1]), float(_calc_ema(c, 21).iloc[-1])
    rsi = float(_calc_rsi(c, 14).iloc[-1])
    atr = float(_calc_atr(df, 14).iloc[-1])
    adx = float(_calc_adx(df, 14).iloc[-1])
    vwap = float(_calc_vwap(df, 24).iloc[-1])
    macd_s = _calc_ema(c, 12) - _calc_ema(c, 26)
    macd, macd_sig = float(macd_s.iloc[-1]), float(_calc_ema(macd_s, 9).iloc[-1])

    vol_ma = df["Volume"].rolling(20).mean().replace(0, np.nan)
    vol_ratio = float(df["Volume"].iloc[-1] / vol_ma.iloc[-1]) if pd.notna(vol_ma.iloc[-1]) else 1.0
    cur, cur_open, prev_close = float(c.iloc[-1]), float(o.iloc[-1]), float(c.iloc[-2])

    mtf = _get_mtf_votes(base)
    bull_tfs = sum(1 for v in mtf.values() if v > 0)
    bear_tfs = sum(1 for v in mtf.values() if v < 0)
    macro_bias = mtf["1h"] + mtf["4h"] + mtf["1d"]

    long_score, long_reasons = 30, []
    if cur > ema9 and cur > prev_close and cur > cur_open:
        long_score += 14; long_reasons.append("Lumânare verde > EMA9")
    if ema9 > ema21 and macd > macd_sig:
        long_score += 14; long_reasons.append("EMA9>21 & MACD+")
    if 42 <= rsi <= 64:
        long_score += 12; long_reasons.append(f"RSI momentum ({rsi:.1f}%)")
    elif rsi < 32 and cur > cur_open:
        long_score += 10; long_reasons.append(f"Revenire supravândut ({rsi:.1f}%)")
    if cur > vwap:
        long_score += 8; long_reasons.append("Peste VWAP")
    if adx >= 20: long_score += 6
    if vol_ratio >= 1.1 and cur > cur_open: long_score += 6
    if bull_tfs >= 4:
        long_score += 16; long_reasons.insert(0, f"MTF ({bull_tfs}/5 Bullish)")
    elif macro_bias > 0:
        long_score += 8; long_reasons.insert(0, "Trend 1H/4H/1D+")
    elif macro_bias < 0:
        long_score -= 20; long_reasons.insert(0, "⚠️ Contra-trend 1H/4H/1D")

    short_score, short_reasons = 30, []
    if cur < ema9 and cur < prev_close and cur < cur_open:
        short_score += 14; short_reasons.append("Lumânare roșie < EMA9")
    if ema9 < ema21 and macd < macd_sig:
        short_score += 14; short_reasons.append("EMA9<21 & MACD-")
    if 36 <= rsi <= 58:
        short_score += 12; short_reasons.append(f"RSI scădere ({rsi:.1f}%)")
    elif rsi > 68 and cur < cur_open:
        short_score += 10; short_reasons.append(f"Respingere supracumpărat ({rsi:.1f}%)")
    if cur < vwap:
        short_score += 8; short_reasons.append("Sub VWAP")
    if adx >= 20: short_score += 6
    if vol_ratio >= 1.1 and cur < cur_open: short_score += 6
    if bear_tfs >= 4:
        short_score += 16; short_reasons.insert(0, f"MTF ({bear_tfs}/5 Bearish)")
    elif macro_bias < 0:
        short_score += 8; short_reasons.insert(0, "Trend 1H/4H/1D-")
    elif macro_bias > 0:
        short_score -= 20; short_reasons.insert(0, "⚠️ Contra-trend 1H/4H/1D")

    long_score, short_score = max(0, min(100, long_score)), max(0, min(100, short_score))
    if short_score > long_score and short_score >= 55:
        direction, score, reasons = "SHORT", short_score, short_reasons or ["Presiune vânzare"]
    else:
        direction, score, reasons = "LONG", long_score, long_reasons or ["Așteptare confirmare"]

    dec = 4 if cur < 5 else 2
    recent = df.tail(60)
    swing_highs = [float(recent["High"].iloc[i]) for i in range(2, len(recent)-2) if recent["High"].iloc[i] >= max(recent["High"].iloc[i-2:i+3])]
    swing_lows = [float(recent["Low"].iloc[i]) for i in range(2, len(recent)-2) if recent["Low"].iloc[i] <= min(recent["Low"].iloc[i-2:i+3])]
    resistances = sorted([h for h in swing_highs if h > cur * 1.0015])
    supports = sorted([l for l in swing_lows if l < cur * 0.9985], reverse=True)

    if direction == "LONG":
        entry_zone = round(cur if score >= 75 else min(cur, ema9), dec)
        valid_res = [r_v for r_v in resistances if r_v >= entry_zone + atr * 1.5]
        take_profit = round(valid_res[0] - atr * 0.25, dec) if valid_res and valid_res[0] < entry_zone + atr * tp_mult else round(entry_zone + atr * tp_mult, dec)
        valid_sup = [s_v for s_v in supports if (entry_zone - atr * 3.2) <= s_v <= (entry_zone - atr * 1.2)]
        stop_loss = round(valid_sup[0] - atr * 0.5, dec) if valid_sup else round(entry_zone - atr * sl_mult, dec)

        stop_50 = round(entry_zone + (take_profit - entry_zone) * 0.50, dec)
        stop_profit = round(entry_zone + (take_profit - entry_zone) * 0.75, dec)
        pot_gain_pct = ((take_profit - entry_zone) / entry_zone) * 100
        pot_risk_pct = max(((entry_zone - stop_loss) / entry_zone) * 100, 0.1)
        stop_50_pct = ((stop_50 - entry_zone) / entry_zone) * 100
        stop_prof_pct = ((stop_profit - entry_zone) / entry_zone) * 100
        active_sl = "PROFIT" if cur >= stop_profit else ("50" if cur >= stop_50 else "SL")
        rr_ratio = round(pot_gain_pct / pot_risk_pct, 2)
        action = "🟢 INTRĂ LONG ACUM" if (score >= 76 and pot_gain_pct >= min_req_gain and rr_ratio >= 1.35) else ("🟡 LIMIT LONG" if (score >= 64 and rr_ratio >= 1.2) else "⏳ STAI DEOPARTE")
        status = "BUY_LONG" if "INTRĂ" in action else ("WATCH_LONG" if "LIMIT" in action else "WAIT")
    else:
        entry_zone = round(cur if score >= 75 else max(cur, ema9), dec)
        valid_sup_tp = [s_v for s_v in supports if s_v <= entry_zone - atr * 1.5]
        take_profit = round(valid_sup_tp[0] + atr * 0.25, dec) if valid_sup_tp and valid_sup_tp[0] > entry_zone - atr * tp_mult else round(entry_zone - atr * tp_mult, dec)
        valid_res_sl = [r_v for r_v in resistances if (entry_zone + atr * 1.2) <= r_v <= (entry_zone + atr * 3.2)]
        stop_loss = round(valid_res_sl[0] + atr * 0.5, dec) if valid_res_sl else round(entry_zone + atr * sl_mult, dec)

        stop_50 = round(entry_zone - (entry_zone - take_profit) * 0.50, dec)
        stop_profit = round(entry_zone - (entry_zone - take_profit) * 0.75, dec)
        pot_gain_pct = ((entry_zone - take_profit) / entry_zone) * 100
        pot_risk_pct = max(((stop_loss - entry_zone) / entry_zone) * 100, 0.1)
        stop_50_pct = ((entry_zone - stop_50) / entry_zone) * 100
        stop_prof_pct = ((entry_zone - stop_profit) / entry_zone) * 100
        active_sl = "PROFIT" if cur <= stop_profit else ("50" if cur <= stop_50 else "SL")
        rr_ratio = round(pot_gain_pct / pot_risk_pct, 2)
        action = "🔴 INTRĂ SHORT ACUM" if (score >= 76 and pot_gain_pct >= min_req_gain and rr_ratio >= 1.35) else ("🟠 LIMIT SHORT" if (score >= 64 and rr_ratio >= 1.2) else "⏳ STAI DEOPARTE")
        status = "BUY_SHORT" if "INTRĂ" in action else ("WATCH_SHORT" if "LIMIT" in action else "WAIT")

    return {
        "ok": True, "source": source_used, "sym": s, "df": df, "direction": direction,
        "cur": round(cur, dec), "rsi": round(rsi, 1), "score": score, "action": action, "status": status,
        "reasons": reasons, "entry": entry_zone, "tp": take_profit, "sl": stop_loss,
        "stop_50": stop_50, "stop_profit": stop_profit, "active_sl": active_sl,
        "gain_pct": round(pot_gain_pct, 2), "risk_pct": round(pot_risk_pct, 2),
        "stop_50_pct": round(stop_50_pct, 2), "stop_prof_pct": round(stop_prof_pct, 2), "rr": rr_ratio,
    }
def render_quantfury_trading(get_logo_url_fn=None):
    if "trd_coins" not in st.session_state:
        raw_tc = gh_load_json("trading_coins.json", DEFAULT_CRYPTO_TRADING.copy())
        st.session_state.trd_coins = list(dict.fromkeys([x.strip().upper().split("-")[0].split("/")[0] for x in raw_tc if x.strip()]))

    now_str = datetime.now(pytz.timezone("Europe/Madrid")).strftime("%H:%M:%S")
    h1, h2 = st.columns((3, 1))
    h1.caption(f"💎 **Quantfury Trading (USD • Long & Short • 0% Fee • Hibrid ATR + S/R)** | `{now_str}`")
    if h2.button("🔄 Actualizează Prețuri", use_container_width=True, key="qf_refresh_btn"):
        analyze_short_term.clear(); _get_mtf_votes.clear(); _fetch_live_ohlcv.clear(); st.rerun()

    with st.expander("➕ Gestionează lista de active Quantfury", expanded=False):
        t1, t2, t3 = st.columns((2, 1, 1))
        new_c = t1.text_input("Adaugă simbol (ex: SUI, NEAR, PEPE, XRP):", "")
        if t2.button("➕ Adaugă", use_container_width=True) and new_c.strip():
            c_clean = new_c.strip().upper().split("-")[0].split("/")[0]
            if c_clean not in st.session_state.trd_coins and len(st.session_state.trd_coins) < 25:
                st.session_state.trd_coins.append(c_clean); gh_save_json("trading_coins.json", st.session_state.trd_coins); st.rerun()
        rem_c = t3.selectbox("Șterge simbol:", ["---"] + st.session_state.trd_coins)
        if rem_c != "---":
            st.session_state.trd_coins.remove(rem_c); gh_save_json("trading_coins.json", st.session_state.trd_coins); st.rerun()

    m1, m2, m3, m4 = st.columns((1.1, 1.1, 1.1, 1.2))
    if "trd_mode" not in st.session_state:
        st.session_state.trd_mode = "INTRADAY"
    if m1.button("⚡ Scalping (5m)", use_container_width=True): st.session_state.trd_mode = "SCALP"
    if m2.button("🔥 Intraday (1H)", use_container_width=True): st.session_state.trd_mode = "INTRADAY"
    if m3.button("🌊 Swing (4H)", use_container_width=True): st.session_state.trd_mode = "SWING"
    trade_budget = m4.number_input("Mărime Poziție ($):", 10.0, 50000.0, 50.0, 10.0)

    coins = st.session_state.trd_coins or DEFAULT_CRYPTO_TRADING
    results, src_counts, failed_syms = {}, {"Binance": 0, "KuCoin": 0, "Kraken": 0, "Eroare": 0}, []
    for c_sym in coins:
        res = analyze_short_term(c_sym, st.session_state.trd_mode)
        if res and res.get("ok"):
            results[res["sym"]] = res
            src_counts[res.get("source", "Binance")] += 1
        else:
            src_counts["Eroare"] += 1; failed_syms.append(c_sym)

    tot = len(coins)
    msg = (f"📡 **Feed Date ({tot}):** 🟢 Binance: **{src_counts['Binance']/tot*100:.0f}%** | "
           f"🟡 KuCoin: **{src_counts['KuCoin']/tot*100:.0f}%** | 🔵 Kraken: **{src_counts['Kraken']/tot*100:.0f}%** | "
           f"🔴 Eroare: **{src_counts['Eroare']/tot*100:.0f}%**")
    if src_counts["Eroare"] == tot:
        st.error(f"🚨 EROARE CRITICĂ (0% date): {', '.join(failed_syms)}"); return
    elif src_counts["Eroare"] > 0:
        st.warning(f"{msg} — ⚠️ Fără date: **{', '.join(failed_syms)}**")
    else:
        st.success(msg)

    c_sel, c_filt = st.columns((2, 1))
    only_sig = c_filt.checkbox("🎯 Doar oportunități clare (LONG / SHORT)", value=False)
    f_coins = [k for k, v in results.items() if not only_sig or v["status"] in ("BUY_LONG", "BUY_SHORT", "WATCH_LONG", "WATCH_SHORT")] or list(results.keys())
    r = results[c_sel.selectbox("Selectează activul:", f_coins)]

    is_short = r["direction"] == "SHORT"
    dir_col = "#FF5722" if is_short else "#00FF66"
    st.markdown(
        f'<div class="hud" style="border-left:5px solid {dir_col};">'
        f'<div class="t-sm">{r["sym"]} • <b>{"🔴 SHORT" if is_short else "🟢 LONG"}</b> • Scor MTF: <b>{r["score"]}/100</b> • Sursă: <b>{r["source"]}</b></div>'
        f'<div style="font-size:1.15rem;font-weight:700;margin-top:3px;">{r["action"]}</div>'
        f'<div style="font-size:0.82rem;color:#CBD5E1;margin-top:3px;">{" | ".join(r["reasons"])}</div></div>',
        unsafe_allow_html=True,
    )

    k1, k2, k3 = st.columns(3)
    _hud_card(k1, "PREȚ CURENT", f"{r['cur']} $", f"RSI: {r['rsi']}% • R/R: 1:{r['rr']}")
    _hud_card(k2, f"PREȚ INTRARE ({r['direction']})", f"{r['entry']} $", "Ordin Limit / Market", dir_col)
    _hud_card(k3, "🎯 IEȘIRE PROFIT (TP)", f"{r['tp']} $", f"+{r['gain_pct']}% (+{round(trade_budget*r['gain_pct']/100, 2)} $)", "#00F3FF")

    s1, s2, s3 = st.columns(3)
    _hud_card(s1, "🛡️ STOP LOSS", f"{r['sl']} $", f"-{r['risk_pct']}% (-{round(trade_budget*r['risk_pct']/100, 2)} $)", "#FF5722" if r["active_sl"] == "SL" else "#94A3B8")
    _hud_card(s2, "⚖️ STOP 50%", f"{r['stop_50']} $", f"+{r['stop_50_pct']}% (+{round(trade_budget*r['stop_50_pct']/100, 2)} $)", "#F59E0B" if r["active_sl"] == "50" else "#94A3B8")
    _hud_card(s3, "🔒 STOP PROFIT (75%)", f"{r['stop_profit']} $", f"+{r['stop_prof_pct']}% (+{round(trade_budget*r['stop_prof_pct']/100, 2)} $)", "#00FF66" if r["active_sl"] == "PROFIT" else "#94A3B8")

    dfp = r["df"].tail(100)
    fig = go.Figure(data=[go.Candlestick(x=dfp.index, open=dfp["Open"], high=dfp["High"], low=dfp["Low"], close=dfp["Close"], increasing_line_color="#00FF66", decreasing_line_color="#FF5722")])
    fig.add_hline(y=r["tp"], line_color="#00F3FF", line_width=2, annotation_text=f"🎯 TP: {r['tp']} $", annotation_position="top left")
    fig.add_hline(y=r["stop_profit"], line_color="#00FF66", line_dash="dot", line_width=1.8, annotation_text=f"🔒 STOP PROFIT: {r['stop_profit']} $", annotation_position="top left")
    fig.add_hline(y=r["stop_50"], line_color="#F59E0B", line_dash="dot", line_width=1.8, annotation_text=f"⚖️ STOP 50%: {r['stop_50']} $", annotation_position="top left")
    fig.add_hline(y=r["entry"], line_color=dir_col, line_dash="dash", line_width=1.8, annotation_text=f"⚡ INTRARE: {r['entry']} $", annotation_position="bottom left")
    fig.add_hline(y=r["sl"], line_color="#FF5722", line_width=2, annotation_text=f"🛡️ STOP LOSS: {r['sl']} $", annotation_position="bottom left")
    fig.update_layout(paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14", font_color="#E2E8F0", height=420, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=20, b=10), showlegend=False)
    st.plotly_chart(fig, use_container_width=True)

    st.caption("📡 RADAR OPORTUNITĂȚI QUANTFURY (CELULA COLORATĂ INDICĂ UNDE SĂ FIE PUS STOP LOSS-UL ACUM)")
    sorted_res = sorted(results.values(), key=lambda x: x["score"], reverse=True)
    tbl_rows = [{
        "Activ": d["sym"],
        "Sursă": {"Binance": "🟢 Binance", "KuCoin": "🟡 KuCoin", "Kraken": "🔵 Kraken"}.get(d["source"], d["source"]),
        "Direcție": "🔴 SHORT" if d["direction"] == "SHORT" else "🟢 LONG",
        "Scor MTF": f"{d['score']}/100",
        "Preț Acum": f"{d['cur']} $",
        "Intrare": f"{d['entry']} $",
        "Ieșire (TP)": f"{d['tp']} $ (+{d['gain_pct']}%)",
        "Stop Loss": f"{d['sl']} $ (-{d['risk_pct']}%)",
        "Stop 50%": f"{d['stop_50']} $ (+{d['stop_50_pct']}%)",
        "Stop Profit": f"{d['stop_profit']} $ (+{d['stop_prof_pct']}%)",
        "Decizie": d["action"],
    } for d in sorted_res]

    df_tbl = pd.DataFrame(tbl_rows)
    active_map = {d["sym"]: d["active_sl"] for d in sorted_res}

    def _style_sl_cells(row):
        styles = [""] * len(row)
        act = active_map.get(row["Activ"], "SL")
        base_dim = "color: #94A3B8;"
        styles[row.index.get_loc("Stop Loss")] = "color: #FF5722; font-weight: 800; background-color: rgba(255, 87, 34, 0.16);" if act == "SL" else base_dim
        styles[row.index.get_loc("Stop 50%")] = "color: #F59E0B; font-weight: 800; background-color: rgba(245, 158, 11, 0.18);" if act == "50" else base_dim
        styles[row.index.get_loc("Stop Profit")] = "color: #00FF66; font-weight: 800; background-color: rgba(0, 255, 102, 0.16);" if act == "PROFIT" else base_dim
        return styles

    st.dataframe(df_tbl.style.apply(_style_sl_cells, axis=1), use_container_width=True, hide_index=True)
