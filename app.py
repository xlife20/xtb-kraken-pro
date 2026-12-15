import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import zipfile, io, os
from datetime import datetime
import pytz
import yfinance as yf

st.set_page_config(page_title="NEXUS // XTB & Kraken Multi-Design", page_icon="⚡", layout="wide", initial_sidebar_state="collapsed")

DATA_DIR = "saved_portfolio"
os.makedirs(DATA_DIR, exist_ok=True)

THEMES = {
    "⚡ Quantum Cyan & Orange": {"bg": "radial-gradient(circle at 15% 10%, #0D1B38 0%, #060911 55%, #030508 100%)", "c1": "#00F3FF", "c2": "#FF5722", "c3": "#00FF66"},
    "🟠 Kraken Pro Dark": {"bg": "#0B0E14", "c1": "#FF5722", "c2": "#00C805", "c3": "#38BDF8"},
    "🟢 Matrix Cyber Green": {"bg": "radial-gradient(circle at 20% 10%, #062114 0%, #030A06 60%, #010402 100%)", "c1": "#00FF66", "c2": "#10B981", "c3": "#34D399"},
    "🟣 Cyberpunk Neon": {"bg": "radial-gradient(circle at 15% 10%, #240B36 0%, #0B0514 60%, #05020A 100%)", "c1": "#FF007F", "c2": "#00F3FF", "c3": "#A855F7"},
}

if "theme_name" not in st.session_state: st.session_state.theme_name = "⚡ Quantum Cyan & Orange"
if "design_mode" not in st.session_state: st.session_state.design_mode = "⚡ Quantum HUD (Compact & RSI)"
if "tab" not in st.session_state: st.session_state.tab = "ALL"

th = THEMES[st.session_state.theme_name]
mode = st.session_state.design_mode

# STILURI SPECIFICE FIECĂRUI DESIGN
if "Quantum" in mode:
    box_style = f"background: linear-gradient(135deg, rgba(15,23,42,0.9), rgba(8,12,24,0.95)); border: 1px solid {th['c1']}55; clip-path: polygon(0 0, calc(100% - 14px) 0, 100% 14px, 100% 100%, 14px 100%, 0 calc(100% - 14px)); box-shadow: 0 0 20px {th['c1']}18;"
    btn_style = "clip-path: polygon(10px 0, 100% 0, 100% calc(100% - 10px), calc(100% - 10px) 100%, 0 100%, 0 10px);"
    font_h = "'Orbitron', sans-serif"
elif "Pro Exchange" in mode:
    box_style = "background: #12161F; border: 1px solid #1E232D; border-radius: 6px; box-shadow: none;"
    btn_style = "border-radius: 6px;"
    font_h = "'JetBrains Mono', monospace"
else:  # Minimalist Glass
    box_style = f"background: rgba(255, 255, 255, 0.04); backdrop-filter: blur(12px); border: 1px solid rgba(255, 255, 255, 0.12); border-radius: 16px; box-shadow: 0 8px 32px rgba(0,0,0,0.35);"
    btn_style = "border-radius: 12px;"
    font_h = "'Inter', sans-serif"

st.markdown(f"""
<style>
@import url('https://googleapis.com');
.stApp {{ background: {th['bg']}; color: #E2E8F0 !important; font-family: 'Inter', sans-serif; }}
header[data-testid="stHeader"] {{ background: rgba(6, 9, 17, 0.85); }}
.hud-box {{ {box_style} padding: 14px 18px; }}
.hud-orange {{ border-left: 3px solid {th['c2']}; }}
.hud-cyan {{ border-left: 3px solid {th['c1']}; }}
.hud-green {{ border-left: 3px solid {th['c3']}; }}
.hud-title {{ font-family: {font_h}; font-size: 0.72rem; color: #94A3B8; letter-spacing: 1.1px; text-transform: uppercase; margin-bottom: 6px; }}
.hud-val {{ font-family: 'JetBrains Mono', monospace; font-size: 1.55rem; font-weight: 700; color: #FFFFFF; }}
.hud-sub {{ font-size: 0.78rem; color: #64748B; margin-top: 4px; }}
.seg-bar {{ display: flex; width: 100%; height: 12px; background: #0B1120; border-radius: 4px; overflow: hidden; margin: 10px 0; border: 1px solid {th['c1']}40; }}
div.stButton > button, div[data-testid="stPopover"] > button {{ background: linear-gradient(90deg, {th['c1']}20 0%, rgba(15, 23, 42, 0.9) 100%) !important; color: #E2E8F0 !important; font-family: {font_h} !important; font-size: 0.74rem !important; border: 1px solid {th['c1']}55 !important; {btn_style} padding: 0.55rem 0.8rem !important; }}
div.stButton > button:hover, div[data-testid="stPopover"] > button:hover {{ border-color: {th['c2']} !important; color: #FFFFFF !important; }}
div[data-testid="stPopover"] svg {{ display: none !important; }}
</style>
""", unsafe_allow_html=True)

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

