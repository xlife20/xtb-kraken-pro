import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
import zipfile, io, os, json, base64, requests
from datetime import datetime, time
import pytz, yfinance as yf

st.set_page_config(page_title="NEXUS // XTB, Kraken & Watchlist", page_icon="⚡", layout="wide", initial_sidebar_state="collapsed")
DATA_DIR = "saved_portfolio"
os.makedirs(DATA_DIR, exist_ok=True)

REPO = "xlife20/xtb-kraken-pro"
GH_API = "https://" + "api.github" + ".com/repos/" + REPO + "/contents/data/"
DEFAULT_WATCHLIST = ["ABEA.DE", "CAT.US", "ARE.US", "LYB.US", "GLAD.US", "NVO.US", "RHM.DE", "VETH.DE", "UNH.US", "O.US", "BTC-EUR", "ETH-EUR", "SOL-EUR"]

def gh_save_json(filename, data_obj):
    local_path = os.path.join(DATA_DIR, filename)
    with open(local_path, "w", encoding="utf-8") as f:
        json.dump(data_obj, f, indent=2)
    if "GITHUB_TOKEN" in st.secrets:
        try:
            url = GH_API + filename
            headers = {"Authorization": "token " + st.secrets["GITHUB_TOKEN"], "Accept": "application/vnd.github.v3+json"}
            r = requests.get(url, headers=headers, timeout=10)
            sha = r.json().get("sha") if r.status_code == 200 else None
            content_b64 = base64.b64encode(json.dumps(data_obj, indent=2).encode("utf-8")).decode("utf-8")
            payload = {"message": f"Auto-save {filename}", "content": content_b64}
            if sha:
                payload["sha"] = sha
            requests.put(url, headers=headers, json=payload, timeout=10)
        except Exception as e:
            st.warning(f"Salvat local, eroare sync GitHub ({filename}): {e}")

