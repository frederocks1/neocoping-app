# NEOCOPING Trade-off Calculator — Run & Test

Prerequisites
- R 4.6.0 (Windows)
- RTools45 installed
- cmdstanr 0.9.0 and CmdStan installed and verified
- R packages: `rmsb`, `rms`, `Hmisc`, `cmdstanr`, `posterior`, `bayesplot`, `ggplot2`, `simstudy`, `plumber`, `jsonlite`

Critical R option (must be present at top of R scripts):

```r
options(contrasts = c("contr.treatment", "contr.treatment"))
```

Quick run (generate data, fit model)
Run from the project root (where `model/` and `data/` live):

```bash
# generate synthetic data
Rscript model/01_simulate_data.R

# fit the CPPO model (may take time; ensure CmdStan is available)
Rscript model/02_fit_model.R
```

Expected outputs
- `data/synthetic_data.rds` and `data/synthetic_data.csv` (created by `01_simulate_data.R`)
- `model/fit.rds` (created by `02_fit_model.R`)

Run API locally (without Docker)
Start plumber directly from project root:

```bash
R -e "pr <- plumber::plumber('api/api.R'); pr$run(host='0.0.0.0', port=8000)"
```

Or use Docker Compose (recommended for simple local serving)

```bash
docker-compose up --build
```

Frontend
- Static files served by the `frontend/` folder. With Docker Compose the frontend is available at `http://localhost:3000`.
- If running plumber locally, open `frontend/index.html` in a browser or serve the folder with a simple HTTP server.

Test the API with curl

```bash
curl -X POST http://localhost:8000/predict \
  -H 'Content-Type: application/json' \
  -d '{"age":52,"surgery_type":"BCS","chemo_regimen":"taxane+anthracycline","tnm_stage":2,"axillary_dissection":"sentinel","perceived_recurrence_risk":45,"baseline_ghs":65}'
```

Expected response (JSON)
```
{
  "ok": true,
  "qol_distribution": {"0":0.00, "8.33":0.01, ..., "100":0.02},
  "levels": [0, 8.33, ..., 100],
  "median": 65.12,
  "credible_interval": [12.34, 89.45]
}
```

Notes & troubleshooting
- `02_fit_model.R` calls `rmsb::blrm()` and requires `rmsb` + backend Stan toolchain; compilation may take several minutes on first run.
- If the plumber API reports the model is not loaded, confirm `model/fit.rds` exists and is readable by the R process.
- The API attempts to use `predict(..., type = 'posterior')` if available; otherwise it falls back to a heuristic approximate prediction. For full posterior predictions, ensure the fitted object exposes a `predict()` method returning posterior draws.

Files of interest
- `model/01_simulate_data.R` — synthetic data generation
- `model/02_fit_model.R` — model fitting (produces `model/fit.rds`)
- `api/api.R` — plumber API (loads `model/fit.rds` at startup)
- `frontend/` — `index.html`, `calculator.js`, `tradeoff_chart.js`
- `docker-compose.yml` — run API + frontend containers

Python + Stan reimplementation (optional)

Folder layout added for a Python/CmdStan reimplementation:
- `models/cppo.stan` — Stan model scaffold (implement CPPO structure here)
- `python/requirements.txt` — Python dependencies for cmdstanpy + FastAPI
- `python/fit_model.py` — skeleton script to fit Stan model with `cmdstanpy`
- `python/api.py` — FastAPI stub that serves precomputed posterior lookup JSON
- `python/Dockerfile` — Dockerfile to run the Python API

How to use the Python workflow
1. Implement or adapt `models/cppo.stan` to match the CPPO structure you need.
2. Run `python/fit_model.py` (after installing `python/requirements.txt`) to fit with `cmdstanpy`.
3. Export posterior summaries (or CSVs) to `data/posterior_lookup.json` for serving.
4. Start the Python API via Docker Compose (service `python_api`, port 8001) or directly with `uvicorn python/api:app --reload --port 8000`.

Serving without R at runtime
- Export a JSON lookup from R or Python (`data/posterior_lookup.json`) and either:
  - Serve the JSON statically from your web host and update `frontend/calculator.js` to read it, or
  - Use the Python `python/api.py` to serve nearest-match responses on `/predict` and host that on your server.

