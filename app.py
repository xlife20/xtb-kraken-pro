import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
import zipfile, io, os
from datetime import datetime, time
import pytz, yfinance as yf

st.set_page_config(page_title="NEXUS // AI Scanner & Live Markets", page_icon="⚡", layout="wide", initial_sidebar_state="collapsed")
DATA_DIR = "saved_portfolio"
os.makedirs(DATA_DIR, exist_ok=True)
if "tab" not in st.session_state: st.session_state.tab = "SCAN"

st.markdown("""<style>
.stApp { background: radial-gradient(circle at 15% 10%, #0D1B38 0%, #060911 60%, #030508 100%); color: #E2E8F0; }
.hud { background: rgba(15,23,42,0.92); border: 1px solid #00F3FF45; border-radius: 8px; padding: 12px 15px; margin-bottom: 8px; }
.t-sm { font-size: 0.7rem; color: #94A3B8; text-transform: uppercase; font-weight: 600; }
.v-lg { font-family: monospace; font-size: 1.35rem; font-weight: 700; color: #FFF; }
div.stButton > button { background: #0F172A !important; color: #E2E8F0 !important; border: 1px solid #00F3FF55 !important; border-radius: 6px; font-weight: 600; }
</style>""", unsafe_allow_html=True)

def is_market_open(sym):
    s = str(sym).strip().upper()
    if "-EUR" in s or "-USD" in s:
        return True, "🟢 24/7"
    if s.endswith((".DE", ".FR", ".IT", ".ES")):
        now = datetime.now(pytz.timezone("Europe/Berlin"))
        ok = now.weekday() < 5 and time(9, 0) <= now.time() <= time(17, 30)
        return ok, ("🟢 DESCHIS (EU)" if ok else "🔴 ÎNCHIS (EU)")
    if s.endswith(".UK"):
        now = datetime.now(pytz.timezone("Europe/London"))
        ok = now.weekday() < 5 and time(8, 0) <= now.time() <= time(16, 30)
        return ok, ("🟢 DESCHIS (UK)" if ok else "🔴 ÎNCHIS (UK)")
    now = datetime.now(pytz.timezone("America/New_York"))
    ok = now.weekday() < 5 and time(9, 30) <= now.time() <= time(16, 0)
    return ok, ("🟢 DESCHIS (US)" if ok else "🔴 ÎNCHIS (US)")

def to_yf(sym):
    s = str(sym).strip().upper()
    return s[:-3] if s.endswith(".US") else (s[:-3] + ".L" if s.endswith(".UK") else s)

def get_gaps(df, pct=0.008):
    gaps, sub = [], df.tail(150)
    for i in range(1, len(sub)):
        ph, pl, cl, ch = float(sub["High"].iloc[i-1]), float(sub["Low"].iloc[i-1]), float(sub["Low"].iloc[i]), float(sub["High"].iloc[i])
        if cl > ph * (1 + pct) and (i+1 == len(sub) or float(sub["Low"].iloc[i+1:].min()) > ph):
            gaps.append(("🟢 GAP SUS", round(ph, 2), round(cl, 2), "rgba(0,255,102,0.16)", "#00FF66"))
        elif ch < pl * (1 - pct) and (i+1 == len(sub) or float(sub["High"].iloc[i+1:].max()) < pl):
            gaps.append(("🔴 GAP JOS", round(ch, 2), round(pl, 2), "rgba(255,87,34,0.16)", "#FF5722"))
    return gaps[-4:]

