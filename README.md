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

## MVP v2 (Option 2 + UI Option C)

This repository now includes an MVP path for a patient-first, explainable hybrid workflow:

- Dual interface modes in the frontend:
  - Patient view: simplified result language.
  - Clinician view: technical explainability details.
- Optional symptom check-in inspired by QLQ-C30 domains:
  - fatigue burden
  - pain burden
  - emotional distress
- Explainability payload returned from `/predict`:
  - `prediction_id`
  - `model_version`
  - `base_prediction`
  - per-feature adjustment effects
  - `adjusted_prediction`
- De-identified feedback collection endpoint:
  - `POST /feedback` writes JSON Lines to `data/feedback_events.jsonl`
  - no patient identifiers are required
- Calibration monitoring endpoint:
  - `GET /calibration/summary` returns event count, MAE, bias, and a monthly recalibration recommendation.
  - `GET /calibration/state` returns the currently active calibration model metadata.
  - `POST /calibration/run-manual` fits and activates a new calibration model from feedback events.

### Feedback loop cadence (scheduled)

- Collect follow-up outcomes in browser-only mode using the feedback form.
- Run a monthly calibration review from `GET /calibration/summary`.
- Trigger retraining/recalibration once enough events are collected (MVP default threshold: 100 events).

### Manual update option in UI

- In Clinician view, the feedback card includes `Run manual model update now`.
- This calls `POST /calibration/run-manual` with `min_events=30`.
- If successful, the new calibration state is saved to `data/calibration_state.json` and used immediately for new predictions.

### Calibration summary card in UI

- In Clinician view, use `Refresh calibration summary` to query `GET /calibration/summary`.
- The card displays:
  - total feedback events
  - scored events (with both predicted and observed QoL)
  - MAE and bias
  - readiness for scheduled monthly recalibration

### Scheduled update script

Run the calibration update as a scheduled task:

```bash
python scripts/recalibrate_model.py --min-events 30
```

Optional arguments:

- `--feedback data/feedback_events.jsonl`
- `--state data/calibration_state.json`

### Synthetic feedback seeding (MVP demos)

Use synthetic de-identified records when you need enough events to exercise manual update flow before real follow-up data accrues:

```bash
python scripts/seed_feedback.py --count 60 --seed 42
```

Then run:

```bash
python scripts/recalibrate_model.py --min-events 30
```

### Local MVP run path

- Start `python_api` (Docker Compose service or `uvicorn python/api:app --reload --port 8000`).
- Open the app from the Python service host so frontend and API share origin:
  - Docker Compose default: `http://localhost:8001`
  - Direct uvicorn default: `http://localhost:8000`

### Important questionnaire note

- Full EORTC QLQ-C30 item wording is licensed. This MVP uses domain-inspired burden sliders and does not embed the copyrighted full questionnaire text.

## Verifiable QoL formula

The prediction is an ordinal distribution, not a single regression coefficient. For each posterior draw, define the common patient score

$$
\eta = \beta_B B + \beta_R R + \beta_T T
  + \sum_{k=1}^{3}\beta_{C_k}I(C=k)
  + \beta_X X + \beta_M M + \beta_A A,
$$

where $B$ is baseline global health status, $R$ is perceived recurrence risk, $T$ is TNM stage, $C$ is chemotherapy regimen, $X$ is full axillary dissection (0/1), $M$ is mastectomy (0/1), and $A$ is age. Chemotherapy uses exactly one of its three fitted category coefficients.

Age and surgery have threshold-varying effects, so the complete QoL score is a vector across the 12 ordinal cutpoints:

$$
	heta_j = \eta + (j - 6.5)(M\gamma_M + A\gamma_A), \qquad j=1,\ldots,12.
$$

With fitted cutpoint $c_j$ and logistic function $\sigma(z)=1/(1+e^{-z})$:

$$
F_j = P(Y \leq j) = \sigma(c_j-\theta_j).
$$

The 13 category probabilities are $p_1=F_1$, $p_k=F_k-F_{k-1}$ for $k=2,\ldots,12$, and $p_{13}=1-F_{12}$. For QoL levels $L=(0,8.33,\ldots,100)$, the scalar expected QoL for a posterior draw is

$$
Q = \sum_{k=1}^{13} L_k p_k.
$$

The application reports the median of $Q$ across posterior draws and its 2.5% to 97.5% credible interval. It averages $p_k$ across draws for the displayed distribution. This preserves parameter uncertainty instead of substituting posterior-mean coefficients into the nonlinear link.

The executable implementation is in `python/qol_model.py`. Verify that it matches the lookup exporter and that every input affects the score with:

```bash
python -m unittest tests.test_qol_model -v
```

