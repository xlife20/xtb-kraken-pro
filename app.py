import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import zipfile, io, os
from datetime import datetime
import pytz
import yfinance as yf

st.set_page_config(page_title="NEXUS // XTB & Fibonacci AI", page_icon="⚡", layout="wide", initial_sidebar_state="collapsed")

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
.hud-title {{ font-size: 0.72rem; color: #94A3B8; letter-spacing: 1px; text-transform: uppercase; margin-bottom: 5px; font-weight: 600; }}
.hud-val {{ font-family: 'JetBrains Mono', monospace; font-size: 1.45rem; font-weight: 700; color: #FFFFFF; }}
.hud-sub {{ font-size: 0.78rem; color: #64748B; margin-top: 3px; }}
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
    for name, sym in {"S&P 500": "^GSPC", "NASDAQ": "^IXIC", "VIX": "^VIX", "EURUSD": "EURUSD=X"}.items():
        try:
            h = yf.Ticker(sym).history(period="2d")
            c, p = float(h["Close"].iloc[-1]), float(h["Close"].iloc[-2])
            res[name] = (c, ((c - p) / p) * 100)
        except: res[name] = (0.0, 0.0)
    return res

@st.cache_data(ttl=1800)
def calc_fib_data(xtb_sym, period="2y", buffer_pct=0.005):
    yf_sym = xtb_to_yf(xtb_sym)
    try:
        df = yf.Ticker(yf_sym).history(period=period, interval="1wk")
        if df.empty or len(df) < 10: return None
        
        p_min = float(df["Low"].min())
        p_max = float(df["High"].max())
        p_cur = float(df["Close"].iloc[-1])
        diff = p_max - p_min
        if diff <= 0: return None

        # Niveluri Fibonacci clasice (de jos in sus)
        f236 = p_max - diff * 0.236
        f382 = p_max - diff * 0.382
        f500 = p_max - diff * 0.500
        f618 = p_max - diff * 0.618

        # RSI 14 pe saptamanal
        delta = df["Close"].diff()
        rs = delta.clip(lower=0).rolling(14).mean() / (-delta.clip(upper=0)).rolling(14).mean()
        rsi = float((100 - (100 / (1 + rs))).iloc[-1]) if len(df) >= 15 else 50.0

        # SMA 50 pe saptamanal
        sma50 = float(df["Close"].rolling(50).mean().iloc[-1]) if len(df) >= 50 else p_cur

        # Ordine sugerate cu buffer de 0.5%
        buy_stop = round(f382 * (1 + buffer_pct), 2)
        buy_lim1 = round(f500 * (1 + buffer_pct), 2)
        buy_lim2 = round(f618 * (1 + buffer_pct), 2)

        if p_cur <= buy_lim2:
            status = "🟢 ZONA BUY LIMIT 2 (61.8%)"
        elif p_cur <= buy_lim1:
            status = "🟡 ZONA BUY LIMIT 1 (50.0%)"
        elif p_cur >= buy_stop:
            status = "🚀 PESTE BUY STOP (TREND SUS)"
        else:
            status = "⏳ AȘTEAPTĂ LIMIT / STOP"

        return {
            "xtb_sym": xtb_sym, "yf_sym": yf_sym, "df": df,
            "cur": round(p_cur, 2), "min": round(p_min, 2), "max": round(p_max, 2),
            "f236": round(f236, 2), "f382": round(f382, 2), "f500": round(f500, 2), "f618": round(f618, 2),
            "buy_stop": buy_stop, "buy_lim1": buy_lim1, "buy_lim2": buy_lim2,
            "rsi": round(rsi, 1), "sma50": round(sma50, 2), "status": status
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
            with zipfile.ZipFile(f, "r") as z: items.extend([(n.lower(), z.read(n)) for n in z.namelist() if not n.startswith("__MACOSX") and not n.endswith("/")])
        else: items.append((f.name.lower(), f.getvalue()))
    for name, raw in items:
        if name.endswith((".xlsx", ".xls")):
            xls = pd.ExcelFile(io.BytesIO(raw))
            lines = [",".join(["" if pd.isna(v) else str(v).strip() for v in r]) for s in xls.sheet_names for _, r in pd.read_excel(xls, s, header=None).iterrows()]
            o, c = parse_xtb(lines); xo.append(o); xc.append(c)
        elif name.endswith(".csv"):
            txt = raw.decode("utf-8-sig", errors="replace")
            if "Open Positions" in txt or "Account number" in txt[:1000]:
                o, c = parse_xtb(txt.splitlines()); xo.append(o); xc.append(c)
            elif "txid" in txt[:500]: kp.append(parse_kraken(txt))
    for name, df_i in [("xo", xo), ("xc", xc), ("kp", kp)]:
        (pd.concat(df_i, ignore_index=True) if df_i else pd.DataFrame()).to_pickle(f"{DATA_DIR}/{name}.pkl")

def load_saved():
    if os.path.exists(f"{DATA_DIR}/xo.pkl"):
        return tuple(pd.read_pickle(f"{DATA_DIR}/{n}.pkl") if os.path.exists(f"{DATA_DIR}/{n}.pkl") else pd.DataFrame() for n in ["xo", "xc", "kp"])
    return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

df_xo, df_xc, df_kp = load_saved()
pulse = get_market_pulse()

# HEADER SUS
now_es = datetime.now(pytz.timezone("Europe/Madrid")).strftime("%H:%M")
now_us = datetime.now(pytz.timezone("America/New_York")).strftime("%H:%M")

h1, h2, h3, h4 = st.columns((1.8, 1, 1, 1))
with h1:
    sp_v, sp_c = pulse["S&P 500"]; nq_v, nq_c = pulse["NASDAQ"]; eu_v, _ = pulse["EURUSD"]
    st.markdown(f'<div class="hud-box hud-cyan"><div style="display:flex; justify-content:space-between; font-size:0.78rem;"><span><b>S&P 500:</b> {sp_v:,.1f} <span style="color:{"#00FF66" if sp_c>=0 else "#FF5722"}">({sp_c:+.2f}%)</span></span><span><b>NASDAQ:</b> {nq_v:,.1f} <span style="color:{"#00FF66" if nq_c>=0 else "#FF5722"}">({nq_c:+.2f}%)</span></span><span><b>EUR/USD:</b> {eu_v:.4f}</span></div><div style="font-size:0.74rem; color:#94A3B8; margin-top:6px;">🕒 <b>{now_es} ES</b> | <b>{now_us} US</b> &nbsp;•&nbsp; <span style="color:#00FF66">● FIBONACCI ENGINE ACTIVE</span></div></div>', unsafe_allow_html=True)

v_xtb = df_xo["Valoare_EUR"].sum() if not df_xo.empty else 0.0
p_xtb = df_xo["Profit_EUR"].sum() if not df_xo.empty else 0.0
h2.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">PORTOFOLIU XTB</div><div class="hud-val" style="color:{th["c1"]}">{v_xtb:,.2f} €</div><div class="hud-sub">{len(df_xo)} poziții active</div></div>', unsafe_allow_html=True)
h3.markdown(f'<div class="hud-box hud-green"><div class="hud-title">PROFIT LATENT XTB</div><div class="hud-val" style="color:{"#00FF66" if p_xtb>=0 else "#FF5722"}">{p_xtb:+,.2f} €</div><div class="hud-sub">Poziții deschise</div></div>', unsafe_allow_html=True)
h4.markdown(f'<div class="hud-box hud-orange"><div class="hud-title">STRATEGIE ORDINE</div><div class="hud-val" style="color:{th["c2"]}">FIB 1W</div><div class="hud-sub">Limit 50%/61.8% • Stop 38.2%</div></div>', unsafe_allow_html=True)

st.write("")
b1, b2, b3, b4 = st.columns((1.3, 1.3, 1.3, 0.25))
if b1.button("📐 Scanner Fibonacci & Ordine XTB", use_container_width=True): st.session_state.tab = "FIB"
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

# TAB 1: SCANNER FIBONACCI & CALCULATOR ORDINE
if st.session_state.tab == "FIB":
    default_list = ["ABEA.DE", "CAT.US", "UNH.US", "O.US", "NVO.US", "OXY.US"]
    if not df_xo.empty:
        xtb_syms = df_xo["Simbol"].dropna().unique().tolist()
        for s in xtb_syms:
            if s not in default_list:
                default_list.insert(0, s)

    c_sel, c_per, c_bud = st.columns((2, 1, 1))
    with c_sel:
        selected_ticker = st.selectbox("🔍 Alege simbolul din XTB (sau scrie mai jos unul nou):", default_list)
        custom_ticker = st.text_input("Sau introdu manual orice ticker XTB (ex: NVDA.US, RHM.DE, BTC-EUR):", value="")
        active_ticker = custom_ticker.strip().upper() if custom_ticker.strip() else selected_ticker
    with c_per:
        per_sel = st.selectbox("Interval istoric Fibonacci:", ["2y", "1y", "3y", "5y"], index=0)
    with c_bud:
        buget_eur = st.number_input("💰 Buget de investit (€):", min_value=10.0, max_value=100000.0, value=100.0, step=10.0)

    fib = calc_fib_data(active_ticker, period=per_sel)

    if fib:
        o1, o2, o3, o4 = st.columns(4)
        o1.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">PREȚ CURENT ({fib["xtb_sym"]})</div><div class="hud-val">{fib["cur"]:.2f}</div><div class="hud-sub">RSI (14): <b>{fib["rsi"]}</b> • {fib["status"]}</div></div>', unsafe_allow_html=True)
        o2.markdown(f'<div class="hud-box hud-orange"><div class="hud-title">🚀 BUY STOP (Peste Fib 38.2%)</div><div class="hud-val" style="color:{th["c2"]}">{fib["buy_stop"]:.2f}</div><div class="hud-sub">Confirmare trend • ~{buget_eur/fib["buy_stop"]:.3f} acțiuni</div></div>', unsafe_allow_html=True)
        o3.markdown(f'<div class="hud-box hud-green"><div class="hud-title">🟢 BUY LIMIT 1 (Suport Fib 50%)</div><div class="hud-val" style="color:{th["c3"]}">{fib["buy_lim1"]:.2f}</div><div class="hud-sub">Prima intrare • ~{(buget_eur*0.5)/fib["buy_lim1"]:.3f} acțiuni ({buget_eur*0.5:.0f}€)</div></div>', unsafe_allow_html=True)
        o4.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">💎 BUY LIMIT 2 (Suport Fib 61.8%)</div><div class="hud-val" style="color:{th["c1"]}">{fib["buy_lim2"]:.2f}</div><div class="hud-sub">Suport major • ~{(buget_eur*0.5)/fib["buy_lim2"]:.3f} acțiuni ({buget_eur*0.5:.0f}€)</div></div>', unsafe_allow_html=True)

        st.write("")
        df_p = fib["df"]
        fig = go.Figure()
        fig.add_trace(go.Candlestick(x=df_p.index, open=df_p["Open"], high=df_p["High"], low=df_p["Low"], close=df_p["Close"], name=fib["xtb_sym"], increasing_line_color="#00FF66", decreasing_line_color="#FF5722"))

        fib_lines = [
            (fib["max"], f"0.0% Maxim ({fib['max']})", "#EF4444", "solid"),
            (fib["f236"], f"23.6% Take Profit ({fib['f236']})", "#F59E0B", "dash"),
            (fib["f382"], f"38.2% Zona Buy Stop ({fib['f382']})", "#38BDF8", "dash"),
            (fib["f500"], f"50.0% Zona Buy Limit 1 ({fib['f500']})", "#10B981", "solid"),
            (fib["f618"], f"61.8% Zona Buy Limit 2 ({fib['f618']})", "#00F3FF", "solid"),
            (fib["min"], f"100% Minim ({fib['min']})", "#64748B", "dot"),
        ]
        for y_val, label, col, dash_st in fib_lines:
            fig.add_hline(y=y_val, line_dash=dash_st, line_color=col, line_width=1.4, annotation_text=label, annotation_position="top left", annotation_font_color=col)

        fig.update_layout(
            title=f"Analiză Săptămânală (1W) + Retragere Fibonacci: {fib['xtb_sym']}",
            paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14", font_color="#E2E8F0",
            height=460, xaxis_rangeslider_visible=False, margin=dict(l=15, r=15, t=45, b=15),
            yaxis=dict(gridcolor="#1E293B"), xaxis=dict(gridcolor="#1E293B")
        )
        st.plotly_chart(fig, use_container_width=True)

        st.markdown('<div class="hud-title">📋 TABEL AUTOMAT ORDINE FIBONACCI PENTRU TOATĂ LISTA TA XTB</div>', unsafe_allow_html=True)
        scan_rows = []
        for tk in default_list[:12]:
            d = calc_fib_data(tk, period=per_sel)
            if d:
                scan_rows.append({
                    "Simbol XTB": d["xtb_sym"],
                    "Preț Curent": d["cur"],
                    "🚀 Buy Stop (38.2%)": d["buy_stop"],
                    "🟢 Buy Limit 1 (50%)": d["buy_lim1"],
                    "💎 Buy Limit 2 (61.8%)": d["buy_lim2"],
                    "🎯 Țintă (23.6%)": d["f236"],
                    "RSI (14)": d["rsi"],
                    "Semnal Actual": d["status"]
                })
        if scan_rows:
            st.dataframe(pd.DataFrame(scan_rows), use_container_width=True, hide_index=True)
    else:
        st.warning(f"Nu s-au putut descărca datele pentru **{active_ticker}**. Verifică simbolul (ex: ABEA.DE, CAT.US, NVDA.US).")

# TAB 2: PORTOFOLIU
elif st.session_state.tab == "PORT":
    df_all = pd.concat([df_xo, df_kp], ignore_index=True)
    if not df_all.empty:
        st.dataframe(df_all, use_container_width=True, hide_index=True)
    else:
        st.info("Nu există încă rapoarte încărcate. Mergi la tab-ul 'Import Rapoarte' pentru a încărca arhiva XTB/Kraken.")

# TAB 3: IMPORT RAPOARTE
elif st.session_state.tab == "IMP":
    st.markdown('<div class="hud-box hud-orange"><div class="hud-title">⚡ IMPORT RAPOARTE XTB & KRAKEN (.ZIP / .XLSX / .CSV)</div></div>', unsafe_allow_html=True)
    files = st.file_uploader("Încarcă rapoartele tale pentru a popula automat lista Fibonacci", type=["zip", "csv", "xlsx"], accept_multiple_files=True)
    if files:
        save_and_load(files)
        st.success("✅ Date salvate! Revino la 'Scanner Fibonacci & Ordine XTB'.")
    if os.path.exists(f"{DATA_DIR}/xo.pkl") and st.button("🗑️ Șterge datele salvate"):
        for fn in os.listdir(DATA_DIR): os.remove(os.path.join(DATA_DIR, fn))
        st.rerun()