@st.cache_data(ttl=1800)
def analyze(sym, tf="1d"):
    try:
        df = yf.Ticker(to_yf(sym)).history(period="2y" if tf=="1d" else "5y", interval=tf)
        if df.empty or len(df) < 50: return None
        c = df["Close"]
        cur = float(c.iloc[-1])
        d = c.diff()
        rs = d.clip(lower=0).rolling(14).mean() / (-d.clip(upper=0)).rolling(14).mean()
        df["RSI"] = 100 - (100 / (1 + rs))
        df["SMA200"] = c.rolling(200).mean()
        rsi = float(df["RSI"].iloc[-1])
        sma200 = float(df["SMA200"].iloc[-1]) if not np.isnan(df["SMA200"].iloc[-1]) else float(c.mean())
        sub_sma = cur < sma200
        r_hi = float(df.tail(60)["High"].max())
        drop = ((cur - r_hi) / r_hi) * 100
        retro = (-35.0 <= drop <= -7.0)
        w_min, w_max = float(df.tail(90)["Low"].min()), float(df.tail(90)["High"].max())
        wd = max(w_max - w_min, 0.01)
        f382, f500, f618 = w_max - wd*0.382, w_max - wd*0.500, w_max - wd*0.618
        if retro:
            sig = "🚨 CUMPĂRĂ (RETROCESO + RSI<30)" if rsi < 30 else f"⚠️ RETROCESO ({drop:.1f}%) - Așteaptă RSI<30"
            buy, p1, p2 = (rsi < 30), (70 if rsi < 30 else 50), (30 if rsi < 30 else 50)
        else:
            if rsi < 30 and sub_sma: sig, buy, p1, p2 = "🟢 CUMPĂRĂ (RSI<30 + Sub SMA200)", True, 60, 40
            elif rsi < 30: sig, buy, p1, p2 = "🟡 RSI<30 dar PESTE SMA200", False, 40, 60
            else: sig, buy, p1, p2 = "⏳ AȘTEAPTĂ SEMNAL", False, 40, 60
        sups = sorted([x for x in [f382, f500, f618, sma200, w_min] if x < cur * 0.99], reverse=True)
        l1 = round(sups[0], 2) if sups else round(cur * 0.95, 2)
        l2 = round(sups[1], 2) if len(sups) > 1 else round(l1 * 0.94, 2)
        m_open, m_txt = is_market_open(sym)
        return {"sym": sym, "df": df, "cur": round(cur, 2), "rsi": round(rsi, 1), "sma": round(sma200, 2), "sub": sub_sma,
                "retro": retro, "drop": round(drop, 1), "sig": sig, "buy": buy, "l1": l1, "l2": l2, "p1": p1, "p2": p2,
                "gaps": get_gaps(df), "m_open": m_open, "m_txt": m_txt}
    except: return None

def load_files(files):
    xo, kp, items = [], [], []
    for f in files:
        if f.name.lower().endswith(".zip"):
            with zipfile.ZipFile(f, "r") as z: items += [(n.lower(), z.read(n)) for n in z.namelist() if not n.endswith("/")]
        else: items.append((f.name.lower(), f.getvalue()))
    for name, raw in items:
        if name.endswith((".xlsx", ".xls")):
            xls = pd.ExcelFile(io.BytesIO(raw))
            lines = [",".join(["" if pd.isna(v) else str(v).strip() for v in r]) for s in xls.sheet_names for _, r in pd.read_excel(xls, s, header=None).iterrows()]
            mode = None
            for line in lines:
                p = [x.strip().strip('"') for x in line.split(";" if line.count(";") > line.count(",") else ",")]
                if not any(p): continue
                if p[0] == "Open Positions": mode = "OP"; continue
                if mode == "OP" and p[0] == "Product": mode = "GO"; continue
                if mode == "GO" and p[0] in ["My Trades", "Investment Plan", "Investment Plans"] and len(p) >= 14 and not p[1].isdigit():
                    try: xo.append({"Platformă": "XTB", "Instrument": p[1], "Simbol": p[2], "Valoare_EUR": float(p[6] or 0), "Profit_EUR": float(p[13] or 0)})
                    except: pass
        elif name.endswith(".csv"):
            txt = raw.decode("utf-8-sig", errors="replace")
            if "txid" in txt[:500]:
                df = pd.read_csv(io.StringIO(txt))
                h = {}
                for _, r in df.iterrows():
                    if str(r["type"]) not in ["hybridearnwithdrawal", "hybridearndeposit"]:
                        a = str(r["asset"]).strip(); h[a] = h.get(a, 0.0) + float(r["amount"]) - float(r["fee"])
                kp += [{"Platformă": "Kraken", "Instrument": a, "Simbol": f"{a}-EUR", "Valoare_EUR": 0.0, "Profit_EUR": 0.0} for a, q in h.items() if q > 1e-6 and a != "EUR"]
    pd.DataFrame(xo).to_pickle(f"{DATA_DIR}/xo.pkl")
    pd.DataFrame(kp).to_pickle(f"{DATA_DIR}/kp.pkl")

