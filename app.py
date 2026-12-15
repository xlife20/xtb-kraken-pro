import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import numpy as np

# 1. CONFIGURARE PAGINĂ
st.set_page_config(
    page_title="XTB & Kraken Pro Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# 2. STILIZARE CSS PENTRU ASPECTUL DARK-NAVY & NEON DIN IMAGINE
st.markdown("""
<style>
    /* Fundal principal */
    .stApp {
        background-color: #080C16;
        color: #E2E8F0;
    }
    
    /* Ascunde bara implicită de sus Streamlit pentru un look curat */
    header[data-testid="stHeader"] {
        background-color: rgba(8, 12, 22, 0.8);
    }

    /* Stil pentru cardurile KPI */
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
        font-size: 0.85rem !important;
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }
    div[data-testid="stMetricValue"] {
        color: #F8FAFC !important;
        font-size: 1.75rem !important;
        font-weight: 700 !important;
    }

    /* Containere pentru grafice */
    .dashboard-card {
        background-color: #0F172A;
        border: 1px solid #1E293B;
        border-radius: 12px;
        padding: 15px;
        margin-bottom: 15px;
    }
    
    /* Bara de sus custom */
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
        font-size: 1.3rem;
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

# 3. DATE DEMONSTRATIVE (Poți conecta aici CSV-urile sau API-urile tale XTB/Kraken)
np.random.seed(42)
zile = pd.date_range(end=pd.Timestamp.today(), periods=60)
valoare_xtb = 15000 + np.cumsum(np.random.normal(80, 250, 60))
valoare_kraken = 8500 + np.cumsum(np.random.normal(60, 320, 60))
valoare_totala = valoare_xtb + valoare_kraken

df_istoric = pd.DataFrame({
    "Data": zile,
    "Total": valoare_totala,
    "XTB": valoare_xtb,
    "Kraken": valoare_kraken
})

# 4. BARA DE SUS (HEADER)
st.markdown("""
<div class="top-bar">
    <div class="brand-title">⚡ XTB & KRAKEN // TERMINAL PORTOFOLIU</div>
    <div class="status-badge">● LIVE SYNC ACTIV</div>
</div>
""", unsafe_allow_html=True)

# 5. RÂNDUL 1: CARDURI KPI (4 COLOANE)
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric(
        label="Valoare Totală Portofoliu",
        value=f"€ {valoare_totala[-1]:,.2f}",
        delta="+12.4% (30z)"
    )
with col2:
    st.metric(
        label="Cont XTB (Acțiuni & ETF)",
        value=f"€ {valoare_xtb[-1]:,.2f}",
        delta="+6.8% (30z)"
    )
with col3:
    st.metric(
        label="Cont Kraken (Crypto)",
        value=f"€ {valoare_kraken[-1]:,.2f}",
        delta="+21.5% (30z)"
    )
with col4:
    st.metric(
        label="Profit / Pierdere Azi (24h)",
        value="+€ 418.50",
        delta="+1.78%"
    )

st.write("") # Spațiere fină

# 6. RÂNDUL 2: GRAFIC PRINCIPAL EVOLUȚIE (STÂNGA) + ALOCARE DONUT CYAN (DREAPTA)
row2_col1, row2_col2 = st.columns([2.2, 1])

with row2_col1:
    fig_main = go.Figure()
    
    # Linie principală cu efect de umplere neon
    fig_main.add_trace(go.Scatter(
        x=df_istoric["Data"],
        y=df_istoric["Total"],
        mode="lines",
        name="Portofoliu Total",
        line=dict(color="#38BDF8", width=2.5),
        fill="tozeroy",
        fillcolor="rgba(56, 189, 248, 0.12)"
    ))
    
    # Linie secundară XTB
    fig_main.add_trace(go.Scatter(
        x=df_istoric["Data"],
        y=df_istoric["XTB"],
        mode="lines",
        name="XTB",
        line=dict(color="#F97316", width=1.8, dash="dot")
    ))

    fig_main.update_layout(
        title=dict(text="EVOLUȚIE PORTOFOLIU (60 ZILE)", font=dict(color="#E2E8F0", size=14)),
        paper_bgcolor="#0F172A",
        plot_bgcolor="#0F172A",
        height=340,
        margin=dict(l=20, r=20, t=45, b=20),
        xaxis=dict(showgrid=True, gridcolor="#1E293B", color="#64748B"),
        yaxis=dict(showgrid=True, gridcolor="#1E293B", color="#64748B", tickprefix="€"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, font=dict(color="#94A3B8")),
        hovermode="x unified"
    )
    st.plotly_chart(fig_main, use_container_width=True)

with row2_col2:
    # Diagramă circulară tip Donut (exact ca în colțul din dreapta-sus al imaginii)
    labels = ["ETF S&P 500 (XTB)", "Bitcoin (Kraken)", "Acțiuni Tech (XTB)", "Ethereum (Kraken)", "Cash EUR"]
    values = [42, 24, 18, 10, 6]
    colors = ["#38BDF8", "#F97316", "#0284C7", "#FB923C", "#1E293B"]

    fig_donut = go.Figure(data=[go.Pie(
        labels=labels,
        values=values,
        hole=0.68,
        marker=dict(colors=colors, line=dict(color="#0F172A", width=3)),
        textinfo="percent",
        textfont=dict(color="#F8FAFC", size=12)
    )])

    fig_donut.update_layout(
        title=dict(text="DISTRIBUȚIE ACTIVE", font=dict(color="#E2E8F0", size=14)),
        paper_bgcolor="#0F172A",
        plot_bgcolor="#0F172A",
        height=340,
        margin=dict(l=15, r=15, t=45, b=15),
        showlegend=True,
        legend=dict(orientation="v", yanchor="middle", y=0.5, font=dict(color="#94A3B8", size=11)),
        annotations=[dict(text="100%<br>ALOCAT", x=0.5, y=0.5, font_size=13, font_color="#38BDF8", showarrow=False)]
    )
    st.plotly_chart(fig_donut, use_container_width=True)

# 7. RÂNDUL 3: PERFORMANȚĂ PE ACTIVE (BAR CHART) + TABEL POZIȚII + INDICATOR RISC (DONUT PORTOCALIU)
row3_col1, row3_col2, row3_col3 = st.columns([1.3, 1.4, 0.9])

with row3_col1:
    active = ["BTC", "NVDA", "SXR8.DE", "ETH", "MSFT", "SOL"]
    randament = [34.2, 28.5, 14.1, 18.7, 11.2, -4.5]
    bar_colors = ["#38BDF8" if x >= 0 else "#F97316" for x in randament]

    fig_bar = go.Figure(go.Bar(
        x=active,
        y=randament,
        marker_color=bar_colors,
        text=[f"{x:+.1f}%" for x in randament],
        textposition="outside",
        textfont=dict(color="#E2E8F0", size=11)
    ))
    fig_bar.update_layout(
        title=dict(text="RANDAMENT PE ACTIV (%)", font=dict(color="#E2E8F0", size=14)),
        paper_bgcolor="#0F172A",
        plot_bgcolor="#0F172A",
        height=300,
        margin=dict(l=15, r=15, t=45, b=20),
        xaxis=dict(showgrid=False, color="#94A3B8"),
        yaxis=dict(showgrid=True, gridcolor="#1E293B", color="#64748B", zerolinecolor="#334155")
    )
    st.plotly_chart(fig_bar, use_container_width=True)

with row3_col2:
    st.markdown("<p style='color:#E2E8F0; font-weight:600; font-size:14px; margin-bottom:10px;'>POZIȚII DESCHISE (XTB & KRAKEN)</p>", unsafe_allow_html=True)
    df_pozitii = pd.DataFrame({
        "Simbol": ["SXR8.DE", "BTC/EUR", "NVDA.US", "ETH/EUR", "EUNL.DE"],
        "Platformă": ["XTB", "Kraken", "XTB", "Kraken", "XTB"],
        "Valoare": ["€ 9,850", "€ 5,620", "€ 4,210", "€ 2,340", "€ 1,890"],
        "P/L": ["+14.1%", "+34.2%", "+28.5%", "+18.7%", "+9.4%"]
    })
    st.dataframe(
        df_pozitii,
        use_container_width=True,
        hide_index=True,
        height=245
    )

with row3_col3:
    # Indicator circular portocaliu (inspirate din panoul din stânga-jos al imaginii)
    fig_gauge = go.Figure(data=[go.Pie(
        values=[68, 32],
        hole=0.75,
        marker=dict(colors=["#F97316", "#1E293B"], line=dict(width=0)),
        textinfo="none",
        hoverinfo="none"
    )])
    fig_gauge.update_layout(
        title=dict(text="EXPUNERE RISC", font=dict(color="#E2E8F0", size=14)),
        paper_bgcolor="#0F172A",
        plot_bgcolor="#0F172A",
        height=300,
        margin=dict(l=15, r=15, t=45, b=15),
        showlegend=False,
        annotations=[dict(text="68%<br><span style='font-size:11px; color:#94A3B8'>OPTIM</span>", x=0.5, y=0.5, font_size=22, font_color="#F97316", showarrow=False)]
    )
    st.plotly_chart(fig_gauge, use_container_width=True)
