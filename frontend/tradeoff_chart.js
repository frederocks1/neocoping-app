// frontend/tradeoff_chart.js
// D3 code to draw QoL posterior distribution and a simple mortality bar

function clear(sel){ const node = document.querySelector(sel); if (node) node.innerHTML = '' }

function drawQoLDistribution(levels, probs){
	clear('#qol_chart');
	const data = levels.map((lvl,i)=> ({level: lvl, prob: probs[i] || 0}));

	const width = 560, height = 240, margin = {top:20, right:16, bottom:40, left:46};
	const svg = d3.select('#qol_chart').append('svg')
		.attr('viewBox', `0 0 ${width} ${height}`)
		.attr('width', '100%')
		.style('display', 'block');

	const x = d3.scaleBand().domain(data.map(d=>d.level)).range([margin.left, width-margin.right]).padding(0.1);
	const y = d3.scaleLinear().domain([0, d3.max(data, d=>d.prob)]).nice().range([height-margin.bottom, margin.top]);

	svg.append('g').selectAll('rect').data(data).join('rect')
		.attr('x', d=>x(d.level))
		.attr('y', d=>y(d.prob))
		.attr('width', x.bandwidth())
		.attr('height', d=> y(0)-y(d.prob))
		.attr('fill', '#2a9fd6');

	svg.append('g').attr('transform', `translate(0,${height-margin.bottom})`)
		.call(d3.axisBottom(x).tickValues(x.domain().filter((d,i)=> i%1===0)).tickFormat(d=>d));

	svg.append('g').attr('transform', `translate(${margin.left},0)`)
		.call(d3.axisLeft(y).tickFormat(d3.format('.0%')));

	svg.append('text').attr('x', width/2).attr('y', 14).attr('text-anchor', 'middle').text('Posterior QoL distribution');
}

function drawQoLIndicator(median, credibleInterval){
	clear('#qol_indicator_chart');
	const container = document.querySelector('#qol_indicator_chart');
	const width = Math.max(320, Math.min(560, container.clientWidth || 560));
	const height = 92, margin = {left:16, right:16};
	const score = Math.min(100, Math.max(0, Number(median)));
	const ciLow = Math.min(100, Math.max(0, Number(credibleInterval[0])));
	const ciHigh = Math.min(100, Math.max(0, Number(credibleInterval[1])));
	const scale = d3.scaleLinear().domain([0, 100]).range([margin.left, width-margin.right]);
	const svg = d3.select('#qol_indicator_chart').append('svg')
		.attr('viewBox', `0 0 ${width} ${height}`)
		.attr('width', '100%')
		.style('display', 'block');

	svg.append('text').attr('x', margin.left).attr('y', 14).attr('font-weight', '600').text('Predicted median QoL');
	svg.append('text').attr('x', width-margin.right).attr('y', 14).attr('text-anchor', 'end').attr('font-weight', '600').text(`${score.toFixed(1)} / 100`);
	svg.append('rect').attr('x', margin.left).attr('y', 28).attr('width', width-margin.left-margin.right).attr('height', 20).attr('fill','#eee');
	svg.append('rect').attr('x', margin.left).attr('y', 28).attr('width', Math.max(0, scale(score)-margin.left)).attr('height', 20).attr('fill','#2a9fd6');
	[25, 50, 75].forEach(value => svg.append('line')
		.attr('x1', scale(value)).attr('x2', scale(value)).attr('y1', 28).attr('y2', 48)
		.attr('stroke', '#fff').attr('stroke-opacity', 0.8));
	svg.append('line').attr('x1', scale(ciLow)).attr('x2', scale(ciHigh)).attr('y1', 61).attr('y2', 61).attr('stroke', '#555').attr('stroke-width', 2);
	[ciLow, ciHigh].forEach(value => svg.append('line')
		.attr('x1', scale(value)).attr('x2', scale(value)).attr('y1', 56).attr('y2', 66).attr('stroke', '#555').attr('stroke-width', 2));
	svg.append('circle').attr('cx', scale(score)).attr('cy', 61).attr('r', 4).attr('fill', '#2a9fd6');
	svg.append('text').attr('x', margin.left).attr('y', 82).attr('font-size', 11).attr('fill', '#666').text('0');
	svg.append('text').attr('x', width-margin.right).attr('y', 82).attr('text-anchor', 'end').attr('font-size', 11).attr('fill', '#666').text('100');
	svg.append('text').attr('x', width/2).attr('y', 82).attr('text-anchor', 'middle').attr('font-size', 11).attr('fill', '#666').text(`95% credible interval ${ciLow.toFixed(1)}-${ciHigh.toFixed(1)}`);
}

function drawMortalityBar(percent, title = 'Approximate 10-year absolute mortality reduction'){
	clear('#mortality_chart');
	const container = document.querySelector('#mortality_chart');
	const w = Math.max(320, Math.min(560, container.clientWidth || 560));
	const h = 82, margin = {left:16, right:16, top:10, bottom:10};
	const svg = d3.select('#mortality_chart').append('svg')
		.attr('viewBox', `0 0 ${w} ${h}`)
		.attr('width', '100%')
		.style('display', 'block');
	const scale = d3.scaleLinear().domain([0,100]).range([margin.left, w-margin.right]);
	svg.append('text').attr('x', margin.left).attr('y', 14).attr('font-weight', '600').attr('font-size', 13).text(title);
	svg.append('rect').attr('x', margin.left).attr('y', 28).attr('width', w-margin.left-margin.right).attr('height', 20).attr('fill','#eee');
	svg.append('rect').attr('x', margin.left).attr('y', 28).attr('width', scale(percent)-margin.left).attr('height', 20).attr('fill','#d9534f');
	svg.append('text').attr('x', margin.left).attr('y', 68).attr('fill', '#555').attr('font-weight','600').attr('font-size', 13).text(`${percent}% mortality reduction`);
}

// Export for calculator to call
window.drawQoLDistribution = drawQoLDistribution;
window.drawQoLIndicator = drawQoLIndicator;
window.drawMortalityBar = drawMortalityBar;
