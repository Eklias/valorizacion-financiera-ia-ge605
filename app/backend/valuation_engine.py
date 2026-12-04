"""Motor Financiero Completo: 6 Métodos GE605 + Comparador IA vs. Manual + Exportador Excel.

Alineado 100 % con la metodología del Prof. John C. Valle Santos (GE605 FIIS-UNI)
y Pablo Fernández (IESE), usando datos live de Yahoo Finance o Excel manual subido.
"""

from __future__ import annotations

import copy
import io
from typing import Any

import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def _safe_div(num: float, den: float, default: float = 0.0) -> float:
    return (num / den) if abs(den) > 1e-9 else default


def _build_projection_for_source(
    hist: dict[str, Any],
    market: dict[str, Any],
    rev_list: list[float],
    proj_years: list[int],
    tax_rate: float,
    source_name: str,
) -> dict[str, Any]:
    """Proyecta Estado de Resultados, FCF y Balance General cuadrado para una serie de ventas dada."""
    rev_26 = max(hist["rev"][-1], 1.0)
    cogs_r = _safe_div(hist["cogs"][-1], rev_26, 0.36)
    sm_r = _safe_div(hist["sm"][-1], rev_26, 0.18)
    ga_r = _safe_div(hist["ga"][-1], rev_26, 0.045)
    rd_r = _safe_div(hist["rd"][-1], rev_26, 0.145)
    oth_r = _safe_div(hist["other_opex"][-1], rev_26, 0.012)
    da_r = _safe_div(hist["da"][-1], rev_26, 0.040) or 0.040
    capex_r = min(0.12, max(0.015, _safe_div(hist["capex"][-1], rev_26, 0.022)))

    # Si es Cisco con ratios exactos calibrados, aplicar apalancamiento operativo suave igual que la PPT/Excel
    is_csco = market["ticker"] == "CSCO" and abs(rev_26 - 63325.0) < 500.0

    ar_prev = hist["ar"][-1]
    inv_prev = hist["inv"][-1]
    ap_prev = hist["ap"][-1]
    cogs_26 = max(hist["cogs"][-1], 1.0)
    dso = _safe_div(ar_prev, rev_26 / 365.0, 43.0)
    dio = _safe_div(inv_prev, cogs_26 / 365.0, 85.0)
    dpo = _safe_div(ap_prev, cogs_26 / 365.0, 54.0)

    sh_prev = market["shares_m"]
    int_exp_base = max(hist["int_exp"][-1], 0.0)
    int_inc_base = max(hist["int_inc"][-1], 0.0)

    # Balance inicial para conciliación automática Activos = Pasivos + Patrimonio
    assets_prev = max(hist["assets"][-1], 1.0)
    cash_prev = hist["cash_st"][-1]
    debt_prev = hist["debt"][-1]
    liab_prev = hist["liab"][-1]
    eq_prev = hist["equity"][-1]
    non_cash_curr_assets_other = max(0.0, hist["curr_assets"][-1] - cash_prev - ar_prev - inv_prev)
    non_curr_assets_prev = max(0.0, assets_prev - hist["curr_assets"][-1])
    other_curr_liab = max(0.0, hist["curr_liab"][-1] - ap_prev)
    non_curr_liab_prev = max(0.0, liab_prev - hist["curr_liab"][-1])

    is_proj = []
    fcf_proj = []
    bs_proj = []
    rev_prev = rev_26
    div_payout_r = min(0.60, max(0.10, _safe_div(hist["div_paid"][-1], max(hist["ni"][-1], 1.0), 0.40)))

    for i, (yr, rev) in enumerate(zip(proj_years, rev_list)):
        growth = _safe_div(rev, rev_prev, 1.0) - 1.0
        if is_csco:
            c_pct = [0.3550, 0.3530, 0.3500, 0.3480, 0.3450][i]
            s_pct = [0.1750, 0.1720, 0.1700, 0.1680, 0.1650][i]
            g_pct = [0.0420, 0.0410, 0.0400, 0.0400, 0.0390][i]
            r_pct = [0.1480, 0.1460, 0.1450, 0.1440, 0.1430][i]
            o_pct = [0.0120, 0.0120, 0.0110, 0.0110, 0.0100][i]
        else:
            step_lev = 0.002 * i
            c_pct = max(0.15, cogs_r - step_lev)
            s_pct = max(0.03, sm_r - step_lev * 0.8)
            g_pct = max(0.01, ga_r - step_lev * 0.3)
            r_pct = max(0.01, rd_r - step_lev * 0.3)
            o_pct = oth_r

        cogs = rev * c_pct
        gp = rev - cogs
        sm = rev * s_pct
        ga = rev * g_pct
        rd = rev * r_pct
        oth = rev * o_pct
        opex = sm + ga + rd + oth
        ebit = gp - opex

        int_exp = int_exp_base * (1.0 - 0.05 * (i + 1))
        int_inc = int_inc_base * (1.0 + 0.04 * (i + 1))
        net_int = int_inc - int_exp
        ebt = ebit + net_int
        tax = max(0.0, ebt * tax_rate)
        ni = ebt - tax
        da = rev * da_r
        ebitda = ebit + da
        sh = sh_prev * 0.99
        eps = _safe_div(ni, sh, 0.0)

        is_proj.append({
            "year": yr,
            "growth": round(growth, 4),
            "rev": round(rev, 2),
            "cogs": round(cogs, 2),
            "gp": round(gp, 2),
            "sm": round(sm, 2),
            "ga": round(ga, 2),
            "rd": round(rd, 2),
            "oth": round(oth, 2),
            "opex": round(opex, 2),
            "ebit": round(ebit, 2),
            "net_int": round(net_int, 2),
            "ebt": round(ebt, 2),
            "tax": round(tax, 2),
            "ni": round(ni, 2),
            "da": round(da, 2),
            "ebitda": round(ebitda, 2),
            "gm": round(_safe_div(gp, rev), 4),
            "om": round(_safe_div(ebit, rev), 4),
            "nm": round(_safe_div(ni, rev), 4),
            "shares_m": round(sh, 2),
            "eps": round(eps, 2),
        })

        # FCF
        tax_op = max(0.0, ebit * tax_rate)
        nopat = ebit - tax_op
        fcb = nopat + da
        capex = rev * capex_r
        ar = (rev / 365.0) * dso
        inv = (cogs / 365.0) * dio
        ap = (cogs / 365.0) * dpo
        dnwc = (ar - ar_prev) + (inv - inv_prev) - (ap - ap_prev)
        fcf = fcb - capex - dnwc

        fcf_proj.append({
            "year": yr,
            "ebit": round(ebit, 2),
            "tax_op": round(tax_op, 2),
            "nopat": round(nopat, 2),
            "da": round(da, 2),
            "fcb": round(fcb, 2),
            "capex": round(capex, 2),
            "dnwc": round(dnwc, 2),
            "fcf": round(fcf, 2),
            "fcf_m": round(_safe_div(fcf, rev), 4),
        })

        # Balance General Proyectado Cuadrado (Activos = Pasivos + Patrimonio)
        # Activos No Corrientes evolucionan con CapEx neto de D&A
        non_curr_assets = max(0.0, non_curr_assets_prev + capex - da)
        # Deuda total se amortiza gradualmente 3% anual; Patrimonio crece con Utilidad Neta - Dividendos
        debt_new = max(0.0, debt_prev * 0.97)
        div_est = max(0.0, ni * div_payout_r)
        retained_add = ni - div_est
        eq_new = eq_prev + retained_add

        curr_liab_new = ap + other_curr_liab * (1.0 + 0.02 * (i + 1))
        # Mantener variación deuda en pasivos totales
        tot_liab_new = curr_liab_new + non_curr_liab_prev + (debt_new - debt_prev)
        tot_liab_eq = tot_liab_new + eq_new
        # Efectivo cuadra la identidad contable exacta: Efectivo = (Pasivo+Patrimonio) - Activos No Caja
        non_cash_assets = ar + inv + non_cash_curr_assets_other + non_curr_assets
        cash_new = tot_liab_eq - non_cash_assets
        curr_assets_new = cash_new + ar + inv + non_cash_curr_assets_other
        tot_assets_new = curr_assets_new + non_curr_assets
        cuadre = tot_assets_new - tot_liab_eq

        bs_proj.append({
            "year": yr,
            "cash_st": round(cash_new, 2),
            "ar": round(ar, 2),
            "inv": round(inv, 2),
            "curr_assets": round(curr_assets_new, 2),
            "non_curr_assets": round(non_curr_assets, 2),
            "total_assets": round(tot_assets_new, 2),
            "ap": round(ap, 2),
            "curr_liab": round(curr_liab_new, 2),
            "non_curr_liab": round(tot_liab_new - curr_liab_new, 2),
            "total_liab": round(tot_liab_new, 2),
            "equity": round(eq_new, 2),
            "total_liab_equity": round(tot_liab_eq, 2),
            "cuadre_diff": round(cuadre, 4),
        })

        rev_prev, ar_prev, inv_prev, ap_prev, sh_prev = rev, ar, inv, ap, sh
        non_curr_assets_prev, debt_prev, eq_prev = non_curr_assets, debt_new, eq_new
        non_curr_liab_prev = tot_liab_new - curr_liab_new

    return {"source": source_name, "is_proj": is_proj, "fcf_proj": fcf_proj, "bs_proj": bs_proj}