@st.cache_data(ttl=900)
def get_crypto_prices(symbols):
    eur_usd = get_market_pulse()["EURUSD"][0] or 1.08
    prices = {"EUR": 1.0, "USDC": 1.0 / eur_usd, "USDT": 1.0 / eur_usd}
    for s in [x for x in symbols if x not in prices]:
        try: prices[s] = float(yf.Ticker(f"{s}-EUR").fast_info["last_price"])
        except: prices[s] = 0.0
    return prices

@st.cache_data(ttl=1800)
def get_rsi_alerts(symbols):
    rows = []
    for sym in symbols[:6]:
        try:
            df = yf.Ticker(sym.replace(".US", "").replace(".UK", ".L")).history(period="1mo")
            if len(df) >= 15:
                d = df["Close"].diff()
                rs = d.clip(lower=0).rolling(14).mean() / (-d.clip(upper=0)).rolling(14).mean()
                rsi = float((100 - (100 / (1 + rs))).iloc[-1])
                st_txt = "🟢 SUPRAVÂNDUT" if rsi < 35 else ("🔴 SUPRACUMPĂRAT" if rsi > 70 else "⚪ NEUTRU")
                rows.append({"Tiker": sym, "Preț": f"{float(df['Close'].iloc[-1]):.2f}", "RSI (14)": round(rsi, 1), "Semnal": st_txt})
        except: pass
    return pd.DataFrame(rows)

def parse_xtb(lines):
    op, cash, cl, mode = [], [], [], None
    for line in lines:
        sep = ";" if line.count(";") > line.count(",") else ","
        p = [x.strip().strip('"') for x in line.split(sep)]
        if not any(p): continue
        if p[0] in ["Closed Positions", "Cash Operations", "Open Positions"]: mode = p[0]; continue
        if mode == "Open Positions" and p[0] == "Product" and "Instrument" in p[1]: mode = "OPEN"; continue
        if mode == "Cash Operations" and p[0] == "Type" and p[1] == "Instrument": mode = "CASH"; continue
        if mode == "Closed Positions" and p[0] == "Instrument" and p[1] == "Ticker": mode = "CLOSED"; continue
        if mode == "OPEN" and p[0] in ["My Trades", "Investment Plan", "Investment Plans"] and len(p) >= 14 and not p[1].isdigit():
            try: op.append({"Platformă": "XTB", "Instrument": p[1], "Simbol": p[2], "Categorie": p[3] or "STOCK", "Cantitate": float(p[5] or 0), "Valoare_EUR": float(p[6] or 0), "Profit_EUR": float(p[13] or 0)})
            except: pass
        elif mode == "CASH" and len(p) >= 6:
            if p[0] == "Total": mode = None; continue
            try: cash.append({"Tip": p[0], "Data": pd.to_datetime(p[4]), "Suma_EUR": float(p[5] or 0)})
            except: pass
        elif mode == "CLOSED" and len(p) >= 11:
            if p[0] == "Profit/loss": mode = None; continue
            try: cl.append({"Profit_EUR": float(p[10] or 0)})
            except: pass
    return pd.DataFrame(op), pd.DataFrame(cash), pd.DataFrame(cl)
