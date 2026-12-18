import base64
import io
import json
import os
import zipfile
from datetime import datetime, time

import numpy as np
import pandas as pd
import pytz
import requests
import streamlit as st
import yfinance as yf

DATA_DIR = "saved_portfolio"
os.makedirs(DATA_DIR, exist_ok=True)

REPO = "xlife20/xtb-kraken-pro"
GH_API = "https://" + "api.github" + ".com/repos/" + REPO + "/contents/data/"
DEFAULT_WATCHLIST = [
    "ABEA.DE", "CAT.US", "ARE.US", "LYB.US", "GLAD.US",
    "NVO.US", "RHM.DE", "VETH.DE", "UNH.US", "O.US",
    "BTC-EUR", "ETH-EUR", "SOL-EUR"
]

def normalize_sym(sym):
    s = str(sym).strip().upper()
    if not s:
        return ""
    if "." not in s and "-" not in s:
        return s + ".US"
    return s

def gh_save_json(filename, data_obj):
    local_path = os.path.join(DATA_DIR, filename)
    with open(local_path, "w", encoding="utf-8") as f:
        json.dump(data_obj, f, indent=2)
    if "GITHUB_TOKEN" in st.secrets:
        try:
            url = GH_API + filename
            headers = {
                "Authorization": "token " + st.secrets["GITHUB_TOKEN"],
                "Accept": "application/vnd.github.v3+json"
            }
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
            headers = {
                "Authorization": "token " + st.secrets["GITHUB_TOKEN"],
                "Accept": "application/vnd.github.v3+json"
            }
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

def get_currency(sym):
    s = normalize_sym(sym)
    if s.endswith(".US") or "-USD" in s:
        return "$"
    if s.endswith(".UK"):
        return "£"
    return "€"

def is_market_open(sym):
    s = normalize_sym(sym)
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
    s = normalize_sym(sym)
    return s[:-3] if s.endswith(".US") else (s[:-3] + ".L" if s.endswith(".UK") else s)

def calculate_rsi(series, period=14):
    d = series.diff()
    gain = d.clip(lower=0).ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - (100 / (1 + rs))).fillna(100)

def get_gaps(df, pct=0.008):
    gaps, sub = list(), df.tail(150)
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
        sym_norm = normalize_sym(sym)
        df = yf.Ticker(to_yf(sym_norm)).history(period="2y" if tf == "1d" else "5y", interval=tf)
        if df.empty or len(df) < 50:
            return None
        c = df["Close"]
        cur = float(c.iloc[-1])
        ccy = get_currency(sym_norm)
        df["RSI"] = calculate_rsi(c, period=14)
        df["SMA200"] = c.rolling(200).mean()
        rsi = float(df["RSI"].iloc[-1])
        sma200 = float(df["SMA200"].iloc[-1]) if not np.isnan(df["SMA200"].iloc[-1]) else float(c.mean())
        sub_sma = cur < sma200
        r_hi = float(df.tail(60)["High"].max())
        drop = ((cur - r_hi) / r_hi) * 100
        retro = (-35.0 <= drop <= -7.0)
        ascenso = (not sub_sma) and (drop > -7.0)

        w_min, w_max = float(df.tail(90)["Low"].min()), float(df.tail(90)["High"].max())
        wd = max(w_max - w_min, 0.01)
        f382, f500, f618 = w_max - wd * 0.382, w_max - wd * 0.500, w_max - wd * 0.618

        if retro:
            sig = "🚨 CUMPĂRĂ (RETROCESO + RSI<30%)" if rsi < 30 else f"⚠️ RETROCESO ({drop:.1f}%) - Așteaptă RSI<30%"
            buy, p1, p2 = (rsi < 30), (70 if rsi < 30 else 50), (30 if rsi < 30 else 50)
        elif ascenso:
            sig = "📈 ASCENSO (Trend Ascendent)"
            buy, p1, p2 = False, 40, 60
        else:
            if rsi < 30 and sub_sma:
                sig, buy, p1, p2 = "🟢 CUMPĂRĂ (RSI<30% + Sub SMA200)", True, 60, 40
            elif rsi < 30:
                sig, buy, p1, p2 = "🟡 RSI<30% dar PESTE SMA200", False, 40, 60
            else:
                sig, buy, p1, p2 = "📉 DESCENDENT / AȘTEAPTĂ", False, 40, 60

        sups = sorted([x for x in [f382, f500, f618, sma200, w_min] if x < cur * 0.99], reverse=True)
        l1 = round(sups[0], 2) if sups else round(cur * 0.95, 2)
        l2 = round(sups[1], 2) if len(sups) > 1 else round(l1 * 0.94, 2)

        all_gaps = get_gaps(df)
        below_gaps = [g for g in all_gaps if g[2] <= cur]
        below_gaps.sort(key=lambda x: x[2], reverse=True)
        next_gap_str = f"{below_gaps[0][1]} - {below_gaps[0][2]} {ccy}" if below_gaps else "-"

        return {
            "sym": sym_norm, "ccy": ccy, "df": df, "cur": round(cur, 2), "rsi": round(rsi, 1),
            "sma": round(sma200, 2), "sub": sub_sma, "retro": retro, "drop": round(drop, 1),
            "sig": sig, "buy": buy, "l1": l1, "l2": l2, "p1": p1, "p2": p2,
            "gaps": all_gaps, "next_gap": next_gap_str, "m_open": is_market_open(sym_norm)
        }
    except Exception:
        return None