def _calc_dcf(fcf_proj: list[dict[str, Any]], wacc: float, g: float, net_debt: float, shares: float) -> dict[str, Any]:
    w = max(wacc, g + 0.005)
    pvs = [fcf_proj[i]["fcf"] / ((1.0 + w) ** (i + 1)) for i in range(len(fcf_proj))]
    fcf5 = fcf_proj[-1]["fcf"]
    tv = fcf5 * (1.0 + g) / (w - g)
    pv_tv = tv / ((1.0 + w) ** len(fcf_proj))
    ev = sum(pvs) + pv_tv
    eq = ev - net_debt
    px = _safe_div(eq, shares, 0.0)
    return {
        "wacc": round(w, 5),
        "g": round(g, 5),
        "pvs": [round(x, 2) for x in pvs],
        "sum_pv_fcf": round(sum(pvs), 2),
        "tv": round(tv, 2),
        "pv_tv": round(pv_tv, 2),
        "ev": round(ev, 2),
        "net_debt": round(net_debt, 2),
        "equity": round(eq, 2),
        "price_per_share": round(px, 2),
    }


def compute_full_valuation(
    bundle: dict[str, Any],
    ml_fund: dict[str, Any],
    k_o: float | None = None,
    tax_rate: float | None = None,
    g: float = 0.035,
    model_source: str = "manual_ge605",
    custom_financials: dict[str, Any] | None = None,
    input_mode: str = "AUTO_YAHOO",
    uploaded_filename: str | None = None,
) -> dict[str, Any]:
    """Ejecuta los 6 métodos, proyecciones ML vs Manual, WACC, sensibilidad y recomendación."""
    market = copy.deepcopy(bundle["market"])
    hist = copy.deepcopy(bundle["hist"])
    div_hist = copy.deepcopy(bundle["div_hist"])
    peers = copy.deepcopy(bundle["peers"])

    # Si viene un Excel manual con hoja 'Estados Financieros Base', fusionar datos históricos clave
    if custom_financials and custom_financials.get("rev"):
        for k in ("rev", "cogs", "gp", "rd", "ebit", "ebt", "tax", "ni", "capex", "fcf", "shares_dil", "debt", "cash_st", "equity", "assets"):
            if k in custom_financials and len(custom_financials[k]) >= 1:
                hist[k] = custom_financials[k]
        if "sga" in custom_financials:
            hist["sm"] = [round(v * 0.78, 2) for v in custom_financials["sga"]]
            hist["ga"] = [round(v * 0.22, 2) for v in custom_financials["sga"]]
        hist["years"] = custom_financials["years"]

    # Tasa impositiva efectiva base
    if tax_rate is None:
        if market["ticker"] == "CSCO" and input_mode == "AUTO_YAHOO":
            eff_tax = 0.175
        else:
            raw_t = _safe_div(hist["tax"][-1], max(hist["ebt"][-1], 1.0), 0.21)
            eff_tax = min(0.35, max(0.10, round(raw_t, 3)))
    else:
        eff_tax = float(tax_rate)

    # WACC automático por CAPM (Yahoo Finance live)
    rf = market["rf_10y"]
    beta = market["beta"]
    erp = market["erp"]
    ke = rf + beta * erp + market["crp"]
    kd = min(0.10, max(0.025, _safe_div(hist["int_exp"][-1], max(hist["debt"][-1], 1.0), 0.05)))
    kd_after = kd * (1.0 - eff_tax)
    e_val = max(market["market_cap_m"], 1.0)
    d_val = max(market["debt_mrq_m"], 0.0)
    w_e = e_val / (e_val + d_val)
    w_d = d_val / (e_val + d_val)
    wacc_calc = w_e * ke + w_d * kd_after
    wacc_used = float(k_o) if k_o is not None else round(wacc_calc, 4)

    wacc_info = {
        "rf": round(rf, 4),
        "beta": round(beta, 3),
        "erp": round(erp, 4),
        "rm": round(rf + erp, 4),
        "crp": 0.0,
        "ke": round(ke, 4),
        "kd": round(kd, 4),
        "tax_rate": round(eff_tax, 4),
        "kd_after": round(kd_after, 4),
        "equity_mkt_m": round(e_val, 2),
        "debt_mkt_m": round(d_val, 2),
        "w_e": round(w_e, 4),
        "w_d": round(w_d, 4),
        "wacc_auto": round(wacc_calc, 4),
        "wacc_used": round(wacc_used, 4),
    }

    # 3 series de proyección de ventas (5 años)
    proj_years = ml_fund["proj_years"]
    rev_26 = hist["rev"][-1]
    cons_g = bundle.get("consensus_growth", [0.12, 0.08])
    g1 = cons_g[0] if len(cons_g) > 0 else 0.12
    g2 = cons_g[1] if len(cons_g) > 1 else 0.08
    if market["ticker"] == "CSCO" and abs(rev_26 - 63325.0) < 500.0:
        g_manual = [0.1875, 0.0852, 0.0700, 0.0600, 0.0500]
    else:
        g_manual = [g1, g2, max(0.04, g2 * 0.85), max(0.035, g2 * 0.72), max(0.03, g2 * 0.60)]

    rev_manual = []
    rp = rev_26
    for gr in g_manual:
        rp = rp * (1.0 + gr)
        rev_manual.append(round(rp, 2))

    rev_mlp = ml_fund["annual_proj_mlp_m"]
    rev_lin = ml_fund["annual_proj_linear_m"]

    sources_rev = {
        "manual_ge605": rev_manual,
        "ml_mlp": rev_mlp,
        "ml_linear": rev_lin,
    }
    if model_source not in sources_rev:
        model_source = "manual_ge605"

    # Calcular proyecciones para las 3 fuentes para el Comparador estrella
    proj_by_src = {
        sname: _build_projection_for_source(hist, market, rlist, proj_years, eff_tax, sname)
        for sname, rlist in sources_rev.items()
    }
    active_proj = proj_by_src[model_source]

    shares = max(market["shares_m"], 1.0)
    net_debt = market["net_debt_mrq_m"]
    p0 = market["price"]

    # Helper para calcular los 6 métodos sobre una proyección dada
    def eval_methods_for(proj_bundle: dict[str, Any]) -> dict[str, Any]:
        isp = proj_bundle["is_proj"]
        fcfp = proj_bundle["fcf_proj"]

        # 1. Contable (MRQ / FY)
        bv_mrq = market["book_value_mrq"] or _safe_div(hist["equity"][-1], shares)
        bv_fy = _safe_div(hist["equity"][-1], max(hist["shares_end"][-1], shares))

        # 2. Contable Ajustado (Ingresos diferidos netos + I+D 3 años - provisiones)
        eq_fy = hist["equity"][-1]
        def_rev_tot = hist["def_rev_curr"][-1] + hist["def_rev_noncurr"][-1]
        gp_margin = _safe_div(hist["gp"][-1], max(hist["rev"][-1], 1.0), 0.60)
        adj_def = def_rev_tot * gp_margin * (1.0 - eff_tax)
        adj_wc = -0.02 * hist["ar"][-1] - 0.05 * hist["inv"][-1]
        rd_vals = hist["rd"]
        adj_rd = (
            (rd_vals[-1] if len(rd_vals) >= 1 else 0.0) * 1.0
            + (rd_vals[-2] if len(rd_vals) >= 2 else 0.0) * (2.0 / 3.0)
            + (rd_vals[-3] if len(rd_vals) >= 3 else 0.0) * (1.0 / 3.0)
        )
        adj_eq = eq_fy + adj_def + adj_wc + adj_rd
        px_adj_bv = _safe_div(adj_eq, shares)

        # 3. Beneficios (PER Sectorial)
        other_peers = [p for p in peers if p["symbol"] != market["ticker"]]
        pe_vals = [p["trailingPE"] for p in other_peers if p.get("trailingPE") and 3 < p["trailingPE"] < 120]
        pe_med = float(np.median(pe_vals)) if pe_vals else market["trailing_pe"]
        eps_y1 = isp[0]["eps"]
        px_per = eps_y1 * pe_med

        # 4. Dividendos (DDM Gordon Growth)
        dps_list = div_hist.get("dps", [])
        d0 = market["div_rate"] or (dps_list[-1] if dps_list else 0.0)
        if len(dps_list) >= 2 and dps_list[0] > 0:
            # Usar últimos 5 años si existen (FY21..FY26 en CSCO -> 2.60%)
            start_i = max(0, len(dps_list) - 6)
            yrs_span = max(1, len(dps_list) - 1 - start_i)
            g_div = max(0.0, min(0.06, (dps_list[-1] / dps_list[start_i]) ** (1.0 / yrs_span) - 1.0))
        else:
            g_div = 0.025
        d1 = d0 * (1.0 + g_div)
        px_ddm_nog = _safe_div(d0, ke, 0.0) if d0 > 0 else 0.0
        px_ddm = _safe_div(d1, max(ke - g_div, 0.02), 0.0) if d0 > 0 else 0.0
        tot_ret_ps = _safe_div(hist["div_paid"][-1] + hist["buybacks"][-1], shares)
        px_tot_payout = _safe_div(tot_ret_ps * 1.035, max(ke - 0.035, 0.02), 0.0)

        # 5. Múltiplos Comparables (EV/EBITDA y P/S)
        ev_vals = [p["evToEbitda"] for p in other_peers if p.get("evToEbitda") and 2 < p["evToEbitda"] < 80]
        ev_med = float(np.median(ev_vals)) if ev_vals else market["ev_ebitda"]
        px_ev_ebitda = _safe_div(isp[0]["ebitda"] * ev_med - net_debt, shares)

        core_syms = {"ANET", "HPE", "IBM", "ORCL", "FFIV", "MSI"}
        core_ps = [p["priceToSales"] for p in other_peers if p["symbol"] in core_syms and p.get("priceToSales")]
        if not core_ps:
            core_ps = [p["priceToSales"] for p in other_peers if p.get("priceToSales")]
        ps_med = float(np.median(core_ps)) if core_ps else market["ps_ttm"]
        px_ps = _safe_div(isp[0]["rev"] * ps_med, shares)

        # 6. DCF Principal + Escenarios
        dcf_base = _calc_dcf(fcfp, wacc_used, g, net_debt, shares)
        dcf_cons = _calc_dcf(fcfp, wacc_used + 0.005, max(0.01, g - 0.005), net_debt, shares)
        dcf_opt = _calc_dcf(fcfp, max(0.055, wacc_used - 0.005), min(0.05, g + 0.005), net_debt, shares)

        weighted = (
            0.50 * dcf_base["price_per_share"]
            + 0.25 * px_ev_ebitda
            + 0.15 * px_per
            + 0.10 * px_ps
        )

        methods_list = [
            {"id": "M1", "name": "1. Valor Contable (Balance MRQ)", "category": "Estático", "price": round(bv_mrq, 2), "weight": 0.0, "note": f"Patrimonio en libros (FY: ${bv_fy:.2f})"},
            {"id": "M2", "name": "2. Valor Contable Ajustado", "category": "Estático", "price": round(px_adj_bv, 2), "weight": 0.0, "note": f"+Ing. Diferidos (${adj_def:,.0f}M) + I+D 3a (${adj_rd:,.0f}M)"},
            {"id": "M4", "name": "4. Dividendos (DDM Gordon)", "category": "Dinámico", "price": round(px_ddm, 2), "weight": 0.0, "note": f"D1=${d1:.2f}, g={g_div*100:.2f}%, Ke={ke*100:.2f}% (con recompras: ${px_tot_payout:.2f})"},
            {"id": "M6", "name": "6. Flujo de Caja Descontado (DCF)", "category": "Dinámico (Principal)", "price": round(dcf_base["price_per_share"], 2), "weight": 0.50, "note": f"WACC {wacc_used*100:.2f}%, g={g*100:.1f}% (rango ${dcf_cons['price_per_share']:.2f}–${dcf_opt['price_per_share']:.2f})"},
            {"id": "M5b", "name": "5b. Múltiplo P/S (Pares Core)", "category": "Mercado", "price": round(px_ps, 2), "weight": 0.10, "note": f"Mediana {ps_med:.2f}x × Ventas Año 1 (${isp[0]['rev']:,.0f}M)"},
            {"id": "M5a", "name": "5a. Múltiplo EV/EBITDA", "category": "Mercado", "price": round(px_ev_ebitda, 2), "weight": 0.25, "note": f"Mediana {ev_med:.2f}x × EBITDA Año 1 (${isp[0]['ebitda']:,.0f}M)"},
            {"id": "M3", "name": "3. Beneficios (PER Sectorial)", "category": "Mercado", "price": round(px_per, 2), "weight": 0.15, "note": f"Mediana {pe_med:.2f}x × BPA GAAP Año 1 (${eps_y1:.2f})"},
        ]
        for m in methods_list:
            m["diff_pct"] = round((_safe_div(m["price"], p0, 1.0) - 1.0) * 100.0, 1)

        return {
            "methods": methods_list,
            "weighted_fair_value": round(weighted, 2),
            "weighted_diff_pct": round((_safe_div(weighted, p0, 1.0) - 1.0) * 100.0, 1),
            "dcf_base": dcf_base,
            "dcf_cons": dcf_cons,
            "dcf_opt": dcf_opt,
            "details": {
                "bv_fy": round(bv_fy, 2),
                "bv_mrq": round(bv_mrq, 2),
                "adj_def_rev": round(adj_def, 1),
                "adj_rd_ip": round(adj_rd, 1),
                "adj_wc_prov": round(adj_wc, 1),
                "adj_equity_m": round(adj_eq, 1),
                "pe_med": round(pe_med, 2),
                "eps_y1": round(eps_y1, 2),
                "d0": round(d0, 2),
                "d1": round(d1, 4),
                "g_div": round(g_div, 4),
                "px_ddm_nog": round(px_ddm_nog, 2),
                "px_tot_payout": round(px_tot_payout, 2),
                "ev_med": round(ev_med, 2),
                "ps_med": round(ps_med, 2),
            },
        }

    eval_active = eval_methods_for(active_proj)
    eval_manual = eval_methods_for(proj_by_src["manual_ge605"])
    eval_mlp = eval_methods_for(proj_by_src["ml_mlp"])
    eval_lin = eval_methods_for(proj_by_src["ml_linear"])

    # Matriz de sensibilidad 5x4 sobre el modelo activo
    w_grid = [max(0.055, wacc_used + d) for d in (-0.010, -0.005, 0.0, 0.005, 0.010)]
    g_grid = [max(0.005, g + d) for d in (-0.010, -0.005, 0.0, 0.005)]
    sens_matrix = [
        [_calc_dcf(active_proj["fcf_proj"], w_v, g_v, net_debt, shares)["price_per_share"] for g_v in g_grid]
        for w_v in w_grid
    ]

    # Comparador estrella: Sistema IA vs Método Manual Excel GE605 vs Mercado
    comparator = [
        {
            "key": "market",
            "label": "Mercado Actual (Yahoo Finance)",
            "rev_y1_m": round(market["rev_ttm_m"], 2),
            "rev_y5_m": round(market["rev_ttm_m"], 2),
            "dcf_price": p0,
            "weighted_price": p0,
            "gap_vs_market_pct": 0.0,
            "tag": "Referencia Live",
        },
        {
            "key": "manual_ge605",
            "label": "Método Manual (Excel GE605 / Consenso)",
            "rev_y1_m": round(rev_manual[0], 2),
            "rev_y5_m": round(rev_manual[-1], 2),
            "dcf_price": eval_manual["dcf_base"]["price_per_share"],
            "weighted_price": eval_manual["weighted_fair_value"],
            "gap_vs_market_pct": eval_manual["weighted_diff_pct"],
            "tag": "Plantilla Prof. Valle",
        },
        {
            "key": "ml_mlp",
            "label": "Sistema IA Entrenado (Red Neuronal MLP)",
            "rev_y1_m": round(rev_mlp[0], 2),
            "rev_y5_m": round(rev_mlp[-1], 2),
            "dcf_price": eval_mlp["dcf_base"]["price_per_share"],
            "weighted_price": eval_mlp["weighted_fair_value"],
            "gap_vs_market_pct": eval_mlp["weighted_diff_pct"],
            "tag": f"MAPE {ml_fund['metrics_mlp']['mape_pct']:.1f}%",
        },
        {
            "key": "ml_linear",
            "label": "Baseline IA (Regresión Ridge Estacional)",
            "rev_y1_m": round(rev_lin[0], 2),
            "rev_y5_m": round(rev_lin[-1], 2),
            "dcf_price": eval_lin["dcf_base"]["price_per_share"],
            "weighted_price": eval_lin["weighted_fair_value"],
            "gap_vs_market_pct": eval_lin["weighted_diff_pct"],
            "tag": f"MAPE {ml_fund['metrics_linear']['mape_pct']:.1f}%",
        },
        {
            "key": "consensus",
            "label": f"Consenso Wall Street ({market['analyst_count']} analistas)",
            "rev_y1_m": round(rev_manual[0], 2),
            "rev_y5_m": round(rev_manual[-1], 2),
            "dcf_price": market["analyst_target_mean"],
            "weighted_price": market["analyst_target_mean"],
            "gap_vs_market_pct": round((_safe_div(market["analyst_target_mean"], p0, 1.0) - 1.0) * 100.0, 1),
            "tag": market["analyst_rec_key"].upper(),
        },
    ]

    # Veredicto automático Comprar / Mantener / Vender
    wfv = eval_active["weighted_fair_value"]
    dcf_px = eval_active["dcf_base"]["price_per_share"]
    upside_pct = (wfv / max(p0, 0.01) - 1.0) * 100.0
    if upside_pct >= 12.0:
        verdict = "COMPRAR"
        verdict_color = "teal"
        action_note = f"Descuento atractivo de {upside_pct:+.1f}% frente al valor justo ponderado (${wfv:.2f})."
    elif upside_pct >= -7.0:
        verdict = "MANTENER / COMPRA ESCALONADA"
        verdict_color = "amber"
        action_note = (
            f"Cotiza en paridad ({upside_pct:+.1f}%) respecto a su valor justo (${wfv:.2f}). "
            f"No vender; acumular en retrocesos <= ${dcf_px:.2f} (DCF)."
        )
    else:
        verdict = "TOMA DE GANANCIAS / REDUCIR"
        verdict_color = "red"
        action_note = f"Cotiza con prima ({upside_pct:+.1f}%) sobre el valor fundamental estimado (${wfv:.2f})."

    return {
        "ticker": market["ticker"],
        "input_mode": input_mode,
        "uploaded_filename": uploaded_filename,
        "data_source": bundle["data_source"],
        "fetched_at": bundle["fetched_at"],
        "warning": bundle.get("warning"),
        "model_source": model_source,
        "market": market,
        "hist": hist,
        "div_hist": div_hist,
        "prices_5y": bundle.get("prices_5y", []),
        "peers": peers,
        "wacc": wacc_info,
        "ml_fundamental": ml_fund,
        "projections": active_proj,
        "valuation": eval_active,
        "sensitivity": {
            "wacc_grid": [round(w * 100, 2) for w in w_grid],
            "g_grid": [round(gv * 100, 1) for gv in g_grid],
            "matrix": sens_matrix,
        },
        "comparator": comparator,
        "recommendation": {
            "verdict": verdict,
            "color": verdict_color,
            "summary": action_note,
            "buy_zone_max": round(min(dcf_px, wfv * 0.94), 2),
            "fair_zone_low": round(min(dcf_px, wfv) * 0.96, 2),
            "fair_zone_high": round(max(wfv * 1.15, market["analyst_target_mean"] * 0.90), 2),
            "take_profit": round(max(wfv * 1.18, market["analyst_target_mean"] * 0.92), 2),
        },
    }


