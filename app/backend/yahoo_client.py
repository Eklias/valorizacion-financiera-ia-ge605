"""Conector directo a Yahoo Finance API con cookie/crumb, caché en disco y fallback offline.

No depende de librerías externas frágiles; consulta directamente los endpoints
oficiales de Yahoo Finance (`query1` / `query2`) y normaliza los estados financieros
anuales, trimestrales, dividendos, precios históricos OHLCV, tasa libre de riesgo (^TNX)
y múltiplos de pares comparables en vivo.
"""

from __future__ import annotations

import datetime
import http.cookiejar
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

APP_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = APP_DIR.parent
DATA_DIR = APP_DIR / "data"
CACHE_DIR = DATA_DIR / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

CACHE_TTL_SECONDS = 30 * 60  # 30 minutos

CSCO_PEERS = ["ANET", "HPE", "IBM", "ORCL", "AVGO", "NVDA", "MSFT", "FFIV", "MSI"]
TECH_PEERS = ["CSCO", "NVDA", "AVGO", "AMD", "ASML", "AMAT", "LRCX", "INTC", "KLAC"]
TICKER_ALIASES = {"KLA": "KLAC"}

UA_HEADER = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


class _YahooSession:
    """Sesión HTTP con cookie/crumb automático y renovación segura ante expiración."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cj = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self._cj))
        self._opener.addheaders = [("User-Agent", UA_HEADER)]
        self._crumb: str | None = None
        self._crumb_ts: float = 0.0

    def _refresh_crumb(self) -> str:
        try:
            self._opener.open("https://fc.yahoo.com", timeout=8)
        except Exception:
            pass
        crumb = (
            self._opener.open("https://query1.finance.yahoo.com/v1/test/getcrumb", timeout=10)
            .read()
            .decode("utf-8", errors="ignore")
            .strip()
        )
        if not crumb or "<" in crumb:
            raise RuntimeError("No se pudo obtener crumb válido de Yahoo Finance.")
        self._crumb = crumb
        self._crumb_ts = time.time()
        return crumb

    def get_crumb(self, force: bool = False) -> str:
        with self._lock:
            if force or not self._crumb or (time.time() - self._crumb_ts > 1800):
                return self._refresh_crumb()
            return self._crumb

    def fetch_json(self, url: str, needs_crumb: bool = False, timeout: int = 15) -> dict[str, Any]:
        for attempt in range(2):
            target = url
            if needs_crumb:
                crumb = self.get_crumb(force=(attempt == 1))
                sep = "&" if "?" in url else "?"
                target = f"{url}{sep}crumb={urllib.parse.quote(crumb)}"
            try:
                raw = self._opener.open(target, timeout=timeout).read().decode("utf-8")
                return json.loads(raw)
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403) and needs_crumb and attempt == 0:
                    continue
                raise


_SESSION = _YahooSession()


def _raw(obj: Any, default: float | None = None) -> float | None:
    if isinstance(obj, dict):
        v = obj.get("raw")
        return float(v) if v is not None else default
    if isinstance(obj, (int, float)):
        return float(obj)
    return default


def _cache_read(name: str, ttl: int | None = CACHE_TTL_SECONDS) -> dict[str, Any] | None:
    p = CACHE_DIR / name
    if not p.exists():
        return None
    if ttl is not None and (time.time() - p.stat().st_mtime > ttl):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _cache_write(name: str, payload: dict[str, Any]) -> None:
    p = CACHE_DIR / name
    with open(p, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def _fetch_quote_summary(symbol: str, modules: str) -> dict[str, Any]:
    sym_q = urllib.parse.quote(symbol)
    url = f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{sym_q}?modules={modules}"
    data = _SESSION.fetch_json(url, needs_crumb=True)
    res = data.get("quoteSummary", {}).get("result") or []
    if not res:
        raise RuntimeError(f"Sin datos quoteSummary para {symbol}")
    return res[0]


def _fetch_timeseries(symbol: str, types: list[str], p1_year: int = 2019) -> dict[str, list[tuple[str, float]]]:
    p1 = int(datetime.datetime(p1_year, 1, 1).timestamp())
    p2 = int(datetime.datetime(2028, 1, 1).timestamp())
    sym_q = urllib.parse.quote(symbol)
    out: dict[str, list[tuple[str, float]]] = {}
    for i in range(0, len(types), 24):
        batch = ",".join(types[i : i + 24])
        url = (
            f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/"
            f"{sym_q}?type={batch}&period1={p1}&period2={p2}&merge=false"
        )
        res = _SESSION.fetch_json(url, needs_crumb=False).get("timeseries", {}).get("result", [])
        for item in res:
            tname = item["meta"]["type"][0]
            entries = item.get(tname, [])
            parsed = []
            for e in entries:
                if e and isinstance(e, dict) and "reportedValue" in e and e["reportedValue"]:
                    rv = e["reportedValue"].get("raw")
                    if rv is not None:
                        parsed.append((e["asOfDate"], float(rv)))
            out[tname] = sorted(parsed, key=lambda x: x[0])
    return out


def _fetch_chart(symbol: str, rng: str = "5y", interval: str = "1mo", events: str = "") -> dict[str, Any]:
    sym_q = urllib.parse.quote(symbol)
    ev = f"&events={events}" if events else ""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym_q}?range={rng}&interval={interval}{ev}"
    data = _SESSION.fetch_json(url, needs_crumb=False)
    res = data.get("chart", {}).get("result") or []
    if not res:
        raise RuntimeError(f"Sin datos chart para {symbol}")
    return res[0]


def _align_annual_series(ts_all: dict[str, list[tuple[str, float]]]) -> dict[str, Any]:
    """Alinea las series anuales de Yahoo Finance a los últimos 4 ejercicios fiscales (USD Millones)."""
    rev_pts = ts_all.get("annualTotalRevenue", [])
    dates = [d for d, _ in rev_pts][-4:]
    if not dates:
        raise RuntimeError("Yahoo Finance no devolvió ingresos anuales.")

    years = [int(d[:4]) for d in dates]

    def get_m(key: str, scale: float = 1e-6, fallback: float = 0.0) -> list[float]:
        mp = dict(ts_all.get(key, []))
        vals = []
        for d in dates:
            v = mp.get(d)
            if v is None:
                # buscar fecha cercana del mismo año fiscal
                yr = d[:4]
                near = [val for dt, val in mp.items() if dt.startswith(yr)]
                v = near[-1] if near else None
            vals.append(round((v * scale) if v is not None else fallback, 2))
        return vals

    rev = get_m("annualTotalRevenue")
    cogs = get_m("annualCostOfRevenue")
    gp = get_m("annualGrossProfit")
    for i in range(len(dates)):
        if gp[i] == 0 and rev[i] > 0:
            gp[i] = round(rev[i] - cogs[i], 2)

    sm = get_m("annualSellingAndMarketingExpense")
    ga = get_m("annualGeneralAndAdministrativeExpense")
    rd = get_m("annualResearchAndDevelopment")
    opex = get_m("annualOperatingExpense")
    ebit = get_m("annualOperatingIncome")
    other_opex = []
    for i in range(len(dates)):
        if opex[i] > 0:
            rem = round(opex[i] - sm[i] - ga[i] - rd[i], 2)
            other_opex.append(max(0.0, rem))
        else:
            other_opex.append(0.0)
        if ebit[i] == 0 and gp[i] != 0:
            ebit[i] = round(gp[i] - opex[i], 2)

    int_inc = get_m("annualInterestIncome")
    int_exp = [abs(x) for x in get_m("annualInterestExpense")]
    other_nonop = get_m("annualOtherIncomeExpense")
    ebt = get_m("annualPretaxIncome")
    tax = get_m("annualTaxProvision")
    ni = get_m("annualNetIncome")
    da = get_m("annualDepreciationAndAmortization")
    ebitda = get_m("annualEBITDA")
    for i in range(len(dates)):
        if ebitda[i] == 0 and ebit[i] != 0:
            ebitda[i] = round(ebit[i] + da[i], 2)

    ocf = get_m("annualOperatingCashFlow")
    capex = [abs(x) for x in get_m("annualCapitalExpenditure")]
    fcf = get_m("annualFreeCashFlow")
    for i in range(len(dates)):
        if fcf[i] == 0 and ocf[i] != 0:
            fcf[i] = round(ocf[i] - capex[i], 2)

    assets = get_m("annualTotalAssets")
    curr_assets = get_m("annualCurrentAssets")
    liab = get_m("annualTotalLiabilitiesNetMinorityInterest")
    curr_liab = get_m("annualCurrentLiabilities")
    equity = get_m("annualStockholdersEquity")
    goodwill = get_m("annualGoodwill")
    intangibles = get_m("annualOtherIntangibleAssets")
    debt = get_m("annualTotalDebt")
    cash_st = get_m("annualCashCashEquivalentsAndShortTermInvestments")
    cash_only = get_m("annualCashAndCashEquivalents")
    for i in range(len(dates)):
        if cash_st[i] == 0 and cash_only[i] > 0:
            cash_st[i] = cash_only[i]
        if liab[i] == 0 and assets[i] > 0 and equity[i] != 0:
            liab[i] = round(assets[i] - equity[i], 2)

    ar = get_m("annualAccountsReceivable")
    inv = get_m("annualInventory")
    ap = get_m("annualAccountsPayable")
    def_rev_curr = get_m("annualCurrentDeferredRevenue")
    def_rev_noncurr = get_m("annualNonCurrentDeferredRevenue")
    shares_end = get_m("annualOrdinarySharesNumber")
    shares_dil = get_m("annualDilutedAverageShares")
    eps_dil = get_m("annualDilutedEPS", scale=1.0)
    div_paid = [abs(x) for x in get_m("annualCashDividendsPaid")]
    buybacks = [abs(x) for x in get_m("annualRepurchaseOfCapitalStock")]

    return {
        "dates": dates,
        "years": years,
        "rev": rev,
        "cogs": cogs,
        "gp": gp,
        "sm": sm,
        "ga": ga,
        "rd": rd,
        "other_opex": other_opex,
        "opex": opex,
        "ebit": ebit,
        "int_inc": int_inc,
        "int_exp": int_exp,
        "other_nonop": other_nonop,
        "ebt": ebt,
        "tax": tax,
        "ni": ni,
        "da": da,
        "ebitda": ebitda,
        "ocf": ocf,
        "capex": capex,
        "fcf": fcf,
        "assets": assets,
        "curr_assets": curr_assets,
        "liab": liab,
        "curr_liab": curr_liab,
        "equity": equity,
        "goodwill": goodwill,
        "intangibles": intangibles,
        "debt": debt,
        "cash_st": cash_st,
        "ar": ar,
        "inv": inv,
        "ap": ap,
        "def_rev_curr": def_rev_curr,
        "def_rev_noncurr": def_rev_noncurr,
        "shares_end": shares_end,
        "shares_dil": shares_dil,
        "eps_dil": eps_dil,
        "div_paid": div_paid,
        "buybacks": buybacks,
    }


def _extract_quarterly(ts_all: dict[str, list[tuple[str, float]]], fy_end_month: int = 7) -> list[dict[str, Any]]:
    q_rev = ts_all.get("quarterlyTotalRevenue", [])
    rows = []
    for d, v in q_rev:
        dt = datetime.date.fromisoformat(d)
        # Determinar año y trimestre fiscal a partir del mes de cierre fiscal
        if dt.month > fy_end_month:
            fy = dt.year + 1
            months_into_fy = dt.month - fy_end_month
        else:
            fy = dt.year
            months_into_fy = 12 - (fy_end_month - dt.month)
        q_num = max(1, min(4, int(round(months_into_fy / 3.0))))
        rows.append({
            "quarter_num": q_num,
            "fiscal_year": fy,
            "period": f"FY{fy}-Q{q_num}",
            "end_date": d,
            "revenue_m": round(v / 1e6, 2),
        })
    return rows


def _extract_dividends(chart_div: dict[str, Any], fy_end_month: int = 7) -> dict[str, Any]:
    divs = chart_div.get("events", {}).get("dividends", {})
    by_fy: dict[int, float] = {}
    for ts_str, obj in sorted(divs.items(), key=lambda x: int(x[0])):
        dt = datetime.datetime.utcfromtimestamp(int(ts_str))
        fy = dt.year + 1 if dt.month > fy_end_month else dt.year
        by_fy[fy] = by_fy.get(fy, 0.0) + float(obj.get("amount", 0.0))
    cur_max_fy = max(by_fy.keys()) if by_fy else 2026
    yrs = sorted([y for y in by_fy if y <= cur_max_fy])[-8:]
    # Si el último año fiscal apenas lleva 1 pago parcial, excluirlo del histórico anual completo
    if len(yrs) >= 2 and by_fy[yrs[-1]] < 0.65 * by_fy[yrs[-2]]:
        yrs = yrs[:-1]
    yrs = yrs[-7:]
    return {"years": yrs, "dps": [round(by_fy[y], 4) for y in yrs]}


def _fetch_peers_live(ticker: str) -> list[dict[str, Any]]:
    base_list = CSCO_PEERS if ticker == "CSCO" else [t for t in TECH_PEERS if t != ticker][:9]
    symbols = [ticker] + base_list
    rows = []
    for sym in symbols:
        try:
            ps = _fetch_quote_summary(sym, "price,summaryDetail,defaultKeyStatistics,financialData")
            price = _raw(ps.get("price", {}).get("regularMarketPrice"))
            mcap = _raw(ps.get("price", {}).get("marketCap"))
            if not price or not mcap:
                continue
            rows.append({
                "symbol": sym,
                "name": ps.get("price", {}).get("shortName") or sym,
                "price": round(price, 2),
                "marketCap": mcap,
                "trailingPE": _raw(ps.get("summaryDetail", {}).get("trailingPE")),
                "forwardPE": _raw(ps.get("summaryDetail", {}).get("forwardPE")),
                "priceToSales": _raw(ps.get("summaryDetail", {}).get("priceToSalesTrailing12Months")),
                "priceToBook": _raw(ps.get("defaultKeyStatistics", {}).get("priceToBook")),
                "evToEbitda": _raw(ps.get("defaultKeyStatistics", {}).get("enterpriseToEbitda")),
                "evToRevenue": _raw(ps.get("defaultKeyStatistics", {}).get("enterpriseToRevenue")),
                "beta": _raw(ps.get("summaryDetail", {}).get("beta")),
                "dividendYield": _raw(ps.get("summaryDetail", {}).get("dividendYield"), 0.0),
                "roe": _raw(ps.get("financialData", {}).get("returnOnEquity")),
            })
        except Exception:
            continue
    return rows


def _offline_fallback_bundle(ticker: str) -> dict[str, Any] | None:
    if ticker != "CSCO":
        return None
    verified_path = PROJECT_DIR / "cisco_model_verified.json"
    prices_path = PROJECT_DIR / "cisco_prices_5y.json"
    if not verified_path.exists():
        return None
    with open(verified_path, encoding="utf-8") as f:
        m = json.load(f)
    prices_5y = []
    if prices_path.exists():
        with open(prices_path, encoding="utf-8") as f:
            prices_5y = json.load(f)
    seed_q_path = DATA_DIR / "csco_quarterly_seed.json"
    q_rows = []
    if seed_q_path.exists():
        with open(seed_q_path, encoding="utf-8") as f:
            q_rows = json.load(f)

    h = m["hist"]
    h.setdefault("dates", [f"{y}-07-31" for y in h["years"]])
    h.setdefault("curr_assets", [43348.0, 36862.0, 34986.0, 38665.0])
    h.setdefault("curr_liab", [31309.0, 40584.0, 35064.0, 41525.0])

    return {
        "ticker": "CSCO",
        "data_source": "OFFLINE_FALLBACK",
        "fetched_at": m["market"]["as_of"] + " (respaldo local)",
        "market": m["market"],
        "hist": h,
        "div_hist": m["div_hist"],
        "quarterly_yahoo": q_rows[-5:],
        "prices_5y": prices_5y,
        "consensus_growth": [0.1875, 0.0852],
        "peers": m["peers"],
    }


def fetch_company_bundle(ticker: str = "CSCO", force_refresh: bool = False) -> dict[str, Any]:
    clean = TICKER_ALIASES.get(ticker.upper().strip() or "CSCO", ticker.upper().strip() or "CSCO")
    cache_file = f"bundle_{clean.replace('^', '_')}.json"

    if not force_refresh:
        cached = _cache_read(cache_file, ttl=CACHE_TTL_SECONDS)
        if cached is not None:
            cached["data_source"] = "CACHE"
            return cached

    try:
        mods = "price,summaryDetail,defaultKeyStatistics,financialData,earningsTrend,recommendationTrend,summaryProfile"
        qs = _fetch_quote_summary(clean, mods)

        ts_types = [
            "annualTotalRevenue", "annualCostOfRevenue", "annualGrossProfit",
            "annualOperatingExpense", "annualSellingAndMarketingExpense",
            "annualGeneralAndAdministrativeExpense", "annualResearchAndDevelopment",
            "annualOperatingIncome", "annualInterestIncome", "annualInterestExpense",
            "annualOtherIncomeExpense", "annualPretaxIncome", "annualTaxProvision",
            "annualNetIncome", "annualEBITDA", "annualDepreciationAndAmortization",
            "annualOperatingCashFlow", "annualCapitalExpenditure", "annualFreeCashFlow",
            "annualTotalAssets", "annualCurrentAssets",
            "annualTotalLiabilitiesNetMinorityInterest", "annualCurrentLiabilities",
            "annualStockholdersEquity", "annualGoodwill", "annualOtherIntangibleAssets",
            "annualTotalDebt", "annualCashCashEquivalentsAndShortTermInvestments",
            "annualCashAndCashEquivalents", "annualAccountsReceivable", "annualInventory",
            "annualAccountsPayable", "annualCurrentDeferredRevenue",
            "annualNonCurrentDeferredRevenue", "annualOrdinarySharesNumber",
            "annualDilutedAverageShares", "annualDilutedEPS",
            "annualCashDividendsPaid", "annualRepurchaseOfCapitalStock",
            "quarterlyTotalRevenue",
            "trailingTotalRevenue", "trailingNetIncome", "trailingEBITDA", "trailingFreeCashFlow",
        ]
        ts_all = _fetch_timeseries(clean, ts_types, p1_year=2020)

        # Determinar mes de cierre fiscal del último año reportado
        last_fy_ts = _raw(qs.get("defaultKeyStatistics", {}).get("lastFiscalYearEnd"))
        fy_end_month = 7 if clean == "CSCO" else (
            datetime.datetime.utcfromtimestamp(int(last_fy_ts)).month if last_fy_ts else 12
        )

        hist = _align_annual_series(ts_all)
        q_yahoo = _extract_quarterly(ts_all, fy_end_month=fy_end_month)

        # ^TNX vivo para Rf
        rf_10y = 0.0494
        try:
            tnx_chart = _fetch_chart("^TNX", rng="5d", interval="1d")
            tnx_px = _raw(tnx_chart.get("meta", {}).get("regularMarketPrice"))
            if tnx_px and 1.0 < tnx_px < 15.0:
                rf_10y = round(tnx_px / 100.0, 4)
        except Exception:
            pass

        # Precios 5Y mensuales y dividendos 10Y
        chart_5y = _fetch_chart(clean, rng="5y", interval="1mo")
        ts_list = chart_5y.get("timestamp", [])
        closes = chart_5y.get("indicators", {}).get("quote", [{}])[0].get("close", [])
        prices_5y = []
        seen_ym = set()
        for t, c in zip(ts_list, closes):
            if c is None:
                continue
            ym = datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m")
            if ym in seen_ym:
                prices_5y[-1] = {"date": ym, "close": round(float(c), 2)}
            else:
                seen_ym.add(ym)
                prices_5y.append({"date": ym, "close": round(float(c), 2)})

        chart_div = _fetch_chart(clean, rng="10y", interval="1mo", events="div")
        div_hist = _extract_dividends(chart_div, fy_end_month=fy_end_month)

        # Consenso de crecimiento de ingresos (0y y +1y)
        trends = qs.get("earningsTrend", {}).get("trend", [])
        g_y1, g_y2 = 0.10, 0.08
        for tr in trends:
            if tr.get("period") == "0y":
                g_val = _raw(tr.get("revenueEstimate", {}).get("growth"))
                if g_val is not None:
                    g_y1 = float(g_val)
            elif tr.get("period") == "+1y":
                g_val = _raw(tr.get("revenueEstimate", {}).get("growth"))
                if g_val is not None:
                    g_y2 = float(g_val)

        # Recomendación analistas
        rec_list = qs.get("recommendationTrend", {}).get("trend", [])
        rec_0m = rec_list[0] if rec_list else {}

        price_d = qs.get("price", {})
        summ_d = qs.get("summaryDetail", {})
        stat_d = qs.get("defaultKeyStatistics", {})
        fin_d = qs.get("financialData", {})
        prof_d = qs.get("summaryProfile", {})

        cur_px = _raw(price_d.get("regularMarketPrice"), 0.0) or 0.0
        shares = (_raw(stat_d.get("sharesOutstanding"), 0.0) or 0.0) / 1e6
        if shares <= 0 and hist["shares_end"][-1] > 0:
            shares = hist["shares_end"][-1]
        mcap = (_raw(price_d.get("marketCap"), cur_px * shares * 1e6) or 0.0) / 1e6
        cash_mrq = (_raw(fin_d.get("totalCash"), hist["cash_st"][-1] * 1e6) or 0.0) / 1e6
        debt_mrq = (_raw(fin_d.get("totalDebt"), hist["debt"][-1] * 1e6) or 0.0) / 1e6
        net_debt_mrq = round(debt_mrq - cash_mrq, 2)
        ev_m = (_raw(stat_d.get("enterpriseValue"), (mcap + net_debt_mrq) * 1e6) or 0.0) / 1e6

        def ttm_val(ts_key: str, fin_key: str, fallback: float) -> float:
            arr = ts_all.get(ts_key, [])
            if arr:
                return round(arr[-1][1] / 1e6, 2)
            v = _raw(fin_d.get(fin_key))
            return round(v / 1e6, 2) if v is not None else fallback

        market = {
            "as_of": datetime.date.today().isoformat(),
            "ticker": clean,
            "company": price_d.get("longName") or price_d.get("shortName") or clean,
            "sector": prof_d.get("sector") or "Technology",
            "industry": prof_d.get("industry") or "Communication Equipment",
            "exchange": price_d.get("exchangeName") or "NASDAQ",
            "price": round(cur_px, 2),
            "prev_close": round(_raw(price_d.get("regularMarketPreviousClose"), cur_px) or cur_px, 2),
            "week52_low": round(_raw(summ_d.get("fiftyTwoWeekLow"), cur_px * 0.75) or 0.0, 2),
            "week52_high": round(_raw(summ_d.get("fiftyTwoWeekHigh"), cur_px * 1.25) or 0.0, 2),
            "sma_50": round(_raw(summ_d.get("fiftyDayAverage"), cur_px) or cur_px, 2),
            "sma_200": round(_raw(summ_d.get("twoHundredDayAverage"), cur_px) or cur_px, 2),
            "shares_m": round(shares, 2),
            "market_cap_m": round(mcap, 2),
            "ev_m": round(ev_m, 2),
            "beta": round(_raw(summ_d.get("beta"), 1.0) or 1.0, 3),
            "rf_10y": rf_10y,
            "erp": 0.0460,
            "rm": round(rf_10y + 0.0460, 4),
            "crp": 0.0,
            "cash_mrq_m": round(cash_mrq, 2),
            "debt_mrq_m": round(debt_mrq, 2),
            "net_debt_mrq_m": net_debt_mrq,
            "trailing_pe": round(_raw(summ_d.get("trailingPE"), 20.0) or 20.0, 2),
            "forward_pe": round(_raw(summ_d.get("forwardPE"), 18.0) or 18.0, 2),
            "ps_ttm": round(_raw(summ_d.get("priceToSalesTrailing12Months"), 4.0) or 4.0, 2),
            "pb_mrq": round(_raw(stat_d.get("priceToBook"), 4.0) or 4.0, 2),
            "ev_ebitda": round(_raw(stat_d.get("enterpriseToEbitda"), 15.0) or 15.0, 2),
            "ev_rev": round(_raw(stat_d.get("enterpriseToRevenue"), 4.0) or 4.0, 2),
            "book_value_mrq": round(_raw(stat_d.get("bookValue"), hist["equity"][-1] / max(shares, 1.0)) or 0.0, 2),
            "eps_ttm": round(_raw(stat_d.get("trailingEps"), hist["eps_dil"][-1]) or 0.0, 2),
            "eps_forward": round(_raw(stat_d.get("forwardEps"), hist["eps_dil"][-1] * 1.1) or 0.0, 2),
            "div_rate": round(_raw(summ_d.get("dividendRate"), 0.0) or 0.0, 2),
            "div_yield": round(_raw(summ_d.get("dividendYield"), 0.0) or 0.0, 4),
            "payout_ratio": round(_raw(summ_d.get("payoutRatio"), 0.0) or 0.0, 4),
            "rev_ttm_m": ttm_val("trailingTotalRevenue", "totalRevenue", hist["rev"][-1]),
            "ni_ttm_m": ttm_val("trailingNetIncome", "netIncomeToCommon", hist["ni"][-1]),
            "ebitda_ttm_m": ttm_val("trailingEBITDA", "ebitda", hist["ebitda"][-1]),
            "fcf_ttm_m": ttm_val("trailingFreeCashFlow", "freeCashflow", hist["fcf"][-1]),
            "analyst_target_mean": round(_raw(fin_d.get("targetMeanPrice"), cur_px * 1.1) or cur_px, 2),
            "analyst_target_median": round(_raw(fin_d.get("targetMedianPrice"), cur_px * 1.1) or cur_px, 2),
            "analyst_target_low": round(_raw(fin_d.get("targetLowPrice"), cur_px * 0.9) or cur_px, 2),
            "analyst_target_high": round(_raw(fin_d.get("targetHighPrice"), cur_px * 1.3) or cur_px, 2),
            "analyst_count": int(_raw(fin_d.get("numberOfAnalystOpinions"), 0) or 0),
            "analyst_rec_mean": round(_raw(fin_d.get("recommendationMean"), 2.0) or 2.0, 2),
            "analyst_rec_key": fin_d.get("recommendationKey") or "hold",
            "analyst_breakdown": {
                "strongBuy": int(rec_0m.get("strongBuy", 0)),
                "buy": int(rec_0m.get("buy", 0)),
                "hold": int(rec_0m.get("hold", 0)),
                "sell": int(rec_0m.get("sell", 0)),
                "strongSell": int(rec_0m.get("strongSell", 0)),
            },
        }

        peers = _fetch_peers_live(clean)
        bundle = {
            "ticker": clean,
            "data_source": "YAHOO_LIVE",
            "fetched_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "market": market,
            "hist": hist,
            "div_hist": div_hist,
            "quarterly_yahoo": q_yahoo,
            "prices_5y": prices_5y,
            "consensus_growth": [round(g_y1, 4), round(g_y2, 4)],
            "peers": peers,
        }
        _cache_write(cache_file, bundle)
        return bundle

    except Exception as exc:
        stale = _cache_read(cache_file, ttl=None)
        if stale is not None:
            stale["data_source"] = "CACHE_STALE"
            stale["warning"] = f"Usando caché local por error temporal en Yahoo Finance: {exc}"
            return stale
        fb = _offline_fallback_bundle(clean)
        if fb is not None:
            fb["warning"] = f"Usando respaldo offline verificado por error de red: {exc}"
            return fb
        raise RuntimeError(f"No se pudo obtener datos de Yahoo Finance para '{clean}': {exc}") from exc


def fetch_daily_ohlcv(ticker: str = "CSCO", years: int = 8, force_refresh: bool = False) -> tuple[pd.DataFrame, str]:
    clean = TICKER_ALIASES.get(ticker.upper().strip() or "CSCO", ticker.upper().strip() or "CSCO")
    cache_file = f"ohlcv_{clean.replace('^', '_')}_{years}y.json"

    if not force_refresh:
        cached = _cache_read(cache_file, ttl=CACHE_TTL_SECONDS)
        if cached is not None and cached.get("rows"):
            df = pd.DataFrame(cached["rows"])
            df["Date"] = pd.to_datetime(df["Date"])
            return df.sort_values("Date").reset_index(drop=True), "CACHE"

    try:
        ch = _fetch_chart(clean, rng=f"{years}y", interval="1d")
        ts = ch.get("timestamp", [])
        q = ch.get("indicators", {}).get("quote", [{}])[0]
        opens = q.get("open", [])
        highs = q.get("high", [])
        lows = q.get("low", [])
        closes = q.get("close", [])
        vols = q.get("volume", [])
        adj_list = ch.get("indicators", {}).get("adjclose", [{}])
        adjs = adj_list[0].get("adjclose", closes) if adj_list else closes

        rows = []
        for t, o, h, l, c, a, v in zip(ts, opens, highs, lows, closes, adjs, vols):
            if c is None or o is None or h is None or l is None:
                continue
            dt_s = datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m-%d")
            rows.append({
                "Date": dt_s,
                "Open": float(o),
                "High": float(h),
                "Low": float(l),
                "Close": float(a if a is not None else c),
                "RawClose": float(c),
                "Volume": float(v or 0.0),
            })
        df = pd.DataFrame(rows)
        df["Date"] = pd.to_datetime(df["Date"])
        df = df.drop_duplicates(subset=["Date"]).sort_values("Date").reset_index(drop=True)
        _cache_write(cache_file, {"ticker": clean, "rows": [
            {**r, "Date": r["Date"]} for r in rows
        ]})
        return df, "YAHOO_LIVE"
    except Exception as exc:
        stale = _cache_read(cache_file, ttl=None)
        if stale is not None and stale.get("rows"):
            df = pd.DataFrame(stale["rows"])
            df["Date"] = pd.to_datetime(df["Date"])
            return df.sort_values("Date").reset_index(drop=True), "CACHE_STALE"
        raise RuntimeError(f"Error descargando OHLCV diario para {clean}: {exc}") from exc
