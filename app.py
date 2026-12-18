import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import numpy as np
import zipfile, io, os
from datetime import datetime
import pytz
import yfinance as yf

st.set_page_config(page_title="NEXUS // Acumulare Termen Lung & Crypto", page_icon="⚡", layout="wide", initial_sidebar_state="collapsed")

DATA_DIR = "saved_portfolio"
os.makedirs(DATA_DIR, exist_ok=True)

THEMES = {
    "⚡ Quantum Cyan & Orange": {"bg": "radial-gradient(circle at 15% 10%, #0D1B38 0%, #060911 55%, #030508 100%)", "c1": "#00F3FF", "c2": "#FF5722", "c3": "#00FF66"},
    "🟠 ProRealTime Dark": {"bg": "#0B0E14", "c1": "#38BDF8", "c2": "#FF5722", "c3": "#00C805"},
    "🟢 Matrix Cyber Green": {"bg": "radial-gradient(circle at 20% 10%, #062114 0%, #030A06 60%, #010402 100%)", "c1": "#00FF66", "c2": "#10B981", "c3": "#34D399"},
    "🟣 Cyberpunk Neon": {"bg": "radial-gradient(circle at 15% 10%, #240B36 0%, #0B0514 60%, #05020A 100%)", "c1": "#FF007F", "c2": "#00F3FF", "c3": "#A855F7"},
}

if "theme_name" not in st.session_state: st.session_state.theme_name = "⚡ Quantum Cyan & Orange"
if "tab" not in st.session_state: st.session_state.tab = "FIB"

th = THEMES[st.session_state.theme_name]

st.markdown(f"""
<style>
.stApp {{ background: {th['bg']}; color: #E2E8F0 !important; font-family: 'Inter', sans-serif; }}
header[data-testid="stHeader"] {{ background: rgba(6, 9, 17, 0.85); }}
.hud-box {{ background: linear-gradient(135deg, rgba(15,23,42,0.92), rgba(8,12,24,0.96)); border: 1px solid {th['c1']}45; border-radius: 10px; padding: 14px 18px; box-shadow: 0 4px 20px rgba(0,0,0,0.4); }}
.hud-orange {{ border-left: 3px solid {th['c2']}; }}
.hud-cyan {{ border-left: 3px solid {th['c1']}; }}
.hud-green {{ border-left: 3px solid {th['c3']}; }}
.hud-purple {{ border-left: 3px solid #A855F7; }}
.hud-title {{ font-size: 0.72rem; color: #94A3B8; letter-spacing: 1px; text-transform: uppercase; margin-bottom: 5px; font-weight: 600; }}
.hud-val {{ font-family: 'JetBrains Mono', monospace; font-size: 1.4rem; font-weight: 700; color: #FFFFFF; }}
.hud-sub {{ font-size: 0.78rem; color: #94A3B8; margin-top: 4px; }}
div.stButton > button, div[data-testid="stPopover"] > button {{ background: linear-gradient(90deg, {th['c1']}20 0%, rgba(15, 23, 42, 0.9) 100%) !important; color: #E2E8F0 !important; font-size: 0.78rem !important; border: 1px solid {th['c1']}55 !important; border-radius: 8px; padding: 0.5rem 0.8rem !important; font-weight: 600; }}
div.stButton > button:hover {{ border-color: {th['c2']} !important; color: #FFFFFF !important; }}
</style>
""", unsafe_allow_html=True)

def xtb_to_yf(sym):
    s = str(sym).strip().upper()
    if s.endswith(".US"): return s[:-3]
    if s.endswith(".UK"): return s[:-3] + ".L"
    return s

@st.cache_data(ttl=600)
def get_market_pulse():
    res = {}
    for name, sym in {"S&P 500": "^GSPC", "NASDAQ": "^IXIC", "BTC-EUR": "BTC-EUR", "EURUSD": "EURUSD=X"}.items():
        try:
            h = yf.Ticker(sym).history(period="2d")
            c, p = float(h["Close"].iloc[-1]), float(h["Close"].iloc[-2])
            res[name] = (c, ((c - p) / p) * 100)
        except: res[name] = (0.0, 0.0)
    return res

