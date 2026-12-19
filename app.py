from datetime import datetime
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pytz
import streamlit as st

from engine import (
    DEFAULT_WATCHLIST,
    analyze,
    format_qty,
    get_currency,
    get_logo_url,
    gh_load_json,
    gh_save_json,
    is_market_open,
    load_files,
    normalize_sym,
    style_pnl_col,
    style_rsi_col,
)
from quantfury_engine import render_quantfury_tab
from trading_engine import render_trading_tab

st.set_page_config(page_title="NEXUS // XTB, Kraken & Watchlist", page_icon="⚡", layout="wide", initial_sidebar_state="collapsed")

if "tab" not in st.session_state:
    st.session_state.tab = "WL"
if "watchlist" not in st.session_state:
    raw_wl = gh_load_json("watchlist.json", DEFAULT_WATCHLIST.copy())
    st.session_state.watchlist = list(dict.fromkeys([normalize_sym(x) for x in raw_wl if normalize_sym(x)]))

st.markdown("""<style>
.stApp { background: radial-gradient(circle at 15% 10%, #0D1B38 0%, #060911 60%, #030508 100%); color: #E2E8F0; }
.hud { background: rgba(15,23,42,0.92); border: 1px solid #00F3FF45; border-radius: 8px; padding: 12px 15px; margin-bottom: 8px; }
.t-sm { font-size: 0.7rem; color: #94A3B8; text-transform: uppercase; font-weight: 600; }
.v-lg { font-family: monospace; font-size: 1.32rem; font-weight: 700; color: #FFF; }
div.stButton > button { background: #0F172A !important; color: #E2E8F0 !important; border: 1px solid #00F3FF55 !important; border-radius: 6px; font-weight: 600; }
</style>""", unsafe_allow_html=True)

xtb_list = gh_load_json("xtb_data.json", list())
kp_list = gh_load_json("kraken_data.json", list())
df_xo = pd.DataFrame(xtb_list) if xtb_list else pd.DataFrame()
df_kp = pd.DataFrame(kp_list) if kp_list else pd.DataFrame()

owned_avg = {}
owned_qty = {}
xtb_syms = list()
if not df_xo.empty:
    df_xo["Simbol_Norm"] = df_xo["Simbol"].apply(normalize_sym)
    for sym_g, grp in df_xo.groupby("Simbol_Norm"):
        if sym_g:
            xtb_syms.append(sym_g)
        tot_q = float(grp["Cantitate"].sum())
        owned_qty[sym_g] = owned_qty.get(sym_g, 0.0) + tot_q
        if tot_q > 0 and "Pret_Mediu" in grp.columns and grp["Pret_Mediu"].sum() > 0:
            owned_avg[sym_g] = round((grp["Cantitate"] * grp["Pret_Mediu"]).sum() / tot_q, 2)
        elif tot_q > 0:
            owned_avg[sym_g] = round(grp["Valoare_EUR"].sum() / tot_q, 2)

kraken_owned = set()
krk_syms = list()
if not df_kp.empty:
    for _, r_k in df_kp.iterrows():
        sk = normalize_sym(r_k["Simbol"])
        if sk:
            kraken_owned.add(sk)
            krk_syms.append(sk)
            owned_qty[sk] = owned_qty.get(sk, 0.0) + float(r_k.get("Cantitate", 0.0))
        if "Pret_Mediu" in r_k and float(r_k["Pret_Mediu"]) > 0:
            owned_avg[sk] = float(r_k["Pret_Mediu"])

all_owned = set(owned_avg.keys()) | kraken_owned
sync_badge = "☁️ GITHUB SYNC ON" if "GITHUB_TOKEN" in st.secrets else "⚠️ LOCAL ONLY"

now_es = datetime.now(pytz.timezone("Europe/Madrid")).strftime("%H:%M")
now_us = datetime.now(pytz.timezone("America/New_York")).strftime("%H:%M")

val_xtb = df_xo["Valoare_EUR"].sum() if not df_xo.empty else 0.0
prof_xtb = df_xo["Profit_EUR"].sum() if not df_xo.empty else 0.0
cost_xtb = val_xtb - prof_xtb
pct_xtb = (prof_xtb / cost_xtb * 100) if cost_xtb > 0 else 0.0
col_xtb = "#00FF66" if prof_xtb >= 0 else "#FF5722"

