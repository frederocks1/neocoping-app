options(contrasts = c("contr.treatment", "contr.treatment"))
# model/02_fit_model.R
# Fit Bayesian CPPO model using rmsb::blrm() and save fit.rds

library(rmsb)

## locate synthetic data (try common paths)
possible_paths <- c("data/synthetic_data.rds", "../data/synthetic_data.rds")
data_path <- NULL
for (p in possible_paths) {
	if (file.exists(p)) { data_path <- p; break }
}
if (is.null(data_path)) stop("Could not find data/synthetic_data.rds; run model/01_simulate_data.R first")

synthetic_data <- readRDS(data_path)

# Ensure tnm_stage is integer not ordered factor
if (!is.integer(synthetic_data$tnm_stage)) synthetic_data$tnm_stage <- as.integer(synthetic_data$tnm_stage)

# Fit per provided blrm() call
fit <- blrm(
	global_health ~ chemo_regimen + tnm_stage + axillary_dissection +
		perceived_recurrence_risk + age * surgery_type +
		baseline_ghs,
	ppo  = ~ surgery_type + age,
	cppo = function(y) y,
	data = synthetic_data
)

# Save fit — place in model/ directory
dir.create("model", showWarnings = FALSE)
saveRDS(fit, file = "model/fit.rds")
message("Model fit saved to model/fit.rds")

