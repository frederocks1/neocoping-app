options(contrasts = c("contr.treatment", "contr.treatment"))
# model/01_simulate_data.R
# Synthetic data generation for NEOCOPING-style CPPO modeling

set.seed(42)
n <- 219

# covariates
age <- pmax(18, pmin(85, rnorm(n, 52, 10)))
surgery_type <- factor(sample(c("mastectomy", "BCS"), n, replace = TRUE, prob = c(0.4, 0.6)))
chemo_regimen <- factor(sample(c("taxane", "anthracycline", "taxane+anthracycline"), n, replace = TRUE,
																prob = c(0.25, 0.25, 0.5)))
tnm_stage <- sample(1:4, n, replace = TRUE, prob = c(0.30, 0.35, 0.25, 0.10))
tnm_stage <- as.integer(tnm_stage)  # ensure integer, not ordered factor
axillary_dissection <- factor(sample(c("sentinel", "full_dissection"), n, replace = TRUE, prob = c(0.65, 0.35)))
perceived_recurrence_risk <- pmax(0, pmin(100, rnorm(n, 45, 20)))
baseline_ghs <- pmax(0, pmin(100, rnorm(n, 65, 20)))

# linear predictor per spec
is_mastectomy <- as.numeric(surgery_type == "mastectomy")
is_combo_chemo <- as.numeric(chemo_regimen == "taxane+anthracycline")
is_stage_IIIA <- as.numeric(tnm_stage == 4)
is_full_dissection <- as.numeric(axillary_dissection == "full_dissection")

lp <- 0.35 * baseline_ghs - 8 * is_mastectomy - 5 * is_combo_chemo - 6 * is_stage_IIIA - 4 * is_full_dissection -
			0.10 * perceived_recurrence_risk + 0.15 * age * is_mastectomy + rnorm(n, 0, 12)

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