@st.cache_data(ttl=1800)
def analyze_accumulation_ai(xtb_sym, period="2y"):
    yf_sym = xtb_to_yf(xtb_sym)
    try:
        df = yf.Ticker(yf_sym).history(period=period, interval="1wk")
        if df.empty or len(df) < 20: return None

        high = df["High"]
        low = df["Low"]
        close = df["Close"]

        p_min = float(low.min())
        p_max = float(high.max())
        p_cur = float(close.iloc[-1])
        diff = p_max - p_min
        if diff <= 0: return None

        # 1. Niveluri Fibonacci
        f236 = p_max - diff * 0.236
        f382 = p_max - diff * 0.382
        f500 = p_max - diff * 0.500
        f618 = p_max - diff * 0.618
        f786 = p_max - diff * 0.786

        # 2. RSI (14)
        delta = close.diff()
        rs = delta.clip(lower=0).rolling(14).mean() / (-delta.clip(upper=0)).rolling(14).mean()
        rsi = float((100 - (100 / (1 + rs))).iloc[-1])

        # 3. Bollinger Bands (20, 2) & SMA 50
        df["SMA20"] = close.rolling(20).mean()
        std20 = close.rolling(20).std()
        df["BB_UPPER"] = df["SMA20"] + 2 * std20
        df["BB_LOWER"] = df["SMA20"] - 2 * std20
        df["SMA50"] = close.rolling(50).mean()

        bb_low = float(df["BB_LOWER"].iloc[-1])
        bb_up = float(df["BB_UPPER"].iloc[-1])
        sma50 = float(df["SMA50"].iloc[-1]) if not np.isnan(df["SMA50"].iloc[-1]) else float(df["SMA20"].iloc[-1])

        # 4. ATR (14) pentru buffer dinamic
        tr = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
        atr = float(tr.rolling(14).mean().iloc[-1])
        buf = 0.2 * atr

        # 5. ADX (14) pentru regimul pietei
        up_move = high.diff()
        down_move = -low.diff()
        plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
        minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
        atr_smooth = tr.rolling(14).mean()
        plus_di = 100 * pd.Series(plus_dm, index=df.index).rolling(14).mean() / atr_smooth
        minus_di = 100 * pd.Series(minus_dm, index=df.index).rolling(14).mean() / atr_smooth
        dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
        adx = float(dx.rolling(14).mean().iloc[-1])
        if np.isnan(adx): adx = 20.0

        # 6. Selectie inteligenta suporturi STRICT SUB pretul curent (pentru Buy Limit 1 si 2)
        candidate_supports = sorted([f236, f382, f500, f618, f786, bb_low, sma50, p_min], reverse=True)
        valid_supports = [lvl for lvl in candidate_supports if lvl < p_cur * 0.99]

        if len(valid_supports) >= 2:
            lim1_raw = valid_supports[0]
            lim2_raw = valid_supports[1]
        elif len(valid_supports) == 1:
            lim1_raw = valid_supports[0]
            lim2_raw = valid_supports[0] - atr
        else:
            lim1_raw = p_cur - 0.5 * atr
            lim2_raw = p_cur - 1.5 * atr

        buy_lim1 = round(min(lim1_raw + buf, p_cur * 0.992), 2)
        buy_lim2 = round(min(lim2_raw + buf, buy_lim1 * 0.96), 2)

        # 7. Selectie inteligenta rezistenta STRICT PESTE pretul curent (pentru Buy Stop)
        candidate_res = sorted([f236, f382, f500, f618, bb_up, sma50, p_max])
        valid_res = [lvl for lvl in candidate_res if lvl > p_cur * 1.01]
        stop_raw = valid_res[0] if valid_res else (p_cur + atr)
        buy_stop = round(max(stop_raw + buf, p_cur * 1.012), 2)

        # 8. Diagnostic acumulare termen lung / crypto
        if adx >= 22:
            if p_cur > sma50:
                regime = f"📈 TREND ASCENDENT (ADX {adx:.0f})"
                best_tool = "Fibonacci Pullback + SMA 50"
            else:
                regime = f"📉 CORECȚIE / REDUCERE (ADX {adx:.0f})"
                best_tool = "Fibonacci 61.8% / 78.6% DCA"
        else:
            regime = f"↔️ CONSOLIDARE / LATERAL (ADX {adx:.0f})"
            best_tool = "Bollinger Bands + RSI (14)"

        if rsi < 38:
            opp_badge = "🔥 ZONĂ EXCELENTĂ DE ACUMULARE (RSI Jos)"
        elif rsi < 52:
            opp_badge = "🟢 ZONĂ BUNĂ DCA (Preț echilibrat)"
        else:
            opp_badge = "⏳ AȘTEAPTĂ RETRAGERE PE BUY LIMIT 1"

        return {
            "xtb_sym": xtb_sym, "yf_sym": yf_sym, "df": df,
            "cur": round(p_cur, 2), "min": round(p_min, 2), "max": round(p_max, 2),
            "f236": round(f236, 2), "f382": round(f382, 2), "f500": round(f500, 2), "f618": round(f618, 2),
            "bb_low": round(bb_low, 2), "bb_up": round(bb_up, 2), "sma50": round(sma50, 2),
            "rsi": round(rsi, 1), "adx": round(adx, 1), "atr": round(atr, 2),
            "regime": regime, "best_tool": best_tool, "opp_badge": opp_badge,
            "buy_lim1": buy_lim1, "buy_lim2": buy_lim2, "buy_stop": buy_stop
        }
    except:
        return None

