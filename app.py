import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import zipfile, io, os
import yfinance as yf

st.set_page_config(page_title="NEXUS PRO // XTB & Kraken Terminal", page_icon="⚡", layout="wide")

st.markdown("""
<style>
@import url('https://googleapis.com');

.stApp { background: radial-gradient(circle at 20% 10%, #101A33 0%, #090C12 55%, #05070B 100%); color: #E5E7EB !important; font-family: 'Inter', sans-serif; }
header[data-testid="stHeader"] { background: rgba(9, 12, 18, 0.85); border-bottom: 1px solid rgba(0, 243, 255, 0.2); }
section[data-testid="stSidebar"] { background: linear-gradient(180deg, #0D121D 0%, #080B11 100%) !important; border-right: 1px solid rgba(0, 243, 255, 0.25); }
section[data-testid="stSidebar"] div.stButton > button:first-child { background: linear-gradient(90deg, #FF5722 0%, #FF784E 100%) !important; color: #FFFFFF !important; font-family: 'Orbitron', sans-serif !important; font-size: 0.78rem !important; letter-spacing: 1px; border: none !important; clip-path: polygon(0 0, calc(100% - 12px) 0, 100% 12px, 100% 100%, 12px 100%, 0 calc(100% - 12px)); padding: 0.65rem 1rem !important; box-shadow: 0 0 18px rgba(255, 87, 34, 0.45); }
div[data-testid="stMetric"] { background: linear-gradient(135deg, rgba(18, 24, 38, 0.85) 0%, rgba(10, 14, 22, 0.95) 100%); border: 1px solid rgba(0, 243, 255, 0.3); border-left: 3px solid #FF5722; clip-path: polygon(0 0, calc(100% - 14px) 0, 100% 14px, 100% 100%, 14px 100%, 0 calc(100% - 14px)); padding: 14px 18px; }
div[data-testid="stMetricLabel"] * { font-family: 'Orbitron', sans-serif !important; color: #8B9BB4 !important; font-size: 0.7rem !important; letter-spacing: 0.1em; }
div[data-testid="stMetricValue"] * { font-family: 'JetBrains Mono', monospace !important; color: #FFFFFF !important; font-size: 1.55rem !important; font-weight: 700 !important; text-shadow: 0 0 10px rgba(0, 243, 255, 0.4); }
.nexus-topbar { display: flex; justify-content: space-between; align-items: center; background: linear-gradient(90deg, rgba(255, 87, 34, 0.14) 0%, rgba(15, 21, 34, 0.9) 50%, rgba(0, 243, 255, 0.14) 100%); border: 1px solid rgba(0, 243, 255, 0.35); clip-path: polygon(16px 0, calc(100% - 16px) 0, 100% 50%, calc(100% - 16px) 100%, 16px 100%, 0 50%); padding: 12px 28px; margin-bottom: 16px; }
.nexus-logo { font-family: 'Orbitron', sans-serif; font-weight: 800; font-size: 1.05rem; letter-spacing: 2px; color: #FFFFFF; }
.nexus-logo .orange { color: #FF5722; }
.nexus-logo .cyan { color: #00F3FF; }
.nexus-status { font-family: 'Orbitron', sans-serif; background: rgba(0, 200, 5, 0.12); color: #00FF66; border: 1px solid #00FF66; padding: 4px 14px; font-size: 0.72rem; font-weight: 700; }
.hud-label { font-family: 'Orbitron', sans-serif; font-size: 0.75rem; font-weight: 700; color: #00F3FF; letter-spacing: 1.5px; border-left: 3px solid #FF5722; padding-left: 8px; margin-bottom: 8px; }
</style>
""", unsafe_allow_html=True)

DATA_DIR = "saved_portfolio"
os.makedirs(DATA_DIR, exist_ok=True)

@st.cache_data(ttl=3600)
def get_usd_to_eur():
    try: return 1.0 / yf.Ticker("EURUSD=X").fast_info["last_price"]
    except: return 0.92

@st.cache_data(ttl=600)
def get_crypto_prices(symbols):
    eur_rate = get_usd_to_eur()
    prices = {"EUR": 1.0, "USDC": eur_rate, "USDT": eur_rate}
    for s in [x for x in symbols if x not in prices]:
        try: prices[s] = float(yf.Ticker(f"{s}-EUR").fast_info["last_price"])
        except: prices[s] = 0.0
    return prices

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
            try: op.append({"Platformă": "XTB", "Instrument": p[1], "Simbol": p[2], "Categorie": p[3] or "ETF/STOCK", "Cantitate": float(p[5] or 0), "Valoare_EUR": float(p[6] or 0), "Profit_EUR": float(p[13] or 0)})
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

