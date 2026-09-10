// frontend/calculator.js
// Collect inputs, POST to API, and render charts via tradeoff_chart.js

const API_URL = '/predict';
const FEEDBACK_URL = '/feedback';
const CALIBRATION_STATE_URL = '/calibration/state';
const CALIBRATION_MANUAL_URL = '/calibration/run-manual';
const CALIBRATION_SUMMARY_URL = '/calibration/summary';
const CLINICAL_CONTEXT_FIELDS = [
	'tumor_size', 'positive_nodes', 'tumor_grade', 'hormone_receptor', 'her2_status',
	'genomic_risk', 'endocrine_therapy', 'her2_targeted_therapy', 'radiotherapy_plan'
];

function el(id){ return document.getElementById(id) }

let interfaceMode = 'clinician';
let latestPrediction = null;
let latestCalibrationState = null;
const touchedClinicalFields = new Set();

// update range labels
el('perceived_recurrence_risk').addEventListener('input', (e)=> el('perceived_val').innerText = e.target.value)
el('baseline_ghs').addEventListener('input', (e)=> el('baseline_val').innerText = e.target.value)
el('fatigue_impact').addEventListener('input', (e)=> el('fatigue_val').innerText = e.target.value)
el('pain_impact').addEventListener('input', (e)=> el('pain_val').innerText = e.target.value)
el('emotional_distress').addEventListener('input', (e)=> el('emotion_val').innerText = e.target.value)

function setMode(mode){
	interfaceMode = mode;
	el('manual_update_row').style.display = mode === 'clinician' ? 'block' : 'none';
	renderExplainability();
}

let _debounceTimer;
function scheduleCalculation(){ clearTimeout(_debounceTimer); _debounceTimer = setTimeout(runCalculation, 300); }

// fire on any control change; button still works as an explicit trigger
['age','surgery_type','chemo_regimen','tnm_stage','axillary_dissection',
 'perceived_recurrence_risk','baseline_ghs','fatigue_impact','pain_impact','emotional_distress'].forEach(id => el(id).addEventListener('input', scheduleCalculation));
['surgery_type','chemo_regimen','tnm_stage','axillary_dissection'].forEach(id => el(id).addEventListener('change', scheduleCalculation));
CLINICAL_CONTEXT_FIELDS.forEach(id => el(id).addEventListener('change', () => { touchedClinicalFields.add(id); scheduleCalculation(); }));

document.getElementById('calculate').addEventListener('click', runCalculation);
el('submit_feedback').addEventListener('click', submitFeedback);
el('run_manual_update').addEventListener('click', runManualUpdate);
el('refresh_calibration_summary').addEventListener('click', refreshCalibrationSummary);

function formatCalibrationState(state){
	if (!state || !state.enabled) return 'No active calibration update has been applied yet.';
	const metrics = state.metrics || {};
	return `Last update used ${state.n_events} events. MAE ${Number(metrics.pre_mae).toFixed(2)} -> ${Number(metrics.post_mae).toFixed(2)}.`;
}

async function refreshCalibrationState(){
	try {
		const resp = await fetch(CALIBRATION_STATE_URL);
		const data = await resp.json();
		if (resp.ok && data.ok) {
			latestCalibrationState = data.state;
			el('manual_update_status').innerText = formatCalibrationState(latestCalibrationState);
		}
	} catch (_err) {
		el('manual_update_status').innerText = 'Calibration status is unavailable.';
	}
}

function formatNumber(value, digits = 2){
	if (value === null || value === undefined || !Number.isFinite(Number(value))) return 'n/a';
	return Number(value).toFixed(digits);
}

async function refreshCalibrationSummary(){
	el('calibration_summary_status').innerText = 'Loading calibration summary...';
	try {
		const resp = await fetch(CALIBRATION_SUMMARY_URL);
		const data = await resp.json();
		if (!resp.ok || !data.ok) {
			el('calibration_summary_status').innerText = 'Calibration summary is unavailable right now.';
			return;
		}
		const readiness = data.ready_for_scheduled_recalibration ? 'Ready for scheduled update' : 'Not ready yet';
		el('calibration_summary_status').innerText =
			`Events: ${data.events}, Scored: ${data.scored_events}, MAE: ${formatNumber(data.mean_absolute_error)}, Bias: ${formatNumber(data.mean_bias)}, Status: ${readiness}.`;
	} catch (_err) {
		el('calibration_summary_status').innerText = 'Calibration summary request failed.';
	}
}

