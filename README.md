# Suite de Valorización Financiera & IA — CSCO & Semiconductores/IA (GE605 FIIS-UNI)

> **¿Qué hace esta app en 30 segundos?**
> 1. **Se conecta en vivo a Yahoo Finance** (sin pagos ni API keys) para analizar al instante las **9 empresas clave de IA/Redes/Semiconductores** —`CSCO`, `NVDA`, `AVGO`, `AMD`, `ASML`, `AMAT`, `LRCX`, `INTC`, `KLAC`— o **cualquier otra empresa** desde el buscador lateral.
> 2. **Valoriza la acción con los 6 métodos del curso GE605** (Contable, Contable Ajustado, PER, Dividendos DDM, Múltiplos EV/EBITDA & P/S, y DCF) y te da un **veredicto automático** (*Comprar / Mantener / Toma de Ganancias*).
> 3. **Compara Manual vs. Inteligencia Artificial:** enfrenta el modelo manual del curso contra una **Red Neuronal MLP** (41 trimestres de ventas) y un **Predictor Bursátil IA (`HistGradientBoosting + MLP`)** a 15, 30 o 45 días.
> 4. **Simula y exporta:** mueve sliders de **WACC, impuestos y `g`**, revisa Estados Financieros proyectados **cuadrados a `$0.00`**, sube un **Excel manual** si deseas o descarga todo en **`.xlsx` con fórmulas reales**.

### Empresas incluidas por defecto (y buscador libre al costado)

| Ticker | Empresa | Sector / Enfoque IA |
|---|---|---|
| `CSCO` | Cisco Systems | Infraestructura de red (caso base monografía) |
| `NVDA` | NVIDIA | GPUs y sistemas IA |
| `AVGO` | Broadcom | Chips y redes IA |
| `AMD` | AMD | CPUs y GPUs IA |
| `ASML` | ASML Holding | Litografía EUV |
| `AMAT` | Applied Materials | Equipos semiconductores |
| `LRCX` | Lam Research | Equipos semiconductores |
| `INTC` | Intel | Chips y fundición |
| `KLAC` | KLA Corporation | Control de procesos semiconductores |

*(Además, la caja **Buscar** al costado izquierdo permite consultar cualquier otro ticker de Yahoo Finance, e incluso acepta `KLA` como alias automático de `KLAC`).*

---

## Guía rápida de inicio (en 2 clics)

1. **Descomprime** todo el `.zip` (requiere **Python 3.10+** en Windows con *"Add Python to PATH"*).
2. Entra a `app/` y haz doble clic en **`start.bat`** (la primera vez instala librerías sola y abre `http://127.0.0.1:8000`).
3. *(Opcional)* Si quieres mostrarla en otra PC o proyector sin copiar archivos, haz doble clic en **`compartir_link.bat`** para obtener un link público `https://...`.

---

## 1. ¿Qué datos usa y qué años/fechas compara?

La aplicación trabaja de forma **100% automática** conectándose directamente a la API oficial de Yahoo Finance (`query1` / `query2` con sesión cookie/crumb), manteniendo una **caché local en disco de 30 minutos** y un **respaldo offline automático** (`cisco_model_verified.json` y `cisco_prices_5y.json`) por si no hay conexión a Internet.

Para **Cisco (`CSCO`)**, según los datos verificados al **`2026-11-30`**:

