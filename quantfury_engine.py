from datetime import datetime
import re
import pandas as pd
import pdfplumber
import plotly.graph_objects as go
import streamlit as st

from engine import gh_load_json, gh_save_json
from trading_engine import render_quantfury_trading


def _clean_num(val):
    if val is None:
        return 0.0
    s = str(val).replace("₮", "").replace("$", "").replace("F", "").replace("¥", "").replace("+", "").strip()
    s = re.sub(r"[^\d.\-]", "", s)
    if not s or s in ("-", "."):
        return 0.0
    if s.count(".") > 1:
        parts = s.split(".")
        s = "".join(parts[:-1]) + "." + parts[-1]
    try:
        return float(s)
    except Exception:
        return 0.0


def _parse_qf_date(dt_str):
    if not dt_str:
        return pd.NaT
    date_part = str(dt_str).strip().split(" ")[0]
    return pd.to_datetime(date_part, dayfirst=True, errors="coerce")


def _hud_card(col, title, val, sub, val_color="#FFF"):
    html = f'<div class="hud"><div class="t-sm">{title}</div><div class="v-lg" style="color:{val_color}">{val}</div><div class="t-sm">{sub}</div></div>'
    col.markdown(html, unsafe_allow_html=True)


def parse_quantfury_pdfs(uploaded_files):
    cash_events = []
    closed_positions = []

    for f in uploaded_files:
        if not f.name.lower().endswith(".pdf"):
            continue
        with pdfplumber.open(f) as pdf:
            full_text = "\n".join((p.extract_text() or "") for p in pdf.pages)

            if "Estado de la cuenta en efectivo" in full_text:
                for page in pdf.pages:
                    tables = page.extract_tables() or []
                    for tbl in tables:
                        for row in tbl:
                            cells = [str(c or "").strip() for c in row]
                            if len(cells) >= 4 and ("Depósito" in cells[1] or "Retiro" in cells[1]):
                                tip = "Depunere" if "Depósito" in cells[1] else "Retragere"
                                val = abs(_clean_num(cells[3]))
                                if val > 0:
                                    cash_events.append({
                                        "Data": cells[0],
                                        "Tip": tip,
                                        "Detalii": cells[2].replace("\n", " "),
                                        "Suma_USD": val,
                                    })

            elif "Informe del historial de trading" in full_text:
                cur_sym = ""
                cur_dir = ""
                cur_open_date = ""
                cur_close_date = ""
                cur_open_price = 0.0
                cur_close_price = 0.0
                cur_max_val = 0.0
                cur_legs_pnl = 0.0

                for page in pdf.pages:
                    text = page.extract_text() or ""
                    for line in text.splitlines():
                        line_s = line.strip()
                        if not line_s:
                            continue

                        if line_s.startswith("Total"):
                            m_tot = re.search(r"([+\-]\s*[\$₮F¥]?\s*[\d,.]+)\s*$", line_s)
                            pnl_tot = _clean_num(m_tot.group(1)) if m_tot else cur_legs_pnl
                            if cur_sym:
                                ret_pct = (pnl_tot / cur_max_val * 100) if cur_max_val > 0 else 0.0
                                closed_positions.append({
                                    "Simbol": cur_sym,
                                    "Directie": cur_dir,
                                    "Data_Deschidere": cur_open_date,
                                    "Data_Inchidere": cur_close_date or cur_open_date,
                                    "Capital_USD": round(cur_max_val, 2),
                                    "Pret_Intrare": cur_open_price,
                                    "Pret_Iesire": cur_close_price,
                                    "PnL_USD": round(pnl_tot, 2),
                                    "Randament_Pct": round(ret_pct, 2),
                                })
                            cur_sym, cur_dir, cur_open_date, cur_close_date = "", "", "", ""
                            cur_open_price, cur_close_price, cur_max_val, cur_legs_pnl = 0.0, 0.0, 0.0, 0.0
                            continue

                        m = re.match(
                            r"^([A-Z0-9]+/[A-Z0-9]+)\s+(\d{2}/\d{2}/\d{4}\s+\d{1,2}:\d{2}:\d{2}\s+[AP]M\s+UTC)\s+((?:COMPRAR|VENDER)\s*\((?:abrir|añadir|reducir|cerrar)\))\s+([\d,.]+)\s+([\d,.]+)\s+[A-Z0-9]+\s+([\$₮F¥]?[\d,.]+)(?:\s+([+\-][\$₮F¥]?[\d,.]+))?$",
                            line_s,
                        )
                        if m:
                            sym, dt_str, act, pr_s, _, val_s, pnl_s = m.groups()
                            pr = _clean_num(pr_s)
                            val = _clean_num(val_s)
                            pnl_leg = _clean_num(pnl_s) if pnl_s else 0.0

                            if "(abrir)" in act:
                                cur_sym = sym
                                cur_dir = "LONG 🟢" if "COMPRAR" in act else "SHORT 🔴"
                                cur_open_date = dt_str
                                cur_open_price = pr
                                cur_max_val = val
                                cur_legs_pnl = 0.0
                            elif "(añadir)" in act:
                                cur_max_val += val
                            elif "(reducir)" in act:
                                cur_legs_pnl += pnl_leg
                            elif "(cerrar)" in act:
                                cur_close_date = dt_str
                                cur_close_price = pr
                                cur_legs_pnl += pnl_leg
                                if val > cur_max_val:
                                    cur_max_val = val

    return {"cash": cash_events, "trades": closed_positions}
