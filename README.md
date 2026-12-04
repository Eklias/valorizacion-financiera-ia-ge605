# Suite de Valorización Financiera & IA — Semiconductores, Redes e Infraestructura IA

Plataforma web de análisis bursátil y valorización automatizada de empresas cotizadas, desarrollada en **Python (FastAPI + Scikit-Learn + Plotly.js)** para el curso **GE605 — Sistema y Gestión Financiera** de la **Facultad de Ingeniería Industrial y de Sistemas — Universidad Nacional de Ingeniería (FIIS-UNI)**.

La aplicación combina extracción financiera en tiempo real desde **Yahoo Finance**, los **6 métodos clásicos de valorización** (metodología *Pablo Fernández / GE605*), modelos de **Machine Learning** para proyección fundamental y bursátil, y un modo híbrido compatible con hojas de cálculo en Excel.

---

## Capacidades principales

- **Conexión directa a Yahoo Finance:** obtiene precios spot, estados financieros anuales y trimestrales, tasa libre de riesgo (`^TNX`), Beta, deuda/caja MRQ, consenso de analistas y múltiplos de pares comparables en vivo (con caché local de 30 minutos y respaldo offline para `CSCO`).
- **Panel de 9 empresas clave + buscador libre:** acceso directo a 9 compañías líderes en redes, semiconductores e infraestructura IA, más búsqueda abierta para cualquier ticker disponible en Yahoo Finance.
- **Comparador IA vs. Método Manual vs. Mercado:** enfrenta en paralelo la proyección fundamental del modelo manual GE605 contra una **Red Neuronal MLP**, una **Regresión Ridge Estacional**, el precio spot y el consenso de Wall Street, emitiendo un veredicto automático (*Comprar / Mantener / Toma de Ganancias*).
- **Simulador interactivo DCF & WACC:** ajuste en vivo de costo de capital ($K_o$), tasa impositiva ($t$) y crecimiento perpetuo ($g$), con matriz de sensibilidad $5 \times 4$ y Estados Financieros proyectados a 5 años (**Estado de Resultados**, **Flujo de Caja Libre** y **Balance General cuadrado** con diferencia `$0.00`).
- **Predictor Bursátil IA:** ensamble `65% HistGradientBoosting + 35% MLP` entrenado sobre 8 años de precios diarios OHLCV y 19 indicadores técnicos para proyectar trayectorias de 15, 30 o 45 días hábiles con bandas de incertidumbre ($\pm\text{MAE}\sqrt{t}$).
- **Modo Híbrido Excel & Exportación:** permite cargar archivos `.xlsx` personalizados para recalcular toda la valorización y reentrenar el modelo, así como exportar libros `.xlsx` auditables con fórmulas reales y archivos `.csv`.

---

## Empresas incluidas y búsqueda abierta

| Ticker | Empresa | Segmento |
|---|---|---|
| `CSCO` | Cisco Systems | Infraestructura de red (caso base) |
| `NVDA` | NVIDIA | GPUs y sistemas IA |
| `AVGO` | Broadcom | Chips y redes IA |
| `AMD` | AMD | CPUs y GPUs IA |
| `ASML` | ASML Holding | Litografía EUV |
| `AMAT` | Applied Materials | Equipos semiconductores |
| `LRCX` | Lam Research | Equipos semiconductores |
| `INTC` | Intel | Chips y fundición |
| `KLAC` | KLA Corporation | Control de procesos semiconductores |

> La barra de búsqueda superior permite consultar **cualquier otro ticker** listado en Yahoo Finance (incluye resolución automática `KLA` → `KLAC`).

---

## Instalación y ejecución rápida

### Requisitos
- **Sistema operativo:** Windows 10/11 (o Linux/macOS por consola).
- **Python:** versión **3.10 o superior** (en Windows, marcar *"Add Python to PATH"* durante la instalación).

### Windows (1 clic)
1. Descargar o clonar el repositorio (`<> Code → Download ZIP` y descomprimir).
2. Entrar a la carpeta `app/` y ejecutar **`start.bat`** con doble clic.
3. En la primera ejecución, el script crea automáticamente el entorno virtual `.venv`, instala las dependencias de `requirements.txt` y abre el navegador en **`http://127.0.0.1:8000`**.

### Consola manual (Windows / Linux / macOS)

```bash
cd app
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
python run_server.py
```

---

## Módulos de la aplicación

| Pestaña | Funcionalidad |
|---|---|
| **1. Comparador & Veredicto** | KPIs en vivo (Spot, Manual GE605, Red Neuronal MLP, IA Bursátil 30d y Veredicto), gráfico *Football Field* de los 6 métodos, velocímetro de zonas de decisión y tabla comparativa unificada. |
| **2. Valorización & Simulador DCF** | Sliders interactivos ($K_o$, $t$, $g$), puente *Enterprise Value → Equity Value*, matriz de sensibilidad $5 \times 4$, proyección de ingresos a 5 años (anual y trimestral), desglose de los 6 métodos, tabla de pares y EE. FF. proyectados exportables a `.csv`. |
| **3. Predicción Bursátil IA** | Proyección a 15, 30 o 45 días hábiles, métricas *out-of-sample* (`RMSE`, `MAE`, `MAPE`, $R^2$, precisión direccional), gráfico con banda de error, validación histórica, Top 8 indicadores técnicos y tabla diaria en `.csv`. |
| **4. Modo Manual Excel & Auditoría** | Carga de archivos `.xlsx` propios (hojas `Datos_Trimestrales` y/o `Estados Financieros Base`), descarga de plantilla de ejemplo, retorno a modo automático y tabla de auditoría de parámetros CAPM y ML. |

---

## Metodología financiera y modelos de IA