def gh_load_json(filename, default_val):
    local_path = os.path.join(DATA_DIR, filename)
    if "GITHUB_TOKEN" in st.secrets:
        try:
            url = GH_API + filename
            headers = {"Authorization": "token " + st.secrets["GITHUB_TOKEN"], "Accept": "application/vnd.github.v3+json"}
            r = requests.get(url, headers=headers, timeout=10)
            if r.status_code == 200:
                raw_txt = base64.b64decode(r.json()["content"]).decode("utf-8")
                data = json.loads(raw_txt)
                with open(local_path, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                return data
        except Exception:
            pass
    if os.path.exists(local_path):
        with open(local_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default_val

if "tab" not in st.session_state:
    st.session_state.tab = "WL"
if "watchlist" not in st.session_state:
    st.session_state.watchlist = gh_load_json("watchlist.json", DEFAULT_WATCHLIST.copy())

st.markdown("""<style>
.stApp { background: radial-gradient(circle at 15% 10%, #0D1B38 0%, #060911 60%, #030508 100%); color: #E2E8F0; }
.hud { background: rgba(15,23,42,0.92); border: 1px solid #00F3FF45; border-radius: 8px; padding: 12px 15px; margin-bottom: 8px; }
.t-sm { font-size: 0.7rem; color: #94A3B8; text-transform: uppercase; font-weight: 600; }
.v-lg { font-family: monospace; font-size: 1.32rem; font-weight: 700; color: #FFF; }
div.stButton > button { background: #0F172A !important; color: #E2E8F0 !important; border: 1px solid #00F3FF55 !important; border-radius: 6px; font-weight: 600; }
</style>""", unsafe_allow_html=True)

def get_currency(sym):
    s = str(sym).strip().upper()
    if s.endswith(".US") or "-USD" in s:
        return "$"
    if s.endswith(".UK"):
        return "£"
    return "€"

def is_market_open(sym):
    s = str(sym).strip().upper()
    if "-EUR" in s or "-USD" in s:
        return True
    if s.endswith((".DE", ".FR", ".IT", ".ES")):
        now = datetime.now(pytz.timezone("Europe/Berlin"))
        return now.weekday() < 5 and time(9, 0) <= now.time() <= time(17, 30)
    if s.endswith(".UK"):
        now = datetime.now(pytz.timezone("Europe/London"))
        return now.weekday() < 5 and time(8, 0) <= now.time() <= time(16, 30)
    now = datetime.now(pytz.timezone("America/New_York"))
    return now.weekday() < 5 and time(9, 30) <= now.time() <= time(16, 0)

def to_yf(sym):
    s = str(sym).strip().upper()
    return s[:-3] if s.endswith(".US") else (s[:-3] + ".L" if s.endswith(".UK") else s)
def get_gaps(df, pct=0.008):
    gaps, sub = [], df.tail(150)
    for i in range(1, len(sub)):
        ph, pl = float(sub["High"].iloc[i - 1]), float(sub["Low"].iloc[i - 1])
        cl, ch = float(sub["Low"].iloc[i]), float(sub["High"].iloc[i])
        if cl > ph * (1 + pct) and (i + 1 == len(sub) or float(sub["Low"].iloc[i + 1:].min()) > ph):
            gaps.append(("🟢 GAP SUS", round(ph, 2), round(cl, 2), "rgba(0,255,102,0.16)", "#00FF66"))
        elif ch < pl * (1 - pct) and (i + 1 == len(sub) or float(sub["High"].iloc[i + 1:].max()) < pl):
            gaps.append(("🔴 GAP JOS", round(ch, 2), round(pl, 2), "rgba(255,87,34,0.16)", "#FF5722"))
    return gaps[-4:]

@st.cache_data(ttl=1800)
def analyze(sym, tf="1d"):
    try:
        df = yf.Ticker(to_yf(sym)).history(period="2y" if tf == "1d" else "5y", interval=tf)
        if df.empty or len(df) < 50:
            return None
        c = df["Close"]
        cur = float(c.iloc[-1])
        d = c.diff()
        rs = d.clip(lower=0).rolling(14).mean() / (-d.clip(upper=0)).rolling(14).mean()
        df["RSI"] = 100 - (100 / (1 + rs))
        df["SMA200"] = c.rolling(200).mean()
        rsi = float(df["RSI"].iloc[-1])
        sma200 = float(df["SMA200"].iloc[-1]) if not np.isnan(df["SMA200"].iloc[-1]) else float(c.mean())
        sub_sma = cur < sma200
        r_hi = float(df.tail(60)["High"].max())
        drop = ((cur - r_hi) / r_hi) * 100
        retro = (-35.0 <= drop <= -7.0)
        w_min, w_max = float(df.tail(90)["Low"].min()), float(df.tail(90)["High"].max())
        wd = max(w_max - w_min, 0.01)
        f382, f500, f618 = w_max - wd * 0.382, w_max - wd * 0.500, w_max - wd * 0.618
        if retro:
            sig = "🚨 CUMPĂRĂ (RETROCESO + RSI<30%)" if rsi < 30 else f"⚠️ RETROCESO ({drop:.1f}%) - Așteaptă RSI<30%"
            buy, p1, p2 = (rsi < 30), (70 if rsi < 30 else 50), (30 if rsi < 30 else 50)
        else:
            if rsi < 30 and sub_sma:
                sig, buy, p1, p2 = "🟢 CUMPĂRĂ (RSI<30% + Sub SMA200)", True, 60, 40
            elif rsi < 30:
                sig, buy, p1, p2 = "🟡 RSI<30% dar PESTE SMA200", False, 40, 60
            else:
                sig, buy, p1, p2 = "⏳ AȘTEAPTĂ SEMNAL", False, 40, 60
        sups = sorted([x for x in [f382, f500, f618, sma200, w_min] if x < cur * 0.99], reverse=True)
        l1 = round(sups[0], 2) if sups else round(cur * 0.95, 2)
        l2 = round(sups[1], 2) if len(sups) > 1 else round(l1 * 0.94, 2)
        return {
            "sym": sym, "ccy": get_currency(sym), "df": df, "cur": round(cur, 2), "rsi": round(rsi, 1),
            "sma": round(sma200, 2), "sub": sub_sma, "retro": retro, "drop": round(drop, 1),
            "sig": sig, "buy": buy, "l1": l1, "l2": l2, "p1": p1, "p2": p2,
            "gaps": get_gaps(df), "m_open": is_market_open(sym)
        }
    except Exception:
        return None

def style_pnl_col(s):
    res = []
    for v in s:
        try:
            num = float(str(v).replace("€", "").replace("$", "").replace("£", "").replace("%", "").replace(",", "").strip())
            res.append("color: #00FF66; font-weight: 700;" if num > 0 else ("color: #FF5722; font-weight: 700;" if num < 0 else "color: #E2E8F0;"))
        except Exception:
            res.append("color: #E2E8F0;")
    return res

def style_rsi_col(s):
    res = []
    for v in s:
        try:
            num = float(str(v).replace("%", "").strip())
            res.append("color: #00FF66; font-weight: 700;" if num < 30 else ("color: #FF5722; font-weight: 700;" if num > 70 else "color: #E2E8F0;"))
        except Exception:
            res.append("color: #E2E8F0;")
    return res

def load_files(files):
    xo, kp, items = [], [], []
    for f in files:
        if f.name.lower().endswith(".zip"):
            with zipfile.ZipFile(f, "r") as z:
                items += [(n.lower(), z.read(n)) for n in z.namelist() if not n.endswith("/")]
        else:
            items.append((f.name.lower(), f.getvalue()))
    for name, raw in items:
        if name.endswith((".xlsx", ".xls")):
            xls = pd.ExcelFile(io.BytesIO(raw))
            lines = [",".join(["" if pd.isna(v) else str(v).strip() for v in r]) for s in xls.sheet_names for _, r in pd.read_excel(xls, s, header=None).iterrows()]
            mode = None
            for line in lines:
                p = [x.strip().strip('"') for x in line.split(";" if line.count(";") > line.count(",") else ",")]
                if not any(p):
                    continue
                if p[0] == "Open Positions":
                    mode = "OP"
                    continue
                if mode == "OP" and p[0] == "Product":
                    mode = "GO"
                    continue
                if mode == "GO" and p[0] in ["My Trades", "Investment Plan", "Investment Plans"] and len(p) >= 14 and not p[1].isdigit() and not p[1].startswith("Open position"):
                    try:
                        open_p = float(p[8]) if len(p) > 8 and p[8] else 0.0
                        xo.append({"Instrument": p[1], "Simbol": p[2], "Categorie": p[3] or "STOCK", "Cantitate": float(p[5] or 0), "Pret_Mediu": open_p, "Valoare_EUR": float(p[6] or 0), "Profit_EUR": float(p[13] or 0)})
                    except Exception:
                        pass
        elif name.endswith(".csv"):
            txt = raw.decode("utf-8-sig", errors="replace")
            try:
                df = pd.read_csv(io.StringIO(txt), sep=None, engine="python")
                cols = [c.lower().strip() for c in df.columns]
                df.columns = cols
                holdings, cost_eur = {}, {}
                def clean_k(a_raw):
                    a = str(a_raw).strip().upper().split(".")[0]
                    return {"XXBT": "BTC", "XBT": "BTC", "XETH": "ETH", "ETH2": "ETH", "XXDG": "DOGE", "XDG": "DOGE", "XXRP": "XRP", "XLTC": "LTC", "ZEUR": "EUR", "ZUSD": "USD"}.get(a, a)
                if "asset" in cols and "amount" in cols:
                    if "time" in cols:
                        df = df.sort_values("time")
                    grp_col = "refid" if "refid" in cols else df.index
                    for _, grp in df.groupby(grp_col):
                        eur_spent, bought = 0.0, []
                        for _, r in grp.iterrows():
                            t = str(r.get("type", "")).strip().lower()
                            if t in ["hybridearnwithdrawal", "hybridearndeposit", "transfer"]:
                                continue
                            a = clean_k(r["asset"])
                            amt, fee = float(r["amount"] or 0), float(r.get("fee", 0) or 0)
                            if a in ["EUR", "USD"]:
                                if amt < 0:
                                    eur_spent += abs(amt) + fee
                            else:
                                net_q = amt - fee
                                holdings[a] = holdings.get(a, 0.0) + net_q
                                if net_q > 0:
                                    bought.append(a)
                        if eur_spent > 0 and len(set(bought)) == 1:
                            cost_eur[bought[0]] = cost_eur.get(bought[0], 0.0) + eur_spent
                elif "pair" in cols and "vol" in cols:
                    for _, r in df.iterrows():
                        pair = str(r["pair"]).upper().replace("/", "")
                        base = clean_k(pair.replace("ZEUR", "").replace("EUR", "").replace("ZUSD", "").replace("USD", ""))
                        side = str(r.get("type", "")).lower()
                        vol, cst = float(r["vol"] or 0), float(r["cost"] or 0)
                        if side == "buy":
                            holdings[base] = holdings.get(base, 0.0) + vol
                            cost_eur[base] = cost_eur.get(base, 0.0) + cst
                        elif side == "sell":
                            holdings[base] = holdings.get(base, 0.0) - vol
                for a, q in holdings.items():
                    if a in ["EUR", "USD", ""] or q <= 1e-5:
                        continue
                    sym_k = f"{a}-EUR"
                    try:
                        p_live = float(yf.Ticker(sym_k).history(period="1d")["Close"].iloc[-1])
                    except Exception:
                        p_live = 0.0
                    val_now = round(q * p_live, 2)
                    if val_now < 1.0 and p_live > 0:
                        continue
                    tot_cost = cost_eur.get(a, 0.0)
                    avg_p = round(tot_cost / q, 2) if tot_cost > 0 else 0.0
                    prof_eur = round(val_now - tot_cost, 2) if tot_cost > 0 else 0.0
                    kp.append({"Monedă": a, "Simbol": sym_k, "Cantitate": round(q, 6), "Pret_Mediu": avg_p, "Valoare_EUR": val_now, "Profit_EUR": prof_eur})
            except Exception as e:
                st.error(f"Eroare CSV Kraken: {e}")
    if xo:
        gh_save_json("xtb_data.json", xo)
    if kp:
        gh_save_json("kraken_data.json", kp)
xtb_list = gh_load_json("xtb_data.json", [])
kp_list = gh_load_json("kraken_data.json", [])
df_xo = pd.DataFrame(xtb_list) if xtb_list else pd.DataFrame()
df_kp = pd.DataFrame(kp_list) if kp_list else pd.DataFrame()

owned_avg = {}
if not df_xo.empty:
    for sym_g, grp in df_xo.groupby("Simbol"):
        tot_q = grp["Cantitate"].sum()
        if tot_q > 0 and "Pret_Mediu" in grp.columns and grp["Pret_Mediu"].sum() > 0:
            owned_avg[str(sym_g).strip()] = round((grp["Cantitate"] * grp["Pret_Mediu"]).sum() / tot_q, 2)
        elif tot_q > 0:
            owned_avg[str(sym_g).strip()] = round(grp["Valoare_EUR"].sum() / tot_q, 2)

kraken_owned = set()
if not df_kp.empty:
    for _, r_k in df_kp.iterrows():
        sk = str(r_k["Simbol"]).strip()
        kraken_owned.add(sk)
        if "Pret_Mediu" in r_k and float(r_k["Pret_Mediu"]) > 0:
            owned_avg[sk] = float(r_k["Pret_Mediu"])

all_owned = set(owned_avg.keys()) | kraken_owned
sync_badge = "☁️ GITHUB SYNC ON" if "GITHUB_TOKEN" in st.secrets else "⚠️ LOCAL ONLY"

now_es = datetime.now(pytz.timezone("Europe/Madrid")).strftime("%H:%M")
now_us = datetime.now(pytz.timezone("America/New_York")).strftime("%H:%M")
c1, c2, c3, c4 = st.columns((1.5, 1, 1, 1))
c1.markdown(f'<div class="hud"><div class="t-sm">⚡ NEXUS // {sync_badge}</div><div style="font-size:0.85rem;margin-top:4px;">🕒 <b>{now_es} ES</b> | <b>{now_us} US</b> • <span style="color:#00FF66">● LIVE</span></div></div>', unsafe_allow_html=True)
c2.markdown(f'<div class="hud"><div class="t-sm">1. XTB PRINCIPAL (TOTAL)</div><div class="v-lg" style="color:#00F3FF">{df_xo["Valoare_EUR"].sum() if not df_xo.empty else 0:,.2f} €</div><div class="t-sm">{len(df_xo)} poziții salvate</div></div>', unsafe_allow_html=True)
c3.markdown(f'<div class="hud"><div class="t-sm">2. KRAKEN CRYPTO (TOTAL)</div><div class="v-lg" style="color:#F59E0B">{df_kp["Valoare_EUR"].sum() if not df_kp.empty and "Valoare_EUR" in df_kp.columns else 0:,.2f} €</div><div class="t-sm">{len(kraken_owned)} monede salvate</div></div>', unsafe_allow_html=True)
c4.markdown(f'<div class="hud"><div class="t-sm">3. PORTOFOLIU NOU (MONITOR)</div><div class="v-lg" style="color:#A855F7">{len(st.session_state.watchlist)} / 20 active</div><div class="t-sm">🟢 Deschis • 🔴 Închis • ⚪ Nou</div></div>', unsafe_allow_html=True)

b1, b2, b3, b4, b5 = st.columns((1.3, 1.1, 1.1, 1.1, 0.3))
if b1.button("🎯 Portofoliu Nou (10-20 Active)", use_container_width=True):
    st.session_state.tab = "WL"
if b2.button("💼 XTB Principal", use_container_width=True):
    st.session_state.tab = "XTB"
if b3.button("🪙 Kraken Crypto", use_container_width=True):
    st.session_state.tab = "KRK"
if b4.button("📥 Import Rapoarte", use_container_width=True):
    st.session_state.tab = "IMP"
if b5.button("🔄", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

if st.session_state.tab == "WL":
    with st.expander("➕ Gestionează lista ta de 10–20 active (Se salvează automat pe GitHub)", expanded=False):
        a1, a2, a3 = st.columns((2, 1, 1))
        new_tk = a1.text_input("Adaugă ticker nou (ex: AMD.US, RHM.DE, XRP-EUR):", "")
        if a2.button("➕ Adaugă în listă", use_container_width=True) and new_tk.strip():
            tk_clean = new_tk.strip().upper()
            if tk_clean not in st.session_state.watchlist and len(st.session_state.watchlist) < 25:
                st.session_state.watchlist.append(tk_clean)
                gh_save_json("watchlist.json", st.session_state.watchlist)
                st.rerun()
        rem_tk = a3.selectbox("Șterge din listă:", ["---"] + st.session_state.watchlist)
        if rem_tk != "---":
            st.session_state.watchlist.remove(rem_tk)
            gh_save_json("watchlist.json", st.session_state.watchlist)
            st.rerun()

    only_open = st.checkbox("🟢 Filtrează DOAR piețele deschise acum", value=False)
    wl_filtered = [t for t in st.session_state.watchlist if (not only_open or is_market_open(t))]
    if not wl_filtered:
        wl_filtered = st.session_state.watchlist

    s1, s2, s3 = st.columns((2, 1, 1))
    tk = s1.selectbox("Analizează activul din Portofoliul Nou:", wl_filtered)
    tf = s2.selectbox("Interval:", ["1d", "1wk"], format_func=lambda x: "Zilnic (1D)" if x == "1d" else "Săptămânal (1W)")
    bud = s3.number_input("Buget pe tranșă (€):", 10.0, 100000.0, 100.0, 10.0)

    r = analyze(tk, tf)
    if r:
        ccy = r["ccy"]
        avg_val = owned_avg.get(tk, 0.0)
        sursa = "KRAKEN" if tk in kraken_owned else "XTB"
        det_txt = f"DEȚINUT {sursa} (Medie: {avg_val} {ccy})" if avg_val > 0 else ("DEȚINUT KRAKEN" if tk in kraken_owned else "ACTIV NOU (NEDETINUT)")
        st.markdown(f'<div class="hud" style="border-left:4px solid {"#00FF66" if r["buy"] else "#FF5722"};"><div class="t-sm">{r["sym"]} ({ccy}) • <b>{det_txt}</b></div><div style="font-size:1.1rem;font-weight:700;">{r["sig"]} • Gap-uri active: {len(r["gaps"])}</div></div>', unsafe_allow_html=True)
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
        rows, colors = [], []
        for x in wl_filtered[:20]:
            d = analyze(x, tf)
            if d:
                sym_d = d["sym"]
                is_owned = sym_d in all_owned
                colors.append(("#00FF66" if d["m_open"] else "#FF5722") if is_owned else "#FFFFFF")
                avg_p = owned_avg.get(sym_d, 0.0)
                avg_str = f"{avg_p} {d['ccy']}" if avg_p > 0 else ("Kraken" if sym_d in kraken_owned else "-")
                pnl_pct = f"{((d['cur'] - avg_p) / avg_p) * 100:+.2f}%" if avg_p > 0 else "-"
                rows.append({
                    "Ticker": sym_d,
                    "Preț Mediu": avg_str,
                    "Preț Piață": f"{d['cur']} {d['ccy']}",
                    "Profit %": pnl_pct,
                    "SMA 200": f"{d['sma']} {d['ccy']}",
                    "RSI": f"{d['rsi']:.1f}%",
                    "Retroceso": f"{d['drop']}%",
                    "Gap": len(d["gaps"]),
                    "Limit 1": f"{d['l1']} {d['ccy']}",
                    "Limit 2": f"{d['l2']} {d['ccy']}",
                    "Verdict": d["sig"]
                })
        if rows:
            df_tbl = pd.DataFrame(rows)
            styler = df_tbl.style.apply(lambda s: [f"color: {c}; font-weight: 700;" for c in colors], subset=["Ticker"])
            styler = styler.apply(style_rsi_col, subset=["RSI"]).apply(style_pnl_col, subset=["Profit %"])
            st.dataframe(styler, use_container_width=True, hide_index=True)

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
        df_k_show["Profit"] = df_k_show["Profit_EUR"].apply(lambda v: f"{v:+,.2f} €")
        cols_k = ["Monedă", "Simbol", "Cantitate", "Preț Mediu", "Valoare", "Profit"]
        st.dataframe(df_k_show[cols_k].style.apply(style_pnl_col, subset=["Profit"]), use_container_width=True, hide_index=True)
    else:
        st.info("Încarcă raportul CSV Kraken din tab-ul 'Import Rapoarte'.")

elif st.session_state.tab == "IMP":
    st.markdown('<div class="hud"><div class="t-sm">📥 IMPORT RAPOARTE & SALVARE PERMANENTĂ PE GITHUB</div></div>', unsafe_allow_html=True)
    files = st.file_uploader("Încarcă rapoarte XTB (.zip/.xlsx) și/sau Kraken (.csv)", type=["zip", "csv", "xlsx"], accept_multiple_files=True)
    if files and st.button("🚀 Procesează și Salvează Permanent pe GitHub", use_container_width=True):
        load_files(files)
        st.rerun()
