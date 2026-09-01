"""
python/api.py
FastAPI stub that loads precomputed posterior outputs (CSV/JSON) at startup
and serves `/predict`. Replace nearest-neighbor logic with more advanced
interpolation as needed.
"""
import os
import json
import uuid
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import numpy as np
from python.recalibration import (
    apply_calibration,
    fit_calibration_state,
    load_calibration_state,
    read_feedback_events,
    save_calibration_state,
)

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
    fatigue_impact: float | None = Field(default=None, ge=0, le=100)
    pain_impact: float | None = Field(default=None, ge=0, le=100)
    emotional_distress: float | None = Field(default=None, ge=0, le=100)


class FeedbackEvent(BaseModel):
    prediction_id: str
    interface_mode: str = Field(default='patient')
    observed_qol: float = Field(ge=0, le=100)
    follow_up_months: int = Field(ge=1, le=24)
    fatigue_impact: float | None = Field(default=None, ge=0, le=100)
    pain_impact: float | None = Field(default=None, ge=0, le=100)
    emotional_distress: float | None = Field(default=None, ge=0, le=100)
    predicted_median: float | None = None
    model_version: str | None = None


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
    global calibration_state
    calibration_state = load_calibration_state(CALIBRATION_STATE_PATH)


CHEMO_MAP = {'taxane': 1, 'anthracycline': 2, 'taxane+anthracycline': 3}
MODEL_VERSION = 'cppo-hybrid-v2-mvp'
FEEDBACK_LOG = os.path.join('data', 'feedback_events.jsonl')
CALIBRATION_STATE_PATH = os.path.join('data', 'calibration_state.json')
calibration_state: dict = {'enabled': False, 'message': 'No calibration model available yet.'}


class ManualCalibrationRequest(BaseModel):
    min_events: int = Field(default=30, ge=10, le=10000)


def _bounded(value: float) -> float:
    return float(max(0.0, min(100.0, value)))


def _symptom_adjustment(patient: Patient) -> tuple[float, list[dict]]:
    """Lightweight transparent adjustment using optional patient-reported symptom burden.

    This is an MVP layer for explainability and extensibility while preserving the
    core posterior model. Positive symptom burden reduces adjusted QoL estimate.
    """
    specs = [
        ('fatigue_impact', 'Fatigue burden', -0.06),
        ('pain_impact', 'Pain burden', -0.05),
        ('emotional_distress', 'Emotional distress', -0.04),
    ]
    effects = []
    total = 0.0
    for key, label, weight in specs:
        value = getattr(patient, key)
        if value is None:
            continue
        centered = float(value) - 50.0
        delta = centered * weight
        total += delta
        effects.append({
            'feature': key,
            'label': label,
            'value': float(value),
            'weight_per_point': weight,
            'effect_points': round(delta, 2),
            'note': 'Scores above 50 indicate higher symptom burden and reduce adjusted QoL.'
        })
    return total, effects


def _build_explainability(patient: Patient, base_median: float, base_ci: list[float], adjustment: float, effects: list[dict], levels: list[float]) -> dict:
    adjusted_median = _bounded(base_median + adjustment)
    adjusted_ci = [_bounded(base_ci[0] + adjustment), _bounded(base_ci[1] + adjustment)]
    return {
        'prediction_id': str(uuid.uuid4()),
        'model_version': MODEL_VERSION,
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'levels': levels,
        'base_prediction': {
            'median': float(base_median),
            'credible_interval': [float(base_ci[0]), float(base_ci[1])]
        },
        'adjustments': effects,
        'total_adjustment_points': round(float(adjustment), 2),
        'adjusted_prediction': {
            'median': adjusted_median,
            'credible_interval': adjusted_ci
        },
        'explainability_note': 'Adjusted prediction applies optional symptom burden modifiers for MVP personalization.'
    }