| Bloque de datos | Rango / Cobertura | Detalle y uso en la app |
|---|---|---|
| **Estados Financieros Anuales (Histórico)** | **FY2023, FY2024, FY2025 y FY2026** (4 ejercicios fiscales; cierres al `31/07/2023` – `31/07/2026`) | Base contable e ingresos/costos históricos para calcular ratios operativos, márgenes, DSO/DIO/DPO, I+D y Deuda/Caja. *(El año fiscal de Cisco cierra en julio).* |
| **Serie Trimestral de Ingresos (ML Fundamental)** | **41 trimestres**: desde **FY2017-Q1 (`2016-10-29`)** hasta **FY2027-Q1 (`2026-10-31`, `$18,517M`)** | Combina la semilla histórica oficial SEC con las cifras frescas de Yahoo Finance. Para proyectar **FY2027E**, suma el trimestre real ya reportado (`FY2027-Q1`) + los 3 trimestres restantes predichos (`Q2–Q4`). |
| **Horizonte de Proyección Fundamental** | **5 años fiscales: `FY2027E` – `FY2031E`** | Compara 3 escenarios de crecimiento de ingresos: **Manual/Consenso GE605**, **Red Neuronal MLP** y **Regresión Ridge Estacional**. |
| **Serie Diaria Bursátil OHLCV (ML Bursátil)** | **8 años / 2,009 días hábiles** (`2018-11-30` → `2026-11-30`) | Entrena el ensamble técnico diario (`HistGradientBoosting + MLP`) y proyecta **15, 30 o 45 días hábiles** (`T+1` hasta `T+N`). |
| **Mercado, Tasa Libre de Riesgo y Pares (Live)** | Tiempo real (`Yahoo Live` / caché 30 min) | Bono US 10Y (`^TNX`), Beta, deuda/caja MRQ, consenso de analistas y múltiplos de 9 pares comparables (`ANET`, `HPE`, `IBM`, `ORCL`, `AVGO`, `NVDA`, `MSFT`, `FFIV`, `MSI`). |

> **Nota sobre otros tickers:** si cargas otro ticker (por ejemplo `NVDA`, `MSFT` o `AAPL`), Yahoo Finance descarga automáticamente sus últimos 4 años fiscales, múltiplos de pares tecnológicos, tasa libre de riesgo, series diarias de 8 años y trimestres disponibles (si devolviera menos de 8 trimestres, el motor sintetiza estacionalmente desde sus anuales para que el MLP siempre pueda entrenar).

---

## 2. Cómo instalar y ejecutar desde 0

### Requisitos previos
- **Sistema operativo:** Windows 10/11 (también compatible con Linux/macOS por consola).
- **Python 3.10 o superior:** durante la instalación en Windows asegúrate de marcar **"Add Python to PATH"**.

### Opción A — Ejecución con 1 clic en Windows (recomendada)
1. **Descomprime todo** el archivo `.zip` en una carpeta (no lo ejecutes desde dentro del ZIP sin extraer).
2. Entra a la carpeta `app/` y haz doble clic en **`start.bat`**.
3. La **primera vez**, el script detectará Python 3, creará el entorno virtual `.venv` e instalará las librerías de `requirements.txt` automáticamente.
4. En cuanto inicie el servidor, abrirá tu navegador en **`http://127.0.0.1:8000`**.

### Opción B — Ejecución manual por consola (Windows / Linux / macOS)

```bash
cd app

# 1. Crear y activar entorno virtual (solo la primera vez)
python -m venv .venv
# En Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# En Windows CMD:
# .\.venv\Scripts\activate.bat
# En Linux/macOS:
# source .venv/bin/activate

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Levantar la aplicación web (abre http://127.0.0.1:8000)
python run_server.py
```

Para ejecutar las pruebas automatizadas End-to-End (con el servidor corriendo o en verificación directa):

```bash
python test_e2e.py
```

---

## 3. Mapa completo de la aplicación (qué hace cada sección)

### Barra superior (controles globales)
- **Selector de Ticker + botón `Cargar`:** escribe cualquier símbolo bursátil o usa los accesos rápidos (**`CSCO`**, **`NVDA`**, **`MSFT`**, **`AAPL`**, **`ANET`**).
- **`↻ Yahoo Live`:** fuerza descarga fresca desde Yahoo Finance ignorando la caché de 30 minutos.
- **`📤 Subir Excel`:** carga un libro `.xlsx` manual para evaluar y reentrenar la IA con tus propios datos contables o trimestrales.
- **`⬇ Exportar .xlsx`:** descarga un libro Excel auditable con **fórmulas reales** que refleja los parámetros activos de WACC, tasa impositiva, crecimiento perpetuo `g` y modelo de ingresos seleccionado.
- **`🧠 Reentrenar IA`:** fuerza reentrenamiento completo de los modelos fundamental y bursátil sobre datos frescos.

