#!/usr/bin/env Rscript
options(contrasts = c("contr.treatment", "contr.treatment"))
cat("Running sanity checks for neocoping-calculator\n")

run_script <- function(script) {
  cat(sprintf("-> Running %s\n", script))
  out <- tryCatch({
    res <- system2("Rscript", args = script, stdout = TRUE, stderr = TRUE)
    status <- attr(res, "status")
    if (!is.null(status) && status != 0) stop(paste(res, collapse = "\n"))
    res
  }, error = function(e) stop(sprintf("Script %s failed: %s", script, e$message)))
  invisible(out)
}

# Run the pipeline scripts
run_script("model/01_simulate_data.R")
run_script("model/02_fit_model.R")

# Check expected files
expect_file <- function(path) {
  if (!file.exists(path)) stop(sprintf("Expected file not found: %s", path))
  cat(sprintf("OK: %s exists\n", path))
}

expect_file("data/synthetic_data.rds")
expect_file("data/synthetic_data.csv")
expect_file("model/fit.rds")

# Code-level checks
check_contains <- function(path, pattern) {
  txt <- paste(readLines(path, warn = FALSE), collapse = "\n")
  if (!grepl(pattern, txt, perl = TRUE)) stop(sprintf("Pattern not found in %s: %s", path, pattern))
  cat(sprintf("OK: %s contains pattern: %s\n", path, pattern))
}

check_contains("model/01_simulate_data.R", "options\\(contrasts\s*=")
check_contains("model/01_simulate_data.R", "as.integer\\(tnm_stage\\)")

check_contains("model/02_fit_model.R", "options\\(contrasts\s*=")
check_contains("model/02_fit_model.R", "ppo\s*=\s*~\s*surgery_type\s*\+\s*age")
check_contains("model/02_fit_model.R", "cppo\s*=\s*function\\(y\\)\\s*y")

check_contains("api/api.R", "MODEL_PATH\s*<-\s*\"model/fit.rds\"")
check_contains("frontend/calculator.js", "localhost:8000/predict")

cat("\nSANITY CHECKS PASSED\n")
quit(status = 0)
