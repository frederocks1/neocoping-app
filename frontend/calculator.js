// frontend/calculator.js
// Collect inputs, POST to API, and render charts via tradeoff_chart.js

const API_URL = '/predict';

function el(id){ return document.getElementById(id) }

// update range labels
el('perceived_recurrence_risk').addEventListener('input', (e)=> el('perceived_val').innerText = e.target.value)
el('baseline_ghs').addEventListener('input', (e)=> el('baseline_val').innerText = e.target.value)

let _debounceTimer;
function scheduleCalculation(){ clearTimeout(_debounceTimer); _debounceTimer = setTimeout(runCalculation, 300); }

// fire on any control change; button still works as an explicit trigger
['age','surgery_type','chemo_regimen','tnm_stage','axillary_dissection',
 'perceived_recurrence_risk','baseline_ghs'].forEach(id => el(id).addEventListener('input', scheduleCalculation));
['surgery_type','chemo_regimen','tnm_stage','axillary_dissection'].forEach(id => el(id).addEventListener('change', scheduleCalculation));

document.getElementById('calculate').addEventListener('click', runCalculation);

async function runCalculation(){
	const payload = {
		age: Number(el('age').value),
		surgery_type: el('surgery_type').value,
		chemo_regimen: el('chemo_regimen').value,
		tnm_stage: Number(el('tnm_stage').value),
		axillary_dissection: el('axillary_dissection').value,
		perceived_recurrence_risk: Number(el('perceived_recurrence_risk').value),
		baseline_ghs: Number(el('baseline_ghs').value)
	};

	try {
		const resp = await fetch(API_URL, {
			method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload)
		});
		const data = await resp.json();
		if (!data.ok) {
			document.getElementById('summary').innerText = 'API error: ' + (data.message || JSON.stringify(data));
			return;
		}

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

		const isStageIV = payload.tnm_stage === 4;
		const warning = document.getElementById('stage4-warning');
		if (warning) warning.style.display = isStageIV ? 'block' : 'none';

		// Update summary
		const median = Number(data.median).toFixed(1);
		const ci_lo = Number(data.credible_interval[0]).toFixed(1);
		const ci_hi = Number(data.credible_interval[1]).toFixed(1);
		const summaryText = `Predicted global health status at end of adjuvant chemotherapy: ${median}/100 (95% CI ${ci_lo}\u2013${ci_hi}). ${payload.chemo_regimen} is associated with approximately ${mort_reduction}% absolute mortality reduction.`;
		document.getElementById('summary').innerText = summaryText;

		// draw simple mortality display
		if (typeof drawMortalityBar === 'function') drawMortalityBar(mort_reduction);

	} catch (err) {
		document.getElementById('summary').innerText = 'Request failed: ' + err;
	}
}

// trigger initial calculation on load
window.addEventListener('load', runCalculation)
