// Draws the two dashboard charts with Chart.js (served locally from static/vendor).
(function () {
  "use strict";
  var source = document.getElementById("chart-data");
  if (!source || typeof Chart === "undefined") return;
  var data = JSON.parse(source.textContent);
  var css = getComputedStyle(document.documentElement);
  var color = function (name) { return css.getPropertyValue(name).trim(); };
  Chart.defaults.color = color("--muted");
  Chart.defaults.borderColor = color("--line");
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;

  var labels = Object.keys(data.results);
  var values = labels.map(function (k) { return data.results[k]; });
  new Chart(document.getElementById("resultsChart"), {
    type: "doughnut",
    data: {
      labels: labels,
      datasets: [{ data: values, borderWidth: 2, borderColor: color("--panel"),
        backgroundColor: [color("--good"), color("--bad"), color("--muted"), color("--warn"), color("--error"),
          color("--line")] }]
    },
    options: { maintainAspectRatio: false, cutout: "62%", plugins: { legend: { position: "right" } } }
  });

  new Chart(document.getElementById("monthlyChart"), {
    type: "bar",
    data: {
      labels: data.labels,
      datasets: [
        { label: "Test cases", data: data.cases, backgroundColor: color("--accent"), borderRadius: 4 },
        { label: "Test plans", data: data.plans, backgroundColor: color("--accent-2"), borderRadius: 4 }
      ]
    },
    options: { maintainAspectRatio: false, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } }
  });
})();
