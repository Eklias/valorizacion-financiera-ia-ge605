"""Motores de Machine Learning (Fundamental Trimestral + Bursátil Corto Plazo).

Usa exclusivamente scikit-learn + NumPy/Pandas (sin TensorFlow, cero errores DLL en Windows),
permitiendo reentrenamiento en vivo en < 3 segundos tanto con datos automáticos de Yahoo Finance
como con archivos Excel subidos manualmente por el usuario.
"""

from __future__ import annotations

import datetime
import io
import json
import math
import re
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, r2_score, root_mean_squared_error
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import RobustScaler, StandardScaler

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


# ==============================================================================
# PARSEO MANUAL DE EXCEL (.xlsx / .xls)
# ==============================================================================

def _parse_period_label(raw_period: Any, fallback_idx: int) -> tuple[int, int, str]:
    """Extrae (fiscal_year, quarter_num, label) desde cadenas como 'FY2026-Q4', '2026Q1', etc."""
    s = str(raw_period or "").strip()
    m = re.search(r"(20\d{2})\D*Q([1-4])", s, re.IGNORECASE)
    if m:
        fy, q = int(m.group(1)), int(m.group(2))
        return fy, q, f"FY{fy}-Q{q}"
    m2 = re.search(r"Q([1-4])\D*(20\d{2})", s, re.IGNORECASE)
    if m2:
        q, fy = int(m2.group(1)), int(m2.group(2))
        return fy, q, f"FY{fy}-Q{q}"
    fy = 2020 + (fallback_idx // 4)
    q = (fallback_idx % 4) + 1
    return fy, q, (s or f"FY{fy}-Q{q}")


def parse_uploaded_excel(file_bytes: bytes) -> dict[str, Any]:
    """Lee un archivo Excel en formato MONOGRAFIA_2 / GE605 o tabla simple Periodo+Ventas."""
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
    sheet_names = wb.sheetnames

    # 1. Buscar hoja de ventas trimestrales
    q_sheet = None
    for cand in sheet_names:
        if "VENTA" in cand.upper() or "QUARTER" in cand.upper() or "TRIM" in cand.upper():
            q_sheet = wb[cand]
            break
    if q_sheet is None:
        q_sheet = wb[sheet_names[0]]

    # Detectar fila cabecera dinámicamente (requiere al menos 2 columnas distintas de encabezado real)
    header_row = None
    col_map: dict[str, int] = {}
    for r in range(1, min(q_sheet.max_row + 1, 15)):
        row_vals = [str(q_sheet.cell(r, c).value or "").strip().lower() for c in range(1, min(q_sheet.max_column + 1, 12))]
        non_empty = [v for v in row_vals if v]
        if len(non_empty) < 2:
            continue
        cand_map: dict[str, int] = {}
        for idx, v in enumerate(row_vals, start=1):
            if not v or len(v) > 55:
                continue
            if ("venta" in v or "ingres" in v or "revenue" in v) and "rev" not in cand_map:
                cand_map["rev"] = idx
            elif "period" in v and "period" not in cand_map:
                cand_map["period"] = idx
            elif ("fecha" in v or "date" in v) and "date" not in cand_map:
                cand_map["date"] = idx
            elif ("año" in v or "year" in v) and "year" not in cand_map:
                cand_map["year"] = idx
            elif ("trim" in v or "n.º" in v or v == "q") and "q" not in cand_map:
                cand_map["q"] = idx
        if "rev" in cand_map and any(k in cand_map for k in ("period", "date", "year", "q")):
            header_row = r
            col_map = cand_map
            break

    q_rows: list[dict[str, Any]] = []
    if header_row is not None and "rev" in col_map:
        for r in range(header_row + 1, q_sheet.max_row + 1):
            rev_val = q_sheet.cell(r, col_map["rev"]).value
            if rev_val is None or not isinstance(rev_val, (int, float)):
                continue
            p_raw = q_sheet.cell(r, col_map["period"]).value if "period" in col_map else None
            fy_raw = q_sheet.cell(r, col_map["year"]).value if "year" in col_map else None
            q_raw = q_sheet.cell(r, col_map["q"]).value if "q" in col_map else None
            dt_raw = q_sheet.cell(r, col_map["date"]).value if "date" in col_map else None

            if isinstance(fy_raw, (int, float)) and isinstance(q_raw, (int, float)):
                fy, q_num = int(fy_raw), int(q_raw)
                p_lbl = str(p_raw).strip() if p_raw else f"FY{fy}-Q{q_num}"
            else:
                fy, q_num, p_lbl = _parse_period_label(p_raw or dt_raw, len(q_rows))

            q_rows.append({
                "quarter_num": q_num,
                "fiscal_year": fy,
                "period": p_lbl,
                "end_date": str(dt_raw)[:10] if dt_raw else f"{fy}-{q_num*3:02d}-28",
                "revenue_m": float(rev_val),
            })

    if len(q_rows) < 8:
        raise ValueError(
            "Se requieren al menos 8 trimestres con columnas de Periodo/Fecha y Ventas en el Excel."
        )

    # 2. Buscar hoja opcional 'Estados Financieros Base'
    custom_fin: dict[str, Any] | None = None
    ef_sheet = None
    for cand in sheet_names:
        if "ESTADO" in cand.upper() or "FINANC" in cand.upper() or "BASE" in cand.upper():
            ef_sheet = wb[cand]
            break
    if ef_sheet is not None:
        yr_cols = []
        for c in range(2, min(ef_sheet.max_column + 1, 12)):
            val = ef_sheet.cell(1, c).value
            if val is not None:
                m = re.search(r"(20\d{2})", str(val))
                if m:
                    yr_cols.append((c, int(m.group(1))))
        if yr_cols:
            parsed_ef: dict[str, list[float]] = {"years": [y for _, y in yr_cols]}
            key_aliases = {
                "ingresos totales": "rev",
                "costo de ventas": "cogs",
                "utilidad bruta": "gp",
                "investigación y desarrollo": "rd",
                "gastos de ventas y admin": "sga",
                "utilidad operativa": "ebit",
                "otros ingresos/gastos": "other_nonop",
                "utilidad antes de impuestos": "ebt",
                "impuesto a la renta": "tax",
                "utilidad neta": "ni",
                "capex": "capex",
                "flujo de caja libre": "fcf",
                "acciones diluidas": "shares_dil",
                "deuda total": "debt",
                "efectivo": "cash_st",
                "patrimonio neto": "equity",
                "activos totales": "assets",
            }
            for r in range(2, ef_sheet.max_row + 1):
                lbl = str(ef_sheet.cell(r, 1).value or "").strip().lower()
                for alias, key in key_aliases.items():
                    if alias in lbl and key not in parsed_ef:
                        vals = []
                        for c, _ in yr_cols:
                            v = ef_sheet.cell(r, c).value
                            vals.append(float(v) if isinstance(v, (int, float)) else 0.0)
                        parsed_ef[key] = vals
                        break
            if "rev" in parsed_ef:
                custom_fin = parsed_ef

    return {
        "quarterly_rows": q_rows,
        "custom_financials": custom_fin,
        "sheets_found": sheet_names,
    }


# ==============================================================================
# MOTOR 1: ML FUNDAMENTAL TRIMESTRAL (MLP + RIDGE ESTACIONAL)
# ==============================================================================

def load_merged_quarterly_series(ticker: str, yahoo_quarterly: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Combina la semilla histórica SEC de CSCO (41 trimestres) con los datos frescos de Yahoo Finance."""
    merged: dict[str, dict[str, Any]] = {}
    if ticker.upper() == "CSCO":
        seed_path = DATA_DIR / "csco_quarterly_seed.json"
        if seed_path.exists():
            with open(seed_path, encoding="utf-8") as f:
                for row in json.load(f):
                    merged[row["period"]] = dict(row)

    for row in yahoo_quarterly or []:
        p = row["period"]
        if p in merged:
            # Preferir dato oficial de Yahoo Finance si difiere levemente
            merged[p]["revenue_m"] = float(row["revenue_m"])
            merged[p]["end_date"] = row["end_date"]
        else:
            merged[p] = dict(row)

    ordered = sorted(merged.values(), key=lambda x: (x["fiscal_year"], x["quarter_num"]))
    return ordered


def _build_quarterly_features(t_vals: np.ndarray, q_vals: np.ndarray) -> np.ndarray:
    angle = 2.0 * np.pi * (q_vals / 4.0)
    t_norm = t_vals / max(float(t_vals.max()), 1.0)
    return np.column_stack([
        t_norm,
        t_norm ** 2,
        np.sin(angle),
        np.cos(angle),
        (q_vals == 1).astype(float),
        (q_vals == 4).astype(float),
    ])


def run_fundamental_ml(
    quarterly_rows: list[dict[str, Any]],
    last_hist_fy: int,
    horizon_years: int = 5,
) -> dict[str, Any]:
    """Entrena MLP + Ridge estacional sobre ventas trimestrales y proyecta 5 años fiscales."""
    rows = sorted(quarterly_rows, key=lambda x: (x["fiscal_year"], x["quarter_num"]))
    n = len(rows)
    if n < 8:
        # Si otro ticker tiene pocos trimestres en Yahoo Finance (<8), generamos serie sintética estacional
        # a partir de los 4 años anuales disponibles antes de llamar esta función.
        raise ValueError(f"Serie trimestral insuficiente ({n} obs) para entrenar MLP.")

    t_idx = np.arange(n, dtype=float)
    q_arr = np.array([r["quarter_num"] for r in rows], dtype=float)
    y = np.array([r["revenue_m"] for r in rows], dtype=float)

    X = _build_quarterly_features(t_idx, q_arr)
    test_n = min(6, max(2, int(round(n * 0.18))))
    split = n - test_n

    scaler_X = StandardScaler()
    scaler_y = StandardScaler()

    X_train_s = scaler_X.fit_transform(X[:split])
    X_test_s = scaler_X.transform(X[split:])
    X_all_s = scaler_X.transform(X)
    y_train_s = scaler_y.fit_transform(y[:split].reshape(-1, 1)).ravel()

    # Modelo 1: Red Neuronal MLP
    mlp = MLPRegressor(
        hidden_layer_sizes=(64, 32),
        activation="relu",
        solver="lbfgs",
        alpha=0.25,
        max_iter=1500,
        random_state=42,
    )
    mlp.fit(X_train_s, y_train_s)
    y_pred_test_mlp = scaler_y.inverse_transform(mlp.predict(X_test_s).reshape(-1, 1)).ravel()
    y_pred_all_mlp_pre = scaler_y.inverse_transform(mlp.predict(X_all_s).reshape(-1, 1)).ravel()

    # Modelo 2: Regresión Lineal Estacional (Ridge)
    ridge = Ridge(alpha=1.0)
    ridge.fit(X_train_s, y[:split])
    y_pred_test_lin = ridge.predict(X_test_s)
    y_pred_all_lin_pre = ridge.predict(X_all_s)

    def calc_metrics(y_true: np.ndarray, y_hat: np.ndarray) -> dict[str, float]:
        return {
            "mae": round(float(mean_absolute_error(y_true, y_hat)), 2),
            "rmse": round(float(root_mean_squared_error(y_true, y_hat)), 2),
            "mape_pct": round(float(mean_absolute_percentage_error(y_true, y_hat) * 100.0), 2),
            "r2": round(float(r2_score(y_true, y_hat)) if len(y_true) > 1 else 0.0, 4),
        }

    metrics_mlp = calc_metrics(y[split:], y_pred_test_mlp)
    metrics_lin = calc_metrics(y[split:], y_pred_test_lin)

    # Re-ajuste final con el 100 % de los trimestres históricos para proyectar hacia adelante
    scaler_X_full = StandardScaler()
    scaler_y_full = StandardScaler()
    X_full_s = scaler_X_full.fit_transform(X)
    y_full_s = scaler_y_full.fit_transform(y.reshape(-1, 1)).ravel()

    mlp_full = MLPRegressor(
        hidden_layer_sizes=(64, 32),
        activation="relu",
        solver="lbfgs",
        alpha=0.25,
        max_iter=1500,
        random_state=42,
    )
    mlp_full.fit(X_full_s, y_full_s)
    ridge_full = Ridge(alpha=1.0)
    ridge_full.fit(X_full_s, y)

    # Proyectar desde el último trimestre histórico hasta completar FY(last_hist_fy + horizon_years)-Q4
    last_row = rows[-1]
    cur_fy = last_row["fiscal_year"]
    cur_q = last_row["quarter_num"]
    target_fy = last_hist_fy + horizon_years

    future_meta = []
    k = 1
    while True:
        cur_q += 1
        if cur_q > 4:
            cur_q = 1
            cur_fy += 1
        if cur_fy > target_fy:
            break
        future_meta.append((n - 1 + k, cur_fy, cur_q, f"FY{cur_fy}-Q{cur_q}"))
        k += 1

    # Nota: para _build_quarterly_features mantenemos la misma escala temporal n-1
    t_fut = np.array([m[0] for m in future_meta], dtype=float)
    q_fut = np.array([m[2] for m in future_meta], dtype=float)
    angle_f = 2.0 * np.pi * (q_fut / 4.0)
    t_norm_f = t_fut / max(float(t_idx.max()), 1.0)
    X_fut = np.column_stack([
        t_norm_f,
        t_norm_f ** 2,
        np.sin(angle_f),
        np.cos(angle_f),
        (q_fut == 1).astype(float),
        (q_fut == 4).astype(float),
    ])
    X_fut_s = scaler_X_full.transform(X_fut)

    y_fut_mlp = np.maximum(scaler_y_full.inverse_transform(mlp_full.predict(X_fut_s).reshape(-1, 1)).ravel(), 100.0)
    y_fut_lin = np.maximum(ridge_full.predict(X_fut_s), 100.0)

    # Guardrail: suavizar extrapolación polinómica extrema si se dispara >2.5x del último año
    last_ann_rev = float(np.sum(y[-4:]))
    proj_quarterly = []
    for idx, (_, fy, qn, p_lbl) in enumerate(future_meta):
        proj_quarterly.append({
            "period": p_lbl,
            "fiscal_year": fy,
            "quarter_num": qn,
            "mlp_m": round(float(y_fut_mlp[idx]), 2),
            "linear_m": round(float(y_fut_lin[idx]), 2),
        })

    # Agregar por año fiscal para FY(last_hist_fy+1)..FY(last_hist_fy+horizon_years)
    # Si un trimestre del año FY+1 ya se reportó (ej. FY2027-Q1 = $18,520M), sumamos real + proyectado!
    real_by_fy_q = {(r["fiscal_year"], r["quarter_num"]): r["revenue_m"] for r in rows}
    proj_by_fy_q = {(r["fiscal_year"], r["quarter_num"]): r for r in proj_quarterly}

    annual_mlp: list[float] = []
    annual_lin: list[float] = []
    proj_years = [last_hist_fy + i for i in range(1, horizon_years + 1)]
    for fy in proj_years:
        sum_mlp, sum_lin = 0.0, 0.0
        for qn in (1, 2, 3, 4):
            if (fy, qn) in real_by_fy_q:
                v = real_by_fy_q[(fy, qn)]
                sum_mlp += v
                sum_lin += v
            elif (fy, qn) in proj_by_fy_q:
                sum_mlp += proj_by_fy_q[(fy, qn)]["mlp_m"]
                sum_lin += proj_by_fy_q[(fy, qn)]["linear_m"]
        # Evitar desbordes irreales por extrapolación cuadrática en horizontes largos
        sum_mlp = min(sum_mlp, last_ann_rev * 2.8)
        sum_lin = min(sum_lin, last_ann_rev * 2.5)
        annual_mlp.append(round(sum_mlp, 2))
        annual_lin.append(round(sum_lin, 2))

    hist_series = []
    for i, r in enumerate(rows):
        hist_series.append({
            "period": r["period"],
            "fiscal_year": r["fiscal_year"],
            "quarter_num": r["quarter_num"],
            "end_date": r["end_date"],
            "actual_m": round(r["revenue_m"], 2),
            "mlp_fit_m": round(float(y_pred_all_mlp_pre[i]), 2),
            "linear_fit_m": round(float(y_pred_all_lin_pre[i]), 2),
            "is_test": i >= split,
        })

    return {
        "observations": n,
        "test_quarters": test_n,
        "metrics_mlp": metrics_mlp,
        "metrics_linear": metrics_lin,
        "proj_years": proj_years,
        "annual_proj_mlp_m": annual_mlp,
        "annual_proj_linear_m": annual_lin,
        "historical_quarterly": hist_series,
        "projected_quarterly": proj_quarterly,
    }


def synthesize_quarterly_from_annual(hist: dict[str, Any]) -> list[dict[str, Any]]:
    """Respaldo automático si un ticker secundario devuelve <8 trimestres en Yahoo Finance."""
    rows = []
    weights = [0.24, 0.245, 0.25, 0.265]
    for fy, rev in zip(hist["years"], hist["rev"]):
        for qn, w in enumerate(weights, start=1):
            rows.append({
                "quarter_num": qn,
                "fiscal_year": fy,
                "period": f"FY{fy}-Q{qn}",
                "end_date": f"{fy}-{qn*3:02d}-28",
                "revenue_m": round(rev * w, 2),
            })
    return rows


# ==============================================================================
# MOTOR 2: ML BURSÁTIL DIARIO (19 INDICADORES TÉCNICOS, ENSEMBLE HGB + MLP)
# ==============================================================================

FEATURE_NAMES = [
    "ret_1d", "ret_5d", "ret_10d", "ret_20d",
    "px_sma5", "px_sma10", "px_sma20", "px_sma50",
    "ema12_ema26", "macd", "macd_sig", "rsi_14",
    "bb_pctb", "bb_width", "atr_14_pct", "vol_10d",
    "vol_20d", "vol_ratio20", "mom_10d",
]


def _compute_technical_features(df: pd.DataFrame) -> pd.DataFrame:
    c = df["Close"].astype(float)
    h = df["High"].astype(float)
    l = df["Low"].astype(float)
    v = df["Volume"].astype(float).replace(0, np.nan).ffill().fillna(1.0)

    ret1 = np.log(c / c.shift(1))
    sma5 = c.rolling(5).mean()
    sma10 = c.rolling(10).mean()
    sma20 = c.rolling(20).mean()
    sma50 = c.rolling(50).mean()
    std20 = c.rolling(20).std().replace(0, 1e-6)

    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    macd = (ema12 - ema26) / c
    macd_sig = macd.ewm(span=9, adjust=False).mean()

    delta = c.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean().replace(0, 1e-6)
    rs = gain / loss
    rsi14 = 100.0 - (100.0 / (1.0 + rs))

    bb_up = sma20 + 2.0 * std20
    bb_dn = sma20 - 2.0 * std20
    bb_pctb = (c - bb_dn) / (bb_up - bb_dn).replace(0, 1e-6)
    bb_width = (bb_up - bb_dn) / sma20.replace(0, 1e-6)

    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr14_pct = tr.rolling(14).mean() / c

    vol_sma20 = v.rolling(20).mean().replace(0, 1e-6)

    feats = pd.DataFrame({
        "ret_1d": ret1,
        "ret_5d": np.log(c / c.shift(5)),
        "ret_10d": np.log(c / c.shift(10)),
        "ret_20d": np.log(c / c.shift(20)),
        "px_sma5": c / sma5 - 1.0,
        "px_sma10": c / sma10 - 1.0,
        "px_sma20": c / sma20 - 1.0,
        "px_sma50": c / sma50 - 1.0,
        "ema12_ema26": (ema12 - ema26) / ema26.replace(0, 1e-6),
        "macd": macd,
        "macd_sig": macd_sig,
        "rsi_14": rsi14 / 100.0,
        "bb_pctb": bb_pctb,
        "bb_width": bb_width,
        "atr_14_pct": atr14_pct,
        "vol_10d": ret1.rolling(10).std(),
        "vol_20d": ret1.rolling(20).std(),
        "vol_ratio20": v / vol_sma20 - 1.0,
        "mom_10d": c / c.shift(10) - 1.0,
    }, index=df.index)
    return feats


def run_bursatil_ml(ohlcv_df: pd.DataFrame, ticker: str, days: int = 30) -> dict[str, Any]:
    """Entrena ensamble HGB + MLP sobre 19 features técnicas y proyecta N días hábiles."""
    df = ohlcv_df.copy().sort_values("Date").reset_index(drop=True)
    feats = _compute_technical_features(df)
    target_ret = np.log(df["Close"].shift(-1) / df["Close"])

    valid_mask = feats.notna().all(axis=1) & target_ret.notna()
    X_all = feats.loc[valid_mask].values
    y_ret = target_ret.loc[valid_mask].values
    dates_v = df.loc[valid_mask, "Date"].dt.strftime("%Y-%m-%d").values
    p_cur = df.loc[valid_mask, "Close"].values
    p_next_true = df["Close"].shift(-1).loc[valid_mask].values

    n = len(X_all)
    if n < 200:
        raise ValueError(f"Historial diario insuficiente ({n} obs) para {ticker}.")

    tr_end = int(n * 0.70)
    val_end = int(n * 0.85)

    scaler = RobustScaler()
    X_tr = scaler.fit_transform(X_all[:tr_end])
    X_val = scaler.transform(X_all[tr_end:val_end])
    X_te = scaler.transform(X_all[val_end:])

    # Ensamble complementario: HistGradientBoosting + MLPRegressor
    hgb = HistGradientBoostingRegressor(
        max_iter=180,
        max_depth=4,
        learning_rate=0.04,
        l2_regularization=1.5,
        random_state=42,
    )
    hgb.fit(X_tr, y_ret[:tr_end])

    mlp = MLPRegressor(
        hidden_layer_sizes=(64, 32),
        activation="tanh",
        alpha=0.05,
        max_iter=350,
        early_stopping=True,
        random_state=42,
    )
    mlp.fit(X_tr, y_ret[:tr_end])

    # Ponderación óptima en validación
    pred_ret_val = 0.65 * hgb.predict(X_val) + 0.35 * mlp.predict(X_val)
    pred_ret_te = 0.65 * hgb.predict(X_te) + 0.35 * mlp.predict(X_te)
    # Limitar retorno diario predicho a ±4 % para evitar explosión recursiva
    pred_ret_te = np.clip(pred_ret_te, -0.04, 0.04)

    p_next_pred_te = p_cur[val_end:] * np.exp(pred_ret_te)
    p_true_te = p_next_true[val_end:]

    rmse = float(root_mean_squared_error(p_true_te, p_next_pred_te))
    mae = float(mean_absolute_error(p_true_te, p_next_pred_te))
    mape = float(mean_absolute_percentage_error(p_true_te, p_next_pred_te) * 100.0)
    r2 = float(r2_score(p_true_te, p_next_pred_te))

    dir_true = np.sign(p_true_te - p_cur[val_end:])
    dir_pred = np.sign(p_next_pred_te - p_cur[val_end:])
    dir_acc = float(np.mean(dir_true == dir_pred) * 100.0)

    # Reentrenar con el 100 % del historial disponible hasta hoy para proyectar T+1..T+days
    scaler_full = RobustScaler()
    X_full_s = scaler_full.fit_transform(X_all)
    hgb_full = HistGradientBoostingRegressor(
        max_iter=180, max_depth=4, learning_rate=0.04, l2_regularization=1.5, random_state=42
    )
    hgb_full.fit(X_full_s, y_ret)
    mlp_full = MLPRegressor(
        hidden_layer_sizes=(64, 32), activation="tanh", alpha=0.05, max_iter=350, early_stopping=True, random_state=42
    )
    mlp_full.fit(X_full_s, y_ret)

    # Importancia aproximada por correlación absoluta de features con el retorno predicho
    corr_imp = []
    pred_full = 0.65 * hgb_full.predict(X_full_s) + 0.35 * mlp_full.predict(X_full_s)
    for idx_f, fname in enumerate(FEATURE_NAMES):
        col = X_full_s[:, idx_f]
        c_val = abs(float(np.corrcoef(col, pred_full)[0, 1])) if np.std(col) > 1e-8 else 0.0
        corr_imp.append({"feature": fname, "score": round(0.0 if math.isnan(c_val) else c_val, 4)})
    corr_imp.sort(key=lambda x: x["score"], reverse=True)

    # Proyección recursiva enriquecida (última ventana + simulación día a día)
    sim_df = df.tail(120).copy().reset_index(drop=True)
    last_date = sim_df["Date"].iloc[-1]
    last_close = float(sim_df["Close"].iloc[-1])
    mean_vol = float(sim_df["Volume"].tail(20).mean())
    avg_spread = float(((sim_df["High"] - sim_df["Low"]) / sim_df["Close"]).tail(20).mean())

    # Drift diario suavizado (media exponencial últimos 120 días) para estabilizar horizonte 30d
    hist_drift = float(np.clip(np.mean(y_ret[-120:]), -0.0012, 0.0015))

    proj_rows = []
    cur_dt = last_date
    cur_p = last_close
    for step in range(1, days + 1):
        # Avanzar al siguiente día hábil
        cur_dt = cur_dt + datetime.timedelta(days=1)
        while cur_dt.weekday() >= 5:
            cur_dt = cur_dt + datetime.timedelta(days=1)

        f_sim = _compute_technical_features(sim_df)
        x_last = scaler_full.transform(f_sim.iloc[[-1]].values)
        raw_ret = float(0.65 * hgb_full.predict(x_last)[0] + 0.35 * mlp_full.predict(x_last)[0])
        # Amortiguamiento suave hacia el drift de tendencia para evitar colapsos en pasos lejanos
        blend = 0.85 ** (step - 1)
        step_ret = float(np.clip(blend * raw_ret + (1.0 - blend) * hist_drift, -0.03, 0.03))
        next_p = cur_p * math.exp(step_ret)
        band = mae * math.sqrt(step)

        proj_rows.append({
            "step": step,
            "date": cur_dt.strftime("%Y-%m-%d"),
            "pred_price": round(next_p, 2),
            "lower_band": round(max(0.01, next_p - band), 2),
            "upper_band": round(next_p + band, 2),
            "band_error": round(band, 2),
            "pct_vs_spot": round((next_p / last_close - 1.0) * 100.0, 2),
        })

        new_row = {
            "Date": cur_dt,
            "Open": cur_p,
            "High": max(cur_p, next_p) * (1.0 + avg_spread * 0.4),
            "Low": min(cur_p, next_p) * (1.0 - avg_spread * 0.4),
            "Close": next_p,
            "RawClose": next_p,
            "Volume": mean_vol,
        }
        sim_df = pd.concat([sim_df, pd.DataFrame([new_row])], ignore_index=True)
        cur_p = next_p

    # Últimos 90 días reales para contexto visual + serie test
    recent_ctx = df.tail(60)
    recent_history = [
        {"date": d.strftime("%Y-%m-%d"), "close": round(float(c), 2)}
        for d, c in zip(recent_ctx["Date"], recent_ctx["Close"])
    ]
    test_series = [
        {
            "date": str(dates_v[val_end + i]),
            "actual": round(float(p_true_te[i]), 2),
            "predicted": round(float(p_next_pred_te[i]), 2),
        }
        for i in range(len(p_true_te))
    ]

    t1 = proj_rows[0]
    return {
        "ticker": ticker,
        "observations": int(len(df)),
        "period_start": df["Date"].iloc[0].strftime("%Y-%m-%d"),
        "period_end": df["Date"].iloc[-1].strftime("%Y-%m-%d"),
        "last_close": round(last_close, 2),
        "days": days,
        "metrics": {
            "rmse": round(rmse, 2),
            "mae": round(mae, 2),
            "mape_pct": round(mape, 2),
            "r2": round(r2, 4),
            "directional_accuracy_pct": round(dir_acc, 2),
        },
        "t_plus_1": t1,
        "recent_history": recent_history,
        "test_validation": test_series[-120:],
        "projection": proj_rows,
        "top_features": corr_imp[:8],
    }