def parse_xtb(lines):
    op, cash = [], []
    mode = None
    for line in lines:
        sep = ";" if line.count(";") > line.count(",") else ","
        p = [x.strip().strip('"') for x in line.split(sep)]
        if not any(p): continue
        if p[0] in ["Closed Positions", "Cash Operations", "Open Positions"]: mode = p[0]; continue
        if mode == "Open Positions" and p[0] == "Product" and "Instrument" in p[1]: mode = "OPEN"; continue
        if mode == "Cash Operations" and p[0] == "Type" and p[1] == "Instrument": mode = "CASH"; continue
        if mode == "OPEN" and p[0] in ["My Trades", "Investment Plan", "Investment Plans"] and len(p) >= 14 and not p[1].isdigit():
            try: op.append({"Platformă": "XTB", "Instrument": p[1], "Simbol": p[2], "Categorie": p[3] or "STOCK", "Cantitate": float(p[5] or 0), "Valoare_EUR": float(p[6] or 0), "Profit_EUR": float(p[13] or 0)})
            except: pass
        elif mode == "CASH" and len(p) >= 6:
            if p[0] == "Total": mode = None; continue
            try: cash.append({"Tip": p[0], "Suma_EUR": float(p[5] or 0)})
            except: pass
    return pd.DataFrame(op), pd.DataFrame(cash)

def parse_kraken(text):
    df = pd.read_csv(io.StringIO(text)).sort_values("time")
    holdings = {}
    for _, r in df.iterrows():
        t, a, amt, fee = str(r["type"]), str(r["asset"]).strip(), float(r["amount"]), float(r["fee"])
        if t in ["hybridearnwithdrawal", "hybridearndeposit"]: continue
        holdings[a] = holdings.get(a, 0.0) + amt - fee
    active = {k: v for k, v in holdings.items() if v > 1e-6}
    pos = [{"Platformă": "Kraken", "Instrument": f"Kraken {a}", "Simbol": f"{a}-EUR" if a != "EUR" else "EUR", "Categorie": "CRYPTO", "Cantitate": q, "Valoare_EUR": 0.0, "Profit_EUR": 0.0} for a, q in active.items() if a != "EUR"]
    return pd.DataFrame(pos)

def save_and_load(files):
    xo, xc, kp, items = [], [], [], []
    for f in files:
        if f.name.lower().endswith(".zip"):
            with zipfile.ZipFile(f, "r") as z:
                items.extend([(n.lower(), z.read(n)) for n in z.namelist() if not n.startswith("__MACOSX") and not n.endswith("/")])
        else:
            items.append((f.name.lower(), f.getvalue()))
    for name, raw in items:
        if name.endswith((".xlsx", ".xls")):
            xls = pd.ExcelFile(io.BytesIO(raw))
            lines = [",".join(["" if pd.isna(v) else str(v).strip() for v in r]) for s in xls.sheet_names for _, r in pd.read_excel(xls, s, header=None).iterrows()]
            o, c = parse_xtb(lines)
            xo.append(o)
            xc.append(c)
        elif name.endswith(".csv"):
            txt = raw.decode("utf-8-sig", errors="replace")
            if "Open Positions" in txt or "Account number" in txt[:1000]:
                o, c = parse_xtb(txt.splitlines())
                xo.append(o)
                xc.append(c)
            elif "txid" in txt[:500]:
                kp.append(parse_kraken(txt))
    for name, df_i in [("xo", xo), ("xc", xc), ("kp", kp)]:
        (pd.concat(df_i, ignore_index=True) if df_i else pd.DataFrame()).to_pickle(f"{DATA_DIR}/{name}.pkl")