def parse_kraken(text):
    df = pd.read_csv(io.StringIO(text)).sort_values("time")
    holdings, earn_eur, dep_eur, with_eur = {}, 0.0, 0.0, 0.0
    for _, r in df.iterrows():
        t, a, amt, fee = str(r["type"]), str(r["asset"]).strip(), float(r["amount"]), float(r["fee"])
        if t in ["hybridearnwithdrawal", "hybridearndeposit"]: continue
        holdings[a] = holdings.get(a, 0.0) + amt - fee
        if a == "EUR" and t == "deposit": dep_eur += amt
        elif a == "EUR" and t == "withdrawal": with_eur += amt
    active = {k: v for k, v in holdings.items() if v > 1e-6}
    prices = get_crypto_prices(list(active.keys()))
    for _, r in df.iterrows():
        if str(r["type"]) == "earn": earn_eur += float(r["amount"]) * prices.get(str(r["asset"]).strip(), 0.0)
    pos = [{"Platformă": "Kraken", "Instrument": f"Kraken {a}", "Simbol": a, "Categorie": "FIAT" if a == "EUR" else "CRYPTO", "Cantitate": q, "Valoare_EUR": q * prices.get(a, 0.0), "Profit_EUR": 0.0} for a, q in active.items()]
    return pd.DataFrame(pos), pd.DataFrame([{"dep": dep_eur, "with": with_eur, "earn": earn_eur}])

def save_and_load(files):
    xo, xc, xcl, kp, km, items = [], [], [], [], [], []
    for f in files:
        if f.name.lower().endswith(".zip"):
            with zipfile.ZipFile(f, "r") as z: items.extend([(n.lower(), z.read(n)) for n in z.namelist() if not n.startswith("__MACOSX") and not n.endswith("/")])
        else: items.append((f.name.lower(), f.getvalue()))
    for name, raw in items:
        if name.endswith((".xlsx", ".xls")):
            xls = pd.ExcelFile(io.BytesIO(raw))
            lines = [",".join(["" if pd.isna(v) else str(v).strip() for v in r]) for s in xls.sheet_names for _, r in pd.read_excel(xls, s, header=None).iterrows()]
            o, c, cl = parse_xtb(lines); xo.append(o); xc.append(c); xcl.append(cl)
        elif name.endswith(".csv"):
            txt = raw.decode("utf-8-sig", errors="replace")
            if "Open Positions" in txt or "Account number" in txt[:1000]:
                o, c, cl = parse_xtb(txt.splitlines()); xo.append(o); xc.append(c); xcl.append(cl)
            elif "txid" in txt[:500]: p, m = parse_kraken(txt); kp.append(p); km.append(m)
    for name, df_i in [("xo", xo), ("xc", xc), ("xcl", xcl), ("kp", kp), ("km", km)]:
        (pd.concat(df_i, ignore_index=True) if df_i else pd.DataFrame()).to_pickle(f"{DATA_DIR}/{name}.pkl")

def load_saved():
    if os.path.exists(f"{DATA_DIR}/xo.pkl"):
        return tuple(pd.read_pickle(f"{DATA_DIR}/{n}.pkl") if os.path.exists(f"{DATA_DIR}/{n}.pkl") else pd.DataFrame() for n in ["xo", "xc", "xcl", "kp", "km"])
    return pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

df_xo, df_xc, df_xcl, df_kp, df_km = load_saved()
has_data = not df_xo.empty or not df_kp.empty
pulse = get_market_pulse()

v_xtb = df_xo["Valoare_EUR"].sum() if not df_xo.empty else 0.0
v_krk = df_kp["Valoare_EUR"].sum() if not df_kp.empty else 0.0
v_tot = v_xtb + v_krk
tot_dep = (df_xc[df_xc["Tip"] == "Deposit"]["Suma_EUR"].sum() if not df_xc.empty else 0.0) + (df_km["dep"].sum() if not df_km.empty else 0.0)
tot_with = (df_xc[df_xc["Tip"] == "Withdrawal"]["Suma_EUR"].sum() if not df_xc.empty else 0.0) + (df_km["with"].sum() if not df_km.empty else 0.0)
net_inv = tot_dep + tot_with
net_prof = v_tot - net_inv
div_net = df_xc[df_xc["Tip"].isin(["Dividend", "Withholding tax"])]["Suma_EUR"].sum() if not df_xc.empty else 0.0
staking_eur = df_km["earn"].sum() if not df_km.empty else 0.0

