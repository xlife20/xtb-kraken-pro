import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(layout="wide")

st.title("📊 Dashboard")

st.markdown("### Manager modern de portofoliu XTB și Kraken")

st.divider()

# KPI

c1, c2, c3, c4, c5 = st.columns(5)

c1.metric(
    "Valoare totală",
    "18.420 €",
    "+12,4%"
)

c2.metric(
    "Profit total",
    "2.135 €",
    "+13,1%"
)

c3.metric(
    "Dividende estimate",
    "486 €"
)

c4.metric(
    "Staking",
    "37 €"
)

c5.metric(
    "Cash disponibil",
    "892 €"
)

st.divider()

# GRAFIC

date_portofoliu = pd.DataFrame({
    "Luna": [
        "Ian",
        "Feb",
        "Mar",
        "Apr",
        "Mai",
        "Iun",
        "Iul",
        "Aug",
        "Sep",
        "Oct",
        "Noi",
        "Dec"
    ],
    "Valoare": [
        12000,
        12300,
        12700,
        12900,
        13600,
        14200,
        15000,
        16100,
        17000,
        17600,
        18200,
        18420
    ]
})

fig = px.line(
    date_portofoliu,
    x="Luna",
    y="Valoare",
    markers=True,
    title="Evoluția portofoliului"
)

fig.update_layout(
    template="plotly_dark",
    height=500
)

st.plotly_chart(
    fig,
    use_container_width=True
)

st.divider()

col1, col2 = st.columns(2)

# PIE CHART

with col1:

    fig2 = px.pie(
        names=[
            "ETF-uri",
            "Acțiuni",
            "Crypto",
            "Aur"
        ],
        values=[
            52,
            28,
            12,
            8
        ],
        hole=0.55,
        title="Alocare portofoliu"
    )

    fig2.update_layout(
        template="plotly_dark",
        height=450
    )

    st.plotly_chart(
        fig2,
        use_container_width=True
    )

# TABEL

with col2:

    st.subheader("🏆 Top dețineri")

    active = pd.DataFrame({
        "Ticker":[
            "VWCE.DE",
            "SXR8.DE",
            "VBTC.DE",
            "VETH.DE",
            "4GLD.DE"
        ],
        "Valoare (€)":[
            5200,
            3800,
            1450,
            900,
            700
        ],
        "Profit":[
            "+14%",
            "+11%",
            "+22%",
            "+18%",
            "+9%"
        ]
    })

    st.dataframe(
        active,
        use_container_width=True
    )

st.divider()

c1, c2, c3 = st.columns(3)

with c1:

    st.subheader("💰 Dividende")

    st.info(
        """
        Dividend estimat anual

        ✅ 486 €

        Dividend încasat

        ✅ 214 €
        """
    )

with c2:

    st.subheader("₿ Kraken")

    st.info(
        """
        Valoare crypto

        ✅ 5.578 €

        Staking

        ✅ 37 €
        """
    )

with c3:

    st.subheader("🎯 Oportunități")

    st.success(
        """
        VWCE.DE

        RSI: 31

        SXR8.DE

        RSI: 34

        BTC

        RSI: 29
        """
    )

st.divider()

st.subheader("📋 Active principale")

portofoliu = pd.DataFrame({
    "Ticker":[
        "VWCE.DE",
        "SXR8.DE",
        "VGWE.DE",
        "VBTC.DE",
        "VETH.DE",
        "4GLD.DE"
    ],
    "Categorie":[
        "ETF",
        "ETF",
        "ETF",
        "Crypto",
        "Crypto",
        "Aur"
    ],
    "Valoare":[
        5200,
        3800,
        1200,
        1450,
        900,
        700
    ],
    "Randament":[
        "+14%",
        "+11%",
        "+8%",
        "+22%",
        "+18%",
        "+9%"
    ]
})

st.dataframe(
    portofoliu,
    use_container_width=True
)
