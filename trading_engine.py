import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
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

def _calc_atr(df, period=14):
    high_low = df["High"] - df["Low"]
    high_close = (df["High"] - df["Close"].shift()).abs()
    low_close = (df["Low"] - df["Close"].shift()).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return tr.ewm(alpha=1/period, min_periods=period, adjust=False).mean()

@st.cache_data(ttl=300)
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
        if df.empty or len(df) < 40:
            return None

        if mode == "SWING":
            df = df.resample("4h").agg({
                "Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"
            }).dropna()

        c = df["Close"]
        df["EMA9"] = _calc_ema(c, 9)
        df["EMA21"] = _calc_ema(c, 21)
        df["RSI"] = _calc_rsi(c, 14)
        df["ATR"] = _calc_atr(df, 14)

        df["BB_MID"] = c.rolling(20).mean()
        bb_std = c.rolling(20).std()
        df["BB_UP"] = df["BB_MID"] + 2 * bb_std
        df["BB_LOW"] = df["BB_MID"] - 2 * bb_std

        ema12 = _calc_ema(c, 12)
        ema26 = _calc_ema(c, 26)
        df["MACD"] = ema12 - ema26
        df["MACD_SIG"] = _calc_ema(df["MACD"], 9)

        cur = float(c.iloc[-1])
        ema9 = float(df["EMA9"].iloc[-1])
        ema21 = float(df["EMA21"].iloc[-1])
        rsi = float(df["RSI"].iloc[-1])
        atr = float(df["ATR"].iloc[-1])
        bb_low = float(df["BB_LOW"].iloc[-1])
        bb_up = float(df["BB_UP"].iloc[-1])
        macd = float(df["MACD"].iloc[-1])
        macd_sig = float(df["MACD_SIG"].iloc[-1])

        # Calcul scor separat pentru LONG (Cumparare) si SHORT (Vanzare)
        long_score = 45
        long_reasons = []
        if cur <= bb_low * 1.006:
            long_score += 20
            long_reasons.append("Preț pe Banda Bollinger Inferioară (Suport)")
        if rsi < 35:
            long_score += 20
            long_reasons.append(f"RSI supravândut ({rsi:.1f}%)")
        if ema9 > ema21 and macd > macd_sig:
            long_score += 15
            long_reasons.append("Trend ascendent (EMA 9 > EMA 21 & MACD+)")
        elif ema9 < ema21 and rsi >= 40:
            long_score -= 10

        short_score = 45
        short_reasons = []
        if cur >= bb_up * 0.994:
            short_score += 20
            short_reasons.append("Preț pe Banda Bollinger Superioară (Rezistență)")
        if rsi > 65:
            short_score += 20
            short_reasons.append(f"RSI supraîncălzit ({rsi:.1f}%)")
        if ema9 < ema21 and macd < macd_sig:
            short_score += 15
            short_reasons.append("Trend descendent (EMA 9 < EMA 21 & MACD-)")
        elif ema9 > ema21 and rsi <= 65:
            short_score -= 10

        long_score = max(0, min(100, long_score))
        short_score = max(0, min(100, short_score))

        # Alegem directia cu avantaj statistic mai mare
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

            if score >= 70 and pot_gain_pct >= min_req_gain:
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

            if score >= 70 and pot_gain_pct >= min_req_gain:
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

    b_col1, b_col2 = st.columns((1.6, 1.4))
    broker = b_col1.radio(
        "Platformă / Mod Operare:",
        ["💎 Quantfury (USD • Long & Short • 0% Fee)", "🪙 Kraken Pro (EUR • Doar Long • 0.50% Fee)"],
        horizontal=True,
    )
    is_qf = "Quantfury" in broker
    quote_ccy = "USD" if is_qf else "EUR"
    ccy_sym = "$" if is_qf else "€"
    fee_pct = 0.0 if is_qf else 0.005

    st.markdown(
        f'<div class="hud"><div class="t-sm">⚡ SHORT-TERM TRADING ({quote_ccy} • {"LONG & SHORT" if is_qf else "DOAR LONG SPOT"})</div>'
        f'<div style="font-size:0.85rem;color:#94A3B8;margin-top:4px;">Strategie: <b>Bollinger Bands (20,2) + RSI (14) + EMA 9/21 + ATR Risk Management</b> • Comision aplicat: <b>{"0.00% (Quantfury)" if is_qf else "~0.50% dus-întors (Kraken Pro)"}</b></div></div>',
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
        f'<div class="t-sm">{r["sym"]} • Direcție Recomandată: <b>{dir_badge}</b> • Scor: <b>{r["score"]}/100</b></div>'
        f'<div style="font-size:1.15rem;font-weight:700;margin-top:3px;">{r["action"]}</div>'
        f'<div style="font-size:0.82rem;color:#CBD5E1;margin-top:3px;">Motiv: {" | ".join(r["reasons"])}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        f'<div class="hud"><div class="t-sm">PREȚ ACTUAL & RSI</div>'
        f'<div class="v-lg">{r["cur"]} {ccy_sym}</div>'
        f'<div class="t-sm">RSI(14): <b>{r["rsi"]}%</b> • R/R: <b>1:{r["rr"]}</b></div></div>',
        unsafe_allow_html=True,
    )
    k2.markdown(
        f'<div class="hud"><div class="t-sm">{"🔴" if is_short else "🟢"} ZONĂ INTRARE ({r["direction"]} LIMIT)</div>'
        f'<div class="v-lg" style="color:{"#FF5722" if is_short else "#00FF66"}">{r["entry"]} {ccy_sym}</div>'
        f'<div class="t-sm">BB {"Sup" if is_short else "Inf"}: {r["bb_up"] if is_short else r["bb_low"]} {ccy_sym}</div></div>',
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
    fig.add_trace(go.Scatter(x=dfp.index, y=dfp["EMA9"], name="EMA 9", line=dict(color="#F59E0B", width=1.4)), row=1, col=1)
    fig.add_trace(go.Scatter(x=dfp.index, y=dfp["EMA21"], name="EMA 21", line=dict(color="#38BDF8", width=1.4)), row=1, col=1)
    fig.add_trace(go.Scatter(x=dfp.index, y=dfp["BB_UP"], name="BB Sup", line=dict(color="rgba(148,163,184,0.4)", dash="dot")), row=1, col=1)
    fig.add_trace(go.Scatter(x=dfp.index, y=dfp["BB_LOW"], name="BB Inf", line=dict(color="rgba(148,163,184,0.4)", dash="dot")), row=1, col=1)

    fig.add_hline(y=r["tp"], line_color="#00F3FF", line_width=1.6, annotation_text=f"TAKE PROFIT: {r['tp']} {ccy_sym}", row=1, col=1)
    fig.add_hline(y=r["entry"], line_color="#FF5722" if is_short else "#00FF66", line_dash="dash", line_width=1.4, annotation_text=f"INTRARE {r['direction']}: {r['entry']} {ccy_sym}", row=1, col=1)
    fig.add_hline(y=r["sl"], line_color="#F59E0B", line_width=1.6, annotation_text=f"STOP LOSS: {r['sl']} {ccy_sym}", row=1, col=1)

    fig.add_trace(go.Scatter(x=dfp.index, y=dfp["RSI"], name="RSI", line=dict(color="#A855F7", width=1.5)), row=2, col=1)
    fig.add_hline(y=70, line_dash="dash", line_color="#FF5722", row=2, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color="#00FF66", row=2, col=1)

    fig.update_layout(
        paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14", font_color="#E2E8F0",
        height=460, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=25, b=10), showlegend=False
    )
    st.plotly_chart(fig, use_container_width=True)

    st.markdown(f'<div class="t-sm">📡 RADAR SEMNALE RAPIDE ({quote_ccy} • LONG & SHORT)</div>', unsafe_allow_html=True)
    tbl_rows = []
    for k_sym, d in results.items():
        tbl_rows.append({
            "Logo": get_logo_url_fn(k_sym),
            "Monedă": k_sym,
            "Direcție": "🔴 SHORT" if d["direction"] == "SHORT" else "🟢 LONG",
            "Preț Acum": f"{d['cur']} {ccy_sym}",
            "Scor": f"{d['score']}/100",
            "RSI": f"{d['rsi']}%",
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