df_xo = pd.read_pickle(f"{DATA_DIR}/xo.pkl") if os.path.exists(f"{DATA_DIR}/xo.pkl") else pd.DataFrame()
df_kp = pd.read_pickle(f"{DATA_DIR}/kp.pkl") if os.path.exists(f"{DATA_DIR}/kp.pkl") else pd.DataFrame()

now_es = datetime.now(pytz.timezone("Europe/Madrid")).strftime("%H:%M")
now_us = datetime.now(pytz.timezone("America/New_York")).strftime("%H:%M")
c1, c2, c3, c4 = st.columns((1.6, 1, 1, 1))
c1.markdown(f'<div class="hud"><div class="t-sm">⚡ NEXUS AI // LIVE MARKET FILTER</div><div style="font-size:0.85rem;margin-top:4px;">🕒 <b>{now_es} ES</b> | <b>{now_us} US</b> • <span style="color:#00FF66">● AUTO ORAR</span></div></div>', unsafe_allow_html=True)
c2.markdown(f'<div class="hud"><div class="t-sm">PORTOFOLIU XTB</div><div class="v-lg" style="color:#00F3FF">{df_xo["Valoare_EUR"].sum() if not df_xo.empty else 0:,.2f} €</div></div>', unsafe_allow_html=True)
c3.markdown(f'<div class="hud"><div class="t-sm">PROFIT LATENT</div><div class="v-lg" style="color:#00FF66">{df_xo["Profit_EUR"].sum() if not df_xo.empty else 0:+,.2f} €</div></div>', unsafe_allow_html=True)
c4.markdown('<div class="hud"><div class="t-sm">FILTRU INTRARE</div><div class="v-lg" style="color:#A855F7">RSI &lt; 30</div></div>', unsafe_allow_html=True)

b1, b2, b3, b4 = st.columns((1.2, 1.2, 1.2, 0.3))
if b1.button("🎯 Scanner Piețe Deschise", use_container_width=True): st.session_state.tab = "SCAN"
if b2.button("💼 Portofoliu", use_container_width=True): st.session_state.tab = "PORT"
if b3.button("📥 Import ZIP", use_container_width=True): st.session_state.tab = "IMP"
if b4.button("🔄", use_container_width=True): st.cache_data.clear(); st.rerun()