def _render_period_dashboard(df_t_sub, df_c_sub, key_prefix):
    if df_t_sub.empty and df_c_sub.empty:
        st.info("Nu există operațiuni de trading sau mișcări de numerar în această perioadă.")
        return

    p_dep = df_c_sub[df_c_sub["Tip"] == "Depunere"]["Suma_USD"].sum() if not df_c_sub.empty else 0.0
    p_ret = df_c_sub[df_c_sub["Tip"] == "Retragere"]["Suma_USD"].sum() if not df_c_sub.empty else 0.0
    p_net = p_dep - p_ret

    cnt = len(df_t_sub)
    pnl = df_t_sub["PnL_USD"].sum() if not df_t_sub.empty else 0.0
    w = len(df_t_sub[df_t_sub["PnL_USD"] > 0]) if not df_t_sub.empty else 0
    l = len(df_t_sub[df_t_sub["PnL_USD"] < 0]) if not df_t_sub.empty else 0
    wr = (w / cnt * 100) if cnt > 0 else 0.0
    roi = df_t_sub["Randament_Pct"].mean() if not df_t_sub.empty else 0.0

    c1, c2, c3, c4 = st.columns(4)
    _hud_card(c1, "NUMERAR PERIOADĂ", f"${p_dep:,.2f}", f"Retras: ${p_ret:,.2f} • Net: ${p_net:+,.2f}", "#00F3FF")
    pnl_c = "#00FF66" if pnl >= 0 else "#FF5722"
    _hud_card(c2, "PROFIT / PIERDERE", f"${pnl:+,.2f}", f"{cnt} poziții închise", pnl_c)
    _hud_card(c3, "WIN RATE PERIOADĂ", f"{wr:.1f}%", f"{w} câștigate / {l} pierdute")
    roi_c = "#00FF66" if roi >= 0 else "#FF5722"
    _hud_card(c4, "RANDAMENT MEDIU", f"{roi:+.2f}%", "Pe operațiune", roi_c)

    if not df_t_sub.empty:
        df_plot = df_t_sub.copy()
        df_plot["PnL_Cumulat"] = df_plot["PnL_USD"].cumsum()
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=list(range(1, len(df_plot) + 1)),
                y=df_plot["PnL_Cumulat"],
                mode="lines+markers",
                fill="tozeroy",
                line=dict(color="#00F3FF", width=2),
                name="PnL Cumulat ($)",
            )
        )
        fig.add_hline(y=0, line_dash="dash", line_color="#94A3B8")
        fig.update_layout(
            title="Evoluția Cumulată a Profitului/Pierderii ($)",
            paper_bgcolor="#0B0E14",
            plot_bgcolor="#0B0E14",
            font_color="#E2E8F0",
            height=260,
            margin=dict(l=10, r=10, t=35, b=10),
        )
        st.plotly_chart(fig, use_container_width=True, key=f"{key_prefix}_chart")

        st.markdown("**📌 RANDAMENT PE ACTIV (ÎN ACEASTĂ PERIOADĂ)**")
        grp_sym = (
            df_t_sub.groupby("Simbol", as_index=False)
            .agg(
                Operatiuni=("PnL_USD", "count"),
                Castigate=("PnL_USD", lambda s: (s > 0).sum()),
                Pierdute=("PnL_USD", lambda s: (s < 0).sum()),
                Profit_Pierdere_USD=("PnL_USD", "sum"),
                Randament_Mediu_Pct=("Randament_Pct", "mean"),
            )
            .sort_values("Profit_Pierdere_USD", ascending=False)
        )
        grp_sym["Win_Rate_%"] = (grp_sym["Castigate"] / grp_sym["Operatiuni"] * 100).round(1)
        grp_sym["Profit_Pierdere_USD"] = grp_sym["Profit_Pierdere_USD"].apply(lambda v: f"${v:+,.2f}")
        grp_sym["Randament_Mediu_Pct"] = grp_sym["Randament_Mediu_Pct"].apply(lambda v: f"{v:+.2f}%")
        st.dataframe(grp_sym, use_container_width=True, hide_index=True)

        st.markdown("**📋 OPERAȚIUNI ÎNCHISE**")
        f1, f2 = st.columns((2, 1))
        syms_avail = ["Toate"] + sorted(df_t_sub["Simbol"].unique().tolist())
        sel_s = f1.selectbox("Filtrează după activ:", syms_avail, key=f"{key_prefix}_sym")
        sel_res = f2.selectbox(
            "Filtrează după rezultat:",
            ["Toate", "Doar Câștigătoare (+)", "Doar Pierzătoare (-)"],
            key=f"{key_prefix}_res",
        )

        df_show = df_t_sub.copy()
        if sel_s != "Toate":
            df_show = df_show[df_show["Simbol"] == sel_s]
        if sel_res == "Doar Câștigătoare (+)":
            df_show = df_show[df_show["PnL_USD"] > 0]
        elif sel_res == "Doar Pierzătoare (-)":
            df_show = df_show[df_show["PnL_USD"] < 0]

        df_show = df_show.iloc[::-1].copy()
        df_show["Capital"] = df_show["Capital_USD"].apply(lambda v: f"${v:,.2f}")
        df_show["Profit/Pierdere"] = df_show["PnL_USD"].apply(lambda v: f"${v:+,.2f}")
        df_show["Randament"] = df_show["Randament_Pct"].apply(lambda v: f"{v:+.2f}%")
        cols_disp = [
            "Data_Inchidere",
            "Simbol",
            "Directie",
            "Capital",
            "Pret_Intrare",
            "Pret_Iesire",
            "Profit/Pierdere",
            "Randament",
        ]
        st.dataframe(df_show[cols_disp], use_container_width=True, hide_index=True)

    if not df_c_sub.empty:
        st.markdown("**💳 DEPUNERI ȘI RETRAGERI (CUENTA EN EFECTIVO)**")
        df_c_disp = df_c_sub.copy()
        df_c_disp["Suma"] = df_c_disp["Suma_USD"].apply(lambda v: f"${v:,.2f}")
        st.dataframe(df_c_disp[["Data", "Tip", "Detalii", "Suma"]], use_container_width=True, hide_index=True)