### 1. Valorización Financiera (`backend/valuation_engine.py`)
- **WACC automático vía CAPM:**

$$K_e = R_f + \beta \cdot \text{ERP}, \qquad \text{WACC} = w_E K_e + w_D K_d(1 - t)$$

- **Los 6 métodos implementados y ponderación del Valor Justo:**
  1. **Valor Contable (MRQ)** *(0% — referencia estática en libros)*.
  2. **Valor Contable Ajustado** *(0% — incorpora ingresos diferidos netos y capitalización de I+D de 3 años)*.
  3. **Beneficios — PER Sectorial** *(15% — mediana PER de pares × BPA proyectado Año 1)*.
  4. **Dividendos — DDM Gordon Growth** *(0% — diagnóstico por dividendo; incluye referencia con recompras)*.
  5. **Múltiplos Comparables** *(25% **EV/EBITDA** sectorial + 10% **P/S** de pares core)*.
  6. **Flujo de Caja Descontado (DCF)** *(50% — método principal descontando FCF a 5 años + Valor Terminal al WACC)*.

### 2. Motor 1 — ML Fundamental (`backend/ml_models.py`)
- Entrena sobre series trimestrales de ventas (41 trimestres históricos SEC + Yahoo Finance para `CSCO`, desde `FY2017-Q1` hasta `FY2027-Q1`, y soporte automático para cualquier ticker).
- **Features (6):** tendencia lineal normalizada ($t_{\text{norm}}$), tendencia cuadrática ($t_{\text{norm}}^2$), estacionalidad armónica ($\sin(2\pi q/4)$, $\cos(2\pi q/4)$) y variables *dummy* (`Q1`, `Q4`), escaladas con `StandardScaler`.
- **Validación cronológica:** reserva los últimos 6 trimestres reales para evaluación *out-of-sample* sin fuga de datos y reentrena con el 100% para proyectar 5 años fiscales (`FY2027E–FY2031E`).
- **Modelos:** compara **Regresión Ridge Estacional** (`Ridge(alpha=1.0)`) frente a **Red Neuronal MLP** (`MLPRegressor(hidden_layer_sizes=(64, 32), activation="relu", solver="lbfgs")`).

### 3. Motor 2 — ML Bursátil Diario (`backend/ml_models.py`)
- Predice el retorno logarítmico del día siguiente $r_{t+1} = \ln(P_{t+1}/P_t)$ sobre 8 años de datos diarios OHLCV.
- **19 indicadores técnicos** (`RobustScaler`): retornos 1d/5d/10d/20d, distancias a `SMA5/10/20/50`, `EMA12/EMA26`, `MACD` y señal, `RSI(14)`, Bollinger (`%B` y ancho), `ATR(14)%`, volatilidades 10d/20d, ratio de volumen y momentum.
- **Partición estricta:** 70% entrenamiento / 15% validación / 15% prueba.
- **Ensamble:** `65% HistGradientBoostingRegressor` + `35% MLPRegressor`, con proyección recursiva amortiguada y banda de error $\pm\text{MAE}\sqrt{t}$.

---

## Arquitectura del proyecto

```text
├── README.md
├── cisco_model_verified.json                 # Respaldo financiero offline para CSCO
├── cisco_prices_5y.json                      # Respaldo de precios históricos para CSCO
└── app/
    ├── start.bat                             # Instalador y lanzador automático (Windows)
    ├── run_server.py                         # Servidor Uvicorn / FastAPI (puerto 8000)
    ├── requirements.txt                      # Dependencias Python
    ├── backend/
    │   ├── main.py                           # API REST FastAPI
    │   ├── yahoo_client.py                   # Cliente directo Yahoo Finance + caché + fallback
    │   ├── ml_models.py                      # Motores ML Fundamental y Bursátil
    │   └── valuation_engine.py               # 6 métodos GE605, CAPM WACC, EEFF y exportador .xlsx
    ├── frontend/
    │   ├── index.html                        # Interfaz web (4 pestañas)
    │   ├── styles.css                        # Hoja de estilos oscura
    │   └── app.js                            # Lógica SPA y visualizaciones Plotly.js
    └── data/
        ├── csco_quarterly_seed.json          # Serie trimestral histórica de CSCO
        └── ejemplo_manual_csco.xlsx          # Plantilla Excel para modo manual
```

### Endpoints REST principales
- `GET /api/health` — Verificación de estado del servicio.
- `GET /api/valuation/full?ticker=CSCO&refresh=false` — Valorización completa + ML fundamental.
- `POST /api/valuation/simulate` — Simulación en vivo de WACC, impuestos, `g` y modelo de ingresos.
- `POST /api/valuation/upload-excel` — Carga de Excel manual y reentrenamiento del modelo.
- `POST /api/valuation/reset-auto` — Restaura la fuente automática desde Yahoo Finance.
- `GET /api/valuation/export-excel` — Descarga de libro `.xlsx` auditable con fórmulas.
- `GET /api/valuation/template-excel` — Descarga de plantilla `.xlsx` prellenada.
- `GET /api/bursatil/predict?ticker=CSCO&days=30` — Predicción bursátil diaria y métricas.
- `POST /api/retrain` — Reentrenamiento completo con datos frescos de mercado.

---

## Créditos y referencias

- **Curso:** GE605 — Sistema y Gestión Financiera · Facultad de Ingeniería Industrial y de Sistemas (FIIS-UNI).
- **Metodología financiera:** J. C. Valle Santos (GE605 FIIS-UNI), P. Fernández (*IESE Business School*), A. Damodaran (*NYU Stern*), Ross, Westerfield & Jaffe.
- **Fuente de datos:** Yahoo Finance API & U.S. SEC Form 10-K.
