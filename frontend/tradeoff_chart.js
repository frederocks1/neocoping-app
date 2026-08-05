// frontend/tradeoff_chart.js
// D3 code to draw QoL posterior distribution and a simple mortality bar

function clear(sel){ const node = document.querySelector(sel); if (node) node.innerHTML = '' }

function drawQoLDistribution(levels, probs){
	clear('#qol_chart');
	const data = levels.map((lvl,i)=> ({level: lvl, prob: probs[i] || 0}));

	const width = 700, height = 240, margin = {top:20, right:20, bottom:40, left:50};
	const svg = d3.select('#qol_chart').append('svg').attr('width', width).attr('height', height);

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

function drawMortalityBar(percent){
	clear('#mortality_chart');
	const w = 700, h = 80, margin = {left:50, right:20, top:10, bottom:10};
	const svg = d3.select('#mortality_chart').append('svg').attr('width', w).attr('height', h);
	const scale = d3.scaleLinear().domain([0,100]).range([margin.left, w-margin.right]);
	svg.append('rect').attr('x', margin.left).attr('y', 30).attr('width', w-margin.left-margin.right).attr('height', 20).attr('fill','#eee');
	svg.append('rect').attr('x', margin.left).attr('y', 30).attr('width', scale(percent)-margin.left).attr('height', 20).attr('fill','#d9534f');
	svg.append('text').attr('x', w-60).attr('y', 45).text(`${percent}% mortality reduction`).attr('font-weight','600');
}

// Export for calculator to call
window.drawQoLDistribution = drawQoLDistribution;
window.drawMortalityBar = drawMortalityBar;
