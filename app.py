import streamlit as st
import plotly.graph_objects as go
import pandas as pd
import numpy as np
import zipfile, io, os
from datetime import datetime
import pytz
import yfinance as yf

st.set_page_config(page_title="NEXUS // RSI 30 + SMA 200 & Retroceso", page_icon="⚡", layout="wide", initial_sidebar_state="collapsed")

DATA_DIR = "saved_portfolio"
os.makedirs(DATA_DIR, exist_ok=True)

THEMES = {
    "⚡ Quantum Cyan & Orange": {"bg": "radial-gradient(circle at 15% 10%, #0D1B38 0%, #060911 55%, #030508 100%)", "c1": "#00F3FF", "c2": "#FF5722", "c3": "#00FF66"},
    "🟠 ProRealTime Dark": {"bg": "#0B0E14", "c1": "#38BDF8", "c2": "#FF5722", "c3": "#00C805"},
    "🟢 Matrix Cyber Green": {"bg": "radial-gradient(circle at 20% 10%, #062114 0%, #030A06 60%, #010402 100%)", "c1": "#00FF66", "c2": "#10B981", "c3": "#34D399"},
}

if "theme_name" not in st.session_state: st.session_state.theme_name = "⚡ Quantum Cyan & Orange"
if "tab" not in st.session_state: st.session_state.tab = "FIB"

th = THEMES[st.session_state.theme_name]

st.markdown(f"""
<style>
.stApp {{ background: {th['bg']}; color: #E2E8F0 !important; font-family: 'Inter', sans-serif; }}
header[data-testid="stHeader"] {{ background: rgba(6, 9, 17, 0.85); }}
.hud-box {{ background: linear-gradient(135deg, rgba(15,23,42,0.92), rgba(8,12,24,0.96)); border: 1px solid {th['c1']}45; border-radius: 10px; padding: 14px 18px; box-shadow: 0 4px 20px rgba(0,0,0,0.4); }}
.hud-orange {{ border-left: 3px solid {th['c2']}; }}
.hud-cyan {{ border-left: 3px solid {th['c1']}; }}
.hud-green {{ border-left: 3px solid {th['c3']}; }}
.hud-purple {{ border-left: 3px solid #A855F7; }}
.hud-title {{ font-size: 0.72rem; color: #94A3B8; letter-spacing: 1px; text-transform: uppercase; margin-bottom: 5px; font-weight: 600; }}
.hud-val {{ font-family: 'JetBrains Mono', monospace; font-size: 1.4rem; font-weight: 700; color: #FFFFFF; }}
.hud-sub {{ font-size: 0.78rem; color: #94A3B8; margin-top: 4px; }}
div.stButton > button, div[data-testid="stPopover"] > button {{ background: linear-gradient(90deg, {th['c1']}20 0%, rgba(15, 23, 42, 0.9) 100%) !important; color: #E2E8F0 !important; font-size: 0.78rem !important; border: 1px solid {th['c1']}55 !important; border-radius: 8px; padding: 0.5rem 0.8rem !important; font-weight: 600; }}
</style>
""", unsafe_allow_html=True)

def xtb_to_yf(sym):
    s = str(sym).strip().upper()
    if s.endswith(".US"): return s[:-3]
    if s.endswith(".UK"): return s[:-3] + ".L"
    return s

@st.cache_data(ttl=600)
def get_market_pulse():
    res = {}
    for name, sym in {"S&P 500": "^GSPC", "NASDAQ": "^IXIC", "BTC-EUR": "BTC-EUR", "EURUSD": "EURUSD=X"}.items():
        try:
            h = yf.Ticker(sym).history(period="2d")
            c, p = float(h["Close"].iloc[-1]), float(h["Close"].iloc[-2])
            res[name] = (c, ((c - p) / p) * 100)
        except: res[name] = (0.0, 0.0)
    return res

