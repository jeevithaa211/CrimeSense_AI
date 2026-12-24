/**
 * CrimeSense AI — Chart.js Visualization Registry
 */
window.CrimeCharts = (function () {
  const registry = {};

  const PALETTE = [
    "#38bdf8", "#14b8a6", "#f59e0b", "#a855f7", "#f43f5e",
    "#22c55e", "#6366f1", "#ec4899", "#06b6d4", "#eab308"
  ];

  if (window.Chart) {
    Chart.defaults.color = "#94a3b8";
    Chart.defaults.borderColor = "rgba(148, 163, 184, 0.12)";
    Chart.defaults.font.family = "'Inter', sans-serif";
  }

  function render(canvasId, config) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return null;
    if (registry[canvasId]) {
      registry[canvasId].destroy();
    }
    registry[canvasId] = new Chart(canvas.getContext("2d"), config);
    return registry[canvasId];
  }

  function renderDashboard(summary, forecast2027Monthly) {
    // 1. Historical Monthly Line Chart
    const mSeries = summary.monthly_series || [];
    render("dashMonthlyChart", {
      type: "line",
      data: {
        labels: mSeries.map((d) => d.year_month),
        datasets: [
          {
            label: "Recorded Incidents",
            data: mSeries.map((d) => d.count),
            borderColor: "#38bdf8",
            backgroundColor: "rgba(56, 189, 248, 0.15)",
            borderWidth: 2.5,
            pointRadius: 3.5,
            pointBackgroundColor: "#2dd4bf",
            tension: 0.32,
            fill: true,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true } },
      },
    });

    // 2. Category Doughnut Chart
    const cats = summary.category_distribution || [];
    render("dashCategoryChart", {
      type: "doughnut",
      data: {
        labels: cats.map((c) => c.crime_type),
        datasets: [
          {
            data: cats.map((c) => c.count),
            backgroundColor: cats.map((_, i) => PALETTE[i % PALETTE.length]),
            borderColor: "#0a1224",
            borderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "60%",
        plugins: {
          legend: { position: "right", labels: { boxWidth: 12, font: { size: 11 } } },
        },
      },
    });

    // 3. Area Horizontal Bar Chart
    const areas = (summary.area_distribution || []).slice(0, 12);
    render("dashAreaChart", {
      type: "bar",
      data: {
        labels: areas.map((a) => a.area),
        datasets: [
          {
            label: "Recorded Incidents",
            data: areas.map((a) => a.count),
            backgroundColor: "rgba(20, 184, 166, 0.78)",
            borderColor: "#2dd4bf",
            borderWidth: 1,
            borderRadius: 6,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { x: { beginAtZero: true } },
      },
    });

    // 4. Year-Wise Monthly Comparison + 2027 Estimate Overlay
    const ymc = summary.yearly_monthly_comparison || { labels: [], by_year: {} };
    const datasets = Object.entries(ymc.by_year || {}).map(([yr, vals], idx) => ({
      label: `${yr} (Actual)`,
      data: vals,
      borderColor: PALETTE[idx % PALETTE.length],
      backgroundColor: PALETTE[idx % PALETTE.length],
      borderWidth: 2,
      tension: 0.3,
    }));

    if (forecast2027Monthly && forecast2027Monthly.length === 12) {
      datasets.push({
        label: "2027 (Est.)",
        data: forecast2027Monthly.map((m) => m.estimated_count),
        borderColor: "#2dd4bf",
        borderDash: [6, 4],
        borderWidth: 2.5,
        tension: 0.3,
      });
    }

    render("dashYearlyChart", {
      type: "line",
      data: { labels: ymc.labels || [], datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true } },
      },
    });
  }

  function renderAnalysis(analysis) {
    // 1. Statistical Anomaly Chart
    const points = (analysis.anomalies && analysis.anomalies.points) || [];
    render("anomalyChart", {
      type: "line",
      data: {
        labels: points.map((p) => p.year_month),
        datasets: [
          {
            label: "Monthly Incidents",
            data: points.map((p) => p.count),
            borderColor: "#38bdf8",
            borderWidth: 2,
            pointRadius: points.map((p) => (p.is_anomaly ? 6 : 3)),
            pointBackgroundColor: points.map((p) =>
              p.is_anomaly ? (p.direction === "spike" ? "#f43f5e" : "#f59e0b") : "#38bdf8"
            ),
            tension: 0.25,
          },
          {
            label: "3-Month Rolling Baseline",
            data: points.map((p) => p.rolling_mean),
            borderColor: "#14b8a6",
            borderDash: [5, 5],
            borderWidth: 1.8,
            pointRadius: 0,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: false } },
      },
    });

    // 2. Hourly Profile
    render("hourlyChart", {
      type: "bar",
      data: {
        labels: analysis.hourly_labels || [],
        datasets: [
          {
            label: "Incidents by Hour",
            data: analysis.hourly_counts || [],
            backgroundColor: "rgba(56, 189, 248, 0.72)",
            borderRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true } },
      },
    });

    // 3. Weekday Distribution
    const wd = analysis.weekday_series || [];
    render("weekdayChart", {
      type: "bar",
      data: {
        labels: wd.map((w) => w.day.slice(0, 3)),
        datasets: [
          {
            label: "Incidents",
            data: wd.map((w) => w.count),
            backgroundColor: wd.map((_, i) => PALETTE[i % PALETTE.length]),
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true } },
      },
    });
  }

  function renderForecast2027(forecast) {
    const hist = forecast.historical_timeline || [];
    const bridge = forecast.bridge_timeline || [];
    const m27 = forecast.monthly_2027 || [];

    const labels = [
      ...hist.map((h) => h.label),
      ...bridge.map((b) => b.label),
      ...m27.map((m) => m.label),
    ];

    const actualData = [
      ...hist.map((h) => h.actual),
      ...bridge.map(() => null),
      ...m27.map(() => null),
    ];

    // Bridge + 2027 estimated series connected seamlessly from last actual
    const lastActual = hist.length ? hist[hist.length - 1].actual : null;
    const prefixNulls = hist.length > 0 ? new Array(hist.length - 1).fill(null) : [];

    const estData = [
      ...prefixNulls,
      ...(hist.length ? [lastActual] : []),
      ...bridge.map((b) => b.estimated_count),
      ...m27.map((m) => m.estimated_count),
    ];

    const lowerData = [
      ...new Array(hist.length).fill(null),
      ...bridge.map((b) => b.lower_bound),
      ...m27.map((m) => m.lower_bound),
    ];
    const upperData = [
      ...new Array(hist.length).fill(null),
      ...bridge.map((b) => b.upper_bound),
      ...m27.map((m) => m.upper_bound),
    ];

    render("forecastTimelineChart", {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Historical Recorded Counts",
            data: actualData,
            borderColor: "#38bdf8",
            backgroundColor: "rgba(56, 189, 248, 0.14)",
            borderWidth: 2.4,
            pointRadius: 3,
            tension: 0.25,
          },
          {
            label: "Upper Bound (80% CI)",
            data: upperData,
            borderColor: "rgba(20, 184, 166, 0.35)",
            borderWidth: 1,
            pointRadius: 0,
            fill: false,
            tension: 0.25,
          },
          {
            label: "2027 & Bridge Estimates",
            data: estData,
            borderColor: "#2dd4bf",
            backgroundColor: "rgba(20, 184, 166, 0.18)",
            borderDash: [6, 4],
            borderWidth: 2.6,
            pointRadius: 3.5,
            tension: 0.25,
            fill: "-1",
          },
          {
            label: "Lower Bound (80% CI)",
            data: lowerData,
            borderColor: "rgba(20, 184, 166, 0.35)",
            backgroundColor: "rgba(20, 184, 166, 0.14)",
            borderWidth: 1,
            pointRadius: 0,
            fill: "-1",
            tension: 0.25,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        scales: { y: { beginAtZero: true } },
      },
    });

    // Year-Wise Comparison Bar
    const yc = forecast.year_comparison || [];
    render("forecastYearCompChart", {
      type: "bar",
      data: {
        labels: yc.map((y) => y.year),
        datasets: [
          {
            label: "Annual Incidents",
            data: yc.map((y) => y.total),
            backgroundColor: yc.map((y) => (y.is_estimate ? "rgba(45, 212, 191, 0.85)" : "rgba(56, 189, 248, 0.78)")),
            borderColor: yc.map((y) => (y.is_estimate ? "#2dd4bf" : "#38bdf8")),
            borderWidth: 1.5,
            borderRadius: 8,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true } },
      },
    });
  }

  function renderComparison(comp) {
    render("compareChart", {
      type: comp.mode === "historical_vs_2027" || comp.mode === "years" ? "line" : "bar",
      data: {
        labels: comp.labels || [],
        datasets: [
          {
            label: comp.left_label,
            data: comp.left_series || [],
            borderColor: "#38bdf8",
            backgroundColor: "rgba(56, 189, 248, 0.65)",
            borderWidth: 2.3,
            tension: 0.3,
            borderRadius: 6,
          },
          {
            label: comp.right_label,
            data: comp.right_series || [],
            borderColor: "#2dd4bf",
            backgroundColor: "rgba(20, 184, 166, 0.65)",
            borderDash: comp.is_forecast_comparison ? [6, 4] : undefined,
            borderWidth: 2.3,
            tension: 0.3,
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true } },
      },
    });
  }

  return {
    PALETTE,
    renderDashboard,
    renderAnalysis,
    renderForecast2027,
    renderComparison,
  };
})();
