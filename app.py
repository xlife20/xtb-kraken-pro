import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import numpy as np
import zipfile
import io
import yfinance as yf

# 1. CONFIGURARE PAGINĂ
st.set_page_config(
    page_title="XTB & Kraken Pro Dashboard",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 2. STILIZARE CSS DARK-NAVY & NEON
st.markdown("""
<style>
    .stApp {
        background-color: #080C16;
        color: #E2E8F0;
    }
    header[data-testid="stHeader"] {
        background-color: rgba(8, 12, 22, 0.8);
    }
    section[data-testid="stSidebar"] {
        background-color: #0B1120;
        border-right: 1px solid #1E293B;
    }
    div[data-testid="stMetric"] {
        background-color: #0F172A;
        border: 1px solid #1E293B;
        border-radius: 12px;
        padding: 16px 20px;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);
        transition: border-color 0.3s ease;
    }
    div[data-testid="stMetric"]:hover {
        border-color: #38BDF8;
    }
    div[data-testid="stMetricLabel"] {
        color: #94A3B8 !important;
        font-size: 0.82rem !important;
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }
    div[data-testid="stMetricValue"] {
        color: #F8FAFC !important;
        font-size: 1.7rem !important;
        font-weight: 700 !important;
    }
    .top-bar {
        display: flex;
        justify-content: space-between;
        align-items: center;
        background-color: #0F172A;
        border: 1px solid #1E293B;
        border-radius: 12px;
        padding: 12px 24px;
        margin-bottom: 20px;
    }
    .brand-title {
        font-size: 1.25rem;
        font-weight: 700;
        color: #38BDF8;
        letter-spacing: 1px;
    }
    .status-badge {
        background-color: rgba(16, 185, 129, 0.15);
        color: #10B981;
        border: 1px solid #10B981;
        padding: 4px 12px;
        border-radius: 20px;
        font-size: 0.8rem;
        font-weight: 600;
    }
</style>
""", unsafe_allow_html=True)

# 3. CURS VALUTAR LIVE USD -> EUR
@st.cache_data(ttl=3600)
def get_usd_to_eur():
    try:
        ticker = yf.Ticker("EURUSD=X")
        rate = ticker.fast_info["last_price"]
        return 1.0 / rate if rate else 0.92
    except Exception:
        return 0.92

@st.cache_data(ttl=600)
def get_crypto_prices_eur(symbols):
    prices = {"EUR": 1.0, "USDC": get_usd_to_eur(), "USDT": get_usd_to_eur()}
    to_fetch = [s for s in symbols if s not in prices]
    for sym in to_fetch:
        try:
            t = yf.Ticker(f"{sym}-EUR")
            prices[sym] = float(t.fast_info["last_price"])
        except Exception:
            prices[sym] = 0.0
    return prices

# 4. PARSERE PENTRU FIȘIERELE TALE XTB ȘI KRAKEN
def parse_xtb_csv(content_str):
    lines = content_str.splitlines()
    open_positions = []
    cash_ops = []
    closed_pos = []

    mode = None
    headers = []

    for line in lines:
        parts = [p.strip().strip('"') for p in line.split(",")]
        if not any(parts):
            continue

        if parts[0] == "Closed Positions":
            mode = "CLOSED"
            continue
        elif parts[0] == "Cash Operations":
            mode = "CASH"
            continue
        elif parts[0] == "Open Positions":
            mode = "OPEN"
            continue

        if mode == "OPEN" and parts[0] == "Product" and len(parts) > 5 and parts[1] == "Instrument/Position":
            headers = parts
            mode = "OPEN_DATA"
            continue
        elif mode == "CASH" and parts[0] == "Type" and len(parts) > 5 and parts[1] == "Instrument":
            headers = parts
            mode = "CASH_DATA"
            continue
        elif mode == "CLOSED" and parts[0] == "Instrument" and len(parts) > 5 and parts[1] == "Ticker":
            headers = parts
            mode = "CLOSED_DATA"
            continue

        if mode == "OPEN_DATA":
            if parts[0] in ["My Trades", "Investment Plan", "Investment Plans"] and len(parts) >= 15:
                # Filtrăm doar rândurile rezumat pe activ (unde Instrument/Position NU este un ID numeric)
                if not parts[1].isdigit():
                    try:
                        open_positions.append({
                            "Platformă": "XTB",
                            "Cont": parts[0],
                            "Instrument": parts[1],
                            "Simbol": parts[2],
                            "Categorie": parts[3] if parts[3] else "ETF/STOCK",
                            "Cantitate": float(parts[5]) if parts[5] else 0.0,
                            "Valoare_EUR": float(parts[6]) if parts[6] else 0.0,
                            "Pret_Deschidere": float(parts[8]) if parts[8] else 0.0,
                            "Profit_Pct": float(parts[12]) if parts[12] else 0.0,
                            "Profit_EUR": float(parts[13]) if parts[13] else 0.0,
                        })
                    except ValueError:
                        pass

        elif mode == "CASH_DATA":
            if parts[0] == "Total":
                mode = None
                continue
            if len(parts) >= 6:
                try:
                    cash_ops.append({
                        "Tip": parts[0],
                        "Instrument": parts[1],
                        "Simbol": parts[2],
                        "Data": pd.to_datetime(parts[4]),
                        "Suma_EUR": float(parts[5]) if parts[5] else 0.0
                    })
                except Exception:
                    pass

        elif mode == "CLOSED_DATA":
            if parts[0] == "Profit/loss":
                mode = None
                continue
            if len(parts) >= 12:
                try:
                    closed_pos.append({
                        "Instrument": parts[0],
                        "Simbol": parts[1],
                        "Profit_EUR": float(parts[10]) if parts[10] else 0.0,
                        "Data_Inchidere": pd.to_datetime(parts[8])
                    })
                except Exception:
                    pass

    return pd.DataFrame(open_positions), pd.DataFrame(cash_ops), pd.DataFrame(closed_pos)

def parse_kraken_csv(content_str, usd_to_eur):
    df = pd.read_csv(io.StringIO(content_str))
    if "txid" not in df.columns or "asset" not in df.columns:
        return pd.DataFrame(), pd.DataFrame()

    df["time"] = pd.to_datetime(df["time"])
    df = df.sort_values("time")

    # Calculăm soldul real pe fiecare activ (inclusiv sumele blocate în hybridearn)
    holdings = {}
    invested_eur = 0.0

    for _, row in df.iterrows():
        asset = str(row["asset"]).strip()
        tx_type = str(row["type"]).strip()
        amt = float(row["amount"])
        fee = float(row["fee"])

        # Ignorăm transferurile interne între spot și hybridearn ca să nu pierdem soldul real de crypto
        if tx_type in ["hybridearnwithdrawal", "hybridearndeposit"]:
            continue

        holdings[asset] = holdings.get(asset, 0.0) + amt - fee

        if asset == "EUR" and tx_type == "deposit":
            invested_eur += amt
        elif asset == "EUR" and tx_type == "withdrawal":
            invested_eur += amt

    # Curățăm sumele insignifiante (praf crypto)
    active_assets = {k: v for k, v in holdings.items() if v > 1e-6}
    prices_eur = get_crypto_prices_eur(list(active_assets.keys()))

    kraken_positions = []
    for asset, qty in active_assets.items():
        price = prices_eur.get(asset, 0.0)
        val_eur = qty * price
        # Estimăm costul din ultimul balanceusd dacă prețul live nu a răspuns
        if val_eur == 0.0:
            last_rows = df[df["asset"] == asset]
            if not last_rows.empty and pd.notna(last_rows.iloc[-1]["balanceusd"]):
                val_eur = float(last_rows.iloc[-1]["balanceusd"]) * usd_to_eur

        kraken_positions.append({
            "Platformă": "Kraken",
            "Cont": "Spot & Earn",
            "Instrument": f"Kraken {asset}",
            "Simbol": asset,
            "Categorie": "FIAT" if asset == "EUR" else "CRYPTO",
            "Cantitate": qty,
            "Valoare_EUR": val_eur,
            "Pret_Deschidere": 0.0,
            "Profit_Pct": 0.0,
            "Profit_EUR": 0.0,
        })

    return pd.DataFrame(kraken_positions), df

def process_uploaded_files(uploaded_files):
    usd_to_eur = get_usd_to_eur()
    all_xtb_open = []
    all_xtb_cash = []
    all_xtb_closed = []
    all_kraken_pos = []
    all_kraken_ledger = []

    csv_texts = []

    for f in uploaded_files:
        if f.name.lower().endswith(".zip"):
            with zipfile.ZipFile(f, "r") as z:
                for filename in z.namelist():
                    if filename.lower().endswith(".csv") and not filename.startswith("__MACOSX"):
                        raw = z.read(filename).decode("utf-8", errors="replace")
                        csv_texts.append((filename, raw))
        elif f.name.lower().endswith(".csv"):
            raw = f.getvalue().decode("utf-8", errors="replace")
            csv_texts.append((f.name, raw))

    for name, text in csv_texts:
        first_lines = text[:500]
        if "Account number" in first_lines and ("Closed Positions" in text or "Open Positions" in text):
            df_open, df_cash, df_closed = parse_xtb_csv(text)
            if not df_open.empty:
                all_xtb_open.append(df_open)
            if not df_cash.empty:
                all_xtb_cash.append(df_cash)
            if not df_closed.empty:
                all_xtb_closed.append(df_closed)
        elif '"txid"' in first_lines or "txid,refid" in first_lines:
            df_k_pos, df_k_led = parse_kraken_csv(text, usd_to_eur)
            if not df_k_pos.empty:
                all_kraken_pos.append(df_k_pos)
            if not df_k_led.empty:
                all_kraken_ledger.append(df_k_led)

    df_xtb_open = pd.concat(all_xtb_open, ignore_index=True) if all_xtb_open else pd.DataFrame()
    df_xtb_cash = pd.concat(all_xtb_cash, ignore_index=True) if all_xtb_cash else pd.DataFrame()
    df_xtb_closed = pd.concat(all_xtb_closed, ignore_index=True) if all_xtb_closed else pd.DataFrame()
    df_kraken_pos = pd.concat(all_kraken_pos, ignore_index=True) if all_kraken_pos else pd.DataFrame()
    df_kraken_ledger = pd.concat(all_kraken_ledger, ignore_index=True) if all_kraken_ledger else pd.DataFrame()

    return df_xtb_open, df_xtb_cash, df_xtb_closed, df_kraken_pos, df_kraken_ledger

# 5. BARA LATERALĂ (SIDEBAR) PENTRU IMPORT ZIP / CSV
with st.sidebar:
    st.markdown("### 📂 Import Date Portofoliu")
    st.caption("Încarcă direct arhiva `.zip` sau fișierele `.csv` exportate din XTB și Kraken.")
    uploaded_files = st.file_uploader(
        "Trage fișierele aici (.zip sau .csv)",
        type=["zip", "csv"],
        accept_multiple_files=True
    )
    st.markdown("---")
    filtru_platforma = st.selectbox("Filtrează Platforma", ["Toate (XTB + Kraken)", "Doar XTB", "Doar Kraken"])

# 6. HEADER PRINCIPAL
st.markdown("""
<div class="top-bar">
    <div class="brand-title">⚡ XTB & KRAKEN // TERMINAL PORTOFOLIU</div>
    <div class="status-badge">● SISTEM PREGĂTIT</div>
</div>
""", unsafe_allow_html=True)

# 7. PROCESARE DATE SAU AFIȘARE STARE INIȚIALĂ
if uploaded_files:
    df_xtb_open, df_xtb_cash, df_xtb_closed, df_kraken_pos, df_kraken_ledger = process_uploaded_files(uploaded_files)

    df_all_pos = pd.concat([df_xtb_open, df_kraken_pos], ignore_index=True)

    if filtru_platforma == "Doar XTB" and not df_all_pos.empty:
        df_all_pos = df_all_pos[df_all_pos["Platformă"] == "XTB"]
    elif filtru_platforma == "Doar Kraken" and not df_all_pos.empty:
        df_all_pos = df_all_pos[df_all_pos["Platformă"] == "Kraken"]

    val_xtb = df_xtb_open["Valoare_EUR"].sum() if not df_xtb_open.empty else 0.0
    val_kraken = df_kraken_pos["Valoare_EUR"].sum() if not df_kraken_pos.empty else 0.0
    val_totala = val_xtb + val_kraken

    profit_deschis_xtb = df_xtb_open["Profit_EUR"].sum() if not df_xtb_open.empty else 0.0
    profit_inchis_xtb = df_xtb_closed["Profit_EUR"].sum() if not df_xtb_closed.empty else 0.0

    dividende_xtb = 0.0
    if not df_xtb_cash.empty:
        div_rows = df_xtb_cash[df_xtb_cash["Tip"].isin(["Dividend", "Withholding tax"])]
        dividende_xtb = div_rows["Suma_EUR"].sum()

    # RÂNDUL 1: CARDURI KPI REALE
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Valoare Totală Portofoliu", f"€ {val_totala:,.2f}", "XTB + Kraken")
    with c2:
        st.metric("Portofoliu XTB", f"€ {val_xtb:,.2f}", f"{profit_deschis_xtb:+.2f} € deschis")
    with c3:
        st.metric("Portofoliu Kraken", f"€ {val_kraken:,.2f}", "Prețuri Live EUR")
    with c4:
        st.metric("Profit Realizat + Dividende", f"€ {(profit_inchis_xtb + dividende_xtb):,.2f}", f"Dividende nete: € {dividende_xtb:.2f}")

    st.write("")

    # RÂNDUL 2: DIVIDENDE LUNARE (STÂNGA) + DISTRIBUȚIE ACTIVE (DREAPTA)
    r2_c1, r2_c2 = st.columns([2.2, 1])

    with r2_c1:
        fig_flow = go.Figure()
        if not df_xtb_cash.empty:
            df_div = df_xtb_cash[df_xtb_cash["Tip"].isin(["Dividend", "Withholding tax"])].copy()
            if not df_div.empty:
                df_div["Luna"] = df_div["Data"].dt.to_period("M").astype(str)
                div_lunare = df_div.groupby("Luna")["Suma_EUR"].sum().reset_index()

                fig_flow.add_trace(go.Bar(
                    x=div_lunare["Luna"],
                    y=div_lunare["Suma_EUR"],
                    name="Dividende Nete (€)",
                    marker_color="#38BDF8",
                    text=[f"€{v:.2f}" for v in div_lunare["Suma_EUR"]],
                    textposition="outside",
                    textfont=dict(color="#E2E8F0", size=10)
                ))

        fig_flow.update_layout(
            title=dict(text="ISTORIC DIVIDENDE NETE LUNARE (XTB)", font=dict(color="#E2E8F0", size=14)),
            paper_bgcolor="#0F172A",
            plot_bgcolor="#0F172A",
            height=340,
            margin=dict(l=20, r=20, t=45, b=20),
            xaxis=dict(showgrid=False, color="#94A3B8"),
            yaxis=dict(showgrid=True, gridcolor="#1E293B", color="#64748B", tickprefix="€")
        )
        st.plotly_chart(fig_flow, use_container_width=True)

    with r2_c2:
        if not df_all_pos.empty:
            df_cat = df_all_pos.groupby("Categorie")["Valoare_EUR"].sum().reset_index()
            colors = ["#38BDF8", "#F97316", "#0284C7", "#10B981", "#8B5CF6", "#64748B"]

            fig_donut = go.Figure(data=[go.Pie(
                labels=df_cat["Categorie"],
                values=df_cat["Valoare_EUR"],
                hole=0.68,
                marker=dict(colors=colors[:len(df_cat)], line=dict(color="#0F172A", width=3)),
                textinfo="percent",
                textfont=dict(color="#F8FAFC", size=12)
            )])
            fig_donut.update_layout(
                title=dict(text="ALOCARE PE CATEGORII", font=dict(color="#E2E8F0", size=14)),
                paper_bgcolor="#0F172A",
                plot_bgcolor="#0F172A",
                height=340,
                margin=dict(l=15, r=15, t=45, b=15),
                legend=dict(orientation="v", yanchor="middle", y=0.5, font=dict(color="#94A3B8", size=11)),
                annotations=[dict(text=f"€{val_totala:,.0f}<br>TOTAL", x=0.5, y=0.5, font_size=13, font_color="#38BDF8", showarrow=False)]
            )
            st.plotly_chart(fig_donut, use_container_width=True)

    # RÂNDUL 3: TOP POZIȚII + TABEL COMPLET + PROPORȚIE XTB VS KRAKEN
    r3_c1, r3_c2, r3_c3 = st.columns([1.3, 1.4, 0.9])

    with r3_c1:
        if not df_all_pos.empty:
            top_pos = df_all_pos.sort_values("Valoare_EUR", ascending=False).head(8)
            fig_top = go.Figure(go.Bar(
                x=top_pos["Simbol"],
                y=top_pos["Valoare_EUR"],
                marker_color=["#38BDF8" if p == "XTB" else "#F97316" for p in top_pos["Platformă"]],
                text=[f"€{v:.0f}" for v in top_pos["Valoare_EUR"]],
                textposition="outside",
                textfont=dict(color="#E2E8F0", size=10)
            ))
            fig_top.update_layout(
                title=dict(text="TOP 8 DEȚINERI (€)", font=dict(color="#E2E8F0", size=14)),
                paper_bgcolor="#0F172A",
                plot_bgcolor="#0F172A",
                height=320,
                margin=dict(l=15, r=15, t=45, b=20),
                xaxis=dict(showgrid=False, color="#94A3B8"),
                yaxis=dict(showgrid=True, gridcolor="#1E293B", color="#64748B", tickprefix="€")
            )
            st.plotly_chart(fig_top, use_container_width=True)

    with r3_c2:
        st.markdown("<p style='color:#E2E8F0; font-weight:600; font-size:14px; margin-bottom:10px;'>TOATE POZIȚIILE ACTIVE</p>", unsafe_allow_html=True)
        if not df_all_pos.empty:
            df_display = df_all_pos[["Platformă", "Instrument", "Simbol", "Cantitate", "Valoare_EUR", "Profit_EUR"]].copy()
            df_display = df_display.sort_values("Valoare_EUR", ascending=False)
            df_display["Valoare_EUR"] = df_display["Valoare_EUR"].map("€ {:,.2f}".format)
            df_display["Profit_EUR"] = df_display["Profit_EUR"].map("{:+.2f} €".format)
            st.dataframe(df_display, use_container_width=True, hide_index=True, height=265)

    with r3_c3:
        pct_xtb = (val_xtb / val_totala * 100) if val_totala > 0 else 0
        fig_split = go.Figure(data=[go.Pie(
            labels=["XTB", "Kraken"],
            values=[val_xtb, val_kraken],
            hole=0.75,
            marker=dict(colors=["#38BDF8", "#F97316"], line=dict(width=0)),
            textinfo="none"
        )])
        fig_split.update_layout(
            title=dict(text="XTB vs KRAKEN", font=dict(color="#E2E8F0", size=14)),
            paper_bgcolor="#0F172A",
            plot_bgcolor="#0F172A",
            height=320,
            margin=dict(l=15, r=15, t=45, b=15),
            showlegend=True,
            legend=dict(orientation="h", y=-0.1, font=dict(color="#94A3B8")),
            annotations=[dict(text=f"{pct_xtb:.0f}%<br>XTB", x=0.5, y=0.5, font_size=20, font_color="#38BDF8", showarrow=False)]
        )
        st.plotly_chart(fig_split, use_container_width=True)

else:
    st.info("👈 Deschide meniul din stânga și încarcă arhiva `.zip` (sau fișierele `.csv`) de la XTB și Kraken pentru a genera instantaneu dashboard-ul cu datele tale reale.")
