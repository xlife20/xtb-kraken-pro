import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import zipfile, io, os
import yfinance as yf

st.set_page_config(page_title="XTB & Kraken Pro Terminal", page_icon="🟠", layout="wide")

st.markdown("""
<style>
.stApp { background-color: #0B0E14; color: #E5E7EB !important; font-family: sans-serif; }
header[data-testid="stHeader"] { background-color: #0B0E14; border-bottom: 1px solid #1E232D; }
section[data-testid="stSidebar"] { background-color: #11151E !important; border-right: 1px solid #1E232D; }
section[data-testid="stSidebar"] div.stButton > button:first-child { background-color: #FF5722 !important; color: #FFFFFF !important; border: none !important; border-radius: 6px !important; font-weight: 700 !important; padding: 0.6rem 1rem !important; box-shadow: 0 4px 14px rgba(255, 87, 34, 0.35); }
div[data-testid="stMetric"] { background-color: #12161F; border: 1px solid #1E232D; border-radius: 6px; padding: 12px 16px; }
div[data-testid="stMetricLabel"] * { color: #8B949E !important; font-size: 0.75rem !important; text-transform: uppercase; }
div[data-testid="stMetricValue"] * { color: #FFFFFF !important; font-size: 1.5rem !important; font-weight: 700 !important; }
.pro-topbar { display: flex; justify-content: space-between; align-items: center; background-color: #12161F; border: 1px solid #1E232D; border-radius: 6px; padding: 10px 20px; margin-bottom: 14px; }
.pro-logo { font-weight: 700; font-size: 1.05rem; color: #FFFFFF; }
.pro-logo span { color: #FF5722; }
.pro-badge-green { background-color: rgba(0, 200, 5, 0.12); color: #00C805; border: 1px solid rgba(0, 200, 5, 0.4); padding: 3px 12px; border-radius: 14px; font-size: 0.78rem; font-weight: 600; }
.panel-header { font-size: 0.8rem; font-weight: 600; color: #8B949E; text-transform: uppercase; margin-bottom: 6px; }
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
    st.markdown("### 🟠 PRO TERMINAL")
    if st.button("⚡ SINCRONIZARE LIVE", use_container_width=True):
        st.cache_data.clear(); st.rerun()
    st.markdown("---")
    sectiune = st.radio("MENIU", ["📊 Terminal Principal", "📋 Registru Poziții", "💰 Dividende & Cashflow"], label_visibility="collapsed")
    st.markdown("---")
    st.caption("IMPORT RAPOARTE (.ZIP / .CSV / .XLSX)")
    files = st.file_uploader("Upload", type=["zip", "csv", "xlsx"], accept_multiple_files=True, label_visibility="collapsed")
    if files:
        save_and_load(files); st.success("Date salvate!")
    filtru = st.selectbox("FILTRU CONT", ["Toate (XTB + Kraken)", "Doar XTB", "Doar Kraken"])
    if os.path.exists(f"{DATA_DIR}/xo.pkl"):
        if st.button("🗑️ Resetează Memoria", use_container_width=True):
            for fn in os.listdir(DATA_DIR): os.remove(os.path.join(DATA_DIR, fn))
            st.rerun()

df_xo, df_xc, df_xcl, df_kp = load_saved()
has_data = not df_xo.empty or not df_kp.empty
st.markdown(f'<div class="pro-topbar"><div class="pro-logo"><span>XTB</span> // <span>KRAKEN</span> PRO WORKSPACE</div><div class="pro-badge-green">{"● PORTOFOLIU ACTIV" if has_data else "○ AȘTEAPTĂ FIȘIERE"}</div></div>', unsafe_allow_html=True)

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
    c1.metric("BALANȚĂ TOTALĂ", f"€ {v_tot:,.2f}", "EUR")
    c2.metric("CONT XTB", f"€ {v_xtb:,.2f}", f"{p_open:+.2f} €")
    c3.metric("CONT KRAKEN", f"€ {v_krk:,.2f}", "LIVE")
    c4.metric("PROFIT + DIVIDENDE", f"€ {(p_closed + div_net):,.2f}", f"DIV: € {div_net:.2f}")
    st.write("")

    if sectiune == "📊 Terminal Principal":
        top_left, top_right = st.columns([2.2, 1])
        with top_left:
            fig_main = go.Figure()
            if not df_all.empty:
                df_s = df_all.sort_values("Valoare_EUR", ascending=False)
                colors = ["#00C805" if p >= 0 else "#FF5722" for p in df_s["Profit_EUR"]]
                fig_main.add_trace(go.Bar(x=df_s["Simbol"], y=df_s["Valoare_EUR"], marker_color=colors, text=[f"€{v:.0f}" for v in df_s["Valoare_EUR"]], textposition="outside"))
            fig_main.update_layout(title="VALOARE POZIȚII & RANDAMENT", paper_bgcolor="#12161F", plot_bgcolor="#0B0E14", font_color="#E5E7EB", height=330, margin=dict(l=15, r=15, t=40, b=20), xaxis=dict(showgrid=True, gridcolor="#1E232D"), yaxis=dict(showgrid=True, gridcolor="#1E232D", tickprefix="€"))
            st.plotly_chart(fig_main, use_container_width=True)
        with top_right:
            fig_div = go.Figure()
            if not df_xc.empty:
                d = df_xc[df_xc["Tip"].isin(["Dividend", "Withholding tax"])].copy()
                if not d.empty:
                    d["Luna"] = d["Data"].dt.to_period("M").astype(str)
                    g = d.groupby("Luna")["Suma_EUR"].sum().reset_index()
                    fig_div.add_trace(go.Scatter(x=g["Luna"], y=g["Suma_EUR"], mode="lines+markers", line=dict(color="#FF5722", width=2.5), marker=dict(color="#00C805", size=6), fill="tozeroy", fillcolor="rgba(255, 87, 34, 0.15)"))
            fig_div.update_layout(title="FLUX DIVIDENDE LUNARE (€)", paper_bgcolor="#12161F", plot_bgcolor="#0B0E14", font_color="#E5E7EB", height=330, margin=dict(l=15, r=15, t=40, b=20), xaxis=dict(showgrid=False), yaxis=dict(gridcolor="#1E232D", tickprefix="€"))
            st.plotly_chart(fig_div, use_container_width=True)

        bot_left, bot_right = st.columns((2.2, 1))
        with bot_left:
            st.markdown('<div class="panel-header">REGISTRU POZIȚII DESCHISE</div>', unsafe_allow_html=True)
            if not df_all.empty:
                disp = df_all[["Platformă", "Simbol", "Instrument", "Categorie", "Cantitate", "Valoare_EUR", "Profit_EUR"]].sort_values("Valoare_EUR", ascending=False).copy()
                disp["Valoare_EUR"] = disp["Valoare_EUR"].map("€ {:,.2f}".format)
                disp["Profit_EUR"] = disp["Profit_EUR"].map("{:+.2f} €".format)
                st.dataframe(disp, use_container_width=True, hide_index=True, height=250)
        with bot_right:
            if not df_all.empty:
                cat = df_all.groupby("Categorie")["Valoare_EUR"].sum().reset_index()
                fig_pie = go.Figure(go.Pie(labels=cat["Categorie"], values=cat["Valoare_EUR"], hole=0.65, marker=dict(colors=["#FF5722", "#00C805", "#3B82F6", "#F59E0B", "#8B5CF6"], line=dict(color="#12161F", width=2))))
                fig_pie.update_layout(title="STRUCTURĂ ACTIVE", paper_bgcolor="#12161F", font_color="#E5E7EB", height=285, margin=dict(l=10, r=10, t=38, b=10), annotations=[dict(text=f"€{v_tot:,.0f}", x=0.5, y=0.5, font_size=14, font_color="#FFFFFF", showarrow=False)])
                st.plotly_chart(fig_pie, use_container_width=True)

    elif sectiune == "📋 Registru Poziții":
        st.markdown('<div class="panel-header">TOATE POZIȚIILE DIN PORTOFOLIU</div>', unsafe_allow_html=True)
        if not df_all.empty:
            st.dataframe(df_all.sort_values("Valoare_EUR", ascending=False), use_container_width=True, hide_index=True, height=520)

    elif sectiune == "💰 Dividende & Cashflow":
        st.markdown('<div class="panel-header">ISTORIC OPERAȚIUNI CASH & DIVIDENDE XTB</div>', unsafe_allow_html=True)
        if not df_xc.empty:
            st.dataframe(df_xc.sort_values("Data", ascending=False), use_container_width=True, hide_index=True, height=520)

else:
    st.info("🟠 Folosește panoul din stânga pentru a încărca arhiva `.zip` (sau fișierele `.csv` / `.xlsx`) din XTB și Kraken.")
