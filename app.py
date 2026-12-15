import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import zipfile, io, os
import yfinance as yf

st.set_page_config(page_title="NEXUS // XTB & Kraken HUD", page_icon="💠", layout="wide")

# CSS FUTURIST: CYBER-HUD, COLȚURI TEȘITE, NEON GLOW & GLASSMORPHISM
st.markdown("""
<style>
@import url('https://googleapis.com');

.stApp {
    background: radial-gradient(circle at 15% 15%, #0D1B3E 0%, #050811 55%, #020308 100%);
    color: #E0F2FE !important;
    font-family: 'Rajdhani', sans-serif;
}
header[data-testid="stHeader"] { background: transparent; }
section[data-testid="stSidebar"] {
    background: rgba(6, 12, 26, 0.92) !important;
    border-right: 1px solid rgba(0, 243, 255, 0.25);
    box-shadow: 4px 0 25px rgba(0, 243, 255, 0.08);
}

/* CARDURI KPI CU COLȚURI TEȘITE SCI-FI */
div[data-testid="stMetric"] {
    background: linear-gradient(135deg, rgba(13, 25, 52, 0.75) 0%, rgba(6, 12, 28, 0.9) 100%);
    border: 1px solid rgba(0, 243, 255, 0.35);
    border-left: 4px solid #00F3FF;
    clip-path: polygon(0 0, calc(100% - 16px) 0, 100% 16px, 100% 100%, 16px 100%, 0 calc(100% - 16px));
    padding: 16px 20px;
    box-shadow: 0 0 20px rgba(0, 243, 255, 0.12);
    transition: all 0.25s ease-in-out;
}
div[data-testid="stMetric"]:hover {
    border-color: #FF007F;
    border-left-color: #FF007F;
    box-shadow: 0 0 25px rgba(255, 0, 127, 0.25);
    transform: translateY(-2px);
}
div[data-testid="stMetricLabel"] * {
    font-family: 'Orbitron', sans-serif !important;
    color: #7DD3FC !important;
    font-size: 0.72rem !important;
    letter-spacing: 0.12em;
}
div[data-testid="stMetricValue"] * {
    font-family: 'Orbitron', sans-serif !important;
    color: #FFFFFF !important;
    font-size: 1.65rem !important;
    text-shadow: 0 0 12px rgba(0, 243, 255, 0.55);
}

/* BARA DE SUS TIP COMMAND CENTER */
.hud-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: linear-gradient(90deg, rgba(0, 243, 255, 0.12) 0%, rgba(10, 18, 38, 0.85) 50%, rgba(255, 0, 127, 0.12) 100%);
    border: 1px solid rgba(0, 243, 255, 0.4);
    clip-path: polygon(18px 0, calc(100% - 18px) 0, 100% 50%, calc(100% - 18px) 100%, 18px 100%, 0 50%);
    padding: 14px 32px;
    margin-bottom: 22px;
    box-shadow: 0 0 30px rgba(0, 243, 255, 0.15);
}
.hud-title {
    font-family: 'Orbitron', sans-serif;
    font-size: 1.25rem;
    font-weight: 900;
    letter-spacing: 2.5px;
    background: linear-gradient(90deg, #00F3FF, #FFFFFF, #FF007F);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}
.hud-pill {
    font-family: 'Orbitron', sans-serif;
    font-size: 0.75rem;
    color: #00F3FF;
    border: 1px solid #00F3FF;
    background: rgba(0, 243, 255, 0.1);
    padding: 4px 14px;
    box-shadow: 0 0 12px rgba(0, 243, 255, 0.4);
}
.section-tag {
    font-family: 'Orbitron', sans-serif;
    font-size: 0.8rem;
    color: #00F3FF;
    letter-spacing: 1.5px;
    border-bottom: 1px solid rgba(0, 243, 255, 0.3);
    padding-bottom: 4px;
    margin-bottom: 8px;
}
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
            try: op.append({"Platformă": "XTB", "Instrument": p[1], "Simbol": p[2], "Categorie": p[3] or "ETF/STOCK",
                            "Cantitate": float(p[5] or 0), "Valoare_EUR": float(p[6] or 0), "Profit_EUR": float(p[13] or 0)})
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
        pos.append({"Platformă": "Kraken", "Instrument": f"Kraken {a}", "Simbol": a, "Categorie": "FIAT" if a == "EUR" else "CRYPTO",
                    "Cantitate": qty, "Valoare_EUR": val, "Profit_EUR": 0.0})
    return pd.DataFrame(pos)

def save_and_load(files):
    usd_eur = get_usd_to_eur()
    xo, xc, xcl, kp, items = [], [], [], [], []
    for f in files:
        if f.name.lower().endswith(".zip"):
            with zipfile.ZipFile(f, "r") as z:
                items.extend([(n.lower(), z.read(n)) for n in z.namelist() if not n.startswith("__MACOSX") and not n.endswith("/")])
        else: items.append((f.name.lower(), f.getvalue()))

    for name, raw in items:
        if name.endswith((".xlsx", ".xls")):
            xls = pd.ExcelFile(io.BytesIO(raw))
            lines = [",".join(["" if pd.isna(v) else str(v).strip() for v in r]) for s in xls.sheet_names for _, r in pd.read_excel(xls, s, header=None).iterrows()]
            o, c, cl = parse_xtb(lines)
            xo.append(o); xc.append(c); xcl.append(cl)
        elif name.endswith(".csv"):
            txt = raw.decode("utf-8-sig", errors="replace")
            if "Open Positions" in txt or "Account number" in txt[:1000]:
                o, c, cl = parse_xtb(txt.splitlines())
                xo.append(o); xc.append(c); xcl.append(cl)
            elif "txid" in txt[:500]:
                kp.append(parse_kraken(txt, usd_eur))

    (pd.concat(xo, ignore_index=True) if xo else pd.DataFrame()).to_pickle(f"{DATA_DIR}/xo.pkl")
    (pd.concat(xc, ignore_index=True) if xc else pd.DataFrame()).to_pickle(f"{DATA_DIR}/xc.pkl")
    (pd.concat(xcl, ignore_index=True) if xcl else pd.DataFrame()).to_pickle(f"{DATA_DIR}/xcl.pkl")
    (pd.concat(kp, ignore_index=True) if kp else pd.DataFrame()).to_pickle(f"{DATA_DIR}/kp.pkl")

def load_saved():
    if os.path.exists(f"{DATA_DIR}/xo.pkl"):
        return (pd.read_pickle(f"{DATA_DIR}/xo.pkl"), pd.read_pickle(f"{DATA_DIR}/xc.pkl"),
                pd.read_pickle(f"{DATA_DIR}/xcl.pkl"), pd.read_pickle(f"{DATA_DIR}/kp.pkl"))
    return pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

with st.sidebar:
    st.markdown('<div class="section-tag">💠 DATA UPLINK</div>', unsafe_allow_html=True)
    files = st.file_uploader("Sync .zip / .csv / .xlsx", type=["zip", "csv", "xlsx"], accept_multiple_files=True)
    if files:
        save_and_load(files)
        st.success("UPLINK COMPLETE")
    filtru = st.selectbox("SECTOR", ["Toate (XTB + Kraken)", "Doar XTB", "Doar Kraken"])
    if os.path.exists(f"{DATA_DIR}/xo.pkl"):
        if st.button("PURGE MEMORY", use_container_width=True):
            for fn in os.listdir(DATA_DIR): os.remove(os.path.join(DATA_DIR, fn))
            st.rerun()

df_xo, df_xc, df_xcl, df_kp = load_saved()
has_data = not df_xo.empty or not df_kp.empty

st.markdown(f'<div class="hud-header"><div class="hud-title">NEXUS // XTB & KRAKEN QUANTUM HUD</div><div class="hud-pill">{"● ONLINE // DATA LOCKED" if has_data else "○ STANDBY"}</div></div>', unsafe_allow_html=True)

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
    c1.metric("TOTAL NET WORTH", f"€ {v_tot:,.2f}", "CORE MATRIX")
    c2.metric("XTB EQUITIES", f"€ {v_xtb:,.2f}", f"{p_open:+.2f} € OPEN P/L")
    c3.metric("KRAKEN VAULT", f"€ {v_krk:,.2f}", "LIVE FEED")
    c4.metric("YIELD + REALIZED", f"€ {(p_closed + div_net):,.2f}", f"DIV: € {div_net:.2f}")

    st.write("")
    r2_1, r2_2 = st.columns([2.2, 1])
    with r2_1:
        fig_div = go.Figure()
        if not df_xc.empty:
            d = df_xc[df_xc["Tip"].isin(["Dividend", "Withholding tax"])].copy()
            if not d.empty:
                d["Luna"] = d["Data"].dt.to_period("M").astype(str)
                g = d.groupby("Luna")["Suma_EUR"].sum().reset_index()
                fig_div.add_trace(go.Scatter(
                    x=g["Luna"], y=g["Suma_EUR"], mode="lines+markers+text",
                    line=dict(color="#00F3FF", width=3, shape="spline"),
                    marker=dict(size=8, color="#FF007F", line=dict(color="#00F3FF", width=2)),
                    fill="tozeroy", fillcolor="rgba(0, 243, 255, 0.12)",
                    text=[f"€{v:.2f}" for v in g["Suma_EUR"]], textposition="top center"
                ))
        fig_div.update_layout(title="FLUX DIVIDENDE NETE (HOLOGRAM)", paper_bgcolor="rgba(10,18,38,0.65)", plot_bgcolor="rgba(5,8,17,0.4)", font_color="#E0F2FE", height=320, margin=dict(l=15,r=15,t=45,b=15), xaxis=dict(showgrid=True, gridcolor="rgba(0,243,255,0.1)"), yaxis=dict(gridcolor="rgba(0,243,255,0.1)", tickprefix="€"))
        st.plotly_chart(fig_div, use_container_width=True)

    with r2_2:
        if not df_all.empty:
            cat = df_all.groupby("Categorie")["Valoare_EUR"].sum().reset_index()
            fig_rad = go.Figure(go.Scatterpolar(
                r=cat["Valoare_EUR"], theta=cat["Categorie"], fill="toself",
                fillcolor="rgba(255, 0, 127, 0.25)", line=dict(color="#FF007F", width=2.5),
                marker=dict(color="#00F3FF", size=7)
            ))
            fig_rad.update_layout(
                title="RADAR EXPUNERE ACTIVE", paper_bgcolor="rgba(10,18,38,0.65)", font_color="#E0F2FE", height=320,
                polar=dict(bgcolor="rgba(5,8,17,0.6)", radialaxis=dict(visible=True, gridcolor="rgba(0,243,255,0.2)", color="#7DD3FC"), angularaxis=dict(gridcolor="rgba(0,243,255,0.2)", color="#00F3FF")),
                margin=dict(l=30,r=30,t=45,b=20)
            )
            st.plotly_chart(fig_rad, use_container_width=True)

    r3_1, r3_2, r3_3 = st.columns([1.2, 1.5, 0.9])
    with r3_1:
        if not df_all.empty:
            top = df_all.sort_values("Valoare_EUR", ascending=False).head(7)
            fig_top = go.Figure(go.Bar(
                y=top["Simbol"][::-1], x=top["Valoare_EUR"][::-1], orientation="h",
                marker=dict(color=["#00F3FF" if p=="XTB" else "#FF007F" for p in top["Platformă"][::-1]]),
                text=[f"€{v:.0f}" for v in top["Valoare_EUR"][::-1]], textposition="outside"
            ))
            fig_top.update_layout(title="TOP NODURI PORTOFOLIU", paper_bgcolor="rgba(10,18,38,0.65)", plot_bgcolor="rgba(5,8,17,0.4)", font_color="#E0F2FE", height=300, margin=dict(l=15,r=35,t=40,b=15), xaxis=dict(gridcolor="rgba(0,243,255,0.1)", tickprefix="€"), yaxis=dict(showgrid=False))
            st.plotly_chart(fig_top, use_container_width=True)

    with r3_2:
        st.markdown('<div class="section-tag">MATRICE POZIȚII ACTIVE</div>', unsafe_allow_html=True)
        if not df_all.empty:
            disp = df_all[["Platformă", "Instrument", "Simbol", "Cantitate", "Valoare_EUR", "Profit_EUR"]].sort_values("Valoare_EUR", ascending=False).copy()
            disp["Valoare_EUR"] = disp["Valoare_EUR"].map("€ {:,.2f}".format)
            disp["Profit_EUR"] = disp["Profit_EUR"].map("{:+.2f} €".format)
            st.dataframe(disp, use_container_width=True, hide_index=True, height=255)

    with r3_3:
        pct = (v_xtb / v_tot * 100) if v_tot > 0 else 0
        fig_g = go.Figure(go.Indicator(
            mode="gauge+number", value=pct, number={"suffix": "%", "font": {"color": "#00F3FF", "size": 30}},
            title={"text": "BALANȚĂ XTB / KRAKEN", "font": {"color": "#E0F2FE", "size": 13}},
            gauge={
                "axis": {"range": (0, 100), "tickcolor": "#7DD3FC"},
                "bar": {"color": "#00F3FF"},
                "bgcolor": "rgba(5,8,17,0.8)",
                "borderwidth": 1, "bordercolor": "#FF007F",
                 "steps": [{"range": (0, 100), "color": "rgba(255, 0, 127, 0.2)"}]
            }
        ))
        fig_g.update_layout(paper_bgcolor="rgba(10,18,38,0.65)", font_color="#E0F2FE", height=300, margin=dict(l=20,r=20,t=45,b=15))
        st.plotly_chart(fig_g, use_container_width=True)

else:
    st.info("💠 Inițializează sistemul încărcând arhiva `.zip` din panoul lateral stâng.")