### Pestaña 1 — Comparador & Veredicto
- **5 tarjetas KPI:** Precio Spot de Mercado, Valor Justo Manual GE605 (y su DCF), Valor Justo Sistema IA MLP (y su DCF), Pronóstico Bursátil IA a 30 días (y `T+1`) y Veredicto automático (**Comprar / Mantener / Toma de Ganancias**).
- **Football Field:** gráfica horizontal con los 6 métodos GE605 + el Valor Justo Ponderado comparados contra la línea vertical del precio spot de mercado.
- **Velocímetro de Zonas de Decisión:** ubica el precio actual en zona verde (compra), ámbar (mantener) o roja (toma de ganancias) respecto al valor justo y al consenso de Wall Street.
- **Tabla Comparativa Estrella:** enfrenta lado a lado *Mercado Live*, *Método Manual (Excel GE605)*, *Sistema IA (Red Neuronal MLP)*, *Baseline IA (Regresión Ridge)* y *Consenso Wall Street* mostrando Ventas Año 1, Ventas Año 5, DCF Base, Valor Justo Ponderado y Brecha % vs. Mercado.

### Pestaña 2 — Valorización & Simulador DCF
- **Simulador Interactivo DCF & WACC:** cambia el modelo base de ingresos (`Manual GE605`, `MLP`, `Ridge`) y ajusta en tiempo real los sliders de **WACC (`Ko`)**, **Tasa Impositiva (`t`)** y **Crecimiento Perpetuo (`g`)**, actualizando al instante el puente `VP Flujos 5a + VP Valor Terminal = Enterprise Value − Deuda Neta = Equity Value → Precio DCF`.
- **Matriz de Sensibilidad DCF (5×4):** muestra el precio por acción variando WACC ($\pm 1.0\%$ en pasos de $0.5\%$) frente a $g$ alrededor del escenario activo.
- **Gráfica de Ingresos Anuales (Histórico vs. 5 años):** compara `Manual GE605` vs. `IA MLP` vs. `IA Ridge`.
- **Gráfica Trimestral (Real vs. Red Neuronal MLP):** muestra el ajuste histórico y la proyección trimestral futura en millones USD.
- **Desglose de los 6 Métodos GE605 + Síntesis Ponderada** y **Tabla de Múltiplos Comparables de Pares** (`P/E`, `Fwd P/E`, `EV/EBITDA`, `P/S`, `Beta`, `Div Yield`).
- **Estados Financieros Proyectados (5 años):** 3 subpestañas (*Estado de Resultados*, *Flujo de Caja Libre (FCF)* y *Balance General cuadrado al centavo*) + descarga directa en **`⬇ CSV`**.

### Pestaña 3 — Predicción Bursátil IA
- Selector de ticker (`CSCO`, `NVDA`, `MSFT`, `AAPL`, `ANET`, `QQQ`), selector de horizonte (**15, 30 o 45 días hábiles**) y descarga **`⬇ CSV Proyección`**.
- **6 métricas *out-of-sample*:** Pronóstico `T+1`, Banda `T+1 (±MAE)`, `RMSE`, `MAE/MAPE`, `R²` y `Precisión Direccional`.
- **3 gráficas:** (1) últimos 60 días reales + proyección con banda $\pm\text{MAE}\sqrt{t}$, (2) validación *out-of-sample* Real vs. IA y (3) Top 8 indicadores técnicos más influyentes.
- **Tabla de Pronóstico Diario:** proyección paso a paso desde `T+1` hasta `T+N` con bandas superior/inferior y variación % frente al spot.

### Pestaña 4 — Modo Manual Excel & Auditoría
- Zona drag-and-drop para subir un `.xlsx` manual (acepta hojas `Datos_Trimestrales` y/o `Estados Financieros Base`).
- Botón **`⬇ Descargar Plantilla Excel de Ejemplo`** (`ejemplo_manual_csco.xlsx`) y botón **`↻ Volver a Modo Automático`**.
- **Tabla de Auditoría:** muestra exactamente qué fuente está activa y los valores verificados de CAPM (`Rf`, `Beta`, `ERP`, `Ke`, `Kd`, pesos `E/D`, `WACC`), deuda neta y métricas RMSE/MAPE de ambos modelos fundamentales.

---

## 4. ¿Cómo funcionan las regresiones y modelos de IA?

