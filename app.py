import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import zipfile, io, os
import yfinance as yf

st.set_page_config(page_title="XTB & Kraken Pro", page_icon="⚡", layout="wide")

st.markdown("""
<style>
    .stApp { background-color: #080C16; color: #F8FAFC !important; }
    header[data-testid="stHeader"] { background-color: rgba(8, 12, 22, 0.85); }
    section[data-testid="stSidebar"] { background-color: #0B1120 !important; border-right: 1px solid #1E293B; }
    div[data-testid="stMetric"] { background-color: #0F172A; border: 1px solid #1E293B; border-radius: 12px; padding: 15px 18px; }
    div[data-testid="stMetric"]:hover { border-color: #38BDF8; }
    div[data-testid="stMetricLabel"] * { color: #94A3B8 !important; font-size: 0.82rem !important; text-transform: uppercase; }
    div[data-testid="stMetricValue"] * { color: #FFFFFF !important; font-size: 1.7rem !important; font-weight: 700 !important; }
    .top-bar { display: flex; justify-content: space-between; align-items: center; background: #0F172A; border: 1px solid #1E293B; border-radius: 12px; padding: 12px 22px; margin-bottom: 18px; }
    .brand-title { font-size: 1.2rem; font-weight: 700; color: #38BDF8; }
    .status-badge { background: rgba(16,185,129,0.15); color: #10B981; border: 1px solid #10B981; padding: 3px 12px; border-radius: 20px; font-size: 0.8rem; font-weight: 600; }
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

    df_xo = pd.concat(xo, ignore_index=True) if xo else pd.DataFrame()
    df_xc = pd.concat(xc, ignore_index=True) if xc else pd.DataFrame()
    df_xcl = pd.concat(xcl, ignore_index=True) if xcl else pd.DataFrame()
    df_kp = pd.concat(kp, ignore_index=True) if kp else pd.DataFrame()

    # Salvăm permanent pe disc
    df_xo.to_pickle(f"{DATA_DIR}/xo.pkl")
    df_xc.to_pickle(f"{DATA_DIR}/xc.pkl")
    df_xcl.to_pickle(f"{DATA_DIR}/xcl.pkl")
    df_kp.to_pickle(f"{DATA_DIR}/kp.pkl")

def load_saved():
    if os.path.exists(f"{DATA_DIR}/xo.pkl"):
        return (pd.read_pickle(f"{DATA_DIR}/xo.pkl"), pd.read_pickle(f"{DATA_DIR}/xc.pkl"),
                pd.read_pickle(f"{DATA_DIR}/xcl.pkl"), pd.read_pickle(f"{DATA_DIR}/kp.pkl"))
    return pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

with st.sidebar:
    st.markdown("### 📂 Date Portofoliu")
    files = st.file_uploader("Actualizează rapoartele (.zip, .csv, .xlsx)", type=["zip", "csv", "xlsx"], accept_multiple_files=True)
    if files:
        save_and_load(files)
        st.success("✅ Date salvate în memorie!")

    filtru = st.selectbox("Platformă", ["Toate (XTB + Kraken)", "Doar XTB", "Doar Kraken"])

    if os.path.exists(f"{DATA_DIR}/xo.pkl"):
        st.markdown("---")
        if st.button("🗑️ Șterge datele salvate", use_container_width=True):
            for fn in os.listdir(DATA_DIR): os.remove(os.path.join(DATA_DIR, fn))
            st.rerun()

df_xo, df_xc, df_xcl, df_kp = load_saved()
has_data = not df_xo.empty or not df_kp.empty

badge_txt = "● DATE SALVATE ACTIV" if has_data else "● AȘTEAPTĂ IMPORT"
st.markdown(f'<div class="top-bar"><div class="brand-title">⚡ XTB & KRAKEN // TERMINAL PORTOFOLIU</div><div class="status-badge">{badge_txt}</div></div>', unsafe_allow_html=True)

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
    c1.metric("Valoare Totală", f"€ {v_tot:,.2f}", "XTB + Kraken")
    c2.metric("Portofoliu XTB", f"€ {v_xtb:,.2f}", f"{p_open:+.2f} € deschis")
    c3.metric("Portofoliu Kraken", f"€ {v_krk:,.2f}", "Prețuri Live")
    c4.metric("Profit Închis + Dividende", f"€ {(p_closed + div_net):,.2f}", f"Dividende: € {div_net:.2f}")

    st.write("")
    r2_1, r2_2 = st.columns([2.2, 1])
    with r2_1:
        fig_div = go.Figure()
        if not df_xc.empty:
            d = df_xc[df_xc["Tip"].isin(["Dividend", "Withholding tax"])].copy()
            if not d.empty:
                d["Luna"] = d["Data"].dt.to_period("M").astype(str)
                g = d.groupby("Luna")["Suma_EUR"].sum().reset_index()
                fig_div.add_trace(go.Bar(x=g["Luna"], y=g["Suma_EUR"], marker_color="#38BDF8", text=[f"€{v:.2f}" for v in g["Suma_EUR"]], textposition="outside"))
        fig_div.update_layout(title="DIVIDENDE NETE LUNARE (XTB)", paper_bgcolor="#0F172A", plot_bgcolor="#0F172A", font_color="#F8FAFC", height=320, margin=dict(l=15,r=15,t=40,b=15), xaxis=dict(showgrid=False), yaxis=dict(gridcolor="#1E293B", tickprefix="€"))
        st.plotly_chart(fig_div, use_container_width=True)

    with r2_2:
        if not df_all.empty:
            cat = df_all.groupby("Categorie")["Valoare_EUR"].sum().reset_index()
            fig_cat = go.Figure(go.Pie(labels=cat["Categorie"], values=cat["Valoare_EUR"], hole=0.68, marker=dict(colors=["#38BDF8","#F97316","#0284C7","#10B981","#8B5CF6"], line=dict(color="#0F172A", width=3))))
            fig_cat.update_layout(title="ALOCARE ACTIVE", paper_bgcolor="#0F172A", font_color="#F8FAFC", height=320, margin=dict(l=10,r=10,t=40,b=10), annotations=[dict(text=f"€{v_tot:,.0f}", x=0.5, y=0.5, font_size=15, font_color="#38BDF8", showarrow=False)])
            st.plotly_chart(fig_cat, use_container_width=True)

    r3_1, r3_2, r3_3 = st.columns([1.3, 1.4, 0.9])
    with r3_1:
        if not df_all.empty:
            top = df_all.sort_values("Valoare_EUR", ascending=False).head(8)
            fig_top = go.Figure(go.Bar(x=top["Simbol"], y=top["Valoare_EUR"], marker_color=["#38BDF8" if p=="XTB" else "#F97316" for p in top["Platformă"]], text=[f"€{v:.0f}" for v in top["Valoare_EUR"]], textposition="outside"))
            fig_top.update_layout(title="TOP 8 DEȚINERI (€)", paper_bgcolor="#0F172A", plot_bgcolor="#0F172A", font_color="#F8FAFC", height=300, margin=dict(l=15,r=15,t=40,b=15), xaxis=dict(showgrid=False), yaxis=dict(gridcolor="#1E293B", tickprefix="€"))
            st.plotly_chart(fig_top, use_container_width=True)

    with r3_2:
        st.markdown("**POZIȚII ACTIVE**")
        if not df_all.empty:
            disp = df_all[["Platformă", "Instrument", "Simbol", "Cantitate", "Valoare_EUR", "Profit_EUR"]].sort_values("Valoare_EUR", ascending=False).copy()
            disp["Valoare_EUR"] = disp["Valoare_EUR"].map("€ {:,.2f}".format)
            disp["Profit_EUR"] = disp["Profit_EUR"].map("{:+.2f} €".format)
            st.dataframe(disp, use_container_width=True, hide_index=True, height=255)

    with r3_3:
        pct = (v_xtb / v_tot * 100) if v_tot > 0 else 0
        fig_sp = go.Figure(go.Pie(labels=["XTB", "Kraken"], values=[v_xtb, v_krk], hole=0.75, marker=dict(colors=["#38BDF8", "#F97316"]), textinfo="none"))
        fig_sp.update_layout(title="XTB vs KRAKEN", paper_bgcolor="#0F172A", font_color="#F8FAFC", height=300, margin=dict(l=10,r=10,t=40,b=10), legend=dict(orientation="h", y=-0.1), annotations=[dict(text=f"{pct:.0f}%<br>XTB", x=0.5, y=0.5, font_size=18, font_color="#38BDF8", showarrow=False)])
        st.plotly_chart(fig_sp, use_container_width=True)

else:
    st.info("👈 Încarcă arhiva `.zip` (sau fișierele `.csv` / `.xlsx`) din XTB și Kraken în meniul din stânga. După încărcare, datele vor rămâne salvate automat.")
