import streamlit as st
import pandas as pd

st.title("📊 Dashboard")

c1, c2, c3, c4 = st.columns(4)

c1.metric("Valoare totală", "18.420 €", "+12,4%")
c2.metric("Profit total", "2.135 €", "+13,1%")
c3.metric("Dividende estimate", "486 €")
c4.metric("Staking", "37 €")

st.divider()

date = pd.DataFrame({
    "Portofoliu":[
        12000,
        12500,
        12800,
        13300,
        14000,
        14500,
        15000,
        15800,
        16900,
        17600,
        18420
    ]
})

st.subheader("Evoluția portofoliului")

st.line_chart(date)

st.divider()

st.subheader("Active principale")

st.dataframe(
    {
        "Ticker":[
            "VWCE.DE",
            "SXR8.DE",
            "VBTC.DE",
            "VETH.DE"
        ],
        "Valoare":[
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
