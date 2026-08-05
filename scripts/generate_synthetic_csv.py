#!/usr/bin/env python3
import numpy as np
import pandas as pd
import os

np.random.seed(42)
n = 219

age = np.clip(np.random.normal(52,10,size=n), 18, 85)
surgery_type = np.random.choice(['mastectomy','BCS'], size=n, p=[0.4,0.6])
chemo_regimen = np.random.choice(['taxane','anthracycline','taxane+anthracycline'], size=n, p=[0.25,0.25,0.5])
tnm_stage = np.random.choice([1,2,3,4], size=n, p=[0.30,0.35,0.25,0.10]).astype(int)
axillary_dissection = np.random.choice(['sentinel','full_dissection'], size=n, p=[0.65,0.35])
perceived_recurrence_risk = np.clip(np.random.normal(45,20,size=n), 0, 100)
baseline_ghs = np.clip(np.random.normal(65,20,size=n), 0, 100)

is_mastectomy = (surgery_type == 'mastectomy').astype(float)
is_combo_chemo = (chemo_regimen == 'taxane+anthracycline').astype(float)
is_stage_IIIA = (tnm_stage == 4).astype(float)
is_full_dissection = (axillary_dissection == 'full_dissection').astype(float)

lp = 0.35 * baseline_ghs - 8 * is_mastectomy - 5 * is_combo_chemo - 6 * is_stage_IIIA - 4 * is_full_dissection - 0.10 * perceived_recurrence_risk + 0.15 * age * is_mastectomy + np.random.normal(0,12,size=n)

qol_levels = np.round(np.linspace(0,100,13),2)
lp_clamped = np.clip(lp, 0, 100)
idx = [np.argmin(np.abs(qol_levels - v)) for v in lp_clamped]
global_health_vals = qol_levels[idx]

global_health = global_health_vals

df = pd.DataFrame({
    'age': age,
    'surgery_type': surgery_type,
    'chemo_regimen': chemo_regimen,
    'tnm_stage': tnm_stage,
    'axillary_dissection': axillary_dissection,
    'perceived_recurrence_risk': perceived_recurrence_risk,
    'baseline_ghs': baseline_ghs,
    'global_health': global_health
})

os.makedirs('data', exist_ok=True)
df.to_csv('data/synthetic_data.csv', index=False)

print('Wrote data/synthetic_data.csv')