def _apply_calibration_layer(patient: Patient, explainability: dict) -> tuple[float, list[float], dict]:
    adjusted = explainability['adjusted_prediction']
    calibrated = apply_calibration(
        calibration_state,
        predicted_median=float(adjusted['median']),
        fatigue=patient.fatigue_impact,
        pain=patient.pain_impact,
        emotion=patient.emotional_distress,
    )

    final_median = float(adjusted['median'])
    final_ci = [float(adjusted['credible_interval'][0]), float(adjusted['credible_interval'][1])]
    calibration_layer = {
        'applied': bool(calibrated.get('applied', False)),
        'delta_points': round(float(calibrated.get('delta', 0.0)), 2),
        'state_summary': {
            'enabled': bool(calibration_state.get('enabled', False)),
            'created_at_utc': calibration_state.get('created_at_utc'),
            'n_events': calibration_state.get('n_events'),
            'metrics': calibration_state.get('metrics'),
        }
    }

    if calibrated.get('applied'):
        final_median = _bounded(float(calibrated['calibrated_median']))
        delta = float(calibrated['delta'])
        final_ci = [_bounded(final_ci[0] + delta), _bounded(final_ci[1] + delta)]

    return final_median, final_ci, calibration_layer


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
            base_median = float(entry['median'])
            base_ci = [float(entry['credible_interval'][0]), float(entry['credible_interval'][1])]
            adjustment, effects = _symptom_adjustment(p)
            explainability = _build_explainability(p, base_median, base_ci, adjustment, effects, entry['levels'])
            final_median, final_ci, calibration_layer = _apply_calibration_layer(p, explainability)
            explainability['calibration_layer'] = calibration_layer
            return {
                'ok': True,
                **entry,
                'median': final_median,
                'credible_interval': final_ci,
                'explainability': explainability
            }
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
            adjustment, effects = _symptom_adjustment(p)
            explainability = _build_explainability(p, median, [ci_lo, ci_hi], adjustment, effects, LEVELS)
            final_median, final_ci, calibration_layer = _apply_calibration_layer(p, explainability)
            explainability['calibration_layer'] = calibration_layer
            return {
                'ok': True,
                'qol_distribution': probs,
                'levels': LEVELS,
                'median': final_median,
                'credible_interval': final_ci,
                'explainability': explainability
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=f'Failed to compute from MCMC CSVs: {e}')

    raise HTTPException(status_code=503, detail='Posterior lookup not available; run export script or fit Stan model')


@app.get('/health')
def health():
    return {
        'ok': True,
        'backend': 'python',
        'has_lookup': bool(posterior_index),
        'model_version': MODEL_VERSION,
        'calibration_enabled': bool(calibration_state.get('enabled', False))
    }


@app.post('/feedback')
def submit_feedback(event: FeedbackEvent):
    os.makedirs(os.path.dirname(FEEDBACK_LOG), exist_ok=True)
    payload = {
        **event.model_dump(),
        'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
        'contains_pii': False,
    }
    with open(FEEDBACK_LOG, 'a', encoding='utf-8') as f:
        f.write(json.dumps(payload) + '\n')
    return {'ok': True, 'message': 'Feedback recorded', 'path': FEEDBACK_LOG}


@app.get('/calibration/summary')
def calibration_summary():
    if not os.path.exists(FEEDBACK_LOG):
        return {
            'ok': True,
            'events': 0,
            'ready_for_scheduled_recalibration': False,
            'message': 'No feedback yet. Start collecting follow-up outcomes.'
        }
    errors = []
    events = 0
    with open(FEEDBACK_LOG, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            events += 1
            rec = json.loads(line)
            pred = rec.get('predicted_median')
            obs = rec.get('observed_qol')
            if pred is not None and obs is not None:
                errors.append(float(obs) - float(pred))
    mae = float(np.mean(np.abs(errors))) if errors else None
    bias = float(np.mean(errors)) if errors else None
    return {
        'ok': True,
        'events': events,
        'scored_events': len(errors),
        'mean_absolute_error': mae,
        'mean_bias': bias,
        'ready_for_scheduled_recalibration': events >= 100,
        'recommended_cadence': 'monthly',
        'active_calibration_state': {
            'enabled': bool(calibration_state.get('enabled', False)),
            'created_at_utc': calibration_state.get('created_at_utc'),
            'n_events': calibration_state.get('n_events'),
            'metrics': calibration_state.get('metrics')
        }
    }


@app.get('/calibration/state')
def calibration_state_get():
    return {'ok': True, 'state': calibration_state}


@app.post('/calibration/run-manual')
def calibration_run_manual(request: ManualCalibrationRequest):
    global calibration_state
    events = read_feedback_events(FEEDBACK_LOG)
    result = fit_calibration_state(events, min_events=request.min_events)
    if not result.ok or result.state is None:
        return {
            'ok': False,
            'message': result.message,
            'events_available': len(events),
            'min_events': request.min_events
        }
    save_calibration_state(result.state, CALIBRATION_STATE_PATH)
    calibration_state = result.state
    return {
        'ok': True,
        'message': 'Manual calibration update completed.',
        'state': calibration_state
    }

# must be last — catches all paths not matched by a route
if os.path.isdir('frontend'):
    app.mount('/', StaticFiles(directory='frontend', html=True), name='frontend')
