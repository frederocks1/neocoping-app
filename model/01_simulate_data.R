options(contrasts = c("contr.treatment", "contr.treatment"))
# model/01_simulate_data.R
# Synthetic data generation for NEOCOPING-style CPPO modeling

set.seed(42)
n <- 219

# covariates calibrated to NEOCOPING (Carmona-Bayonas 2021, npj Breast Cancer, Table 1)
age <- pmax(18, pmin(85, rnorm(n, 53, 11)))
surgery_type <- factor(sample(c("mastectomy", "BCS"), n, replace = TRUE, prob = c(0.42, 0.58)))
chemo_regimen <- factor(sample(c("taxane", "anthracycline", "taxane+anthracycline"), n, replace = TRUE,
														prob = c(0.25, 0.25, 0.5)))
tnm_stage <- sample(1:4, n, replace = TRUE, prob = c(0.30, 0.59, 0.10, 0.01))
tnm_stage <- as.integer(tnm_stage)  # ensure integer, not ordered factor
axillary_dissection <- factor(sample(c("sentinel", "full_dissection"), n, replace = TRUE, prob = c(0.76, 0.24)))
perceived_recurrence_risk <- pmax(0, pmin(100, rnorm(n, 45, 20)))
baseline_ghs <- pmax(0, pmin(100, rnorm(n, 71, 19)))

# linear predictor calibrated to published effects:
#  post-GHS ~ baseline - 2 (Rodriguez-Gonzalez Table 4: 71.2 -> 69.2)
#  mastectomy ~ -8 (end GHS 62 vs 70); age nonlinear, worse at extremes, amplified by mastectomy
#  perceived risk strong; TNM/ALND weak; taxane vs non-taxane ~null
is_mastectomy <- as.numeric(surgery_type == "mastectomy")
is_combo_chemo <- as.numeric(chemo_regimen == "taxane+anthracycline")
is_stage3plus <- as.numeric(tnm_stage >= 3)
is_full_dissection <- as.numeric(axillary_dissection == "full_dissection")

age_c2 <- (age - 53)^2
# +4 intercept absorbs average covariate effects so marginal post-GHS mean ~69
lp <- baseline_ghs + 4 - 8 * is_mastectomy - 0.10 * (perceived_recurrence_risk - 45) -
			3 * is_stage3plus - 2 * is_full_dissection - 1 * is_combo_chemo -
			0.010 * age_c2 - 0.008 * age_c2 * is_mastectomy + rnorm(n, 0, 13)

# Map lp to 13 ordinal QoL levels 0, 8.33, ..., 100
qol_levels <- round(seq(0, 100, length.out = 13), 2)

# clamp lp into 0-100 for mapping
lp_clamped <- pmax(0, pmin(100, lp))

# assign nearest QoL level for each lp
idx <- sapply(lp_clamped, function(x) which.min(abs(qol_levels - x)))
global_health_vals <- qol_levels[idx]

global_health <- factor(global_health_vals, levels = qol_levels, ordered = TRUE)

synthetic_data <- data.frame(
	age = age,
	surgery_type = surgery_type,
	chemo_regimen = chemo_regimen,
	tnm_stage = tnm_stage,
	axillary_dissection = axillary_dissection,
	perceived_recurrence_risk = perceived_recurrence_risk,
	baseline_ghs = baseline_ghs,
	global_health = global_health
)

dir.create("../data", showWarnings = FALSE)
dir.create("data", showWarnings = FALSE)

saveRDS(synthetic_data, file = "data/synthetic_data.rds")
write.csv(synthetic_data, file = "data/synthetic_data.csv", row.names = FALSE)

message("Synthetic data written to data/synthetic_data.rds and data/synthetic_data.csv")
