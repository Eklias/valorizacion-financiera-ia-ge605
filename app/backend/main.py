"""Servidor REST FastAPI — CSCO Financial & AI Valuation Suite (GE605 FIIS-UNI)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.ml_models import (
    load_merged_quarterly_series,
    parse_uploaded_excel,
    run_bursatil_ml,
    run_fundamental_ml,
    synthesize_quarterly_from_annual,
)
from backend.valuation_engine import (
    compute_full_valuation,
    export_excel_bytes,
    generate_template_excel_bytes,
)
from backend.yahoo_client import fetch_company_bundle, fetch_daily_ohlcv

APP_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = APP_DIR / "frontend"

app = FastAPI(
    title="CSCO Financial & AI Valuation Suite",
    description="Valorización automática Yahoo Finance + Modo Manual Excel + ML Fundamental y Bursátil (GE605 UNI)",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Estado en memoria por sesión para modo manual Excel y caché rápido de cálculos
_STATE: dict[str, Any] = {
    "manual_excel": None,   # {"filename": str, "quarterly_rows": list, "custom_financials": dict|None}
    "bundles": {},          # ticker -> bundle
    "ml_fund": {},          # cache_key -> ml_fund
    "bursatil": {},         # (ticker, days) -> res
}


class SimulateRequest(BaseModel):
    ticker: str = "CSCO"
    k_o: float = Field(..., gt=0.02, lt=0.35)
    tax_rate: float = Field(..., ge=0.0, le=0.50)
    g: float = Field(..., ge=0.0, lt=0.15)
    model_source: Literal["manual_ge605", "ml_mlp", "ml_linear"] = "manual_ge605"


class RetrainRequest(BaseModel):
    ticker: str = "CSCO"
    days: int = Field(default=30, ge=5, le=60)


def _get_bundle_and_ml(ticker: str, refresh: bool = False) -> tuple[dict[str, Any], dict[str, Any], str, dict[str, Any] | None, str | None]:
    clean = ticker.upper().strip() or "CSCO"
    if refresh or clean not in _STATE["bundles"]:
        _STATE["bundles"][clean] = fetch_company_bundle(clean, force_refresh=refresh)
    bundle = _STATE["bundles"][clean]

    manual = _STATE["manual_excel"]
    use_manual = manual is not None and clean == "CSCO"
    if use_manual:
        q_rows = manual["quarterly_rows"]
        custom_fin = manual.get("custom_financials")
        input_mode = "MANUAL_EXCEL"
        up_name = manual["filename"]
        last_fy = custom_fin["years"][-1] if custom_fin and custom_fin.get("years") else bundle["hist"]["years"][-1]
        ml_key = f"{clean}:MANUAL:{up_name}:{len(q_rows)}"
    else:
        q_rows = load_merged_quarterly_series(clean, bundle.get("quarterly_yahoo", []))
        if len(q_rows) < 8:
            q_rows = synthesize_quarterly_from_annual(bundle["hist"])
        custom_fin = None
        input_mode = "AUTO_YAHOO"
        up_name = None
        last_fy = bundle["hist"]["years"][-1]
        ml_key = f"{clean}:AUTO:{len(q_rows)}:{bundle['fetched_at']}"

    if refresh or ml_key not in _STATE["ml_fund"]:
        _STATE["ml_fund"][ml_key] = run_fundamental_ml(q_rows, last_hist_fy=last_fy, horizon_years=5)

    return bundle, _STATE["ml_fund"][ml_key], input_mode, custom_fin, up_name


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "CSCO Financial & AI Valuation Suite v2"}


@app.get("/api/valuation/full")
def valuation_full(
    ticker: str = Query(default="CSCO"),
    k_o: float | None = Query(default=None, gt=0.02, lt=0.35),
    tax_rate: float | None = Query(default=None, ge=0.0, le=0.50),
    g: float = Query(default=0.035, ge=0.0, lt=0.15),
    model_source: Literal["manual_ge605", "ml_mlp", "ml_linear"] = Query(default="manual_ge605"),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    try:
        bundle, ml_fund, input_mode, custom_fin, up_name = _get_bundle_and_ml(ticker, refresh=refresh)
        return compute_full_valuation(
            bundle=bundle,
            ml_fund=ml_fund,
            k_o=k_o,
            tax_rate=tax_rate,
            g=g,
            model_source=model_source,
            custom_financials=custom_fin,
            input_mode=input_mode,
            uploaded_filename=up_name,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/valuation/simulate")
def valuation_simulate(payload: SimulateRequest) -> dict[str, Any]:
    if payload.k_o <= payload.g:
        raise HTTPException(status_code=400, detail="El WACC (Ko) debe ser estrictamente mayor que g.")
    try:
        bundle, ml_fund, input_mode, custom_fin, up_name = _get_bundle_and_ml(payload.ticker, refresh=False)
        return compute_full_valuation(
            bundle=bundle,
            ml_fund=ml_fund,
            k_o=payload.k_o,
            tax_rate=payload.tax_rate,
            g=payload.g,
            model_source=payload.model_source,
            custom_financials=custom_fin,
            input_mode=input_mode,
            uploaded_filename=up_name,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/valuation/upload-excel")
async def valuation_upload_excel(
    file: UploadFile = File(...),
    ticker: str = Query(default="CSCO"),
    k_o: float | None = Query(default=None),
    tax_rate: float | None = Query(default=None),
    g: float = Query(default=0.035),
    model_source: Literal["manual_ge605", "ml_mlp", "ml_linear"] = Query(default="ml_mlp"),
) -> dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Solo se admiten archivos Excel (.xlsx / .xls).")
    try:
        content = await file.read()
        parsed = parse_uploaded_excel(content)
        _STATE["manual_excel"] = {
            "filename": file.filename,
            "quarterly_rows": parsed["quarterly_rows"],
            "custom_financials": parsed.get("custom_financials"),
            "sheets_found": parsed["sheets_found"],
        }
        bundle, ml_fund, input_mode, custom_fin, up_name = _get_bundle_and_ml(ticker, refresh=False)
        return compute_full_valuation(
            bundle=bundle,
            ml_fund=ml_fund,
            k_o=k_o,
            tax_rate=tax_rate,
            g=g,
            model_source=model_source,
            custom_financials=custom_fin,
            input_mode=input_mode,
            uploaded_filename=up_name,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Error procesando Excel manual: {exc}") from exc


@app.post("/api/valuation/reset-auto")
def valuation_reset_auto(ticker: str = Query(default="CSCO")) -> dict[str, Any]:
    _STATE["manual_excel"] = None
    bundle, ml_fund, input_mode, custom_fin, up_name = _get_bundle_and_ml(ticker, refresh=False)
    return compute_full_valuation(
        bundle=bundle,
        ml_fund=ml_fund,
        model_source="manual_ge605",
        custom_financials=custom_fin,
        input_mode=input_mode,
        uploaded_filename=up_name,
    )


@app.get("/api/valuation/export-excel")
def valuation_export_excel(
    ticker: str = Query(default="CSCO"),
    k_o: float | None = Query(default=None),
    tax_rate: float | None = Query(default=None),
    g: float = Query(default=0.035),
    model_source: Literal["manual_ge605", "ml_mlp", "ml_linear"] = Query(default="manual_ge605"),
) -> Response:
    bundle, ml_fund, input_mode, custom_fin, up_name = _get_bundle_and_ml(ticker, refresh=False)
    res = compute_full_valuation(
        bundle=bundle,
        ml_fund=ml_fund,
        k_o=k_o,
        tax_rate=tax_rate,
        g=g,
        model_source=model_source,
        custom_financials=custom_fin,
        input_mode=input_mode,
        uploaded_filename=up_name,
    )
    xlsx = export_excel_bytes(res)
    fname = f"Valorizacion_{res['ticker']}_GE605_IA.xlsx"
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.get("/api/valuation/template-excel")
def valuation_template_excel(ticker: str = Query(default="CSCO")) -> Response:
    bundle, ml_fund, _, _, _ = _get_bundle_and_ml(ticker, refresh=False)
    q_hist = [
        {
            "quarter_num": r["quarter_num"],
            "fiscal_year": r["fiscal_year"],
            "period": r["period"],
            "end_date": r["end_date"],
            "revenue_m": r["actual_m"],
        }
        for r in ml_fund["historical_quarterly"]
    ]
    xlsx = generate_template_excel_bytes(bundle, q_hist)
    fname = f"Plantilla_Manual_{bundle['ticker']}_GE605.xlsx"
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.get("/api/bursatil/predict")
def bursatil_predict(
    ticker: str = Query(default="CSCO"),
    days: int = Query(default=30, ge=5, le=60),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    clean = ticker.upper().strip() or "CSCO"
    key = (clean, days)
    if not refresh and key in _STATE["bursatil"]:
        return _STATE["bursatil"][key]
    try:
        df, src = fetch_daily_ohlcv(clean, years=8, force_refresh=refresh)
        res = run_bursatil_ml(df, ticker=clean, days=days)
        res["data_source"] = src
        _STATE["bursatil"][key] = res
        return res
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/retrain")
def retrain_all(payload: RetrainRequest) -> dict[str, Any]:
    clean = payload.ticker.upper().strip() or "CSCO"
    bundle, ml_fund, input_mode, custom_fin, up_name = _get_bundle_and_ml(clean, refresh=True)
    val_res = compute_full_valuation(
        bundle=bundle,
        ml_fund=ml_fund,
        custom_financials=custom_fin,
        input_mode=input_mode,
        uploaded_filename=up_name,
    )
    df, src = fetch_daily_ohlcv(clean, years=8, force_refresh=True)
    burs_res = run_bursatil_ml(df, ticker=clean, days=payload.days)
    burs_res["data_source"] = src
    _STATE["bursatil"][(clean, payload.days)] = burs_res
    return {"status": "ok", "valuation": val_res, "bursatil": burs_res}


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend no encontrado.")
    return FileResponse(index_path)