val_krk = df_kp["Valoare_EUR"].sum() if not df_kp.empty and "Valoare_EUR" in df_kp.columns else 0.0
prof_krk = df_kp["Profit_EUR"].sum() if not df_kp.empty and "Profit_EUR" in df_kp.columns else 0.0
cost_krk = val_krk - prof_krk
pct_krk = (prof_krk / cost_krk * 100) if cost_krk > 0 else 0.0
col_krk = "#00FF66" if prof_krk >= 0 else "#FF5722"

wl_set = set(st.session_state.watchlist)
val_wl, prof_wl = 0.0, 0.0
if not df_xo.empty:
    sub_xo = df_xo[df_xo["Simbol_Norm"].isin(wl_set)]
    val_wl += sub_xo["Valoare_EUR"].sum()
    prof_wl += sub_xo["Profit_EUR"].sum()
if not df_kp.empty and "Valoare_EUR" in df_kp.columns:
    sub_kp = df_kp[df_kp["Simbol"].apply(normalize_sym).isin(wl_set)]
    val_wl += sub_kp["Valoare_EUR"].sum()
    prof_wl += sub_kp["Profit_EUR"].sum()
cost_wl = val_wl - prof_wl
pct_wl = (prof_wl / cost_wl * 100) if cost_wl > 0 else 0.0
col_wl = "#00FF66" if prof_wl >= 0 else "#FF5722"

c1, c2, c3, c4 = st.columns((1.4, 1.1, 1.1, 1.1))
c1.markdown(f'<div class="hud"><div class="t-sm">⚡ NEXUS // {sync_badge}</div><div style="font-size:0.85rem;margin-top:4px;">🕒 <b>{now_es} ES</b> | <b>{now_us} US</b> • <span style="color:#00FF66">● LIVE</span></div></div>', unsafe_allow_html=True)
c2.markdown(f'<div class="hud"><div class="t-sm">1. XTB PRINCIPAL</div><div class="v-lg" style="color:#00F3FF">{val_xtb:,.2f} €</div><div class="t-sm">{len(df_xo)} poz. • <span style="color:{col_xtb}"><b>{prof_xtb:+,.2f} € ({pct_xtb:+.1f}%)</b></span></div></div>', unsafe_allow_html=True)
c3.markdown(f'<div class="hud"><div class="t-sm">2. KRAKEN CRYPTO</div><div class="v-lg" style="color:#F59E0B">{val_krk:,.2f} €</div><div class="t-sm">{len(kraken_owned)} mon. • <span style="color:{col_krk}"><b>{prof_krk:+,.2f} € ({pct_krk:+.1f}%)</b></span></div></div>', unsafe_allow_html=True)
c4.markdown(f'<div class="hud"><div class="t-sm">3. PORTOFOLIU NOU</div><div class="v-lg" style="color:#A855F7">{val_wl:,.2f} €</div><div class="t-sm">{len(st.session_state.watchlist)} active • <span style="color:{col_wl}"><b>{prof_wl:+,.2f} € ({pct_wl:+.1f}%)</b></span></div></div>', unsafe_allow_html=True)

b1, b2, b3, b4, b5, b6, b7 = st.columns((1.15, 0.95, 0.95, 1.0, 0.95, 0.95, 0.3))
if b1.button("🎯 Portofoliu Nou (10-20 Active)", use_container_width=True):
    st.session_state.tab = "WL"
if b2.button("💼 XTB Principal", use_container_width=True):
    st.session_state.tab = "XTB"
if b3.button("🪙 Kraken Crypto", use_container_width=True):
    st.session_state.tab = "KRK"
if b4.button("⚡ Trading Kraken", use_container_width=True):
    st.session_state.tab = "TRD"
if b5.button("📊 Quantfury", use_container_width=True):
    st.session_state.tab = "QTF"
if b6.button("📥 Import Rapoarte", use_container_width=True):
    st.session_state.tab = "IMP"
