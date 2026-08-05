# api/api.R
# Plumber API placeholder. Full implementation will be added in task 4.

library(plumber)
library(jsonlite)

# Load model at startup (do not refit per request)
MODEL_PATH <- "model/fit.rds"
fit_obj <- NULL
model_loaded <- FALSE
if (file.exists(MODEL_PATH)) {
  try({
    fit_obj <- readRDS(MODEL_PATH)
    model_loaded <- TRUE
  }, silent = TRUE)
}

qol_levels <- round(seq(0, 100, length.out = 13), 2)

summarize_draws_to_probs <- function(draws, levels = qol_levels) {
  # draws: numeric vector of predicted QoL values (matching levels)
  tabs <- table(factor(draws, levels = levels))
  probs <- as.numeric(tabs) / sum(tabs)
  names(probs) <- as.character(levels)
  median_val <- as.numeric(stats::median(draws))
  ci <- as.numeric(stats::quantile(draws, probs = c(0.025, 0.975)))
  list(probabilities = probs, median = median_val, ci = ci)
}

# Attempt to produce posterior predictive draws for a single-row newdata
predict_posterior_draws <- function(fit, newdata, draws = 2000) {
  # Try multiple strategies depending on available methods
  # 1) predict(..., type = "posterior")
  res <- NULL
  try({
    res_pred <- tryCatch({
      predict(fit, newdata = newdata, type = "posterior", draws = draws)
    }, error = function(e) NULL)
    if (!is.null(res_pred)) {
      # assume returns matrix of draws with values equal to qol levels or indices
      if (is.matrix(res_pred) || is.data.frame(res_pred)) {
        # pick first column if matrix(draws x 1)
        vec <- as.numeric(res_pred[,1])
      } else vec <- as.numeric(res_pred)
      return(vec)
    }
  }, silent = TRUE)

  # 2) If fit contains coefficients and residual sd, approximate draws from Normal(lp, sd)
  try({
    coefs <- NULL
    if (!is.null(fit$coef)) coefs <- fit$coef
    if (is.null(coefs) && !is.null(coef(fit))) coefs <- coef(fit)
    if (!is.null(coefs)) {
      # construct linear predictor using names that match newdata
      # This is a heuristic fallback and may not match complex model encodings
      lp <- 0
      for (nm in names(coefs)) {
        if (nm == "(Intercept)") { lp <- lp + coefs[nm]; next }
        if (nm %in% names(newdata)) {
          lp <- lp + coefs[nm] * as.numeric(newdata[[nm]])
        }
      }
      sd <- if (!is.null(fit$sigma)) fit$sigma else if (!is.null(fit$scale)) fit$scale else 12
      draws_vec <- rnorm(draws, mean = lp, sd = sd)
      draws_vec <- pmax(0, pmin(100, draws_vec))
      # map to nearest qol_levels
      idx <- sapply(draws_vec, function(x) qol_levels[which.min(abs(qol_levels - x))])
      return(idx)
    }
  }, silent = TRUE)

  stop("Model does not expose a supported posterior prediction method; refit/export with compatible predict() or provide posterior draws.")
}

#* Health check and model metadata
#* @get /health
function(req, res){
  if (!model_loaded) {
    res$status <- 503
    return(list(ok = FALSE, message = "Model not loaded; run model/02_fit_model.R to create model/fit.rds"))
  }
  list(ok = TRUE, model = "blrm_cppo", levels = qol_levels)
}

#* Predict posterior QoL distribution for a patient profile
#* @post /predict
#* @parser json
function(req, res){
  if (!model_loaded) {
    res$status <- 503
    return(list(ok = FALSE, message = "Model not loaded"))
  }
  body <- tryCatch(fromJSON(req$postBody), error = function(e) NULL)
  if (is.null(body)) {
    res$status <- 400
    return(list(ok = FALSE, message = "Invalid JSON body"))
  }

  # Expected covariates
  expected <- c("age", "surgery_type", "chemo_regimen", "tnm_stage", "axillary_dissection",
                "perceived_recurrence_risk", "baseline_ghs")
  missing <- setdiff(expected, names(body))
  if (length(missing) > 0) {
    res$status <- 400
    return(list(ok = FALSE, message = paste("Missing fields:", paste(missing, collapse = ", "))))
  }

  newdata <- data.frame(
    age = as.numeric(body$age),
    surgery_type = factor(body$surgery_type, levels = c("mastectomy", "BCS")),
    chemo_regimen = factor(body$chemo_regimen, levels = c("taxane", "anthracycline", "taxane+anthracycline")),
    tnm_stage = as.integer(body$tnm_stage),
    axillary_dissection = factor(body$axillary_dissection, levels = c("sentinel", "full_dissection")),
    perceived_recurrence_risk = as.numeric(body$perceived_recurrence_risk),
    baseline_ghs = as.numeric(body$baseline_ghs)
  )

  draws <- tryCatch(predict_posterior_draws(fit_obj, newdata), error = function(e) NULL)
  if (is.null(draws)) {
    res$status <- 500
    return(list(ok = FALSE, message = "Failed to generate posterior draws"))
  }

  summary <- summarize_draws_to_probs(draws)
  list(ok = TRUE, qol_distribution = summary$probabilities, levels = qol_levels, median = summary$median,
       credible_interval = summary$ci)
}