async function runManualUpdate(){
	el('manual_update_status').innerText = 'Running manual update...';
	try {
		const resp = await fetch(CALIBRATION_MANUAL_URL, {
			method: 'POST',
			headers: {'Content-Type':'application/json'},
			body: JSON.stringify({ min_events: 30 })
		});
		const data = await resp.json();
		if (!resp.ok || !data.ok) {
			el('manual_update_status').innerText = data.message || 'Manual update could not be completed.';
			return;
		}
		latestCalibrationState = data.state;
		el('manual_update_status').innerText = `Manual update completed. ${formatCalibrationState(latestCalibrationState)}`;
		await refreshCalibrationSummary();
		await runCalculation();
	} catch (err) {
		el('manual_update_status').innerText = 'Manual update request failed: ' + err;
	}
}

function getPayload(){
	return {
		age: Number(el('age').value),
		surgery_type: el('surgery_type').value,
		chemo_regimen: el('chemo_regimen').value,
		tnm_stage: Number(el('tnm_stage').value),
		axillary_dissection: el('axillary_dissection').value,
		perceived_recurrence_risk: Number(el('perceived_recurrence_risk').value),
		baseline_ghs: Number(el('baseline_ghs').value),
		fatigue_impact: Number(el('fatigue_impact').value),
		pain_impact: Number(el('pain_impact').value),
		emotional_distress: Number(el('emotional_distress').value)
	};
}

function getClinicalContext(){
	return Object.fromEntries(CLINICAL_CONTEXT_FIELDS.map(id => [id, el(id).value]));
}

function renderMortalityExtrapolation(context, coreEstimate){
	const panel = el('mortality_extrapolation');
	if (!panel) return;
	const selected = Object.entries(context).filter(([name]) => touchedClinicalFields.has(name));
	if (selected.length === 0) {
		panel.innerHTML = `<strong>Core chemotherapy estimate only:</strong> ${coreEstimate} percentage points is a stage-and-regimen lookup. Add clinical details to document factors that a validated survival model must incorporate.`;
		return;
	}
	const labels = {
		tumor_size: 'tumor size', positive_nodes: 'positive-node burden', tumor_grade: 'tumor grade',
		hormone_receptor: 'hormone-receptor status', her2_status: 'HER2 status', genomic_risk: 'genomic-risk result',
		endocrine_therapy: 'endocrine-therapy plan', her2_targeted_therapy: 'HER2-targeted-therapy plan',
		radiotherapy_plan: 'radiotherapy plan'
	};
	const factorList = selected.map(([name]) => labels[name]).join(', ');
	const radiationNote = context.radiotherapy_plan === 'whole_breast'
		? 'Whole-breast radiotherapy after breast-conserving surgery has randomized evidence of lower recurrence and lower 15-year breast-cancer mortality, but that result cannot be added numerically to this 10-year chemotherapy lookup.'
		: context.radiotherapy_plan === 'chest_wall' || context.radiotherapy_plan === 'regional_nodes'
			? 'Postmastectomy or regional-node radiotherapy can reduce recurrence and mortality in selected higher-risk groups, but requires treatment-specific risk modeling.'
			: '';
	panel.innerHTML = `<strong>Extrapolated scenario in use:</strong> The displayed ${coreEstimate} percentage-point figure remains the core chemotherapy lookup. It has not been recalibrated for ${factorList}. Combining these factors into a single mortality percentage would be an unvalidated extrapolation and must not guide treatment decisions. ${radiationNote} Use a validated survival model and multidisciplinary clinical review for an individual estimate.`;
}