now_es = datetime.now(pytz.timezone("Europe/Madrid")).strftime("%H:%M")
now_us = datetime.now(pytz.timezone("America/New_York")).strftime("%H:%M")
r1_1, r1_2, r1_3, r1_4, r1_5 = st.columns((1.6, 1, 1, 1, 1))
with r1_1:
    sp_v, sp_c = pulse["S&P 500"]; nq_v, nq_c = pulse["NASDAQ"]; vx_v, vx_c = pulse["VIX"]
    st.markdown(f'<div class="hud-box hud-cyan" style="padding:10px 14px;"><div style="display:flex; justify-content:space-between; font-size:0.75rem; border-bottom:1px solid #1E293B; padding-bottom:6px; margin-bottom:6px;"><span><b>S&P 500</b><br><span style="color:{th["c1"]}">{sp_v:,.1f}</span> <span style="color:{"#00FF66" if sp_c>=0 else "#FF5722"}">({sp_c:+.2f}%)</span></span><span><b>NASDAQ</b><br><span style="color:{th["c1"]}">{nq_v:,.1f}</span> <span style="color:{"#00FF66" if nq_c>=0 else "#FF5722"}">({nq_c:+.2f}%)</span></span><span><b>VIX</b><br><span style="color:{th["c1"]}">{vx_v:.2f}</span> <span style="color:{"#FF5722" if vx_c>=0 else "#00FF66"}">({vx_c:+.2f}%)</span></span></div><div style="font-size:0.74rem; color:#94A3B8;">🕒 <b>{now_es} ES</b> | <b>{now_us} US</b> &nbsp;•&nbsp; <span style="color:#00FF66">● LIVE</span></div></div>', unsafe_allow_html=True)

r1_2.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">DEPOZIT TOTAL</div><div class="hud-val" style="color:{th["c1"]}">{tot_dep:,.2f} €</div><div class="hud-sub">XTB + Kraken</div></div>', unsafe_allow_html=True)
r1_3.markdown(f'<div class="hud-box hud-orange"><div class="hud-title">RETRAGERE</div><div class="hud-val" style="color:{th["c2"]}">{tot_with:,.2f} €</div><div class="hud-sub">XTB + Kraken</div></div>', unsafe_allow_html=True)
r1_4.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">INVESTIT NET</div><div class="hud-val" style="color:#38BDF8">{net_inv:,.2f} €</div><div class="hud-sub">Capital Activ</div></div>', unsafe_allow_html=True)
r1_5.markdown(f'<div class="hud-box hud-green"><div class="hud-title">PROFIT / P&L NET</div><div class="hud-val" style="color:{"#00FF66" if net_prof>=0 else "#FF5722"}">{net_prof:+,.2f} €</div><div class="hud-sub">Valoare: {v_tot:,.2f} €</div></div>', unsafe_allow_html=True)

st.write("")
b1, b2, b3, b4, b5 = st.columns((1.15, 1.15, 1.15, 1.15, 0.22))
if b1.button("🌐 Consolidat", use_container_width=True): st.session_state.tab = "ALL"
if b2.button("🔵 XTB", use_container_width=True): st.session_state.tab = "XTB"
if b3.button("🟠 Kraken", use_container_width=True): st.session_state.tab = "KRK"
if b4.button("📥 Import ZIP", use_container_width=True): st.session_state.tab = "IMP"
with b5:
    with st.popover("⚙️", use_container_width=True):
        st.markdown("**🎛️ Arhitectură Design**")
        new_mode = st.radio("Alege Layout", ["⚡ Quantum HUD (Compact & RSI)", "📊 Pro Exchange (Grafice Mari)", "💎 Minimalist Glass (Aerisit)"], index=["⚡ Quantum HUD (Compact & RSI)", "📊 Pro Exchange (Grafice Mari)", "💎 Minimalist Glass (Aerisit)"].index(st.session_state.design_mode))
        st.markdown("**🎨 Temă Culori**")
        new_th = st.selectbox("Paletă", list(THEMES.keys()), index=list(THEMES.keys()).index(st.session_state.theme_name))
        if new_mode != st.session_state.design_mode or new_th != st.session_state.theme_name:
            st.session_state.design_mode = new_mode
            st.session_state.theme_name = new_th
            st.rerun()
        st.markdown("---")
        if st.button("🔄 Refresh Prețuri Live", use_container_width=True):
            st.cache_data.clear(); st.rerun()