@st.cache_data(ttl=1800)
def analyze_custom_rule(xtb_sym, tf="1d"):
    yf_sym = xtb_to_yf(xtb_sym)
    hist_period = "2y" if tf == "1d" else "5y"
    try:
        df = yf.Ticker(yf_sym).history(period=hist_period, interval=tf)
        if df.empty or len(df) < 50: return None

        high = df["High"]
        low = df["Low"]
        close = df["Close"]
        p_cur = float(close.iloc[-1])

        # 1. RSI (14)
        delta = close.diff()
        rs = delta.clip(lower=0).rolling(14).mean() / (-delta.clip(upper=0)).rolling(14).mean()
        rsi_series = 100 - (100 / (1 + rs))
        rsi = float(rsi_series.iloc[-1])

        # 2. SMA (200)
        df["SMA200"] = close.rolling(200).mean()
        sma200 = float(df["SMA200"].iloc[-1]) if not np.isnan(df["SMA200"].iloc[-1]) else float(close.mean())
        sub_sma200 = p_cur < sma200

        # 3. Detecție RETROCESO (retragere de min -8% fata de maximul ultimelor 60 perioade)
        recent_window = df.tail(60)
        recent_high = float(recent_window["High"].max())
        recent_low = float(recent_window["Low"].min())
        drop_from_high_pct = ((p_cur - recent_high) / recent_high) * 100

        # Fibonacci pe ultimul val (de la minimul la maximul ferestrei de 90 perioade)
        wave_df = df.tail(90)
        w_min = float(wave_df["Low"].min())
        w_max = float(wave_df["High"].max())
        w_diff = w_max - w_min if (w_max - w_min) > 0 else 1.0
        f382 = w_max - w_diff * 0.382
        f500 = w_max - w_diff * 0.500
        f618 = w_max - w_diff * 0.618

        # Este retroceso daca a scazut intre -7% si -35% din maximul recent (corectie, nu prabusire totala)
        is_retroceso = (-35.0 <= drop_from_high_pct <= -7.0)

        # 4. EVALUARE REGULI EXACTE ALE UTILIZATORULUI
        if is_retroceso:
            if rsi < 30:
                semnal = "🚨 CUMPĂRĂ (RETROCESO + RSI < 30)"
                explicatie = f"Retroceso activ ({drop_from_high_pct:.1f}% din vârf) și RSI ({rsi:.1f}) sub 30! Se ignoră SMA 200."
                can_buy = True
                aloc_l1, aloc_l2 = 70, 30
            else:
                semnal = "⚠️ ALERTĂ RETROCESO (Așteaptă RSI < 30)"
                explicatie = f"Activul face retroceso ({drop_from_high_pct:.1f}% din maximul {recent_high:.2f}), dar RSI este {rsi:.1f}. Pregătește ordinul pentru RSI < 30."
                can_buy = False
                aloc_l1, aloc_l2 = 50, 50
        else:
            if rsi < 30 and sub_sma200:
                semnal = "🟢 CUMPĂRĂ (RSI < 30 + Sub SMA 200)"
                explicatie = f"Ambele condiții îndeplinite: RSI ({rsi:.1f}) < 30 și Preț ({p_cur:.2f}) < SMA 200 ({sma200:.2f})."
                can_buy = True
                aloc_l1, aloc_l2 = 60, 40
            elif rsi < 30 and not sub_sma200:
                semnal = "🟡 RSI < 30, dar PESTE SMA 200"
                explicatie = f"RSI este {rsi:.1f} (< 30), dar prețul este peste SMA 200 ({sma200:.2f}) și nu este retroceso."
                can_buy = False
                aloc_l1, aloc_l2 = 40, 60
            else:
                semnal = "⏳ NU CUMPĂRA (Așteaptă semnal)"
                explicatie = f"RSI este {rsi:.1f} (peste 30) • Preț {'sub' if sub_sma200 else 'peste'} SMA 200 ({sma200:.2f})."
                can_buy = False
                aloc_l1, aloc_l2 = 40, 60

        # 5. Preturi sugerate pentru Buy Limit 1 si Buy Limit 2 (strict sub pretul curent)
        suporturi = sorted([f382, f500, f618, sma200, w_min], reverse=True)
        valide = [x for x in suporturi if x < p_cur * 0.99]
        lim1 = round(valide[0], 2) if len(valide) >= 1 else round(p_cur * 0.95, 2)
        lim2 = round(valide[1], 2) if len(valide) >= 2 else round(lim1 * 0.94, 2)

        return {
            "xtb_sym": xtb_sym, "df": df, "cur": round(p_cur, 2),
            "rsi": round(rsi, 1), "sma200": round(sma200, 2), "sub_sma200": sub_sma200,
            "is_retroceso": is_retroceso, "drop_pct": round(drop_from_high_pct, 1),
            "recent_high": round(recent_high, 2), "f382": round(f382, 2), "f500": round(f500, 2), "f618": round(f618, 2),
            "semnal": semnal, "explicatie": explicatie, "can_buy": can_buy,
            "buy_lim1": lim1, "buy_lim2": lim2, "aloc_l1": aloc_l1, "aloc_l2": aloc_l2
        }
    except:
        return None
