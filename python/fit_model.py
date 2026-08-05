"""
python/fit_model.py
Skeleton script to compile and fit the Stan CPPO model using cmdstanpy.
This is a starting point; after adding the Stan model in `models/cppo.stan`
you can adapt data loading and model code to match the Stan data block.
"""
import os
import numpy as np
import pandas as pd
from cmdstanpy import CmdStanModel
import json
import os

LEVELS = [0.00,8.33,16.67,25.0,33.33,41.67,50.0,58.33,66.67,75.0,83.33,91.67,100.0]

DATA_CSV = os.path.join('data', 'synthetic_data.csv')
STAN_PATH = os.path.join('models', 'cppo.stan')

def main():
    if not os.path.exists(DATA_CSV):
        raise SystemExit('Run model/01_simulate_data.R first to create data/synthetic_data.csv')
    if not os.path.exists(STAN_PATH):
        raise SystemExit('Add Stan model at models/cppo.stan before fitting')

    df = pd.read_csv(DATA_CSV)

    # Map categorical columns to numeric codes that match the Stan data block
    chemo_map = {'taxane':1, 'anthracycline':2, 'taxane+anthracycline':3}
    df['chemo_idx'] = df['chemo_regimen'].map(chemo_map).fillna(1).astype(int)
    df['surgery_mast'] = (df['surgery_type'] == 'mastectomy').astype(int)
    df['axillary_full'] = (df['axillary_dissection'] == 'full_dissection').astype(int)

    # Map global_health values to 1..13 index
    level_to_idx = {v: i+1 for i,v in enumerate(LEVELS)}
    # global_health may be numeric values like 0,8.33,...; map with tolerance
    def map_level(x):
        for v,i in level_to_idx.items():
            if abs(x - v) < 1e-6: return i
        # fallback to nearest
        return int(np.argmin([abs(x - v) for v in LEVELS]) + 1)

    df['y_idx'] = df['global_health'].apply(map_level).astype(int)

    stan_data = {
        'N': len(df),
        'K': 13,
        'y': df['y_idx'].tolist(),
        'age': df['age'].astype(float).tolist(),
        'baseline_ghs': df['baseline_ghs'].astype(float).tolist(),
        'perceived': df['perceived_recurrence_risk'].astype(float).tolist(),
        'chemo': df['chemo_idx'].astype(int).tolist(),
        'surgery_mast': df['surgery_mast'].astype(int).tolist(),
        'tnm_stage': df['tnm_stage'].astype(int).tolist(),
        'axillary_full': df['axillary_full'].astype(int).tolist()
    }

    print('Compiling Stan model...')
    model = CmdStanModel(stan_file=STAN_PATH)

    print('Sampling (this may take a while)...')
    fit = model.sample(data=stan_data, chains=4, iter_warmup=1000, iter_sampling=1000)

    outdir = 'python/output'
    os.makedirs(outdir, exist_ok=True)
    fit.save_csvfiles(dir=outdir)
    print(f'Fit CSVs saved to {outdir}')

    # Optionally save posterior summaries to JSON (compact)
    # Here we save posterior means of key parameters as a simple reference
    summary = fit.summary()
    params_of_interest = ['beta_baseline','beta_perceived','beta_tnm','beta_chemo[1]','beta_chemo[2]','beta_chemo[3]','beta_axillary','beta_surgery_common','beta_age_common','gamma_surgery_slope','gamma_age_slope']
    out = {p: (summary.loc[p,'Mean'] if p in summary.index else None) for p in params_of_interest}
    with open(os.path.join(outdir,'posterior_params.json'),'w') as f:
        json.dump(out, f, indent=2)
    print('Posterior parameter summary written to', os.path.join(outdir,'posterior_params.json'))

if __name__ == '__main__':
    main()
