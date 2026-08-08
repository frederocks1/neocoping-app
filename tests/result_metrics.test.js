const test = require('node:test');
const assert = require('node:assert/strict');

const { analyzePrediction, getInputWarnings, getScaleQuartile } = require('../frontend/result_metrics.js');

test('assigns exact 0-100 scale quartile boundaries', () => {
	assert.equal(getScaleQuartile(0).number, 1);
	assert.equal(getScaleQuartile(24.999).number, 1);
	assert.equal(getScaleQuartile(25).number, 2);
	assert.equal(getScaleQuartile(50).number, 3);
	assert.equal(getScaleQuartile(75).number, 4);
	assert.equal(getScaleQuartile(100).number, 4);
});

test('accepts lookup rounding and verifies probability summation', () => {
	const probabilities = [0.00029, 0.00178, 0.00587, 0.00561, 0.01747, 0.06638, 0.16032, 0.25578, 0.28114, 0.11321, 0.06844, 0.0142, 0.00952];
	const result = analyzePrediction(61.76, [57.22, 65.97], Array.from({ length: 13 }), probabilities);

	assert.equal(result.quartile.number, 3);
	assert.equal(result.sumValid, true);
	assert.ok(Math.abs(result.probabilitySum - 1) < 0.0001);
	assert.deepEqual(result.warnings, []);
});

test('highlights malformed probability totals', () => {
	const result = analyzePrediction(50, [45, 55], [0, 50, 100], [0.2, 0.2, 0.2]);

	assert.equal(result.sumValid, false);
	assert.match(result.warnings[0], /60.0%/);
});

test('highlights scale boundaries and broad uncertainty', () => {
	const result = analyzePrediction(100, [0, 100], [0, 50, 100], [0.1, 0.2, 0.7]);

	assert.equal(result.quartile.number, 4);
	assert.equal(result.warnings.length, 3);
	assert.ok(result.warnings.some(message => message.includes('scale boundary')));
	assert.ok(result.warnings.some(message => message.includes('full score quartile')));
});

test('highlights inputs outside the fitted lookup support', () => {
	const warnings = getInputWarnings({ age: 85, baseline_ghs: 0, tnm_stage: 4 });

	assert.equal(warnings.length, 3);
	assert.ok(warnings.some(message => message.includes('25-75 lookup grid')));
	assert.ok(warnings.some(message => message.includes('30-90 lookup grid')));
	assert.ok(warnings.some(message => message.includes('Stage IV')));
	assert.deepEqual(getInputWarnings({ age: 52, baseline_ghs: 65, tnm_stage: 2 }), []);
});

test('rejects mismatched categories and non-finite scores', () => {
	assert.throws(() => analyzePrediction(50, [40, 60], [0, 100], [1]), /equal length/);
	assert.throws(() => getScaleQuartile(Number.NaN), /finite number/);
});