def parse_xtb(lines):
    op, cash = [], []
    mode = None
    for line in lines:
        sep = ";" if line.count(";") > line.count(",") else ","
        p = [x.strip().strip('"') for x in line.split(sep)]
        if not any(p): continue
        if p[0] in ["Closed Positions", "Cash Operations", "Open Positions"]: mode = p[0]; continue
        if mode == "Open Positions" and p[0] == "Product" and "Instrument" in p[1]: mode = "OPEN"; continue
        if mode == "Cash Operations" and p[0] == "Type" and p[1] == "Instrument": mode = "CASH"; continue
        if mode == "OPEN" and p[0] in ["My Trades", "Investment Plan", "Investment Plans"] and len(p) >= 14 and not p[1].isdigit():
            try: op.append({"Platformă": "XTB", "Instrument": p[1], "Simbol": p[2], "Categorie": p[3] or "STOCK", "Cantitate": float(p[5] or 0), "Valoare_EUR": float(p[6] or 0), "Profit_EUR": float(p[13] or 0)})
            except: pass
        elif mode == "CASH" and len(p) >= 6:
            if p[0] == "Total": mode = None; continue
            try: cash.append({"Tip": p[0], "Suma_EUR": float(p[5] or 0)})
            except: pass
    return pd.DataFrame(op), pd.DataFrame(cash)

def parse_kraken(text):
    df = pd.read_csv(io.StringIO(text)).sort_values("time")
    holdings = {}
    for _, r in df.iterrows():
        t, a, amt, fee = str(r["type"]), str(r["asset"]).strip(), float(r["amount"]), float(r["fee"])
        if t in ["hybridearnwithdrawal", "hybridearndeposit"]: continue
        holdings[a] = holdings.get(a, 0.0) + amt - fee
    active = {k: v for k, v in holdings.items() if v > 1e-6}
    pos = [{"Platformă": "Kraken", "Instrument": f"Kraken {a}", "Simbol": f"{a}-EUR" if a != "EUR" else "EUR", "Categorie": "CRYPTO", "Cantitate": q, "Valoare_EUR": 0.0, "Profit_EUR": 0.0} for a, q in active.items() if a != "EUR"]
    return pd.DataFrame(pos)

def save_and_load(files):
    xo, xc, kp, items = [], [], [], []
    for f in files:
        if f.name.lower().endswith(".zip"):
            with zipfile.ZipFile(f, "r") as z:
                items.extend([(n.lower(), z.read(n)) for n in z.namelist() if not n.startswith("__MACOSX") and not n.endswith("/")])
        else:
            items.append((f.name.lower(), f.getvalue()))
    for name, raw in items:
        if name.endswith((".xlsx", ".xls")):
            xls = pd.ExcelFile(io.BytesIO(raw))
            lines = [",".join(["" if pd.isna(v) else str(v).strip() for v in r]) for s in xls.sheet_names for _, r in pd.read_excel(xls, s, header=None).iterrows()]
            o, c = parse_xtb(lines)
            xo.append(o); xc.append(c)
        elif name.endswith(".csv"):
            txt = raw.decode("utf-8-sig", errors="replace")
            if "Open Positions" in txt or "Account number" in txt[:1000]:
                o, c = parse_xtb(txt.splitlines())
                xo.append(o); xc.append(c)
            elif "txid" in txt[:500]:
                kp.append(parse_kraken(txt))
    for name, df_i in [("xo", xo), ("xc", xc), ("kp", kp)]:
        (pd.concat(df_i, ignore_index=True) if df_i else pd.DataFrame()).to_pickle(f"{DATA_DIR}/{name}.pkl")