if st.session_state.tab == "SCAN":
    all_tickers = ["ABEA.DE", "CAT.US", "UNH.US", "O.US", "NVO.US", "OXY.US", "BTC-EUR", "ETH-EUR", "SOL-EUR"]
    for df_i in [df_xo, df_kp]:
        if not df_i.empty:
            for s in df_i["Simbol"].dropna().unique():
                if s not in all_tickers: all_tickers.insert(0, s)

    only_open = st.checkbox("🟢 Afișează DOAR piețele deschise acum (EU 09:00-17:30 • US 15:30-22:00 • Crypto 24/7)", value=True)
    active_list = [t for t in all_tickers if (not only_open or is_market_open(t)[0])]
    if not active_list: active_list = all_tickers

    s1, s2, s3 = st.columns((2, 1, 1))
    sel = s1.selectbox("Simbol activ:", active_list)
    man = s1.text_input("Sau scrie manual (ex: NVDA.US, XRP-EUR):", "")
    tk = man.strip().upper() if man.strip() else sel
    tf = s2.selectbox("Interval:", ["1d", "1wk"], format_func=lambda x: "Zilnic (1D)" if x=="1d" else "Săptămânal (1W)")
    bud = s3.number_input("Buget (€):", 10.0, 100000.0, 100.0, 10.0)

    r = analyze(tk, tf)
    if r:
        st.markdown(f'<div class="hud" style="border-left:4px solid {"#00FF66" if r["buy"] else "#FF5722"};"><div class="t-sm">VERDICT REGULĂ ({r["sym"]}) • {r["m_txt"]}</div><div style="font-size:1.1rem;font-weight:700;">{r["sig"]} • Gap-uri active: {len(r["gaps"])}</div></div>', unsafe_allow_html=True)
        k1, k2, k3, k4 = st.columns(4)
        k1.markdown(f'<div class="hud"><div class="t-sm">PREȚ vs SMA 200</div><div class="v-lg">{r["cur"]}</div><div class="t-sm">SMA 200: {r["sma"]} ({"Sub ✅" if r["sub"] else "Peste"})</div></div>', unsafe_allow_html=True)
        k2.markdown(f'<div class="hud"><div class="t-sm">RSI (14) & RETROCESO</div><div class="v-lg" style="color:{"#00FF66" if r["rsi"]<30 else "#FF5722"}">{r["rsi"]}</div><div class="t-sm">Retragere: {r["drop"]}%</div></div>', unsafe_allow_html=True)
        k3.markdown(f'<div class="hud"><div class="t-sm">🟢 BUY LIMIT 1 ({r["p1"]}%)</div><div class="v-lg" style="color:#00FF66">{r["l1"]}</div><div class="t-sm">{bud*r["p1"]/100:.0f} € (~{(bud*r["p1"]/100)/r["l1"]:.4f} unit.)</div></div>', unsafe_allow_html=True)
        k4.markdown(f'<div class="hud"><div class="t-sm">💎 BUY LIMIT 2 ({r["p2"]}%)</div><div class="v-lg" style="color:#00F3FF">{r["l2"]}</div><div class="t-sm">{bud*r["p2"]/100:.0f} € (~{(bud*r["p2"]/100)/r["l2"]:.4f} unit.)</div></div>', unsafe_allow_html=True)

        dfp = r["df"].tail(200)
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.76, 0.24])
        fig.add_trace(go.Candlestick(x=dfp.index, open=dfp["Open"], high=dfp["High"], low=dfp["Low"], close=dfp["Close"], name="Preț", increasing_line_color="#00FF66", decreasing_line_color="#FF5722"), row=1, col=1)
        fig.add_trace(go.Scatter(x=dfp.index, y=dfp["SMA200"], name="SMA 200", line=dict(color="#EF4444", width=1.8)), row=1, col=1)
        for tip, jos, sus, col, lin in r["gaps"]:
            fig.add_hrect(y0=jos, y1=sus, fillcolor=col, line_dash="dot", line_color=lin, annotation_text=f"{tip} {jos}-{sus}", row=1, col=1)
        fig.add_hline(y=r["l1"], line_color="#00FF66", line_width=1.8, annotation_text=f"LIMIT 1: {r['l1']}", row=1, col=1)
        fig.add_hline(y=r["l2"], line_color="#00F3FF", line_width=1.8, annotation_text=f"LIMIT 2: {r['l2']}", row=1, col=1)
        fig.add_trace(go.Scatter(x=dfp.index, y=dfp["RSI"], name="RSI 14", line=dict(color="#A855F7", width=1.5)), row=2, col=1)
        fig.add_hline(y=30, line_dash="dash", line_color="#00FF66", row=2, col=1)
        fig.update_layout(paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14", font_color="#E2E8F0", height=520, xaxis_rangeslider_visible=False, margin=dict(l=10,r=10,t=25,b=10), showlegend=False)
        st.plotly_chart(fig, use_container_width=True)

        rows = [{"Simbol": d["sym"], "Piață": d["m_txt"], "Preț": d["cur"], "SMA 200": d["sma"], "RSI": d["rsi"], "Retroceso": f"{d['drop']}%", "Gap-uri": len(d["gaps"]), "Limit 1": d["l1"], "Limit 2": d["l2"], "Verdict": d["sig"]} for x in active_list[:18] if (d := analyze(x, tf))]
        if rows: st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

elif st.session_state.tab == "PORT":
    st.dataframe(pd.concat([df_xo, df_kp], ignore_index=True), use_container_width=True, hide_index=True)
elif st.session_state.tab == "IMP":
    files = st.file_uploader("Încarcă rapoarte XTB / Kraken (.zip / .xlsx / .csv)", type=["zip", "csv", "xlsx"], accept_multiple_files=True)
    if files: load_files(files); st.success("✅ Salvat!")