def format_qty(q):
    if q is None or q <= 0:
        return "-"
    if abs(q - round(q)) < 1e-6:
        return f"{int(round(q))}"
    s = f"{q:.3f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")

def style_pnl_col(s):
    res = list()
    for v in s:
        try:
            num = float(str(v).replace("€", "").replace("$", "").replace("£", "").replace("%", "").replace(",", "").strip())
            res.append("color: #00FF66; font-weight: 700;" if num > 0 else ("color: #FF5722; font-weight: 700;" if num < 0 else "color: #E2E8F0;"))
        except Exception:
            res.append("color: #E2E8F0;")
    return res
def style_rsi_col(s):
    res = list()
    for v in s:
        try:
            num = float(str(v).replace("%", "").strip())
            res.append("color: #00FF66; font-weight: 700;" if num < 30 else ("color: #FF5722; font-weight: 700;" if num > 70 else "color: #E2E8F0;"))
        except Exception:
            res.append("color: #E2E8F0;")
    return res

@st.cache_data(ttl=86400)
def get_logo_url(sym):
    from urllib.parse import urlunparse
    s = normalize_sym(sym)
    etf_crypto = {
        "VWCE.DE": "vanguard.com", "VGWE.DE": "vanguard.com", "VUSA.DE": "vanguard.com",
        "VETH.DE": "vaneck.com", "VBTC.DE": "vaneck.com", "VSOL.DE": "vaneck.com", "VDOT.DE": "vaneck.com",
        "SXRV.DE": "ishares.com", "EUNL.DE": "ishares.com", "QDVE.DE": "ishares.com", "IUSN.DE": "ishares.com",
        "4GLD.DE": "boerse-frankfurt.de",
        "BTC-EUR": "bitcoin.org", "ETH-EUR": "ethereum.org", "SOL-EUR": "solana.com",
        "XRP-EUR": "ripple.com", "ADA-EUR": "cardano.org", "DOGE-EUR": "dogecoin.com"
    }
    domain = etf_crypto.get(s)

    if not domain:
        try:
            web = yf.Ticker(to_yf(s)).info.get("website", "")
            if web:
                domain = web.split("//")[-1].replace("www.", "").split("/")[0].strip()
        except Exception:
            pass

    if not domain:
        domain = s.split(".")[0].split("-")[0].lower() + ".com"

    headers = {"User-Agent": "Mozilla/5.0"}
    urls = [
        urlunparse(("https", "https://duckduckgo.com", f"/ip3/{domain}.ico", "", "", "")),
        urlunparse(("https", "https://google.com", "/s2/favicons", "", f"domain={domain}&sz=64", ""))
    ]
    for u in urls:
        try:
            r = requests.get(u, headers=headers, timeout=4)
            if r.status_code == 200 and len(r.content) > 100:
                b64 = base64.b64encode(r.content).decode("utf-8")
                mime = "image/x-icon" if u.endswith(".ico") else "image/png"
                return f"data:{mime};base64,{b64}"
        except Exception:
            continue

    initials = s.split(".")[0].split("-")[0][:3]
    svg = f'<svg xmlns="http://w3.org" width="32" height="32"><circle cx="16" cy="16" r="15" fill="#1E293B" stroke="#00F3FF" stroke-width="1.5"/><text x="16" y="20" font-size="10" font-family="Arial" font-weight="bold" fill="#FFF" text-anchor="middle">{initials}</text></svg>'
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("utf-8")
def load_files(files):
    xo, kp, items = list(), list(), list()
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
                        xo.append({"Instrument": p[1], "Simbol": normalize_sym(p[2]), "Categorie": p[3] or "STOCK", "Cantitate": float(p[5] or 0), "Pret_Mediu": open_p, "Valoare_EUR": float(p[6] or 0), "Profit_EUR": float(p[13] or 0)})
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
                        eur_spent, bought = 0.0, list()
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