if b7.button("🔄", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

if st.session_state.tab == "WL":
    with st.expander("➕ Gestionează lista ta de 10–20 active (Se salvează automat pe GitHub)", expanded=False):
        a1, a2, a3 = st.columns((2, 1, 1))
        new_tk = a1.text_input("Adaugă ticker nou (ex: AMD.US, RHM.DE, XRP-EUR):", "")
        if a2.button("➕ Adaugă în listă", use_container_width=True) and new_tk.strip():
            tk_clean = normalize_sym(new_tk)
            if tk_clean not in st.session_state.watchlist and len(st.session_state.watchlist) < 25:
                st.session_state.watchlist.append(tk_clean)
                gh_save_json("watchlist.json", st.session_state.watchlist)
                st.rerun()
        rem_tk = a3.selectbox("Șterge din listă:", ["---"] + st.session_state.watchlist)
        if rem_tk != "---":
            st.session_state.watchlist.remove(rem_tk)
            gh_save_json("watchlist.json", st.session_state.watchlist)
            st.rerun()

    f1, f2, f3, f4, f5 = st.columns(5)
    only_open = f1.checkbox("🟢 Piețe Deschise Acum", value=False)
    sel_wl = f2.checkbox("🎯 Portofoliu Nou", value=False)
    sel_xtb = f3.checkbox("💼 Portofoliu XTB", value=False)
    sel_krk = f4.checkbox("🪙 Portofoliu Kraken", value=False)
    only_buy = f5.checkbox("🚨 CUMPĂRĂ", value=False)

    s1, s2, s3 = st.columns((2, 1, 1))
    tf = s2.selectbox("Interval:", ["1d", "1wk"], format_func=lambda x: "Zilnic (1D)" if x == "1d" else "Săptămânal (1W)")
    bud = s3.number_input("Buget pe tranșă (€):", 10.0, 100000.0, 100.0, 10.0)

    base_list = list()
    if not sel_wl and not sel_xtb and not sel_krk:
        base_list = list(dict.fromkeys(st.session_state.watchlist + xtb_syms + krk_syms))
    else:
        if sel_wl:
            base_list += st.session_state.watchlist
        if sel_xtb:
            base_list += xtb_syms
        if sel_krk:
            base_list += krk_syms
        base_list = list(dict.fromkeys(base_list))

    wl_filtered = [t for t in base_list if (not only_open or is_market_open(t))]
    if not wl_filtered:
        st.warning("Nicio piață deschisă în selecția curentă. Se afișează lista completă selectată.")
        wl_filtered = base_list if base_list else st.session_state.watchlist

    analyzed_map = {}
    for x in wl_filtered:
        res = analyze(x, tf)
        if res:
            analyzed_map[x] = res

    if only_buy:
        buy_list = [x for x in wl_filtered if x in analyzed_map and analyzed_map[x]["buy"]]
        if buy_list:
            wl_filtered = buy_list
        else:
            st.info("Momentan niciun activ din selecția curentă nu are semnal activ 🚨 CUMPĂRĂ (RSI < 30%).")

    tk = s1.selectbox(f"Analizează activul ({len(wl_filtered)} disponibile):", wl_filtered)

    r = analyzed_map.get(tk) or analyze(tk, tf)
    if r:
        ccy = r["ccy"]
        avg_val = owned_avg.get(tk, 0.0)
        qty_val = owned_qty.get(tk, 0.0)
        sursa = "KRAKEN" if tk in kraken_owned else "XTB"
        det_txt = f"DEȚINUT {sursa} ({format_qty(qty_val)} buc • Medie: {avg_val} {ccy})" if avg_val > 0 else ("DEȚINUT KRAKEN" if tk in kraken_owned else "ACTIV NOU (NEDETINUT)")
        st.markdown(f'<div class="hud" style="border-left:4px solid {"#00FF66" if r["buy"] else "#FF5722"};"><div class="t-sm">{r["sym"]} ({ccy}) • <b>{det_txt}</b></div><div style="font-size:1.1rem;font-weight:700;">{r["sig"]} • Următorul Gap sub preț: {r["next_gap"]}</div></div>', unsafe_allow_html=True)
        k1, k2, k3, k4 = st.columns(4)
        k1.markdown(f'<div class="hud"><div class="t-sm">PREȚ vs SMA 200</div><div class="v-lg">{r["cur"]} {ccy}</div><div class="t-sm">SMA 200: {r["sma"]} {ccy} ({"Sub ✅" if r["sub"] else "Peste"})</div></div>', unsafe_allow_html=True)
        k2.markdown(f'<div class="hud"><div class="t-sm">RSI (14) & RETROCESO</div><div class="v-lg" style="color:{"#00FF66" if r["rsi"]<30 else ("#FF5722" if r["rsi"]>70 else "#FFF")}">{r["rsi"]:.1f}%</div><div class="t-sm">Retragere: {r["drop"]}%</div></div>', unsafe_allow_html=True)
        k3.markdown(f'<div class="hud"><div class="t-sm">🟢 BUY LIMIT 1 ({r["p1"]}%)</div><div class="v-lg" style="color:#00FF66">{r["l1"]} {ccy}</div><div class="t-sm">Alocare: {bud*r["p1"]/100:.0f} €</div></div>', unsafe_allow_html=True)
        k4.markdown(f'<div class="hud"><div class="t-sm">💎 BUY LIMIT 2 ({r["p2"]}%)</div><div class="v-lg" style="color:#00F3FF">{r["l2"]} {ccy}</div><div class="t-sm">Alocare: {bud*r["p2"]/100:.0f} €</div></div>', unsafe_allow_html=True)

        dfp = r["df"].tail(200)
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.76, 0.24])
        fig.add_trace(go.Candlestick(x=dfp.index, open=dfp["Open"], high=dfp["High"], low=dfp["Low"], close=dfp["Close"], name="Preț", increasing_line_color="#00FF66", decreasing_line_color="#FF5722"), row=1, col=1)
        fig.add_trace(go.Scatter(x=dfp.index, y=dfp["SMA200"], name="SMA 200", line=dict(color="#EF4444", width=1.8)), row=1, col=1)
        for tip, jos, sus, col, lin in r["gaps"]:
            fig.add_hrect(y0=jos, y1=sus, fillcolor=col, line_dash="dot", line_color=lin, annotation_text=f"{tip} {jos}-{sus}", row=1, col=1)
        fig.add_hline(y=r["l1"], line_color="#00FF66", line_width=1.8, annotation_text=f"LIMIT 1: {r['l1']} {ccy}", row=1, col=1)
        fig.add_hline(y=r["l2"], line_color="#00F3FF", line_width=1.8, annotation_text=f"LIMIT 2: {r['l2']} {ccy}", row=1, col=1)
        fig.add_trace(go.Scatter(x=dfp.index, y=dfp["RSI"], name="RSI 14", line=dict(color="#A855F7", width=1.5)), row=2, col=1)
        fig.add_hline(y=30, line_dash="dash", line_color="#00FF66", row=2, col=1)
        fig.update_layout(paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14", font_color="#E2E8F0", height=480, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=25, b=10), showlegend=False)
        st.plotly_chart(fig, use_container_width=True)

        st.markdown('<div class="t-sm">📋 TABEL MONITORIZARE (🟢 Deținut + Deschis | 🔴 Deținut + Închis | ⚪ Nedetinut)</div>', unsafe_allow_html=True)
        rows, colors, sma_colors = list(), list(), list()
        for x in wl_filtered:
            d = analyzed_map.get(x)
            if d:
                sym_d = d["sym"]
                is_owned = sym_d in all_owned
                colors.append(("#00FF66" if d["m_open"] else "#FF5722") if is_owned else "#FFFFFF")
                sma_colors.append("#00FF66" if d["sma"] > d["cur"] else "#FF5722")
                avg_p = owned_avg.get(sym_d, 0.0)
                qty_p = owned_qty.get(sym_d, 0.0)
                avg_str = f"{avg_p} {d['ccy']}" if avg_p > 0 else ("Kraken" if sym_d in kraken_owned else "-")
                pnl_pct = f"{((d['cur'] - avg_p) / avg_p) * 100:+.2f}%" if avg_p > 0 else "-"
                rows.append({
                    "Logo": get_logo_url(sym_d),
                    "Ticker": sym_d,
                    "Preț Mediu": avg_str,
                    "Preț Piață": f"{d['cur']} {d['ccy']}",
                    "Active": format_qty(qty_p),
                    "Profit %": pnl_pct,
                    "SMA 200": f"{d['sma']} {d['ccy']}",
                    "RSI": f"{d['rsi']:.1f}%",
                    "Retroceso": f"{d['drop']}%",
                    "Gap": d["next_gap"],
                    "Limit 1": f"{d['l1']} {d['ccy']}",
                    "Limit 2": f"{d['l2']} {d['ccy']}",
                    "Verdict": d["sig"]
                })
        if rows:
            df_tbl = pd.DataFrame(rows)
            styler = df_tbl.style.apply(lambda s: [f"color: {c}; font-weight: 700;" for c in colors], subset=["Ticker"])
            styler = styler.apply(lambda s: [f"color: {c}; font-weight: 700;" for c in sma_colors], subset=["SMA 200"])
            styler = styler.apply(style_rsi_col, subset=["RSI"]).apply(style_pnl_col, subset=["Profit %"])
            st.dataframe(
                styler,
                column_config={
                    "Logo": st.column_config.ImageColumn("Logo", width="small", pinned=True),
                    "Ticker": st.column_config.TextColumn("Ticker", pinned=True),
                },
                use_container_width=True,
                hide_index=True
            )

elif st.session_state.tab == "XTB":
    tot_x = df_xo["Valoare_EUR"].sum() if not df_xo.empty else 0.0
    prof_x = df_xo["Profit_EUR"].sum() if not df_xo.empty else 0.0
    st.markdown(f'<div class="hud"><div class="t-sm">💼 PORTOFOLIU XTB PRINCIPAL • TOTAL: <b>{tot_x:,.2f} €</b> • PROFIT: <b style="color:{"#00FF66" if prof_x>=0 else "#FF5722"}">{prof_x:+,.2f} €</b></div></div>', unsafe_allow_html=True)
    if not df_xo.empty:
        df_x_show = df_xo.copy()
        df_x_show["Preț Mediu"] = df_x_show.apply(lambda r: f"{r['Pret_Mediu']:.2f} {get_currency(r['Simbol'])}" if r["Pret_Mediu"] > 0 else "-", axis=1)
        df_x_show["Valoare"] = df_x_show["Valoare_EUR"].apply(lambda v: f"{v:,.2f} €")
        df_x_show["Profit"] = df_x_show["Profit_EUR"].apply(lambda v: f"{v:+,.2f} €")
        cols_x = ["Instrument", "Simbol", "Categorie", "Cantitate", "Preț Mediu", "Valoare", "Profit"]
        st.dataframe(df_x_show[cols_x].style.apply(style_pnl_col, subset=["Profit"]), use_container_width=True, hide_index=True)
    else:
        st.info("Încarcă raportul XTB din tab-ul 'Import Rapoarte'.")

elif st.session_state.tab == "KRK":
    tot_k = df_kp["Valoare_EUR"].sum() if not df_kp.empty and "Valoare_EUR" in df_kp.columns else 0.0
    prof_k = df_kp["Profit_EUR"].sum() if not df_kp.empty and "Profit_EUR" in df_kp.columns else 0.0
    st.markdown(f'<div class="hud"><div class="t-sm">🪙 PORTOFOLIU KRAKEN CRYPTO • TOTAL: <b>{tot_k:,.2f} €</b> • PROFIT: <b style="color:{"#00FF66" if prof_k>=0 else "#FF5722"}">{prof_k:+,.2f} €</b></div></div>', unsafe_allow_html=True)
    if not df_kp.empty:
        df_k_show = df_kp.copy()
        df_k_show["Preț Mediu"] = df_k_show["Pret_Mediu"].apply(lambda v: f"{v:,.2f} €" if v > 0 else "-")
        df_k_show["Valoare"] = df_k_show["Valoare_EUR"].apply(lambda v: f"{v:,.2f} €")
        df_k_show["Profit"] = df_kp["Profit_EUR"].apply(lambda v: f"{v:+,.2f} €")
        cols_k = ["Monedă", "Simbol", "Cantitate", "Preț Mediu", "Valoare", "Profit"]
        st.dataframe(df_k_show[cols_k].style.apply(style_pnl_col, subset=["Profit"]), use_container_width=True, hide_index=True)
    else:
        st.info("Încarcă raportul CSV Kraken din tab-ul 'Import Rapoarte'.")

elif st.session_state.tab == "TRD":
    render_trading_tab(df_kp, owned_avg, owned_qty, get_logo_url, format_qty)

elif st.session_state.tab == "QTF":
    render_quantfury_tab()

elif st.session_state.tab == "IMP":
    st.markdown('<div class="hud"><div class="t-sm">📥 IMPORT RAPOARTE & SALVARE PERMANENTĂ PE GITHUB</div></div>', unsafe_allow_html=True)
    files = st.file_uploader("Încarcă rapoarte XTB (.zip/.xlsx) și/sau Kraken (.csv)", type=["zip", "csv", "xlsx"], accept_multiple_files=True)
    if files and st.button("🚀 Procesează și Salvează Permanent pe GitHub", use_container_width=True):
        load_files(files)
        st.rerun()

    st.markdown("---")
    st.markdown('<div class="t-sm">🗑️ CURĂȚARE / RESETARE DATE SALVATE</div>', unsafe_allow_html=True)
    d1, d2 = st.columns(2)
    if d1.button("🗑️ Șterge toate datele XTB", use_container_width=True):
        gh_save_json("xtb_data.json", list())
        st.rerun()
    if d2.button("🗑️ Șterge toate datele Kraken", use_container_width=True):
        gh_save_json("kraken_data.json", list())
        st.rerun()