Todo el aprendizaje automático vive en `app/backend/ml_models.py` (usando `scikit-learn`), dividido en **dos motores independientes**:

### Motor 1 — ML Fundamental (Ventas Trimestrales → Proyección 5 Años)
Predice los ingresos trimestrales futuros para alimentar el Estado de Resultados, el Flujo de Caja Libre y el DCF.

1. **Variables de entrada (6 *features* por trimestre $t$ y trimestre fiscal $q \in \{1,2,3,4\}$):**
   - Tendencia lineal normalizada: $t_{\text{norm}} = t / t_{\max}$
   - Tendencia cuadrática: $t_{\text{norm}}^2$
   - Estacionalidad armónica de ciclo anual: $\sin(2\pi q / 4)$ y $\cos(2\pi q / 4)$
   - Variables *dummy* de inicio y cierre fiscal: `es_Q1` y `es_Q4`
   *(Todas escaladas con `StandardScaler`).*
2. **Validación temporal sin fuga de datos (*data leakage*):**
   - En CSCO (41 trimestres), entrena con los primeros **35 trimestres** y evalúa fuera de muestra sobre los **últimos 6 trimestres reales** (`~18%`).
   - Luego reentrena con el **100% de los trimestres históricos** para proyectar desde el último trimestre real hasta `FY(último + 5)-Q4`.
3. **Modelos comparados:**
   - **Baseline — Regresión Lineal Estacional Ridge (`Ridge(alpha=1.0)`):** regresión lineal múltiple con regularización $L_2$ para evitar sobreajuste en coeficientes estacionales.
   - **Modelo Principal IA — Red Neuronal MLP (`MLPRegressor`):** arquitectura de **2 capas ocultas (`64 → 32` neuronas)**, activación `ReLU`, optimizador `lbfgs`, regularización `alpha=0.25` y `max_iter=1500`. Captura aceleraciones no lineales recientes (por ejemplo, integración de adquisiciones e infraestructura IA).
4. **Guardrail de estabilidad:** limita la extrapolación anual a máx. $2.8\times$ (MLP) y $2.5\times$ (Ridge) respecto al último año real para evitar desbordes polinómicos en horizontes de 5 años.

### Motor 2 — ML Bursátil Diario (Trayectoria de Corto Plazo)
Predice la evolución diaria del precio a `15`, `30` o `45` días hábiles.

1. **Variable objetivo (*target*):** no predice el precio crudo directamente (lo cual falla en máximos históricos), sino el **retorno logarítmico del día siguiente**:
   $$r_{t+1} = \ln\left(\frac{P_{t+1}}{P_t}\right) \implies \hat{P}_{t+1} = P_t \cdot e^{\hat{r}_{t+1}}$$
2. **19 indicadores técnicos de entrada** (escalados con `RobustScaler`):
   - Retornos logarítmicos: `ret_1d`, `ret_5d`, `ret_10d`, `ret_20d`
   - Distancia a medias móviles simples: `px_sma5`, `px_sma10`, `px_sma20`, `px_sma50`
   - Cruce y tendencia exponencial: `ema12_ema26`, `macd`, `macd_sig`
   - Osciladores y volatilidad: `rsi_14`, `bb_pctb`, `bb_width` (Bollinger), `atr_14_pct`, `vol_10d`, `vol_20d`
   - Volumen y momento: `vol_ratio20`, `mom_10d`
3. **Partición cronológica estricta:** **70% entrenamiento**, **15% validación**, **15% prueba (*out-of-sample*)**.
4. **Arquitectura Ensamble:**
   - **65% `HistGradientBoostingRegressor`** (`max_iter=180`, `max_depth=4`, `learning_rate=0.04`, `l2_regularization=1.5`)
   - **35% `MLPRegressor`** (capas `64 → 32`, activación `tanh`, `alpha=0.05`, `early_stopping=True`)
5. **Proyección recursiva estabilizada:** avanza día hábil por día hábil recalculando los 19 indicadores en cada paso, aplicando amortiguamiento exponencial ($0.85^{\text{paso}-1}$) hacia la deriva histórica de los últimos 120 días, un límite diario de $\pm 3\%$ y una banda de error creciente $\pm \text{MAE}\sqrt{t}$.

