(function (root, factory) {
	const api = factory();
	if (typeof module === 'object' && module.exports) module.exports = api;
	root.QolResultMetrics = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
	const QUARTILES = [
		{ number: 1, label: 'lowest score band', range: '0 to <25' },
		{ number: 2, label: 'lower-middle score band', range: '25 to <50' },
		{ number: 3, label: 'upper-middle score band', range: '50 to <75' },
		{ number: 4, label: 'highest score band', range: '75 to 100' }
	];

	function clampScore(value) {
		return Math.min(100, Math.max(0, Number(value)));
	}

	function getScaleQuartile(value) {
		if (!Number.isFinite(Number(value))) throw new TypeError('QoL score must be a finite number');
		const score = clampScore(value);
		const index = score === 100 ? 3 : Math.floor(score / 25);
		return QUARTILES[index];
	}

	function getInputWarnings(patient) {
		const warnings = [];
		const age = Number(patient.age);
		const baseline = Number(patient.baseline_ghs);
		const stage = Number(patient.tnm_stage);
		if (age < 25 || age > 75) warnings.push('Age is outside the 25-75 lookup grid; the nearest supported age is used.');
		if (baseline < 30 || baseline > 90) warnings.push('Baseline QoL is outside the 30-90 lookup grid; the nearest supported value is used.');
		if (stage === 4) warnings.push('Stage IV is outside the fitted study population and is an extrapolation.');
		return warnings;
	}

	function analyzePrediction(median, credibleInterval, levels, probabilities) {
		if (!Array.isArray(levels) || !Array.isArray(probabilities) || levels.length !== probabilities.length || levels.length === 0) {
			throw new TypeError('QoL levels and probabilities must be non-empty arrays of equal length');
		}
		const numericProbabilities = probabilities.map(Number);
		const probabilitiesValid = numericProbabilities.every(value => Number.isFinite(value) && value >= 0 && value <= 1);
		const probabilitySum = numericProbabilities.reduce((total, value) => total + value, 0);
		const sumValid = probabilitiesValid && Math.abs(probabilitySum - 1) <= 0.002;

		const numericMedian = Number(median);
		const interval = credibleInterval.map(Number);
		if (!Number.isFinite(numericMedian) || interval.length !== 2 || !interval.every(Number.isFinite)) {
			throw new TypeError('Median and credible interval must contain finite numbers');
		}

		const warnings = [];
		if (numericMedian < 0 || numericMedian > 100) warnings.push('The predicted median is outside the 0-100 QoL scale and was clamped for display.');
		if (!probabilitiesValid) warnings.push('The distribution contains an invalid probability.');
		else if (!sumValid) warnings.push(`The category probabilities total ${(probabilitySum * 100).toFixed(1)}%, not 100%.`);
		if (numericMedian <= 0 || numericMedian >= 100) warnings.push('The prediction is at a scale boundary, where the indicator cannot show further change in that direction.');
		if (interval[0] <= 0 || interval[1] >= 100) warnings.push('The credible interval reaches a boundary of the QoL scale.');
		if (interval[1] - interval[0] >= 25) warnings.push('The credible interval spans at least one full score quartile, indicating substantial uncertainty.');

		return {
			displayMedian: clampScore(numericMedian),
			quartile: getScaleQuartile(numericMedian),
			probabilitySum,
			sumValid,
			warnings
		};
	}

	return { analyzePrediction, getInputWarnings, getScaleQuartile };
});