#!/usr/bin/env python3
"""
scripts/export_lookup.py
Generate a posterior lookup JSON (`data/posterior_lookup.json`) from CmdStan CSV outputs
located in `python/output/` (produced by `python/fit_model.py`). The script computes the
posterior predictive probability for each QoL level over a configurable grid and writes a
compact JSON mapping keys to probability vectors, median, and 95% CI.
"""
import os
import glob
import json
import numpy as np
from cmdstanpy import from_csv

OUT_JSON = os.path.join('data', 'posterior_lookup.json')
CHAIN_CSV_GLOB = os.path.join('python', 'output', '*.csv')

LEVELS = [0.00,8.33,16.67,25.0,33.33,41.67,50.0,58.33,66.67,75.0,83.33,91.67,100.0]


def load_mcmc_from_csvs():
    files = glob.glob(CHAIN_CSV_GLOB)
    if not files:
        raise FileNotFoundError(f'No CmdStan CSV files found in python/output; run python/fit_model.py first')
    mcmc = from_csv(files)
    return mcmc


def extract_draws(mcmc):
    c = np.array(mcmc.stan_variable('c'))
    J = c.shape[1]
    return {
        'c': c,
        'jj_centered': np.array([(j - (J + 1) / 2.0) for j in range(1, J + 1)]),
        'beta_baseline': np.array(mcmc.stan_variable('beta_baseline')).reshape(-1),
        'beta_perceived': np.array(mcmc.stan_variable('beta_perceived')).reshape(-1),
        'beta_tnm': np.array(mcmc.stan_variable('beta_tnm')).reshape(-1),
        'beta_chemo': np.array(mcmc.stan_variable('beta_chemo')),
        'beta_axillary': np.array(mcmc.stan_variable('beta_axillary')).reshape(-1),
        'beta_surgery_common': np.array(mcmc.stan_variable('beta_surgery_common')).reshape(-1),
        'beta_age_common': np.array(mcmc.stan_variable('beta_age_common')).reshape(-1),
        'gamma_surgery_slope': np.array(mcmc.stan_variable('gamma_surgery_slope')).reshape(-1),
        'gamma_age_slope': np.array(mcmc.stan_variable('gamma_age_slope')).reshape(-1),
    }


def compute_probs_for_point(draws, age, baseline, perceived, chemo_idx, surgery_mast, tnm, axillary_full):
    c = draws['c']  # (S, J)
    S, J = c.shape
    jj = draws['jj_centered']
    lp_common = (draws['beta_baseline'] * baseline + draws['beta_perceived'] * perceived
                 + draws['beta_tnm'] * float(tnm) + draws['beta_chemo'][:, chemo_idx - 1]
                 + draws['beta_axillary'] * float(axillary_full)
                 + draws['beta_surgery_common'] * float(surgery_mast)
                 + draws['beta_age_common'] * float(age))
    slope = float(surgery_mast) * draws['gamma_surgery_slope'] + float(age) * draws['gamma_age_slope']
    theta = lp_common[:, None] + slope[:, None] * jj[None, :]
    # P(y<=j) = inv_logit(c_j - theta), matching the Stan model
    cum = 1.0 / (1.0 + np.exp(np.clip(theta - c, -700, 700)))
    p = np.empty((S, J + 1))
    p[:, 0] = cum[:, 0]
    p[:, 1:J] = np.diff(cum, axis=1)
    p[:, J] = 1.0 - cum[:, -1]
    # guard tiny negatives from threshold-varying effects
    p = np.clip(p, 0.0, 1.0)
    p /= p.sum(axis=1, keepdims=True)
    probs = p.mean(axis=0)
    expected_vals = p @ np.array(LEVELS)
    median = float(np.median(expected_vals))
    ci_lo, ci_hi = np.quantile(expected_vals, [0.025, 0.975]).tolist()
    # field names match python/api.py and the frontend contract
    return {'levels': LEVELS,
            'qol_distribution': [round(float(x), 5) for x in probs],
            'median': round(median, 2),
            'credible_interval': [round(ci_lo, 2), round(ci_hi, 2)]}


def main():
    print('Loading MCMC CSVs...')
    mcmc = load_mcmc_from_csvs()
    draws = extract_draws(mcmc)
    ages = list(range(25, 76, 5))
    baselines = list(range(30, 91, 10))
    perceived = list(range(0, 101, 20))
    surgery = [0,1]
    chemo = [1,2,3]
    tnm = [1,2,3,4]
    axillary = [0,1]

    out = {}
    total = len(ages)*len(baselines)*len(perceived)*len(surgery)*len(chemo)*len(tnm)*len(axillary)
    i = 0
    for a in ages:
        for b in baselines:
            for p in perceived:
                for s in surgery:
                    for c in chemo:
                        for t in tnm:
                            for x in axillary:
                                key = f"{a}|{b}|{p}|{s}|{c}|{t}|{x}"
                                out[key] = compute_probs_for_point(draws, age=a, baseline=b, perceived=p, chemo_idx=c, surgery_mast=s, tnm=t, axillary_full=x)
                                i += 1
                                if i % 1000 == 0:
                                    print(f'Computed {i}/{total}')

    print(f'Writing {OUT_JSON}...')
    with open(OUT_JSON, 'w') as f:
        json.dump(out, f)
    print('Done')

if __name__ == '__main__':
    main()
