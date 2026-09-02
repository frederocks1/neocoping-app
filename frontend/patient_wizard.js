const wizardFields = [
	'age', 'baseline_ghs', 'surgery_type', 'chemo_regimen', 'tnm_stage',
	'axillary_dissection', 'perceived_recurrence_risk', 'fatigue_impact',
	'pain_impact', 'emotional_distress'
];

let wizardStep = 0;

function patientField(name) {
	return document.getElementById(`patient_${name}`);
}

function syncPatientInputs() {
	wizardFields.forEach((name) => {
		const source = patientField(name);
		const target = el(name);
		if (source && target) {
			target.value = source.value;
			target.dispatchEvent(new Event('input', { bubbles: true }));
		}
	});
}

function updateWizardReadout(name, targetId, suffix) {
	const input = patientField(name);
	const output = el(targetId);
	const update = () => {
		output.textContent = `${input.value}${suffix}`;
		const minimum = Number(input.min) || 0;
		const maximum = Number(input.max) || 100;
		const percentage = ((Number(input.value) - minimum) / (maximum - minimum)) * 100;
		input.style.setProperty('--slider-fill', `${percentage}%`);
	};
	input.addEventListener('input', update);
	update();
}

function renderWizardStep() {
	document.querySelectorAll('.wizard-step').forEach((step) => {
		step.classList.toggle('active', Number(step.dataset.step) === wizardStep);
	});
	el('wizard_progress').textContent = `Step ${wizardStep + 1} of 5`;
	el('wizard_back').hidden = wizardStep === 0;
	el('wizard_next').textContent = wizardStep === 4 ? 'Start over' : (wizardStep === 3 ? 'See my estimate' : 'Next');
}

function moveResults(destination) {
	const charts = el('charts');
	if (charts.parentElement !== destination) destination.appendChild(charts);
}

function showRoute() {
	const route = window.location.hash.slice(1);
	const view = route === 'patient' ? 'patient' : (route === 'clinician' ? 'clinician' : 'home');
	['home', 'patient', 'clinician'].forEach((name) => {
		el(`${name}_view`).classList.toggle('active', name === view);
	});
	if (view === 'patient') {
		setMode('patient');
		moveResults(el('patient_result_slot'));
	} else if (view === 'clinician') {
		setMode('clinician');
		moveResults(el('app'));
	}
}

function advanceWizard() {
	if (wizardStep === 4) {
		wizardStep = 0;
		renderWizardStep();
		return;
	}
	wizardStep += 1;
	if (wizardStep === 4) {
		syncPatientInputs();
		runCalculation();
	}
	renderWizardStep();
}

el('wizard_next').addEventListener('click', advanceWizard);
el('wizard_back').addEventListener('click', () => {
	if (wizardStep > 0) wizardStep -= 1;
	renderWizardStep();
});

updateWizardReadout('baseline_ghs', 'patient_baseline_val', '');
updateWizardReadout('perceived_recurrence_risk', 'patient_perceived_val', '');
updateWizardReadout('fatigue_impact', 'patient_fatigue_val', '');
updateWizardReadout('pain_impact', 'patient_pain_val', '');
updateWizardReadout('emotional_distress', 'patient_emotion_val', '');

window.addEventListener('hashchange', showRoute);
window.addEventListener('load', () => {
	renderWizardStep();
	showRoute();
});