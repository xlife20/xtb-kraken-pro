import streamlit as st
import pandas as pd

st.title("💼 Portofoliu")

date = pd.DataFrame({
    "Ticker":[
        "VWCE.DE",
        "SXR8.DE",
        "VBTC.DE",
        "VETH.DE",
        "4GLD.DE"
    ],
    "Categorie":[
        "ETF",
        "ETF",
        "Crypto",
        "Crypto",
        "Aur"
    ],
    "Valoare":[
        5200,
        3800,
        1450,
        900,
        700
    ],
    "Profit %":[
        14,
        11,
        22,
        18,
        9
    ]
})

c1, c2, c3 = st.columns(3)

c1.metric("Valoare", "12.050 €")
c2.metric("Poziții", len(date))
c3.metric("Profit mediu", "+14,8%")

st.divider()

filtru = st.selectbox(
    "Categorie",
    ["Toate", "ETF", "Crypto", "Aur"]
)

if filtru != "Toate":
    date = date[date["Categorie"] == filtru]

st.dataframe(
    date,
    use_container_width=True
)