def parse_kraken(text, usd_to_eur):
    df = pd.read_csv(io.StringIO(text)).sort_values("time")
    holdings = {}
    for _, r in df.iterrows():
        if str(r["type"]) in ["hybridearnwithdrawal", "hybridearndeposit"]: continue
        a = str(r["asset"]).strip()
        holdings[a] = holdings.get(a, 0.0) + float(r["amount"]) - float(r["fee"])
    active = {k: v for k, v in holdings.items() if v > 1e-6}
    prices = get_crypto_prices(list(active.keys()))
    pos = []
    for a, qty in active.items():
        val = qty * prices.get(a, 0.0)
        if val == 0.0:
            sub = df[df["asset"] == a]
            if not sub.empty and pd.notna(sub.iloc[-1]["balanceusd"]): val = float(sub.iloc[-1]["balanceusd"]) * usd_to_eur
        pos.append({"Platformă": "Kraken", "Instrument": f"Kraken {a}", "Simbol": a, "Categorie": "FIAT" if a == "EUR" else "CRYPTO", "Cantitate": qty, "Valoare_EUR": val, "Profit_EUR": 0.0})
    return pd.DataFrame(pos)

def save_and_load(files):
    usd_eur = get_usd_to_eur()
    xo, xc, xcl, kp, items = [], [], [], [], []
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
            elif "txid" in txt[:500]: kp.append(parse_kraken(txt, usd_eur))
    (pd.concat(xo, ignore_index=True) if xo else pd.DataFrame()).to_pickle(f"{DATA_DIR}/xo.pkl")
    (pd.concat(xc, ignore_index=True) if xc else pd.DataFrame()).to_pickle(f"{DATA_DIR}/xc.pkl")
    (pd.concat(xcl, ignore_index=True) if xcl else pd.DataFrame()).to_pickle(f"{DATA_DIR}/xcl.pkl")
    (pd.concat(kp, ignore_index=True) if kp else pd.DataFrame()).to_pickle(f"{DATA_DIR}/kp.pkl")

def load_saved():
    if os.path.exists(f"{DATA_DIR}/xo.pkl"):
        return pd.read_pickle(f"{DATA_DIR}/xo.pkl"), pd.read_pickle(f"{DATA_DIR}/xc.pkl"), pd.read_pickle(f"{DATA_DIR}/xcl.pkl"), pd.read_pickle(f"{DATA_DIR}/kp.pkl")
    return pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

with st.sidebar:
    st.markdown('<div class="hud-label">⚡ NEXUS COMMAND</div>', unsafe_allow_html=True)
    if st.button("⚡ LIVE SYNC UPLINK", use_container_width=True):
        st.cache_data.clear(); st.rerun()
    st.markdown("---")
    sectiune = st.radio("NAVIGARE", ["📊 Terminal Principal", "📋 Registru Orderbook", "💰 Dividende & Cashflow"], label_visibility="collapsed")
    st.markdown("---")
    st.caption("DATA INGESTION (.ZIP / .CSV / .XLSX)")
    files = st.file_uploader("Upload", type=["zip", "csv", "xlsx"], accept_multiple_files=True, label_visibility="collapsed")
    if files:
        save_and_load(files); st.success("SYSTEM LOCKED!")
    filtru = st.selectbox("SECTOR", ["Toate (XTB + Kraken)", "Doar XTB", "Doar Kraken"])
    if os.path.exists(f"{DATA_DIR}/xo.pkl"):
        if st.button("🗑️ Purge Memory", use_container_width=True):
            for fn in os.listdir(DATA_DIR): os.remove(os.path.join(DATA_DIR, fn))
            st.rerun()

df_xo, df_xc, df_xcl, df_kp = load_saved()
has_data = not df_xo.empty or not df_kp.empty
st.markdown(f'<div class="nexus-topbar"><div class="nexus-logo"><span class="orange">XTB</span> // <span class="cyan">KRAKEN</span> QUANTUM TERMINAL</div><div class="nexus-status">{"● ONLINE // DATA LOCKED" if has_data else "○ STANDBY"}</div></div>', unsafe_allow_html=True)

