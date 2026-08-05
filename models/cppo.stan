// models/cppo.stan
// CPPO-style ordinal regression with linear threshold-varying effects
// for `surgery_mast` and `age`. This implements a cumulative logit model
// where selected covariate effects vary linearly across thresholds (j).

data {
  int<lower=1> N;           // number of observations
  int<lower=2> K;           // number of ordinal outcome categories (13)
  array[N] int<lower=1, upper=K> y;

  vector[N] age;                   // continuous
  vector[N] baseline_ghs;          // continuous
  vector[N] perceived;             // continuous
  array[N] int<lower=1, upper=3> chemo; // 1..3
  array[N] int<lower=0, upper=1> surgery_mast; // 0/1
  array[N] int<lower=1, upper=4> tnm_stage;
  array[N] int<lower=0, upper=1> axillary_full;
}

transformed data {
  int J = K - 1; // number of cutpoints
  vector[J] jj_centered;
  // standardize continuous predictors so the sampler works on unit-scale coefficients
  real age_m = mean(age);
  real age_s = sd(age);
  real bl_m = mean(baseline_ghs);
  real bl_s = sd(baseline_ghs);
  real pc_m = mean(perceived);
  real pc_s = sd(perceived);
  vector[N] age_z = (age - age_m) / age_s;
  vector[N] bl_z = (baseline_ghs - bl_m) / bl_s;
  vector[N] pc_z = (perceived - pc_m) / pc_s;
  for (j in 1:J) jj_centered[j] = (j - (J+1)/2.0);
}

parameters {
  ordered[K-1] c_std; // cutpoints on the standardized-predictor scale

  real beta_baseline_std;      // coefficient of standardized baseline_ghs
  real beta_perceived_std;     // coefficient of standardized perceived
  real beta_tnm;               // treat tnm_stage as numeric
  vector[3] beta_chemo;       // chemo effects (no identifiability constraints here)
  real beta_axillary;         // effect of full dissection (vs sentinel)

  // Proportional component for surgery and age
  real beta_surgery_common;   // common effect across thresholds
  real beta_age_common_std;   // coefficient of standardized age

  // Linear slope across thresholds for partial PO (cpop-like linear constraint)
  real gamma_surgery_slope;   // multiplies centered threshold index
  real gamma_age_slope_std;   // slope for standardized age
}

model {
  // weakly informative priors (on the standardized scale for continuous predictors)
  // prior on cutpoints keeps unobserved upper categories identified
  c_std ~ normal(0, 4);
  beta_baseline_std ~ normal(0, 1);
  beta_perceived_std ~ normal(0, 1);
  beta_tnm ~ normal(0, 1);
  beta_chemo ~ normal(0, 1);
  beta_axillary ~ normal(0, 1);
  beta_surgery_common ~ normal(0, 1);
  beta_age_common_std ~ normal(0, 1);
  gamma_surgery_slope ~ normal(0, 0.5);
  gamma_age_slope_std ~ normal(0, 0.02 * age_s); // matches original normal(0, 0.02) per raw year

  // likelihood on the log scale for the observed category (numerically stable)
  for (n in 1:N) {
    real lp_common = beta_baseline_std * bl_z[n] + beta_perceived_std * pc_z[n] + beta_tnm * tnm_stage[n] + beta_chemo[chemo[n]] + beta_axillary * axillary_full[n] + beta_surgery_common * surgery_mast[n] + beta_age_common_std * age_z[n];
    real slope_n = surgery_mast[n] * gamma_surgery_slope + age_z[n] * gamma_age_slope_std;
    int yn = y[n];
    if (yn == 1) {
      target += log_inv_logit(c_std[1] - (lp_common + jj_centered[1] * slope_n));
    } else if (yn == K) {
      target += log1m_inv_logit(c_std[J] - (lp_common + jj_centered[J] * slope_n));
    } else {
      // rejects draws where threshold-varying effects make cumulative probs non-monotone
      target += log_diff_exp(
        log_inv_logit(c_std[yn] - (lp_common + jj_centered[yn] * slope_n)),
        log_inv_logit(c_std[yn - 1] - (lp_common + jj_centered[yn - 1] * slope_n)));
    }
  }
}

generated quantities {
  // raw-scale parameters (original names) so downstream consumers are unchanged
  real beta_baseline = beta_baseline_std / bl_s;
  real beta_perceived = beta_perceived_std / pc_s;
  real beta_age_common = beta_age_common_std / age_s;
  real gamma_age_slope = gamma_age_slope_std / age_s;
  vector[J] c;
  {
    real shift = beta_baseline_std * bl_m / bl_s
               + beta_perceived_std * pc_m / pc_s
               + beta_age_common_std * age_m / age_s;
    for (j in 1:J)
      c[j] = c_std[j] + shift + jj_centered[j] * (gamma_age_slope_std * age_m / age_s);
  }
}