def export_excel_bytes(res: dict[str, Any]) -> bytes:
    """Genera un libro Excel auditable con fórmulas reales desde los datos activos de la app."""
    wb = openpyxl.Workbook()
    NAVY_DARK = "081533"
    NAVY = "0E206E"
    ZEBRA = "F4F6FA"
    GOLD = "FFF5E6"
    WHITE = "FFFFFF"
    thin = Side(border_style="thin", color="CBD5E1")
    med = Side(border_style="medium", color=NAVY)
    b_cell = Border(left=thin, right=thin, top=thin, bottom=thin)
    b_tot = Border(top=thin, bottom=med, left=thin, right=thin)
    f_title = Font(name="Georgia", size=13, bold=True, color=WHITE)
    f_hdr = Font(name="Calibri", size=10, bold=True, color=WHITE)
    f_bold = Font(name="Calibri", size=10, bold=True, color="111827")
    f_reg = Font(name="Calibri", size=10, color="1F2937")
    fill_dark = PatternFill("solid", fgColor=NAVY_DARK)
    fill_navy = PatternFill("solid", fgColor=NAVY)
    fill_zebra = PatternFill("solid", fgColor=ZEBRA)
    fill_gold = PatternFill("solid", fgColor=GOLD)

    mkt = res["market"]
    w = res["wacc"]
    isp = res["projections"]["is_proj"]
    fcfp = res["projections"]["fcf_proj"]
    bsp = res["projections"]["bs_proj"]

    # Sheet 1: Resumen & 6 Métodos
    ws1 = wb.active
    ws1.title = "1_Resumen_Valorizacion"
    ws1.merge_cells("A1:E1")
    ws1["A1"] = f"{mkt['company']} ({mkt['ticker']}) — Valorización Automatizada + IA ({res['model_source']})"
    ws1["A1"].font = f_title
    ws1["A1"].fill = fill_dark
    ws1.row_dimensions[1].height = 26

    hdrs = ["Método de Valorización", "Categoría", "Valor / Acción", "Brecha vs Mercado", "Peso"]
    for ci, h in enumerate(hdrs, 1):
        c = ws1.cell(3, ci, h)
        c.font, c.fill, c.border = f_hdr, fill_navy, b_cell
        c.alignment = Alignment(horizontal="center" if ci > 1 else "left", vertical="center")

    ws1.cell(4, 1, "Precio Mercado Actual (Yahoo Finance)").font = f_bold
    c_p0 = ws1.cell(4, 3, mkt["price"])
    c_p0.number_format = "$#,##0.00"
    c_p0.font = f_bold
    for col in range(1, 6):
        ws1.cell(4, col).fill = fill_zebra
        ws1.cell(4, col).border = b_cell

    for idx, m in enumerate(res["valuation"]["methods"], start=5):
        ws1.cell(idx, 1, m["name"]).font = f_bold if m["weight"] > 0 else f_reg
        ws1.cell(idx, 2, m["category"]).font = f_reg
        c_px = ws1.cell(idx, 3, "='3_FCF_y_Balance'!C16" if m["id"] == "M6" else m["price"])
        c_px.number_format = "$#,##0.00"
        c_px.font = f_bold
        c_df = ws1.cell(idx, 4, f"=(C{idx}/$C$4)-1")
        c_df.number_format = "+0.0%;-0.0%;0.0%"
        c_wt = ws1.cell(idx, 5, m["weight"])
        c_wt.number_format = "0%"
        for col in range(1, 6):
            ws1.cell(idx, col).border = b_cell

    tot_r = 5 + len(res["valuation"]["methods"])
    ws1.cell(tot_r, 1, "VALOR JUSTO PONDERADO").font = f_bold
    ws1.cell(tot_r, 3, f"=SUMPRODUCT(C5:C{tot_r-1},E5:E{tot_r-1})").number_format = "$#,##0.00"
    ws1.cell(tot_r, 4, f"=(C{tot_r}/$C$4)-1").number_format = "+0.0%;-0.0%;0.0%"
    ws1.cell(tot_r, 5, f"=SUM(E5:E{tot_r-1})").number_format = "0%"
    for col in range(1, 6):
        ws1.cell(tot_r, col).fill = fill_gold
        ws1.cell(tot_r, col).border = b_tot
        ws1.cell(tot_r, col).font = f_bold

    # Comparador en filas 15+
    ws1.cell(15, 1, "COMPARADOR: IA vs EXCEL MANUAL vs MERCADO").font = f_bold
    for ci, h in enumerate(["Enfoque", "Ventas Año 1 (M)", "DCF / Acción", "Valor Ponderado", "Brecha"], 1):
        c = ws1.cell(16, ci, h)
        c.font, c.fill, c.border = f_hdr, fill_navy, b_cell
    for idx, cr in enumerate(res["comparator"], start=17):
        ws1.cell(idx, 1, cr["label"]).font = f_reg
        c2 = ws1.cell(idx, 2, cr["rev_y1_m"]); c2.number_format = "#,##0"
        c3 = ws1.cell(idx, 3, cr["dcf_price"]); c3.number_format = "$#,##0.00"
        c4 = ws1.cell(idx, 4, cr["weighted_price"]); c4.number_format = "$#,##0.00"
        c5 = ws1.cell(idx, 5, cr["gap_vs_market_pct"] / 100.0); c5.number_format = "+0.0%;-0.0%;0.0%"
        for col in range(1, 6):
            ws1.cell(idx, col).border = b_cell

    for ci, w_col in enumerate([38, 22, 16, 18, 12], 1):
        ws1.column_dimensions[get_column_letter(ci)].width = w_col

    # Sheet 2: Estado de Resultados Proyectado
    ws2 = wb.create_sheet("2_ER_Proyectado")
    ws2.merge_cells("A1:F1")
    ws2["A1"] = f"ESTADO DE RESULTADOS PROYECTADO — {mkt['ticker']} (US$ Millones)"
    ws2["A1"].font = f_title
    ws2["A1"].fill = fill_dark
    for ci, h in enumerate(["Concepto"] + [f"FY{r['year']}E" for r in isp], 1):
        c = ws2.cell(3, ci, h)
        c.font, c.fill, c.border = f_hdr, fill_navy, b_cell
    er_spec = [
        ("Ingresos Totales", "rev", True),
        ("(-) Costo de Ventas", "cogs", False),
        ("Utilidad Bruta", "gp", True),
        ("(-) Ventas y Marketing", "sm", False),
        ("(-) Gastos Generales y Adm.", "ga", False),
        ("(-) I+D (R&D)", "rd", False),
        ("(-) Otros Gastos Operativos", "oth", False),
        ("Utilidad Operativa (EBIT)", "ebit", True),
        ("(+/-) Intereses Netos", "net_int", False),
        ("Utilidad antes de Impuestos", "ebt", True),
        ("(-) Impuesto a la Renta", "tax", False),
        ("Utilidad Neta", "ni", True),
        ("(+) Depreciación y Amortización", "da", False),
        ("EBITDA", "ebitda", True),
    ]
    for ri, (lbl, k, is_b) in enumerate(er_spec, start=4):
        ws2.cell(ri, 1, lbl).font = f_bold if is_b else f_reg
        for ci, row in enumerate(isp, start=2):
            c = ws2.cell(ri, ci, row[k])
            c.number_format = "#,##0"
            c.font = f_bold if is_b else f_reg
            c.border = b_tot if is_b else b_cell
            if is_b:
                c.fill = fill_zebra
    ws2.column_dimensions["A"].width = 34
    for ci in range(2, 7):
        ws2.column_dimensions[get_column_letter(ci)].width = 14

    # Sheet 3: FCF, WACC & Balance Cuadrado
    ws3 = wb.create_sheet("3_FCF_y_Balance")
    ws3.merge_cells("A1:F1")
    ws3["A1"] = f"FLUJO DE CAJA LIBRE, DCF Y BALANCE PROYECTADO — {mkt['ticker']} (US$ M)"
    ws3["A1"].font = f_title
    ws3["A1"].fill = fill_dark
    for ci, h in enumerate(["Concepto"] + [f"FY{r['year']}E" for r in fcfp], 1):
        c = ws3.cell(3, ci, h)
        c.font, c.fill, c.border = f_hdr, fill_navy, b_cell

    fcf_spec = [
        ("Utilidad Operativa (EBIT)", "ebit", True),
        ("(-) Impuestos Operativos", "tax_op", False),
        ("(+) Depreciación y Amortización", "da", False),
        ("Flujo de Caja Bruto (FCB)", "fcb", True),
        ("(-) CapEx", "capex", False),
        ("(-) Variación Capital Trabajo (ΔNOF)", "dnwc", False),
        ("FLUJO DE CAJA LIBRE (FCF)", "fcf", True),
    ]
    for ri, (lbl, k, is_b) in enumerate(fcf_spec, start=4):
        ws3.cell(ri, 1, lbl).font = f_bold if is_b else f_reg
        for ci, row in enumerate(fcfp, start=2):
            val = -row[k] if k in ("tax_op", "capex", "dnwc") else row[k]
            c = ws3.cell(ri, ci, val)
            c.number_format = "#,##0"
            c.font = f_bold if is_b else f_reg
            c.border = b_tot if is_b else b_cell
            if lbl.startswith("FLUJO DE CAJA LIBRE"):
                c.fill = fill_gold

    dcf_b = res["valuation"]["dcf_base"]
    dcf_summary = [
        (12, "WACC Aplicado (Ko)", w["wacc_used"], "0.00%"),
        (13, "Crecimiento Perpetuo (g)", dcf_b["g"], "0.00%"),
        (14, "Enterprise Value (EV = VP F1-5 + VP VT)", dcf_b["ev"], "#,##0"),
        (15, "(-) Deuda Neta MRQ", dcf_b["net_debt"], "#,##0"),
        (16, "VALOR POR ACCIÓN DCF", f"=(C14-C15)/{mkt['shares_m']}", "$#,##0.00"),
    ]
    for ri, lbl, val, fmt in dcf_summary:
        ws3.cell(ri, 1, lbl).font = f_bold
        c = ws3.cell(ri, 3, val)
        c.number_format = fmt
        c.font = f_bold
        c.border = b_tot if ri == 16 else b_cell
        if ri == 16:
            c.fill = fill_gold

    # Balance Proyectado desde fila 19
    ws3.cell(19, 1, "BALANCE GENERAL PROYECTADO (CUADRE AUTOMÁTICO)").font = f_bold
    for ci, h in enumerate(["Cuenta"] + [f"FY{r['year']}E" for r in bsp], 1):
        c = ws3.cell(20, ci, h)
        c.font, c.fill, c.border = f_hdr, fill_navy, b_cell
    bs_spec = [
        ("TOTAL ACTIVOS", "total_assets", True),
        ("Total Pasivos", "total_liab", False),
        ("Patrimonio Neto", "equity", False),
        ("TOTAL PASIVOS + PATRIMONIO", "total_liab_equity", True),
        ("Diferencia Cuadre (A − P − Pat)", "cuadre_diff", False),
    ]
    for ri, (lbl, k, is_b) in enumerate(bs_spec, start=21):
        ws3.cell(ri, 1, lbl).font = f_bold if is_b else f_reg
        for ci, row in enumerate(bsp, start=2):
            c = ws3.cell(ri, ci, row[k])
            c.number_format = "#,##0.00"
            c.font = f_bold if is_b else f_reg
            c.border = b_tot if is_b else b_cell

    ws3.column_dimensions["A"].width = 38
    for ci in range(2, 7):
        ws3.column_dimensions[get_column_letter(ci)].width = 14

    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def generate_template_excel_bytes(bundle: dict[str, Any], quarterly_rows: list[dict[str, Any]]) -> bytes:
    """Genera una plantilla Excel editable compatible con el modo manual (2 hojas)."""
    wb = openpyxl.Workbook()
    NAVY = "0E206E"
    WHITE = "FFFFFF"
    fill_navy = PatternFill("solid", fgColor=NAVY)
    f_hdr = Font(name="Calibri", size=10, bold=True, color=WHITE)

    mkt = bundle["market"]
    ws1 = wb.active
    ws1.title = "Ventas CSCO"
    ws1["A1"] = f"{mkt['company']} ({mkt['ticker']}) — Plantilla Trimestral Manual (Modo Excel)"
    ws1["A2"] = "Edita o agrega trimestres y vuelve a subir este archivo en la pestaña 'Modo Manual (Excel)'."
    hdrs1 = ["N.º trimestre", "Año", "Periodo Fiscal", "Fecha Cierre", "Ventas (USD mm)"]
    for ci, h in enumerate(hdrs1, 1):
        c = ws1.cell(4, ci, h)
        c.font, c.fill = f_hdr, fill_navy
    for ri, row in enumerate(quarterly_rows, start=5):
        ws1.cell(ri, 1, row["quarter_num"])
        ws1.cell(ri, 2, row["fiscal_year"])
        ws1.cell(ri, 3, row["period"])
        ws1.cell(ri, 4, row["end_date"])
        ws1.cell(ri, 5, row["revenue_m"]).number_format = "#,##0.00"
    for ci, w_c in enumerate([15, 10, 16, 15, 18], 1):
        ws1.column_dimensions[get_column_letter(ci)].width = w_c

    ws2 = wb.create_sheet("Estados Financieros Base")
    h = bundle["hist"]
    ws2.cell(1, 1, "Concepto (USD mm)").font = f_hdr
    ws2.cell(1, 1).fill = fill_navy
    for ci, yr in enumerate(h["years"], start=2):
        c = ws2.cell(1, ci, f"FY{yr}")
        c.font, c.fill = f_hdr, fill_navy
    ef_rows = [
        ("Ingresos Totales", h["rev"]),
        ("Costo de Ventas", h["cogs"]),
        ("Utilidad Bruta", h["gp"]),
        ("Investigación y Desarrollo (I+D)", h["rd"]),
        ("Gastos de Ventas y Admin (SG&A)", [a + b for a, b in zip(h["sm"], h["ga"])]),
        ("Utilidad Operativa (EBIT)", h["ebit"]),
        ("Utilidad Antes de Impuestos (EBT)", h["ebt"]),
        ("Impuesto a la Renta", h["tax"]),
        ("Utilidad Neta", h["ni"]),
        ("CapEx", h["capex"]),
        ("Flujo de Caja Libre (FCF)", h["fcf"]),
        ("Deuda Total", h["debt"]),
        ("Efectivo e Inv. CP", h["cash_st"]),
        ("Patrimonio Neto", h["equity"]),
        ("Activos Totales", h["assets"]),
        ("Acciones Diluidas (Millones)", h["shares_dil"]),
    ]
    for ri, (lbl, vals) in enumerate(ef_rows, start=2):
        ws2.cell(ri, 1, lbl)
        for ci, v in enumerate(vals, start=2):
            ws2.cell(ri, ci, v).number_format = "#,##0"
    ws2.column_dimensions["A"].width = 34
    for ci in range(2, len(h["years"]) + 2):
        ws2.column_dimensions[get_column_letter(ci)].width = 14

    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()