st.write("")

if st.session_state.tab == "IMP" or not has_data:
    st.markdown('<div class="hud-box hud-orange"><div class="hud-title">⚡ TERMINAL INGESTIE DATE (.ZIP / .CSV / .XLSX)</div></div>', unsafe_allow_html=True)
    files = st.file_uploader("Încarcă rapoartele XTB și Kraken", type=["zip", "csv", "xlsx"], accept_multiple_files=True)
    if files:
        save_and_load(files); st.success("✅ Date salvate permanent! Apasă pe 'Consolidat'.")
    if has_data and st.button("🗑️ Șterge datele salvate"):
        for fn in os.listdir(DATA_DIR): os.remove(os.path.join(DATA_DIR, fn))
        st.rerun()
else:
    df_all = pd.concat([df_xo, df_kp], ignore_index=True)
    if st.session_state.tab == "XTB": df_all = df_xo.copy()
    elif st.session_state.tab == "KRK": df_all = df_kp.copy()
    tot_tab = df_all["Valoare_EUR"].sum() if not df_all.empty else 1.0

    if "Pro Exchange" in mode:
        g1, g2 = st.columns((2.1, 1))
        with g1:
            fig_b = go.Figure()
            if not df_all.empty:
                ds = df_all.sort_values("Valoare_EUR", ascending=False).head(15)
                fig_b.add_trace(go.Bar(x=ds["Simbol"], y=ds["Valoare_EUR"], marker_color=[th["c3"] if p >= 0 else th["c2"] for p in ds["Profit_EUR"]], text=[f"€{v:.0f}" for v in ds["Valoare_EUR"]], textposition="outside"))
            fig_b.update_layout(title="TOP 15 DEȚINERI & PERFORMANȚĂ (€)", paper_bgcolor="#12161F", plot_bgcolor="#0B0E14", font_color="#E5E7EB", height=320, margin=dict(l=15,r=15,t=40,b=15), yaxis=dict(gridcolor="#1E232D", tickprefix="€"))
            st.plotly_chart(fig_b, use_container_width=True)
        with g2:
            if not df_all.empty:
                cat = df_all.groupby("Categorie")["Valoare_EUR"].sum().reset_index()
                fig_p = go.Figure(go.Pie(labels=cat["Categorie"], values=cat["Valoare_EUR"], hole=0.65, marker=dict(colors=[th["c1"], th["c2"], th["c3"], "#A855F7"])))
                fig_p.update_layout(title="ALOCARE ACTIVE", paper_bgcolor="#12161F", font_color="#E5E7EB", height=320, margin=dict(l=10,r=10,t=40,b=10), annotations=[dict(text=f"€{tot_tab:,.0f}", x=0.5, y=0.5, font_size=15, font_color="#FFFFFF", showarrow=False)])
                st.plotly_chart(fig_p, use_container_width=True)

        st.markdown('<div class="hud-title">📋 REGISTRU COMPLET POZIȚII ACTIVE</div>', unsafe_allow_html=True)
        if not df_all.empty:
            disp = df_all.sort_values("Valoare_EUR", ascending=False).copy()
            disp["Pondere %"] = (disp["Valoare_EUR"] / tot_tab * 100).map("{:.2f}%".format)
            disp["Valoare €"] = disp["Valoare_EUR"].map("{:,.2f} €".format)
            disp["Profit €"] = disp["Profit_EUR"].map("{:+.2f} €".format)
            st.dataframe(disp[["Platformă", "Simbol", "Instrument", "Categorie", "Cantitate", "Valoare €", "Profit €", "Pondere %"]], use_container_width=True, hide_index=True, height=260)

    else:
        p_xtb = (v_xtb / v_tot * 100) if v_tot > 0 else 0
        p_krk = 100 - p_xtb if v_tot > 0 else 0
        v_stk = df_all[df_all["Categorie"] == "STOCK"]["Valoare_EUR"].sum() if not df_all.empty else 0.0
        v_etf = df_all[df_all["Categorie"] == "ETF"]["Valoare_EUR"].sum() if not df_all.empty else 0.0
        v_cry = df_all[df_all["Categorie"] == "CRYPTO"]["Valoare_EUR"].sum() if not df_all.empty else 0.0
        v_oth = max(0.0, tot_tab - v_stk - v_etf - v_cry)
        s_p, e_p, c_p, o_p = v_stk/tot_tab*100, v_etf/tot_tab*100, v_cry/tot_tab*100, v_oth/tot_tab*100

        r3_1, r3_2 = st.columns(2)
        r3_1.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">DISTRIBUȚIE PE PLATFORME</div><div class="seg-bar"><div style="width:{p_xtb}%; background:{th["c1"]};"></div><div style="width:{p_krk}%; background:{th["c2"]};"></div></div><div style="font-size:0.82rem;"><span style="color:{th["c1"]}">●</span> <b>XTB {p_xtb:.1f}%</b> ({v_xtb:,.0f} €) &nbsp;&nbsp; <span style="color:{th["c2"]}">●</span> <b>Kraken {p_krk:.1f}%</b> ({v_krk:,.0f} €)</div></div>', unsafe_allow_html=True)
        r3_2.markdown(f'<div class="hud-box hud-orange"><div class="hud-title">DISTRIBUȚIE PE CLASE DE ACTIVE</div><div class="seg-bar"><div style="width:{s_p}%; background:{th["c3"]};"></div><div style="width:{e_p}%; background:{th["c1"]};"></div><div style="width:{c_p}%; background:{th["c2"]};"></div><div style="width:{o_p}%; background:#A855F7;"></div></div><div style="font-size:0.8rem;"><span style="color:{th["c3"]}">●</span> Acțiuni {s_p:.1f}% &nbsp; <span style="color:{th["c1"]}">●</span> ETF {e_p:.1f}% &nbsp; <span style="color:{th["c2"]}">●</span> Crypto {c_p:.1f}% &nbsp; <span style="color:#A855F7">●</span> ETC/Fiat {o_p:.1f}%</div></div>', unsafe_allow_html=True)

        st.write("")
        r4_1, r4_2, r4_3 = st.columns(3)
        r4_1.markdown(f'<div class="hud-box hud-green"><div class="hud-title">💰 DIVIDENDE NETE ÎNCASATE (XTB)</div><div class="hud-val" style="color:{th["c3"]}">{div_net:,.2f} €</div><div class="hud-sub">Total istoric net după impozit</div></div>', unsafe_allow_html=True)
        r4_2.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">📈 ESTIMARE DIVIDENDE / AN (XTB)</div><div class="hud-val" style="color:{th["c1"]}">~{div_net*1.15:,.2f} €</div><div class="hud-sub">Proiecție anuală estimată</div></div>', unsafe_allow_html=True)
        r4_3.markdown(f'<div class="hud-box hud-orange"><div class="hud-title">⚡ RECOMPENSE STAKING / EARN (KRAKEN)</div><div class="hud-val" style="color:{th["c2"]}">{staking_eur:,.2f} €</div><div class="hud-sub">Valoare live monede primite gratuit</div></div>', unsafe_allow_html=True)

        st.write("")
        r5_1, r5_2 = st.columns((1.4, 1))
        with r5_1:
            st.markdown('<div class="hud-title">🏆 TOP POZIȚII DIN PORTOFOLIU (LIVE)</div>', unsafe_allow_html=True)
            if not df_all.empty:
                disp = df_all.sort_values("Valoare_EUR", ascending=False).copy()
                disp["Pondere %"] = (disp["Valoare_EUR"] / tot_tab * 100).map("{:.2f}%".format)
                disp["Valoare €"] = disp["Valoare_EUR"].map("{:,.2f} €".format)
                disp["Profit €"] = disp["Profit_EUR"].map("{:+.2f} €".format)
                st.dataframe(disp[["Simbol", "Instrument", "Platformă", "Valoare €", "Profit €", "Pondere %"]], use_container_width=True, hide_index=True, height=280)
        with r5_2:
            st.markdown('<div class="hud-title">🔔 ALERTE TEHNICE AUTOMATE (RSI 14)</div>', unsafe_allow_html=True)
            if not df_xo.empty:
                df_rsi = get_rsi_alerts(df_xo.sort_values("Valoare_EUR", ascending=False)["Simbol"].tolist())
                if not df_rsi.empty: st.dataframe(df_rsi, use_container_width=True, hide_index=True, height=280)
                else: st.info("Se calculează indicatorii RSI...")