def render_quantfury_tab(get_logo_url_fn):
    qf_data = gh_load_json("quantfury_data.json", {"cash": [], "trades": []})
    cash_list = qf_data.get("cash", [])
    trades_list = qf_data.get("trades", [])

    df_c = pd.DataFrame(cash_list) if cash_list else pd.DataFrame()
    df_t = pd.DataFrame(trades_list) if trades_list else pd.DataFrame()

    tot_dep = df_c[df_c["Tip"] == "Depunere"]["Suma_USD"].sum() if not df_c.empty else 0.0
    tot_ret = df_c[df_c["Tip"] == "Retragere"]["Suma_USD"].sum() if not df_c.empty else 0.0
    net_invested = tot_dep - tot_ret

    tot_trades = len(df_t)
    tot_pnl = df_t["PnL_USD"].sum() if not df_t.empty else 0.0
    wins = len(df_t[df_t["PnL_USD"] > 0]) if not df_t.empty else 0
    losses = len(df_t[df_t["PnL_USD"] < 0]) if not df_t.empty else 0
    win_rate = (wins / tot_trades * 100) if tot_trades > 0 else 0.0
    avg_roi = df_t["Randament_Pct"].mean() if not df_t.empty else 0.0

    k1, k2, k3, k4 = st.columns(4)
    _hud_card(k1, "TOTAL DEPUNERI vs RETRAGERI", f"${tot_dep:,.2f}", f"Retras: ${tot_ret:,.2f} • Net: ${net_invested:,.2f}", "#00F3FF")
    pnl_col = "#00FF66" if tot_pnl >= 0 else "#FF5722"
    _hud_card(k2, "TOTAL PROFIT / PIERDERE", f"${tot_pnl:+,.2f}", f"{tot_trades} poziții închise", pnl_col)
    _hud_card(k3, "WIN RATE GLOBAL", f"{win_rate:.1f}%", f"{wins} câștigate / {losses} pierdute")
    roi_col = "#00FF66" if avg_roi >= 0 else "#FF5722"
    _hud_card(k4, "RANDAMENT MEDIU GLOBAL", f"{avg_roi:+.2f}%", "Comisioane: 0.00% (Quantfury)", roi_col)

    sub_trd, sub_rep = st.tabs(["⚡ Semnale Trading Live (Long & Short)", "📊 Rapoarte PDF & Istoric Cont"])

    with sub_trd:
        render_quantfury_trading(get_logo_url_fn)

    with sub_rep:
        with st.expander("📥 Încarcă / Actualizează Rapoartele PDF Quantfury", expanded=(len(trades_list) == 0)):
            qf_files = st.file_uploader(
                "Selectează PDF-urile din Quantfury (Estado de la cuenta en efectivo + Informe del historial de trading):",
                type=["pdf"],
                accept_multiple_files=True,
                key="qf_uploader",
            )
            c_imp, c_del = st.columns((2, 1))
            if qf_files and c_imp.button("🚀 Procesează și Salvează pe GitHub", use_container_width=True):
                parsed = parse_quantfury_pdfs(qf_files)
                new_cash = parsed["cash"] if parsed["cash"] else cash_list
                new_trades = parsed["trades"] if parsed["trades"] else trades_list
                gh_save_json("quantfury_data.json", {"cash": new_cash, "trades": new_trades})
                st.success(f"Importat: {len(new_cash)} mișcări numerar și {len(new_trades)} poziții închise!")
                st.rerun()
            if c_del.button("🗑️ Resetează datele Quantfury", use_container_width=True):
                gh_save_json("quantfury_data.json", {"cash": [], "trades": []})
                st.rerun()

        if not df_t.empty or not df_c.empty:
            cutoff_date = st.date_input(
                "📅 Dată separare istoric (afișează tot ce s-a întâmplat începând cu această dată):",
                value=datetime(2026, 12, 19).date(),
                key="qf_cutoff_date",
            )
            cutoff_ts = pd.Timestamp(cutoff_date)

            if not df_t.empty:
                df_t["Parsed_Date"] = df_t["Data_Inchidere"].apply(_parse_qf_date)
                df_t_new = df_t[df_t["Parsed_Date"] >= cutoff_ts].copy()
                df_t_old = df_t[df_t["Parsed_Date"] < cutoff_ts].copy()
            else:
                df_t_new, df_t_old = pd.DataFrame(), pd.DataFrame()

            if not df_c.empty:
                df_c["Parsed_Date"] = df_c["Data"].apply(_parse_qf_date)
                df_c_new = df_c[df_c["Parsed_Date"] >= cutoff_ts].copy()
                df_c_old = df_c[df_c["Parsed_Date"] < cutoff_ts].copy()
            else:
                df_c_new, df_c_old = pd.DataFrame(), pd.DataFrame()

            n_new = len(df_t_new)
            w_new = len(df_t_new[df_t_new["PnL_USD"] > 0]) if n_new > 0 else 0
            l_new = len(df_t_new[df_t_new["PnL_USD"] < 0]) if n_new > 0 else 0

            st.markdown(
                f"### 🚀 PERIOADĂ NOUĂ (Începând cu {cutoff_date.strftime('%d/%m/%Y')}) — **{n_new} operațiuni** ({w_new} ✅ / {l_new} ❌)"
            )
            _render_period_dashboard(df_t_new, df_c_new, "new_period")

            n_old = len(df_t_old)
            w_old = len(df_t_old[df_t_old["PnL_USD"] > 0]) if n_old > 0 else 0
            l_old = len(df_t_old[df_t_old["PnL_USD"] < 0]) if n_old > 0 else 0

            st.markdown("---")
            st.markdown(
                f"### 📜 ISTORIC ANTERIOR (Înainte de {cutoff_date.strftime('%d/%m/%Y')}) — **{n_old} operațiuni** ({w_old} ✅ / {l_old} ❌)"
            )
            _render_period_dashboard(df_t_old, df_c_old, "old_period")