---

## 5. Metodología Financiera (GE605)

Implementada en `app/backend/valuation_engine.py`:

1. **Costo de Capital (CAPM & WACC automático):**
   $$K_e = R_f + \beta \cdot \text{ERP} \quad (\text{ERP} = 4.60\%)$$
   $$\text{WACC} = w_E\,K_e + w_D\,K_d\,(1 - t)$$
   Usando `Rf` del bono US 10Y (`^TNX`), `Kd = Gasto Financiero / Deuda Total` y pesos a valor de mercado (`E` = Market Cap, `D` = Deuda MRQ).
2. **Los 6 métodos valorizados y ponderación del Valor Justo:**
   - **M1. Valor Contable (Balance MRQ):** patrimonio / acciones (`0%` estático).
   - **M2. Valor Contable Ajustado:** suma ingresos diferidos netos de margen e impuestos + capitalización de I+D de los últimos 3 años (`100%`, `66.7%`, `33.3%`) − provisiones de CxC e inventarios (`0%` estático).
   - **M3. Beneficios (PER Sectorial):** mediana P/E de pares × BPA proyectado Año 1 (**peso `15%`**).
   - **M4. Dividendos (DDM Gordon Growth):** $D_1 / (K_e - g_{\text{div}})$ con tasa de crecimiento histórico de dividendos (`0%`; muestra referencia con recompras).
   - **M5a y M5b. Múltiplos Comparables:** mediana **EV/EBITDA** de pares (**peso `25%`**) y mediana **P/S de pares core** (**peso `10%`**).
   - **M6. Flujo de Caja Descontado (DCF):** método principal (**peso `50%`**), descontando 5 años de $\text{FCF} = \text{NOPAT} + D\&A - \text{CapEx} - \Delta\text{NWC}$ más Valor Terminal $FCF_5(1+g)/(\text{WACC}-g)$ menos Deuda Neta MRQ.
   $$\text{Valor Justo Ponderado} = 0.50\cdot\text{DCF} + 0.25\cdot\text{EV/EBITDA} + 0.15\cdot\text{PER} + 0.10\cdot\text{P/S}$$
3. **Regla del veredicto automático:**
   - **COMPRAR:** brecha (upside) $\ge +12\%$
   - **MANTENER / COMPRA ESCALONADA:** brecha entre $-7\%$ y $+12\%$
   - **TOMA DE GANANCIAS / REDUCIR:** brecha $< -7\%$
4. **Cuadre exacto del Balance General:** proyecta CxC, Inventarios y CxP con DSO/DIO/DPO, amortiza deuda 3% anual, acumula utilidades retenidas netas de dividendos y ajusta Caja automáticamente para cumplir $\text{Activos} = \text{Pasivo} + \text{Patrimonio}$ (`cuadre_diff = 0.00`).

---

## 6. Resultados verificados de referencia para CSCO (`2026-11-30`)

| Indicador / Modelo | Resultado verificado | Métricas / Detalle |
|---|---|---|
| **Precio Spot Mercado (`CSCO`)** | **`$97.69`** | Yahoo Live · `WACC Auto = 9.18%` (`Ke = 9.59%`, `Rf = 4.98%`, `β = 1.002`) |
| **Método Manual (Excel GE605)** | **Justo `$96.89`** (`DCF $90.46`) | Crecimiento consenso calibrado · Brecha `-0.8%` |
| **Sistema IA (Red Neuronal MLP)** | **Justo `$99.89`** (`DCF $97.86`) | Test 6 trim.: **MAPE `5.08%`**, RMSE `$1,286.14M`, MAE `$884.62M` |
| **Baseline IA (Regresión Ridge)** | **Justo `$84.44`** (`DCF $76.17`) | Test 6 trim.: **MAPE `8.79%`**, RMSE `$1,898.67M`, MAE `$1,496.88M` |
| **Predictor Bursátil IA (`HGB+MLP`)** | **`T+1: $97.71`** · **`30d: $95.69`** | Test out-of-sample: **RMSE `$2.32`**, MAE `$1.54`, **MAPE `1.59%`**, **$R^2 = 0.9842$**, **Dir. `60.54%`** |