def load_saved():
    if os.path.exists(f"{DATA_DIR}/xo.pkl"):
        return tuple(pd.read_pickle(f"{DATA_DIR}/{n}.pkl") if os.path.exists(f"{DATA_DIR}/{n}.pkl") else pd.DataFrame() for n in ["xo", "xc", "kp"])
    return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

df_xo, df_xc, df_kp = load_saved()
pulse = get_market_pulse()

now_es = datetime.now(pytz.timezone("Europe/Madrid")).strftime("%H:%M")
now_us = datetime.now(pytz.timezone("America/New_York")).strftime("%H:%M")

h1, h2, h3, h4 = st.columns((1.8, 1, 1, 1))
with h1:
    sp_v, sp_c = pulse["S&P 500"]; btc_v, btc_c = pulse["BTC-EUR"]; eu_v, _ = pulse["EURUSD"]
    st.markdown(f'<div class="hud-box hud-cyan"><b>S&P 500:</b> {sp_v:,.1f} ({sp_c:+.2f}%) | <b>BTC:</b> €{btc_v:,.0f} ({btc_c:+.2f}%) | <b>EUR/USD:</b> {eu_v:.4f}<div class="hud-sub">🕒 {now_es} ES | {now_us} US • REGULĂ: RSI &lt; 30 + SMA 200 / RETROCESO</div></div>', unsafe_allow_html=True)

v_xtb = df_xo["Valoare_EUR"].sum() if not df_xo.empty else 0.0
p_xtb = df_xo["Profit_EUR"].sum() if not df_xo.empty else 0.0
h2.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">PORTOFOLIU XTB</div><div class="hud-val" style="color:{th["c1"]}">{v_xtb:,.2f} €</div><div class="hud-sub">{len(df_xo)} poziții active</div></div>', unsafe_allow_html=True)
h3.markdown(f'<div class="hud-box hud-green"><div class="hud-title">PROFIT LATENT XTB</div><div class="hud-val" style="color:{"#00FF66" if p_xtb>=0 else "#FF5722"}">{p_xtb:+,.2f} €</div><div class="hud-sub">Buy & Hold</div></div>', unsafe_allow_html=True)
h4.markdown('<div class="hud-box hud-purple"><div class="hud-title">FILTRU INTRARE</div><div class="hud-val" style="color:#A855F7">RSI &lt; 30</div><div class="hud-sub">Sub SMA 200 sau Retroceso</div></div>', unsafe_allow_html=True)

st.write("")
b1, b2, b3, b4 = st.columns((1.3, 1.3, 1.3, 0.25))
if b1.button("🎯 Scanner RSI 30 / SMA 200 / Retroceso", use_container_width=True): st.session_state.tab = "FIB"
if b2.button("💼 Portofoliu XTB / Kraken", use_container_width=True): st.session_state.tab = "PORT"
if b3.button("📥 Import Rapoarte (.ZIP/.XLSX)", use_container_width=True): st.session_state.tab = "IMP"
with b4:
    with st.popover("⚙️", use_container_width=True):
        new_th = st.selectbox("Temă", list(THEMES.keys()), index=list(THEMES.keys()).index(st.session_state.theme_name))
        if new_th != st.session_state.theme_name:
            st.session_state.theme_name = new_th; st.rerun()
        if st.button("🔄 Refresh Date Live", use_container_width=True):
            st.cache_data.clear(); st.rerun()

st.write("")

