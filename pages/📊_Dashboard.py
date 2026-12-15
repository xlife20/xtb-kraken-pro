import streamlit as st
import pandas as pd
import plotly.express as px

st.title("📊 Dashboard")

c1, c2, c3, c4 = st.columns(4)

c1.metric("Valoare totală", "18.420 €", "+12,4%")
c2.metric("Profit total", "2.135 €", "+13,1%")
c3.metric("Dividende estimate", "486 €")
c4.metric("Staking", "37 €")

st.divider()

grafic = pd.DataFrame({
    "Luna": [
        "Ian","Feb","Mar","Apr","Mai",
        "Iun","Iul","Aug","Sep","Oct","Noi"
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
        17900,
        18420
    ]
})

fig = px.line(
    grafic,
    x="Luna",
    y="Valoare",
    markers=True,
    title="Evoluția portofoliului"
)

st.plotly_chart(
    fig,
    use_container_width=True
)

st.divider()

col1, col2 = st.columns(2)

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
        hole=0.5,
        title="Alocare portofoliu"
    )

    st.plotly_chart(
        fig2,
        use_container_width=True
    )

with col2:

    st.subheader("Top dețineri")

    st.dataframe(
        {
            "Ticker":[
                "VWCE.DE",
                "SXR8.DE",
                "VBTC.DE",
                "VETH.DE"
            ],
            "Valoare (€)":[
                5200,
                3800,
                1450,
                900
            ],
            "Randament":[
                "+14%",
                "+11%",
                "+22%",
                "+18%"
            ]
        },
        use_container_width=True
    )