---

## 7. Estructura del proyecto y API REST

### Estructura de archivos

```text
├── cisco_model_verified.json                 # Respaldo local verificado para CSCO (modo offline)
├── cisco_prices_5y.json                      # Respaldo local de precios diarios para CSCO
├── Modelo_Valorizacion_Cisco_CSCO_2026.xlsx  # Libro Excel completo de la monografía
├── Monografia_Valorizacion_Cisco_CSCO_2026.pptx / .pdf
└── app/
    ├── start.bat                             # Arranque 1 clic Windows (crea .venv e instala reqs)
    ├── run_server.py                         # Lanzador FastAPI + Uvicorn (puerto 8000)
    ├── requirements.txt                      # Dependencias Python (FastAPI, scikit-learn, pandas, etc.)
    ├── test_e2e.py                           # Suite de 8 pruebas End-to-End de la API
    ├── backend/
    │   ├── main.py                           # Servidor FastAPI y endpoints REST
    │   ├── yahoo_client.py                   # Conector directo Yahoo Finance + caché + fallback
    │   ├── ml_models.py                      # Motores ML Fundamental (MLP/Ridge) y Bursátil (HGB+MLP)
    │   └── valuation_engine.py               # 6 métodos GE605, CAPM WACC, EEFF y exportador .xlsx
    ├── frontend/
    │   ├── index.html                        # Interfaz Dark Executive (4 pestañas)
    │   ├── styles.css                        # Estilos oscuros institucionales
    │   └── app.js                            # Lógica cliente SPA y 7 gráficas Plotly.js
    └── data/
        ├── csco_quarterly_seed.json          # Serie histórica SEC trimestral de CSCO (41 trimestres)
        └── ejemplo_manual_csco.xlsx          # Plantilla Excel lista para probar el Modo Manual
```

### Endpoints principales (FastAPI)
- `GET /api/health` — Estado del servidor.
- `GET /api/valuation/full?ticker=CSCO&refresh=false` — Ejecuta valoración completa + ML fundamental.
- `POST /api/valuation/simulate` — Simulación instantánea con `k_o`, `tax_rate`, `g` y `model_source`.
- `POST /api/valuation/upload-excel` — Sube un `.xlsx` manual, reentrena MLP y recalcula los 6 métodos.
- `POST /api/valuation/reset-auto` — Restaura la fuente automática desde Yahoo Finance Live.
- `GET /api/valuation/export-excel` — Descarga `.xlsx` auditable con fórmulas reales.
- `GET /api/valuation/template-excel` — Descarga plantilla `.xlsx` prellenada para modo manual.
- `GET /api/bursatil/predict?ticker=CSCO&days=30` — Entrena/devuelve proyección bursátil diaria + métricas.
- `POST /api/retrain` — Reentrena ambos motores IA con datos frescos de Yahoo Finance.

---

## 8. Preguntas frecuentes rápidas (para sustentación)

- **¿Funciona si falla el internet durante la exposición?**  
  Sí. Para `CSCO` utiliza la caché local (válida 30 min) o cambia automáticamente a `OFFLINE_FALLBACK` leyendo `cisco_model_verified.json`, `cisco_prices_5y.json` y `csco_quarterly_seed.json`.
- **¿Por qué la Red Neuronal MLP tiene menor error (`MAPE 5.08%`) que la Regresión Ridge (`MAPE 8.79%`)?**  
  Porque Ridge fuerza una relación estrictamente lineal sobre las variables estacionales/temporales, mientras que el MLP (`64→32` con activación `ReLU`) modela cambios no lineales de pendiente tras el salto de ingresos de Cisco en los últimos ejercicios (`FY2025`–`FY2027-Q1`).
- **¿Por qué coinciden tanto el Método Manual (`$96.89`), el Sistema IA (`$99.89`) y el Mercado (`$97.69`)?**  
  Porque la plantilla manual usa proyecciones basadas en consenso fundamental y el MLP aprende únicamente de la trayectoria trimestral real; que dos enfoques independientes converjan alrededor de `$97–$100` confirma que `CSCO` cotiza prácticamente en paridad con su valor intrínseco.