def load_saved():
    if os.path.exists(f"{DATA_DIR}/xo.pkl"):
        return tuple(pd.read_pickle(f"{DATA_DIR}/{n}.pkl") if os.path.exists(f"{DATA_DIR}/{n}.pkl") else pd.DataFrame() for n in ["xo", "xc", "kp"])
    return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

df_xo, df_xc, df_kp = load_saved()
pulse = get_market_pulse()

now_es = datetime.now(pytz.timezone("Europe/Madrid")).strftime("%H:%M")
now_us = datetime.now(pytz.timezone("America/New_York")).strftime("%H:%M")

h1, h2, h3, h4 = st.columns((1.8, 1, 1, 1))
with h1:
    sp_v, sp_c = pulse["S&P 500"]
    btc_v, btc_c = pulse["BTC-EUR"]
    eu_v, _ = pulse["EURUSD"]
    st.markdown(f'<div class="hud-box hud-cyan"><b>S&P 500:</b> {sp_v:,.1f} ({sp_c:+.2f}%) | <b>BTC:</b> €{btc_v:,.0f} ({btc_c:+.2f}%) | <b>EUR/USD:</b> {eu_v:.4f}<div class="hud-sub">🕒 {now_es} ES | {now_us} US • LONG-TERM & CRYPTO DCA</div></div>', unsafe_allow_html=True)

v_xtb = df_xo["Valoare_EUR"].sum() if not df_xo.empty else 0.0
p_xtb = df_xo["Profit_EUR"].sum() if not df_xo.empty else 0.0
h2.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">PORTOFOLIU XTB</div><div class="hud-val" style="color:{th["c1"]}">{v_xtb:,.2f} €</div><div class="hud-sub">{len(df_xo)} poziții active</div></div>', unsafe_allow_html=True)
h3.markdown(f'<div class="hud-box hud-green"><div class="hud-title">PROFIT LATENT XTB</div><div class="hud-val" style="color:{"#00FF66" if p_xtb>=0 else "#FF5722"}">{p_xtb:+,.2f} €</div><div class="hud-sub">Buy & Hold</div></div>', unsafe_allow_html=True)
h4.markdown('<div class="hud-box hud-orange"><div class="hud-title">MOD OPERARE</div><div class="hud-val" style="color:#FF5722">ACUMULARE</div><div class="hud-sub">2 Tranșe Limit + 1 Confirmare</div></div>', unsafe_allow_html=True)

