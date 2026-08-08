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
from python.qol_model import DEFAULT_LEVELS, predict_qol

OUT_JSON = os.path.join('data', 'posterior_lookup.json')
CHAIN_CSV_GLOB = os.path.join('python', 'output', '*.csv')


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
    prediction = predict_qol(
        draws,
        age=age,
        baseline_ghs=baseline,
        perceived_recurrence_risk=perceived,
        chemo_idx=chemo_idx,
        surgery_mast=surgery_mast,
        tnm_stage=tnm,
        axillary_full=axillary_full,
    )
    ci_lo, ci_hi = prediction['credible_interval']
    # field names match python/api.py and the frontend contract
    return {'levels': DEFAULT_LEVELS.tolist(),
            'qol_distribution': [round(float(x), 5) for x in prediction['qol_distribution']],
            'median': round(prediction['median'], 2),
            'credible_interval': [round(float(ci_lo), 2), round(float(ci_hi), 2)]}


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
