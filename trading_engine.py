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

@st.cache_data(ttl=60)
def analyze_short_term(sym, mode="INTRADAY", quote_ccy="USD", fee_pct=0.0, allow_short=True):
    try:
        base = sym.strip().upper().split("-")[0].split("/")[0]
        s = f"{base}-{quote_ccy}"

        if mode == "SCALP":
            period, interval, tp_mult, sl_mult = "14d", "15m", 2.4, 1.2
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

        long_score = 40
        long_reasons = []

        if cur <= bb_low * 1.006:
            long_score += 18
            long_reasons.append("Suport Banda Bollinger Inf.")
        if rsi < 35:
            long_score += 16
            long_reasons.append(f"RSI scăzut ({rsi:.1f}%)")
        if stoch_rsi < 20:
            long_score += 10
            long_reasons.append(f"StochRSI supravândut ({stoch_rsi:.0f})")
        if ema9 > ema21 and macd > macd_sig:
            long_score += 12
            long_reasons.append("Momentum EMA9>21 & MACD+")
        if cur > vwap:
            long_score += 8
            long_reasons.append("Preț peste VWAP (Cumpărători activi)")
        if cur > ema200:
            long_score += 6
            long_reasons.append("Trend major bullish (>EMA200)")
        elif cur < ema200 and adx > 28 and rsi >= 30:
            long_score -= 12

        if vol_ratio >= 1.15 and cur > float(df["Open"].iloc[-1]):
            long_score += 6
            long_reasons.append(f"Volum ridicat ({vol_ratio:.1f}x)")

        short_score = 40
        short_reasons = []

        if cur >= bb_up * 0.994:
            short_score += 18
            short_reasons.append("Rezistență Banda Bollinger Sup.")
        if rsi > 65:
            short_score += 16
            short_reasons.append(f"RSI supraîncălzit ({rsi:.1f}%)")
        if stoch_rsi > 80:
            short_score += 10
            short_reasons.append(f"StochRSI supracumpărat ({stoch_rsi:.0f})")
        if ema9 < ema21 and macd < macd_sig:
            short_score += 12
            short_reasons.append("Momentum EMA9<21 & MACD-")
        if cur < vwap:
            short_score += 8
            short_reasons.append("Preț sub VWAP (Presiune vânzare)")
        if cur < ema200:
            short_score += 6
            short_reasons.append("Trend major bearish (<EMA200)")
        elif cur > ema200 and adx > 28 and rsi <= 72:
            short_score -= 12

        if vol_ratio >= 1.15 and cur < float(df["Open"].iloc[-1]):
            short_score += 6
            short_reasons.append(f"Volum vânzare ({vol_ratio:.1f}x)")

        long_score = max(0, min(100, long_score))
        short_score = max(0, min(100, short_score))

        if allow_short and short_score > long_score and short_score >= 55:
            direction = "SHORT"
            score = short_score
            reasons = short_reasons if short_reasons else ["Zonă de rezistență pe termen scurt"]
        else:
            direction = "LONG"
            score = long_score
            reasons = long_reasons if long_reasons else ["Consolidare / Așteptare suport"]

        dec = 4 if cur < 5 else 2
        min_req_gain = 0.8 if fee_pct == 0 else 1.3

        if direction == "LONG":
            entry_zone = round(min(cur, (cur + bb_low) / 2) if score >= 65 else bb_low, dec)
            stop_loss = round(entry_zone - atr * sl_mult, dec)
            take_profit = round(max(entry_zone + atr * tp_mult, bb_up), dec)
            pot_gain_pct = ((take_profit - entry_zone) / entry_zone) * 100
            pot_risk_pct = ((entry_zone - stop_loss) / entry_zone) * 100

            if score >= 72 and pot_gain_pct >= min_req_gain:
                action = "🟢 INTRĂ LONG (COMPRAR)"
                status = "BUY_LONG"
            elif score >= 60:
                action = "🟡 LIMIT LONG (Așteaptă retragere)"
                status = "WATCH_LONG"
            else:
                action = "⏳ AȘTEAPTĂ (Fără avantaj clar)"
                status = "WAIT"
        else:
            entry_zone = round(max(cur, (cur + bb_up) / 2) if score >= 65 else bb_up, dec)
            stop_loss = round(entry_zone + atr * sl_mult, dec)
            take_profit = round(min(entry_zone - atr * tp_mult, bb_low), dec)
            pot_gain_pct = ((entry_zone - take_profit) / entry_zone) * 100
            pot_risk_pct = ((stop_loss - entry_zone) / entry_zone) * 100

            if score >= 72 and pot_gain_pct >= min_req_gain:
                action = "🔴 INTRĂ SHORT (VENDER)"
                status = "BUY_SHORT"
            elif score >= 60:
                action = "🟠 LIMIT SHORT (Așteaptă vârf)"
                status = "WATCH_SHORT"
            else:
                action = "⏳ AȘTEAPTĂ (Fără avantaj clar)"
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
            "bb_low": round(bb_low, dec),
            "bb_up": round(bb_up, dec),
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
def render_trading_tab(df_kp, owned_avg, owned_qty, get_logo_url_fn, format_qty_fn):
    if "trd_coins" not in st.session_state:
        raw_tc = gh_load_json("trading_coins.json", DEFAULT_CRYPTO_TRADING.copy())
        st.session_state.trd_coins = list(dict.fromkeys([
            x.strip().upper().split("-")[0].split("/")[0]
            for x in raw_tc if x.strip()
        ]))

    b_col1, b_col2 = st.columns((2.2, 0.8))
    broker = b_col1.radio(
        "Platformă / Mod Operare:",
        ["💎 Quantfury (USD • Long & Short • 0% Fee)", "🪙 Kraken Pro (EUR • Doar Long • 0.50% Fee)"],
        horizontal=True,
    )
    if b_col2.button("🔄 Actualizează Prețuri Live", use_container_width=True, key="trd_refresh_btn"):
        analyze_short_term.clear()
        st.rerun()

    is_qf = "Quantfury" in broker
    quote_ccy = "USD" if is_qf else "EUR"
    ccy_sym = "$" if is_qf else "€"
    fee_pct = 0.0 if is_qf else 0.005
    now_str = datetime.now(pytz.timezone("Europe/Madrid")).strftime("%H:%M:%S")

    st.markdown(
        f'<div class="hud"><div class="t-sm">⚡ PRO MULTI-INDICATOR TRADING ({quote_ccy} • AUTO-REFRESH: 1 MIN • ACTUALIZAT: {now_str})</div>'
        f'<div style="font-size:0.85rem;color:#94A3B8;margin-top:4px;">Filtre active: <b>Bollinger + RSI + StochRSI + EMA 9/21/200 + VWAP + ADX + Volum</b> • Comision: <b>{"0.00% (Quantfury)" if is_qf else "~0.50% (Kraken Pro)"}</b></div></div>',
        unsafe_allow_html=True,
    )

    with st.expander("➕ Gestionează lista de monede pentru Trading (Se salvează automat pe GitHub)", expanded=False):
        t1, t2, t3 = st.columns((2, 1, 1))
        new_c = t1.text_input("Adaugă simbol monedă (ex: SUI, NEAR, PEPE, XRP):", "")
        if t2.button("➕ Adaugă monedă", use_container_width=True) and new_c.strip():
            c_clean = new_c.strip().upper().split("-")[0].split("/")[0]
            if c_clean not in st.session_state.trd_coins and len(st.session_state.trd_coins) < 25:
                st.session_state.trd_coins.append(c_clean)
                gh_save_json("trading_coins.json", st.session_state.trd_coins)
                st.rerun()
        rem_c = t3.selectbox("Șterge monedă:", ["---"] + st.session_state.trd_coins)
        if rem_c != "---":
            st.session_state.trd_coins.remove(rem_c)
            gh_save_json("trading_coins.json", st.session_state.trd_coins)
            st.rerun()

    m1, m2, m3, m4 = st.columns((1.1, 1.1, 1.1, 1.2))
    if "trd_mode" not in st.session_state:
        st.session_state.trd_mode = "INTRADAY"

    if m1.button("⚡ Scalping Rapid (15m)", use_container_width=True):
        st.session_state.trd_mode = "SCALP"
    if m2.button("🔥 Intraday Recomandat (1H)", use_container_width=True):
        st.session_state.trd_mode = "INTRADAY"
    if m3.button("🌊 Swing Scurt (4H)", use_container_width=True):
        st.session_state.trd_mode = "SWING"

    trade_budget = m4.number_input(f"Mărime Poziție ({ccy_sym}):", 10.0, 50000.0, 50.0 if is_qf else 100.0, 10.0)

    mode_labels = {
        "SCALP": "⚡ SCALPING RAPID (15 minute • Țintă: câteva ore)",
        "INTRADAY": "🔥 INTRADAY STANDARD (1 oră • Țintă: 1–2 zile)",
        "SWING": "🌊 SWING SCURT (4 ore • Țintă: 2–7 zile)",
    }
    st.caption(f"Mod activ: **{mode_labels[st.session_state.trd_mode]}**")

    coins = st.session_state.trd_coins if st.session_state.trd_coins else DEFAULT_CRYPTO_TRADING

    results = {}
    for c_sym in coins:
        res = analyze_short_term(c_sym, st.session_state.trd_mode, quote_ccy, fee_pct, allow_short=is_qf)
        if res:
            results[res["sym"]] = res

    if not results:
        st.error("Nu s-au putut încărca datele live de la Yahoo Finance.")
        return

    c_sel, c_filt = st.columns((2, 1))
    only_signals = c_filt.checkbox("🎯 Arată doar semnale active (LONG / SHORT)", value=False)
    filtered_coins = [
        k for k, v in results.items()
        if not only_signals or v["status"] in ("BUY_LONG", "BUY_SHORT", "WATCH_LONG", "WATCH_SHORT")
    ]
    if not filtered_coins:
        filtered_coins = list(results.keys())

    sel_coin = c_sel.selectbox("Selectează moneda pentru planul de tranzacționare:", filtered_coins)
    r = results[sel_coin]

    fee_val = round(trade_budget * fee_pct, 2)
    net_profit_val = round((trade_budget * (r["gain_pct"] / 100)) - fee_val, 2)
    max_loss_val = round((trade_budget * (r["risk_pct"] / 100)) + fee_val, 2)

    is_short = r["direction"] == "SHORT"
    dir_badge = "🔴 SHORT (VENDER — Pariezi pe scădere)" if is_short else "🟢 LONG (COMPRAR — Pariezi pe creștere)"
    border_col = "#FF5722" if is_short else "#00FF66"

    st.markdown(
        f'<div class="hud" style="border-left:5px solid {border_col};">'
        f'<div class="t-sm">{r["sym"]} • Direcție: <b>{dir_badge}</b> • Scor Confluență: <b>{r["score"]}/100</b> • VWAP: <b>{r["vwap"]} {ccy_sym}</b> • ADX: <b>{r["adx"]}</b></div>'
        f'<div style="font-size:1.15rem;font-weight:700;margin-top:3px;">{r["action"]}</div>'
        f'<div style="font-size:0.82rem;color:#CBD5E1;margin-top:3px;">Indicatori confirmați: {" | ".join(r["reasons"])}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        f'<div class="hud"><div class="t-sm">PREȚ, RSI & STOCH</div>'
        f'<div class="v-lg">{r["cur"]} {ccy_sym}</div>'
        f'<div class="t-sm">RSI: <b>{r["rsi"]}%</b> • Stoch: <b>{r["stoch_rsi"]:.0f}</b> • Vol: <b>{r["vol_ratio"]}x</b></div></div>',
        unsafe_allow_html=True,
    )
    k2.markdown(
        f'<div class="hud"><div class="t-sm">{"🔴" if is_short else "🟢"} ZONĂ INTRARE ({r["direction"]} LIMIT)</div>'
        f'<div class="v-lg" style="color:{"#FF5722" if is_short else "#00FF66"}">{r["entry"]} {ccy_sym}</div>'
        f'<div class="t-sm">R/R: <b>1:{r["rr"]}</b> • VWAP: {r["vwap"]} {ccy_sym}</div></div>',
        unsafe_allow_html=True,
    )
    k3.markdown(
        f'<div class="hud"><div class="t-sm">🎯 IEȘIRE PROFIT (TAKE PROFIT)</div>'
        f'<div class="v-lg" style="color:#00F3FF">{r["tp"]} {ccy_sym}</div>'
        f'<div class="t-sm">+{r["gain_pct"]}% (Net: +{net_profit_val} {ccy_sym})</div></div>',
        unsafe_allow_html=True,
    )
    k4.markdown(
        f'<div class="hud"><div class="t-sm">🛡️ PROTECȚIE (STOP LOSS)</div>'
        f'<div class="v-lg" style="color:#F59E0B">{r["sl"]} {ccy_sym}</div>'
        f'<div class="t-sm">-{r["risk_pct"]}% (Max risc: -{max_loss_val} {ccy_sym})</div></div>',
        unsafe_allow_html=True,
    )

    dfp = r["df"].tail(120)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.75, 0.25])
    fig.add_trace(
        go.Candlestick(
            x=dfp.index, open=dfp["Open"], high=dfp["High"], low=dfp["Low"], close=dfp["Close"],
            name="Preț", increasing_line_color="#00FF66", decreasing_line_color="#FF5722"
        ),
        row=1, col=1,
    )
    fig.add_trace(go.Scatter(x=dfp.index, y=dfp["EMA9"], name="EMA 9", line=dict(color="#F59E0B", width=1.3)), row=1, col=1)
    fig.add_trace(go.Scatter(x=dfp.index, y=dfp["EMA21"], name="EMA 21", line=dict(color="#38BDF8", width=1.3)), row=1, col=1)
    fig.add_trace(go.Scatter(x=dfp.index, y=dfp["VWAP"], name="VWAP", line=dict(color="#C084FC", width=1.6, dash="dashdot")), row=1, col=1)
    fig.add_trace(go.Scatter(x=dfp.index, y=dfp["BB_UP"], name="BB Sup", line=dict(color="rgba(148,163,184,0.35)", dash="dot")), row=1, col=1)
    fig.add_trace(go.Scatter(x=dfp.index, y=dfp["BB_LOW"], name="BB Inf", line=dict(color="rgba(148,163,184,0.35)", dash="dot")), row=1, col=1)

    fig.add_hline(y=r["tp"], line_color="#00F3FF", line_width=1.6, annotation_text=f"TAKE PROFIT: {r['tp']} {ccy_sym}", row=1, col=1)
    fig.add_hline(y=r["entry"], line_color="#FF5722" if is_short else "#00FF66", line_dash="dash", line_width=1.4, annotation_text=f"INTRARE {r['direction']}: {r['entry']} {ccy_sym}", row=1, col=1)
    fig.add_hline(y=r["sl"], line_color="#F59E0B", line_width=1.6, annotation_text=f"STOP LOSS: {r['sl']} {ccy_sym}", row=1, col=1)

    fig.add_trace(go.Scatter(x=dfp.index, y=dfp["RSI"], name="RSI", line=dict(color="#A855F7", width=1.5)), row=2, col=1)
    fig.add_trace(go.Scatter(x=dfp.index, y=dfp["STOCH_RSI"], name="StochRSI", line=dict(color="#38BDF8", width=1.0, dash="dot")), row=2, col=1)
    fig.add_hline(y=70, line_dash="dash", line_color="#FF5722", row=2, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color="#00FF66", row=2, col=1)

    fig.update_layout(
        paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14", font_color="#E2E8F0",
        height=460, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=25, b=10), showlegend=False
    )
    st.plotly_chart(fig, use_container_width=True)

    st.markdown(f'<div class="t-sm">📡 RADAR SEMNALE PRO ({quote_ccy} • SORTAT DUPĂ PROBABILITATE)</div>', unsafe_allow_html=True)
    sorted_res = sorted(results.values(), key=lambda item: item["score"], reverse=True)
    tbl_rows = []
    for d in sorted_res:
        tbl_rows.append({
            "Logo": get_logo_url_fn(d["sym"]),
            "Monedă": d["sym"],
            "Direcție": "🔴 SHORT" if d["direction"] == "SHORT" else "🟢 LONG",
            "Scor": f"{d['score']}/100",
            "Preț Acum": f"{d['cur']} {ccy_sym}",
            "VWAP": f"{d['vwap']} {ccy_sym}",
            "RSI / Stoch": f"{d['rsi']}% / {d['stoch_rsi']:.0f}",
            "Intrare": f"{d['entry']} {ccy_sym}",
            "Take Profit": f"{d['tp']} {ccy_sym} (+{d['gain_pct']}%)",
            "Stop Loss": f"{d['sl']} {ccy_sym} (-{d['risk_pct']}%)",
            "Decizie": d["action"],
        })
    st.dataframe(
        pd.DataFrame(tbl_rows),
        column_config={"Logo": st.column_config.ImageColumn("Logo", width="small", pinned=True)},
        use_container_width=True,
        hide_index=True,
    )