st.write("")
b1, b2, b3, b4 = st.columns((1.3, 1.3, 1.3, 0.25))
if b1.button("💎 Plan Acumulare & Ordine DCA", use_container_width=True): st.session_state.tab = "FIB"
if b2.button("💼 Portofoliu XTB / Kraken", use_container_width=True): st.session_state.tab = "PORT"
if b3.button("📥 Import Rapoarte (.ZIP/.XLSX)", use_container_width=True): st.session_state.tab = "IMP"
with b4:
    with st.popover("⚙️", use_container_width=True):
        new_th = st.selectbox("Temă", list(THEMES.keys()), index=list(THEMES.keys()).index(st.session_state.theme_name))
        if new_th != st.session_state.theme_name:
            st.session_state.theme_name = new_th
            st.rerun()
        if st.button("🔄 Refresh Date Live", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

st.write("")

if st.session_state.tab == "FIB":
    default_list = ["ABEA.DE", "CAT.US", "UNH.US", "O.US", "NVO.US", "OXY.US", "BTC-EUR", "ETH-EUR", "SOL-EUR"]
    if not df_xo.empty:
        for s in df_xo["Simbol"].dropna().unique().tolist():
            if s not in default_list:
                default_list.insert(0, s)
    if not df_kp.empty:
        for s in df_kp["Simbol"].dropna().unique().tolist():
            if s not in default_list:
                default_list.append(s)

    c_sel, c_per, c_bud = st.columns((2, 1, 1))
    with c_sel:
        selected_ticker = st.selectbox("🔍 Alege acțiunea (XTB) sau Crypto (Kraken):", default_list)
        custom_ticker = st.text_input("Sau introdu manual orice simbol (ex: NVDA.US, XRP-EUR, SXR8.DE):", value="")
        active_ticker = custom_ticker.strip().upper() if custom_ticker.strip() else selected_ticker
    with c_per:
        per_sel = st.selectbox("Orizont analiză istorică:", ["2y", "3y", "5y", "1y"], index=0)
    with c_bud:
        buget_eur = st.number_input("💰 Buget de acumulat (€):", min_value=10.0, max_value=100000.0, value=100.0, step=10.0)

    ai = analyze_accumulation_ai(active_ticker, period=per_sel)

    if ai:
        st.markdown(f'<div class="hud-box hud-purple" style="margin-bottom:14px;"><div class="hud-title">💎 EVALUARE ACUMULARE ({ai["xtb_sym"]})</div><b>{ai["opp_badge"]}</b> • Regim: <b>{ai["regime"]}</b> • Indicator: <b>{ai["best_tool"]}</b><div class="hud-sub">RSI (14): {ai["rsi"]} | ADX: {ai["adx"]} | SMA 50: {ai["sma50"]} | BB Jos: {ai["bb_low"]}</div></div>', unsafe_allow_html=True)

        o1, o2, o3, o4 = st.columns(4)
        o1.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">PREȚ CURENT</div><div class="hud-val">{ai["cur"]:.2f}</div><div class="hud-sub">Min {per_sel}: {ai["min"]} • Max: {ai["max"]}</div></div>', unsafe_allow_html=True)
        o2.markdown(f'<div class="hud-box hud-green"><div class="hud-title">🟢 BUY LIMIT 1 (50% Buget)</div><div class="hud-val" style="color:{th["c3"]}">{ai["buy_lim1"]:.2f}</div><div class="hud-sub">{buget_eur*0.5:.0f} € (~{(buget_eur*0.5)/ai["buy_lim1"]:.4f} unit.)</div></div>', unsafe_allow_html=True)
        o3.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">💎 BUY LIMIT 2 (50% Buget)</div><div class="hud-val" style="color:{th["c1"]}">{ai["buy_lim2"]:.2f}</div><div class="hud-sub">{buget_eur*0.5:.0f} € (~{(buget_eur*0.5)/ai["buy_lim2"]:.4f} unit.)</div></div>', unsafe_allow_html=True)
        o4.markdown(f'<div class="hud-box hud-orange"><div class="hud-title">🚀 BUY STOP (Dacă urcă)</div><div class="hud-val" style="color:{th["c2"]}">{ai["buy_stop"]:.2f}</div><div class="hud-sub">{buget_eur:.0f} € (~{buget_eur/ai["buy_stop"]:.4f} unit.)</div></div>', unsafe_allow_html=True)

        st.write("")
        chk1, chk2, chk3 = st.columns(3)
        show_fib = chk1.checkbox("Arată niveluri Fibonacci", value=True)
        show_bb = chk2.checkbox("Arată Benzi Bollinger (BB 20)", value=("Bollinger" in ai["best_tool"]))
        show_sma = chk3.checkbox("Arată Media Mobilă SMA 50", value=True)

        df_p = ai["df"]
        fig = go.Figure()
        fig.add_trace(go.Candlestick(x=df_p.index, open=df_p["Open"], high=df_p["High"], low=df_p["Low"], close=df_p["Close"], name=ai["xtb_sym"], increasing_line_color="#00FF66", decreasing_line_color="#FF5722"))

        if show_sma:
            fig.add_trace(go.Scatter(x=df_p.index, y=df_p["SMA50"], mode="lines", name="SMA 50", line=dict(color="#F59E0B", width=1.6)))
        if show_bb:
            fig.add_trace(go.Scatter(x=df_p.index, y=df_p["BB_UPPER"], mode="lines", name="BB Upper", line=dict(color="#A855F7", width=1, dash="dot")))
            fig.add_trace(go.Scatter(x=df_p.index, y=df_p["BB_LOWER"], mode="lines", name="BB Lower", line=dict(color="#A855F7", width=1, dash="dot"), fill="tonexty", fillcolor="rgba(168,85,247,0.06)"))
        if show_fib:
            for y_val, label, col, dash_st in [
                (ai["f236"], f"Fib 23.6% ({ai['f236']})", "#F59E0B", "dash"),
                (ai["f382"], f"Fib 38.2% ({ai['f382']})", "#38BDF8", "dash"),
                (ai["f500"], f"Fib 50.0% ({ai['f500']})", "#10B981", "dot"),
                (ai["f618"], f"Fib 61.8% ({ai['f618']})", "#00F3FF", "dot"),
            ]:
                fig.add_hline(y=y_val, line_dash=dash_st, line_color=col, line_width=1.1, annotation_text=label, annotation_position="top left", annotation_font_color=col)

        fig.add_hline(y=ai["buy_lim1"], line_dash="solid", line_color="#00FF66", line_width=2, annotation_text=f"🟢 BUY LIMIT 1: {ai['buy_lim1']}", annotation_position="bottom right", annotation_font_color="#00FF66")
        fig.add_hline(y=ai["buy_lim2"], line_dash="solid", line_color="#00F3FF", line_width=2, annotation_text=f"💎 BUY LIMIT 2: {ai['buy_lim2']}", annotation_position="bottom right", annotation_font_color="#00F3FF")
        fig.add_hline(y=ai["buy_stop"], line_dash="solid", line_color="#FF5722", line_width=2, annotation_text=f"🚀 BUY STOP: {ai['buy_stop']}", annotation_position="top right", annotation_font_color="#FF5722")

        fig.update_layout(
            title=f"Harta de Acumulare (1W): {ai['xtb_sym']}",
            paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14", font_color="#E2E8F0",
            height=480, xaxis_rangeslider_visible=False, margin=dict(l=15, r=15, t=45, b=15),
            yaxis=dict(gridcolor="#1E293B"), xaxis=dict(gridcolor="#1E293B")
        )
        st.plotly_chart(fig, use_container_width=True)

        st.markdown('<div class="hud-title">📋 SCANNER ACUMULARE (ACȚIUNI XTB & CRYPTO KRAKEN)</div>', unsafe_allow_html=True)
        scan_rows = []
        for tk in default_list[:16]:
            d = analyze_accumulation_ai(tk, period=per_sel)
            if d:
                scan_rows.append({
                    "Simbol": d["xtb_sym"],
                    "Preț": d["cur"],
                    "🟢 Buy Limit 1": d["buy_lim1"],
                    "💎 Buy Limit 2": d["buy_lim2"],
                    "🚀 Buy Stop": d["buy_stop"],
                    "RSI (14)": d["rsi"],
                    "Status Acumulare": d["opp_badge"]
                })
        if scan_rows:
            st.dataframe(pd.DataFrame(scan_rows), use_container_width=True, hide_index=True)
    else:
        st.warning(f"Nu s-au putut descărca datele pentru **{active_ticker}**.")

elif st.session_state.tab == "PORT":
    df_all = pd.concat([df_xo, df_kp], ignore_index=True)
    if not df_all.empty:
        st.dataframe(df_all, use_container_width=True, hide_index=True)
    else:
        st.info("Încarcă rapoartele din tab-ul 'Import Rapoarte'.")

elif st.session_state.tab == "IMP":
    st.markdown('<div class="hud-box hud-orange"><div class="hud-title">⚡ IMPORT RAPOARTE XTB & KRAKEN (.ZIP / .XLSX / .CSV)</div></div>', unsafe_allow_html=True)
    files = st.file_uploader("Încarcă rapoartele tale", type=["zip", "csv", "xlsx"], accept_multiple_files=True)
    if files:
        save_and_load(files)
        st.success("✅ Date salvate!")
    if os.path.exists(f"{DATA_DIR}/xo.pkl") and st.button("🗑️ Șterge datele salvate"):
        for fn in os.listdir(DATA_DIR):
            os.remove(os.path.join(DATA_DIR, fn))
        st.rerun()
