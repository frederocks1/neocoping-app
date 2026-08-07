"""
python/api.py
FastAPI stub that loads precomputed posterior outputs (CSV/JSON) at startup
and serves `/predict`. Replace nearest-neighbor logic with more advanced
interpolation as needed.
"""
import os
import json
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import numpy as np

app = FastAPI(title='NEOCOPING Python API')
app.add_middleware(CORSMiddleware,
    allow_origins=['https://getpalapp.com', 'https://www.getpalapp.com'],
    allow_methods=['*'], allow_headers=['*'])

POSTERIOR_PATH = os.path.join('python', 'output')
posterior_index = {}


class Patient(BaseModel):
    age: float
    surgery_type: str
    chemo_regimen: str
    tnm_stage: int
    axillary_dissection: str
    perceived_recurrence_risk: float
    baseline_ghs: float


@app.on_event('startup')
def load_posterior():
    # Placeholder: load precomputed posterior lookup or CSVs
    global posterior_index
    posterior_index = {}
    # If you export a JSON lookup from R or Python, load it here.
    json_path = os.path.join('data', 'posterior_lookup.json')
    if os.path.exists(json_path):
        with open(json_path, 'r') as f:
            posterior_index = json.load(f)
    else:
        # attempt to load CmdStan CSVs for on-the-fly prediction
        csv_dir = os.path.join('python','output')
        if os.path.exists(csv_dir):
            try:
                import glob
                files = glob.glob(os.path.join(csv_dir,'*.csv'))
                if files:
                    posterior_index['__mcmc_files__'] = files
            except Exception:
                pass


CHEMO_MAP = {'taxane': 1, 'anthracycline': 2, 'taxane+anthracycline': 3}


def find_lookup_entry(p: Patient):
    """Nearest grid entry: exact match on categoricals, L1-nearest on continuous."""
    chemo_idx = CHEMO_MAP.get(p.chemo_regimen, 1)
    surgery_mast = 1 if p.surgery_type == 'mastectomy' else 0
    axillary_full = 1 if p.axillary_dissection == 'full_dissection' else 0
    best, best_d = None, float('inf')
    for key, v in posterior_index.items():
        if key == '__mcmc_files__':
            continue
        a, b, pr, s, c, t, x = key.split('|')
        if int(s) != surgery_mast or int(c) != chemo_idx or int(t) != p.tnm_stage or int(x) != axillary_full:
            continue
        d = abs(float(a) - p.age) + abs(float(b) - p.baseline_ghs) + abs(float(pr) - p.perceived_recurrence_risk)
        if d < best_d:
            best_d, best = d, v
    return best


@app.post('/predict')
def predict(p: Patient):
    if posterior_index and '__mcmc_files__' not in posterior_index:
        entry = find_lookup_entry(p)
        if entry is not None:
            return {'ok': True, **entry}
    # if MCMC CSVs were registered, compute on-the-fly
    if '__mcmc_files__' in posterior_index:
        try:
            from cmdstanpy import from_csv
            mcmc = from_csv(posterior_index['__mcmc_files__'])
            # compute posterior predictive probabilities similarly to export_lookup
            # Prepare input mapping
            chemo_map = {'taxane':1, 'anthracycline':2, 'taxane+anthracycline':3}
            chemo_idx = chemo_map.get(p.chemo_regimen,1)
            surgery_mast = 1 if p.surgery_type=='mastectomy' else 0
            axillary_full = 1 if p.axillary_dissection=='full_dissection' else 0

            # reuse computation logic here
            c = mcmc.stan_variable('c')
            beta_baseline = mcmc.stan_variable('beta_baseline')
            beta_perceived = mcmc.stan_variable('beta_perceived')
            beta_tnm = mcmc.stan_variable('beta_tnm')
            beta_chemo = mcmc.stan_variable('beta_chemo')
            beta_axillary = mcmc.stan_variable('beta_axillary')
            beta_surgery_common = mcmc.stan_variable('beta_surgery_common')
            beta_age_common = mcmc.stan_variable('beta_age_common')
            gamma_surgery_slope = mcmc.stan_variable('gamma_surgery_slope')
            gamma_age_slope = mcmc.stan_variable('gamma_age_slope')

            import numpy as np
            c = np.array(c)
            S = c.shape[0]
            J = c.shape[1]
            jj_centered = np.array([ (j - (J+1)/2.0) for j in range(1, J+1) ])

            beta_baseline = np.array(beta_baseline).reshape(-1)
            beta_perceived = np.array(beta_perceived).reshape(-1)
            beta_tnm = np.array(beta_tnm).reshape(-1)
            beta_chemo = np.array(beta_chemo)
            beta_axillary = np.array(beta_axillary).reshape(-1)
            beta_surgery_common = np.array(beta_surgery_common).reshape(-1)
            beta_age_common = np.array(beta_age_common).reshape(-1)
            gamma_surgery_slope = np.array(gamma_surgery_slope).reshape(-1)
            gamma_age_slope = np.array(gamma_age_slope).reshape(-1)

            LEVELS = [0.00,8.33,16.67,25.0,33.33,41.67,50.0,58.33,66.67,75.0,83.33,91.67,100.0]
            sum_probs = np.zeros(len(LEVELS))
            expected_vals = np.zeros(S)
            for s_idx in range(S):
                lp_common = (beta_baseline[s_idx] * p.baseline_ghs + beta_perceived[s_idx] * p.perceived_recurrence_risk + beta_tnm[s_idx] * float(p.tnm_stage) + beta_chemo[s_idx, chemo_idx-1] + beta_axillary[s_idx] * float(axillary_full) + beta_surgery_common[s_idx] * float(surgery_mast) + beta_age_common[s_idx] * float(p.age))
                prev = 0.0
                pvec = np.zeros(len(LEVELS))
                for j in range(J):
                    adj = float(surgery_mast) * (gamma_surgery_slope[s_idx] * jj_centered[j]) + float(p.age) * (gamma_age_slope[s_idx] * jj_centered[j])
                    theta = lp_common + adj
                    # P(y<=j) = inv_logit(c_j - theta), matching the Stan model
                    cum = 1.0 / (1.0 + np.exp(theta - c[s_idx, j]))
                    pvec[j] = cum - prev
                    prev = cum
                pvec[J] = 1.0 - prev
                sum_probs += pvec
                expected_vals[s_idx] = float(np.sum(pvec * np.array(LEVELS)))

            probs = (sum_probs / float(S)).tolist()
            median = float(np.median(expected_vals))
            ci_lo, ci_hi = np.quantile(expected_vals, [0.025, 0.975]).tolist()
            return {'ok': True, 'qol_distribution': probs, 'levels': LEVELS, 'median': median, 'credible_interval': [ci_lo, ci_hi]}
        except Exception as e:
            raise HTTPException(status_code=500, detail=f'Failed to compute from MCMC CSVs: {e}')

    raise HTTPException(status_code=503, detail='Posterior lookup not available; run export script or fit Stan model')


@app.get('/health')
def health():
    return {'ok': True, 'backend': 'python', 'has_lookup': bool(posterior_index)}

# must be last — catches all paths not matched by a route
if os.path.isdir('frontend'):
    app.mount('/', StaticFiles(directory='frontend', html=True), name='frontend')
