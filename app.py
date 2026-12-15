import streamlit as st

st.set_page_config(
    page_title="XTB Kraken Pro",
    page_icon="📊",
    layout="wide"
)

st.title("📊 XTB Kraken Pro")

st.markdown("### Manager modern de portofoliu")

st.divider()

c1, c2, c3, c4 = st.columns(4)

with c1:
    st.metric(
        "Valoare totală",
        "18.420 €",
        "+12,4%"
    )

with c2:
    st.metric(
        "Profit total",
        "2.135 €",
        "+13,1%"
    )

with c3:
    st.metric(
        "Dividende estimate",
        "486 €"
    )

with c4:
    st.metric(
        "Staking",
        "37 €"
    )

st.divider()

st.subheader("Evoluția portofoliului")

st.line_chart(
    {
        "Portofoliu": [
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
    }
)

st.divider()

st.subheader("Top dețineri")

st.dataframe(
    {
        "Ticker": [
            "VWCE.DE",
            "SXR8.DE",
            "VBTC.DE"
        ],
        "Valoare (€)": [
            5200,
            3800,
            1450
        ],
        "Randament": [
            "+14%",
            "+11%",
            "+21%"
        ]
    },
    use_container_width=True
)