function renderExplainability(){
	const explain = el('explainability');
	if (!latestPrediction || !latestPrediction.explainability){
		explain.innerText = 'Explainability details will appear after a calculation.';
		return;
	}
	const meta = latestPrediction.explainability;
	const adjusted = meta.adjusted_prediction;
	const base = meta.base_prediction;
	if (interfaceMode === 'patient'){
		const trend = meta.total_adjustment_points < 0 ? 'lowered' : (meta.total_adjustment_points > 0 ? 'increased' : 'did not change');
		explain.innerHTML = `<strong>How to read this:</strong> Your optional symptom check-in ${trend} the estimate by ${Math.abs(meta.total_adjustment_points).toFixed(1)} points. This helps personalize the estimate while the core model remains based on treatment and baseline health.`;
		return;
	}
	const effects = (meta.adjustments || []).map(item => `<li>${item.label}: value ${item.value}, weight ${item.weight_per_point}, effect ${item.effect_points}</li>`).join('');
	const calibrationLayer = meta.calibration_layer || { applied: false, delta_points: 0 };
	const calibrationLine = calibrationLayer.applied
		? `Calibration layer applied: yes (${Number(calibrationLayer.delta_points).toFixed(1)} points).`
		: 'Calibration layer applied: no (base+symptom prediction only).';
	explain.innerHTML = `<strong>Model version:</strong> ${meta.model_version}<br><strong>Prediction ID:</strong> ${meta.prediction_id}<br><strong>Base median:</strong> ${base.median.toFixed(1)} (95% CI ${base.credible_interval[0].toFixed(1)}-${base.credible_interval[1].toFixed(1)})<br><strong>Adjustment total:</strong> ${meta.total_adjustment_points.toFixed(1)}<br><strong>Adjusted median:</strong> ${adjusted.median.toFixed(1)} (95% CI ${adjusted.credible_interval[0].toFixed(1)}-${adjusted.credible_interval[1].toFixed(1)})<br><strong>${calibrationLine}</strong><ul>${effects || '<li>No optional symptom adjustments applied.</li>'}</ul>`;
}

async function submitFeedback(){
	if (!latestPrediction || !latestPrediction.explainability){
		el('feedback_status').innerText = 'Run a calculation first to create a prediction ID.';
		return;
	}
	const body = {
		prediction_id: latestPrediction.explainability.prediction_id,
		interface_mode: interfaceMode,
		observed_qol: Number(el('observed_qol').value),
		follow_up_months: Number(el('follow_up_months').value),
		fatigue_impact: Number(el('fatigue_impact').value),
		pain_impact: Number(el('pain_impact').value),
		emotional_distress: Number(el('emotional_distress').value),
		predicted_median: Number(latestPrediction.median),
		model_version: latestPrediction.explainability.model_version
	};
	try {
		const resp = await fetch(FEEDBACK_URL, {
			method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body)
		});
		const data = await resp.json();
		if (!resp.ok || !data.ok) {
			el('feedback_status').innerText = 'Feedback could not be submitted.';
			return;
		}
		el('feedback_status').innerText = 'Feedback recorded. Thank you.';
	} catch (err) {
		el('feedback_status').innerText = 'Feedback request failed: ' + err;
		return;
	}
	await refreshCalibrationSummary();
}