if st.session_state.tab == "FIB":
    default_list = ["ABEA.DE", "CAT.US", "UNH.US", "O.US", "NVO.US", "OXY.US", "BTC-EUR", "ETH-EUR", "SOL-EUR"]
    if not df_xo.empty:
        for s in df_xo["Simbol"].dropna().unique().tolist():
            if s not in default_list: default_list.insert(0, s)
    if not df_kp.empty:
        for s in df_kp["Simbol"].dropna().unique().tolist():
            if s not in default_list: default_list.append(s)

    c_sel, c_tf, c_bud = st.columns((2, 1, 1))
    with c_sel:
        selected_ticker = st.selectbox("🔍 Alege acțiunea (XTB) sau Crypto (Kraken):", default_list)
        custom_ticker = st.text_input("Sau scrie manual orice simbol (ex: NVDA.US, XRP-EUR, SXR8.DE):", value="")
        active_ticker = custom_ticker.strip().upper() if custom_ticker.strip() else selected_ticker
    with c_tf:
        tf_sel = st.selectbox("Interval grafic:", ["1d", "1wk"], index=0, format_func=lambda x: "Zilnic (1D - Recomandat)" if x == "1d" else "Săptămânal (1W)")
    with c_bud:
        buget_eur = st.number_input("💰 Buget de acumulat (€):", min_value=10.0, max_value=100000.0, value=100.0, step=10.0)

    ai = analyze_custom_rule(active_ticker, tf=tf_sel)

    if ai:
        box_cls = "hud-green" if ai["can_buy"] else ("hud-orange" if ai["is_retroceso"] else "hud-purple")
        st.markdown(f'<div class="hud-box {box_cls}" style="margin-bottom:14px;"><div class="hud-title">🎯 VERDICT REGULĂ PERSONALĂ ({ai["xtb_sym"]})</div><div style="font-size:1.12rem; font-weight:700; color:#FFFFFF;">{ai["semnal"]}</div><div class="hud-sub" style="color:#CBD5E1; margin-top:4px;">{ai["explicatie"]}</div></div>', unsafe_allow_html=True)

        o1, o2, o3, o4 = st.columns(4)
        o1.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">PREȚ vs SMA (200)</div><div class="hud-val">{ai["cur"]:.2f}</div><div class="hud-sub">SMA 200: <b>{ai["sma200"]:.2f}</b> ({"Sub SMA ✅" if ai["sub_sma200"] else "Peste SMA"})</div></div>', unsafe_allow_html=True)
        o2.markdown(f'<div class="hud-box {"hud-green" if ai["rsi"]<30 else "hud-orange"}"><div class="hud-title">RSI (14) & RETROCESO</div><div class="hud-val" style="color:{"#00FF66" if ai["rsi"]<30 else "#FF5722"}">{ai["rsi"]}</div><div class="hud-sub">Retragere vârf: <b>{ai["drop_pct"]}%</b> ({"Retroceso ✅" if ai["is_retroceso"] else "Normal"})</div></div>', unsafe_allow_html=True)
        o3.markdown(f'<div class="hud-box hud-green"><div class="hud-title">🟢 BUY LIMIT 1 ({ai["aloc_l1"]}%)</div><div class="hud-val" style="color:{th["c3"]}">{ai["buy_lim1"]:.2f}</div><div class="hud-sub">Alocare: <b>{buget_eur*(ai["aloc_l1"]/100):.0f} €</b> (~{(buget_eur*(ai["aloc_l1"]/100))/ai["buy_lim1"]:.4f} unit.)</div></div>', unsafe_allow_html=True)
        o4.markdown(f'<div class="hud-box hud-cyan"><div class="hud-title">💎 BUY LIMIT 2 ({ai["aloc_l2"]}%)</div><div class="hud-val" style="color:{th["c1"]}">{ai["buy_lim2"]:.2f}</div><div class="hud-sub">Alocare: <b>{buget_eur*(ai["aloc_l2"]/100):.0f} €</b> (~{(buget_eur*(ai["aloc_l2"]/100))/ai["buy_lim2"]:.4f} unit.)</div></div>', unsafe_allow_html=True)

        st.write("")
        df_p = ai["df"].tail(220)
        fig = go.Figure()
        fig.add_trace(go.Candlestick(x=df_p.index, open=df_p["Open"], high=df_p["High"], low=df_p["Low"], close=df_p["Close"], name=ai["xtb_sym"], increasing_line_color="#00FF66", decreasing_line_color="#FF5722"))
        fig.add_trace(go.Scatter(x=df_p.index, y=df_p["SMA200"], mode="lines", name="SMA (200)", line=dict(color="#EF4444", width=2)))

        fig.add_hline(y=ai["f382"], line_dash="dot", line_color="#38BDF8", line_width=1.1, annotation_text=f"Fib 38.2% ({ai['f382']})", annotation_position="top left", annotation_font_color="#38BDF8")
        fig.add_hline(y=ai["f500"], line_dash="dot", line_color="#10B981", line_width=1.1, annotation_text=f"Fib 50.0% ({ai['f500']})", annotation_position="top left", annotation_font_color="#10B981")
        fig.add_hline(y=ai["buy_lim1"], line_dash="solid", line_color="#00FF66", line_width=1.8, annotation_text=f"🟢 BUY LIMIT 1: {ai['buy_lim1']}", annotation_position="bottom right", annotation_font_color="#00FF66")
        fig.add_hline(y=ai["buy_lim2"], line_dash="solid", line_color="#00F3FF", line_width=1.8, annotation_text=f"💎 BUY LIMIT 2: {ai['buy_lim2']}", annotation_position="bottom right", annotation_font_color="#00F3FF")

        fig.update_layout(
            title=f"Grafic {tf_sel.upper()} + SMA (200) & Retroceso: {ai['xtb_sym']}",
            paper_bgcolor="#0B0E14", plot_bgcolor="#0B0E14", font_color="#E2E8F0",
            height=460, xaxis_rangeslider_visible=False, margin=dict(l=15, r=15, t=45, b=15),
            yaxis=dict(gridcolor="#1E293B"), xaxis=dict(gridcolor="#1E293B")
        )
        st.plotly_chart(fig, use_container_width=True)

        st.markdown('<div class="hud-title">📋 SCANNER AUTOMAT PE TOATĂ LISTA (ALERTE RSI < 30, SMA 200 & RETROCESO)</div>', unsafe_allow_html=True)
        scan_rows = []
        for tk in default_list[:18]:
            d = analyze_custom_rule(tk, tf=tf_sel)
            if d:
                scan_rows.append({
                    "Simbol": d["xtb_sym"],
                    "Preț": d["cur"],
                    "SMA (200)": d["sma200"],
                    "RSI (14)": d["rsi"],
                    "Retroceso %": f"{d['drop_pct']}%",
                    "Status Retroceso": "⚠️ DA" if d["is_retroceso"] else "Nu",
                    "🟢 Buy Limit 1": d["buy_lim1"],
                    "💎 Buy Limit 2": d["buy_lim2"],
                    "Verdict": d["semnal"]
                })
        if scan_rows:
            st.dataframe(pd.DataFrame(scan_rows), use_container_width=True, hide_index=True)
    else:
        st.warning(f"Nu s-au putut descărca datele pentru **{active_ticker}**.")

elif st.session_state.tab == "PORT":
    df_all = pd.concat([df_xo, df_kp], ignore_index=True)
    if not df_all.empty:
        st.dataframe(df_all, use_container_width=True, hide_index=True)
    else:
        st.info("Încarcă rapoartele din tab-ul 'Import Rapoarte'.")

elif st.session_state.tab == "IMP":
    st.markdown('<div class="hud-box hud-orange"><div class="hud-title">⚡ IMPORT RAPOARTE XTB & KRAKEN (.ZIP / .XLSX / .CSV)</div></div>', unsafe_allow_html=True)
    files = st.file_uploader("Încarcă rapoartele tale", type=["zip", "csv", "xlsx"], accept_multiple_files=True)
    if files:
        save_and_load(files)
        st.success("✅ Date salvate!")
    if os.path.exists(f"{DATA_DIR}/xo.pkl") and st.button("🗑️ Șterge datele salvate"):
        for fn in os.listdir(DATA_DIR):
            os.remove(os.path.join(DATA_DIR, fn))
        st.rerun()