if has_data:
    df_all = pd.concat([df_xo, df_kp], ignore_index=True)
    if filtru == "Doar XTB" and not df_all.empty: df_all = df_all[df_all["Platformă"] == "XTB"]
    elif filtru == "Doar Kraken" and not df_all.empty: df_all = df_all[df_all["Platformă"] == "Kraken"]
    v_xtb = df_xo["Valoare_EUR"].sum() if not df_xo.empty else 0.0
    v_krk = df_kp["Valoare_EUR"].sum() if not df_kp.empty else 0.0
    v_tot = v_xtb + v_krk
    p_open = df_xo["Profit_EUR"].sum() if not df_xo.empty else 0.0
    p_closed = df_xcl["Profit_EUR"].sum() if not df_xcl.empty else 0.0
    div_net = df_xc[df_xc["Tip"].isin(["Dividend", "Withholding tax"])]["Suma_EUR"].sum() if not df_xc.empty else 0.0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("TOTAL NET WORTH", f"€ {v_tot:,.2f}", "EUR CORE")
    c2.metric("XTB EQUITIES", f"€ {v_xtb:,.2f}", f"{p_open:+.2f} € OPEN")
    c3.metric("KRAKEN VAULT", f"€ {v_krk:,.2f}", "LIVE FEED")
    c4.metric("YIELD + REALIZED", f"€ {(p_closed + div_net):,.2f}", f"DIV: € {div_net:.2f}")
    st.write("")

    if sectiune == "📊 Terminal Principal":
        top_left, top_right = st.columns((2.2, 1))
        with top_left:
            fig_main = go.Figure()
            if not df_all.empty:
                df_s = df_all.sort_values("Valoare_EUR", ascending=False)
                colors = ["#00FF66" if p >= 0 else "#FF5722" for p in df_s["Profit_EUR"]]
                fig_main.add_trace(go.Bar(x=df_s["Simbol"], y=df_s["Valoare_EUR"], marker=dict(color=colors, line=dict(color="#00F3FF", width=0.6)), text=[f"€{v:.0f}" for v in df_s["Valoare_EUR"]], textposition="outside"))
            fig_main.update_layout(title="VALOARE POZIȚII & RANDAMENT", paper_bgcolor="rgba(16, 22, 36, 0.75)", plot_bgcolor="rgba(8, 11, 18, 0.6)", font_color="#E5E7EB", height=330, margin=dict(l=15, r=15, t=40, b=20), xaxis=dict(showgrid=True, gridcolor="rgba(0, 243, 255, 0.08)"), yaxis=dict(showgrid=True, gridcolor="rgba(0, 243, 255, 0.08)", tickprefix="€"))
            st.plotly_chart(fig_main, use_container_width=True)
        with top_right:
            fig_div = go.Figure()
            if not df_xc.empty:
                d = df_xc[df_xc["Tip"].isin(["Dividend", "Withholding tax"])].copy()
                if not d.empty:
                    d["Luna"] = d["Data"].dt.to_period("M").astype(str)
                    g = d.groupby("Luna")["Suma_EUR"].sum().reset_index()
                    fig_div.add_trace(go.Scatter(x=g["Luna"], y=g["Suma_EUR"], mode="lines+markers", line=dict(color="#FF5722", width=2.5, shape="spline"), marker=dict(color="#00F3FF", size=7), fill="tozeroy", fillcolor="rgba(255, 87, 34, 0.16)"))
            fig_div.update_layout(title="FLUX DIVIDENDE HOLOGRAM (€)", paper_bgcolor="rgba(16, 22, 36, 0.75)", plot_bgcolor="rgba(8, 11, 18, 0.6)", font_color="#E5E7EB", height=330, margin=dict(l=15, r=15, t=40, b=20), xaxis=dict(showgrid=False), yaxis=dict(gridcolor="rgba(0, 243, 255, 0.08)", tickprefix="€"))
            st.plotly_chart(fig_div, use_container_width=True)

        bot_left, bot_right = st.columns((2.2, 1))
        with bot_left:
            st.markdown('<div class="hud-label">MATRICE POZIȚII ACTIVE (ORDERBOOK)</div>', unsafe_allow_html=True)
            if not df_all.empty:
                disp = df_all[["Platformă", "Simbol", "Instrument", "Categorie", "Cantitate", "Valoare_EUR", "Profit_EUR"]].sort_values("Valoare_EUR", ascending=False).copy()
                disp["Valoare_EUR"] = disp["Valoare_EUR"].map("€ {:,.2f}".format)
                disp["Profit_EUR"] = disp["Profit_EUR"].map("{:+.2f} €".format)
                st.dataframe(disp, use_container_width=True, hide_index=True, height=250)
        with bot_right:
            if not df_all.empty:
                cat = df_all.groupby("Categorie")["Valoare_EUR"].sum().reset_index()
                fig_rad = go.Figure(go.Scatterpolar(r=cat["Valoare_EUR"], theta=cat["Categorie"], fill="toself", fillcolor="rgba(0, 243, 255, 0.2)", line=dict(color="#00F3FF", width=2.5), marker=dict(color="#FF5722", size=7)))
                fig_rad.update_layout(title="RADAR STRUCTURĂ ACTIVE", paper_bgcolor="rgba(16, 22, 36, 0.75)", font_color="#E5E7EB", height=285, polar=dict(bgcolor="rgba(8, 11, 18, 0.6)", radialaxis=dict(visible=True, gridcolor="rgba(0, 243, 255, 0.2)", color="#8B9BB4"), angularaxis=dict(gridcolor="rgba(0, 243, 255, 0.2)", color="#FF5722")), margin=dict(l=30, r=30, t=40, b=15))
                st.plotly_chart(fig_rad, use_container_width=True)

    elif sectiune == "📋 Registru Orderbook":
        st.markdown('<div class="hud-label">REGISTRU COMPLET DEȚINERI</div>', unsafe_allow_html=True)
        if not df_all.empty:
            st.dataframe(df_all.sort_values("Valoare_EUR", ascending=False), use_container_width=True, hide_index=True, height=520)

    elif sectiune == "💰 Dividende & Cashflow":
        st.markdown('<div class="hud-label">ISTORIC OPERAȚIUNI CASH & DIVIDENDE XTB</div>', unsafe_allow_html=True)
        if not df_xc.empty:
            st.dataframe(df_xc.sort_values("Data", ascending=False), use_container_width=True, hide_index=True, height=520)

else:
    st.info("⚡ Folosește meniul din stânga pentru a încărca arhiva `.zip` (sau fișierele `.csv` / `.xlsx`) din XTB și Kraken.")