async function runCalculation(){
	const payload = getPayload();

	try {
		const resp = await fetch(API_URL, {
			method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload)
		});
		const data = await resp.json();
		if (!data.ok) {
			document.getElementById('summary').innerText = 'API error: ' + (data.message || JSON.stringify(data));
			return;
		}
		latestPrediction = data;

		const probs = Object.values(data.qol_distribution).map(Number);
		const levels = data.levels;
		// Draw QoL distribution
		if (typeof drawQoLDistribution === 'function') drawQoLDistribution(levels, probs);
		const resultMetrics = QolResultMetrics.analyzePrediction(data.median, data.credible_interval, levels, probs);
		const cornerWarnings = resultMetrics.warnings.concat(QolResultMetrics.getInputWarnings(payload));
		if (typeof drawQoLIndicator === 'function') drawQoLIndicator(resultMetrics.displayMedian, data.credible_interval);

		const quartile = resultMetrics.quartile;
		const details = el('qol_indicator_details');
		const quartileText = document.createElement('p');
		quartileText.innerHTML = `<strong>Scale quartile ${quartile.number}:</strong> ${quartile.label} (${quartile.range}). This divides the 0-100 QoL scale into four equal bands; it is not a population ranking.`;
		const sumText = document.createElement('p');
		sumText.className = resultMetrics.sumValid ? 'check-pass' : 'check-warning';
		sumText.textContent = `Distribution check: ${(resultMetrics.probabilitySum * 100).toFixed(1)}% across ${probs.length} outcome categories${resultMetrics.sumValid ? ' (passes)' : ' (review required)'}.`;
		const cornerText = document.createElement('p');
		cornerText.className = cornerWarnings.length ? 'check-warning' : 'check-pass';
		cornerText.textContent = cornerWarnings.length
			? `Corner-case checks: ${cornerWarnings.join(' ')}`
			: 'Corner-case checks: no scale-boundary, malformed-distribution, or broad-uncertainty condition detected.';
		details.replaceChildren(quartileText, sumText, cornerText);

		// 10-yr absolute survival benefit: EBCTCG 2012/2019 Lancet, scaled by baseline stage risk
		// Stage IV values are mathematical extrapolations only — outside training data scope
		const mortality_lookup = {
			'taxane':               {1:1, 2:3, 3:6,  4:10},
			'anthracycline':        {1:2, 2:4, 3:7,  4:11},
			'taxane+anthracycline': {1:3, 2:6, 3:11, 4:17}
		};
		const mort_reduction = (mortality_lookup[payload.chemo_regimen] || {})[payload.tnm_stage] || 0;
		const clinicalContext = getClinicalContext();
		renderMortalityExtrapolation(clinicalContext, mort_reduction);

		const isStageIV = payload.tnm_stage === 4;
		const warning = document.getElementById('stage4-warning');
		if (warning) warning.style.display = isStageIV ? 'block' : 'none';

		// Update summary
		const median = Number(data.median).toFixed(1);
		const ci_lo = Number(data.credible_interval[0]).toFixed(1);
		const ci_hi = Number(data.credible_interval[1]).toFixed(1);
		const summaryText = interfaceMode === 'patient'
			? `Estimated quality-of-life score after treatment: ${median}/100 (likely range ${ci_lo}–${ci_hi}). For your selected treatment profile, the estimated absolute reduction in breast cancer deaths over 10 years is about ${mort_reduction} percentage points.`
			: `Predicted global health status at end of adjuvant chemotherapy: ${median}/100 (95% CI ${ci_lo}\u2013${ci_hi}). ${payload.chemo_regimen} is associated with approximately ${mort_reduction}% absolute mortality reduction.`;
		document.getElementById('summary').innerText = summaryText;
		const patientResultIntro = el('patient_result_intro');
		if (patientResultIntro) {
			patientResultIntro.innerHTML = interfaceMode === 'patient'
				? `<p><strong>What the quality-of-life score means:</strong> This 0 to 100 score is a snapshot of everyday wellbeing after treatment, including how you feel physically and emotionally and how easily you can do usual activities. Higher scores mean better overall wellbeing. It is not a score for how serious the cancer is or a prediction of whether cancer will return.</p><p><strong>What “likely range” means:</strong> ${median} is the middle estimate. The range from ${ci_lo} to ${ci_hi} shows where the scores of many similar people may fall. It reflects uncertainty because people and their experiences of treatment differ.</p><p><strong>What “absolute mortality reduction” means:</strong> Over 10 years, this treatment plan is associated with about ${mort_reduction} fewer deaths from breast cancer for every 100 similar people, compared with not having this chemotherapy. This is a group-level comparison, not your personal chance of dying or surviving. Your individual benefit also depends on details such as the biology of your cancer and other health conditions.</p>`
				: '';
		}
		renderExplainability();

		// draw simple mortality display
		if (typeof drawMortalityBar === 'function') drawMortalityBar(mort_reduction, 'Core 10-year chemotherapy-associated mortality reduction');

	} catch (err) {
		document.getElementById('summary').innerText = 'Request failed: ' + err;
	}
}

// trigger initial calculation on load
window.addEventListener('load', () => {
	setMode('clinician');
	refreshCalibrationState();
	refreshCalibrationSummary();
	runCalculation();
})
