/**
 * CrimeSense AI — Main Frontend Controller
 * Orchestrates navigation across all 13 sections, data loading,
 * interactive comparisons, pattern calendar, AI chatbot, and dataset upload.
 */
(function () {
  const SECTION_META = {
    home: ["CrimeSense AI", "Intelligent Crime Pattern Analysis, Interactive Crime Mapping & 2027 Forecasting"],
    dashboard: ["Analytics Dashboard", "Live statistical KPIs, category distribution, and Bengaluru trends"],
    map: ["Interactive Crime Map", "Clustered Bengaluru incident markers with location search & filters"],
    heatmap: ["Crime Heatmap", "Dynamic spatial concentration overlay across Bengaluru"],
    analysis: ["Crime Analysis & Anomaly Detection", "Temporal patterns, environmental metrics, and unusual historical shifts"],
    prediction: ["2027 Crime Prediction", "Prophet & Scikit-learn Jan–Dec 2027 estimates with validation metrics"],
    "forecast-map": ["2027 Geographical Forecast Map", "Area-level 2027 monthly estimates vs historical averages"],
    explainer: ["AI Crime Trend Explainer", "Plain-English insights synthesized from dataset statistics"],
    chat: ["Ask CrimeSense AI", "Interactive dataset-grounded intelligence assistant"],
    compare: ["Smart Crime Comparison", "Compare months, years, categories, or historical vs 2027 estimates"],
    calendar: ["Crime Pattern Calendar", "Daily recorded incident intensity calendar & date inspector"],
    reports: ["Download Reports", "Generate comprehensive ReportLab PDF analytical reports"],
    about: ["About Project", "System architecture, methodology, tech stack & responsible forecasting"],
  };

  const CANONICAL_MAPPING_FIELDS = [
    ["date", "Date (Required)"],
    ["crime_type", "Crime Category (Required)"],
    ["area", "Area / Locality"],
    ["latitude", "Latitude"],
    ["longitude", "Longitude"],
    ["crime_severity", "Crime Severity"],
    ["time", "Time"],
    ["hour", "Hour (0-23)"],
    ["lighting_score", "Lighting Score"],
    ["cctv_score", "CCTV Score"],
    ["crowd_density", "Crowd Density"],
    ["police_proximity", "Police Proximity"],
    ["is_night", "Is Night Flag"],
  ];

  const state = {
    activeSection: "home",
    loadedSections: new Set(),
    dashboardData: null,
    forecastData: null,
    compareOptions: null,
    calendarData: null,
    inspectedToken: null,
    inspectedColumns: [],
  };

  function navigateTo(sectionId) {
    if (!SECTION_META[sectionId]) return;
    state.activeSection = sectionId;

    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.section === sectionId);
    });
    document.querySelectorAll(".page-section").forEach((sec) => {
      sec.classList.toggle("active", sec.id === `sec-${sectionId}`);
    });

    const [title, sub] = SECTION_META[sectionId];
    document.getElementById("topbarTitle").textContent = title;
    document.getElementById("topbarSubtitle").textContent = sub;

    // Close mobile sidebar
    document.getElementById("sidebar").classList.remove("open");

    // Lazy-load section data if not loaded yet
    loadSectionData(sectionId);
    if (["map", "heatmap", "forecast-map"].includes(sectionId)) {
      window.CrimeMaps.invalidateAll();
    }
  }

  async function loadSectionData(sectionId, force = false) {
    if (!force && state.loadedSections.has(sectionId)) return;

    try {
      if (sectionId === "home" || sectionId === "dashboard") {
        await refreshDashboard();
        state.loadedSections.add("home");
        state.loadedSections.add("dashboard");
      } else if (sectionId === "map") {
        await refreshCrimeMap(true);
        state.loadedSections.add("map");
      } else if (sectionId === "heatmap") {
        await refreshHeatmap(true);
        state.loadedSections.add("heatmap");
      } else if (sectionId === "analysis") {
        await refreshAnalysis();
        state.loadedSections.add("analysis");
      } else if (sectionId === "prediction") {
        await refreshForecast("All");
        state.loadedSections.add("prediction");
      } else if (sectionId === "forecast-map") {
        await refreshForecastMap();
        state.loadedSections.add("forecast-map");
      } else if (sectionId === "explainer") {
        await refreshExplainer();
        state.loadedSections.add("explainer");
      } else if (sectionId === "compare") {
        await refreshCompare(true);
        state.loadedSections.add("compare");
      } else if (sectionId === "calendar") {
        await refreshCalendar();
        state.loadedSections.add("calendar");
      } else if (sectionId === "reports") {
        await refreshDatasetAudit();
        state.loadedSections.add("reports");
      }
    } catch (err) {
      console.error(`Error loading section ${sectionId}:`, err);
    }
  }

  async function refreshDashboard() {
    const data = await window.CrimeAPI.getDashboard();
    state.dashboardData = data;
    const { audit, summary, forecast_summary, forecast_2027_monthly } = data;

    // Topbar badge & Home telemetry
    document.getElementById("activeDatasetLabel").textContent = `${audit.filename} (${audit.clean_rows.toLocaleString()} rows)`;
    document.getElementById("homeTotalRecords").textContent = summary.total_incidents.toLocaleString();
    document.getElementById("homeDateRange").textContent = `${audit.date_min} → ${audit.date_max}`;
    document.getElementById("homeAreasCount").textContent = summary.unique_areas;
    document.getElementById("homeCatsCount").textContent = summary.unique_categories;
    if (forecast_summary) {
      document.getElementById("homeForecastFoot").innerHTML =
        `<i class="fa-solid fa-sparkles"></i> <span>2027 Est. Total: ${forecast_summary.estimated_total_2027.toLocaleString()} incidents (Prophet)</span>`;
    }

    // Dashboard KPIs
    document.getElementById("kpiTotal").textContent = summary.total_incidents.toLocaleString();
    document.getElementById("kpiTotalMeta").textContent = `${summary.months_covered} months (${audit.date_min} to ${audit.date_max})`;
    document.getElementById("kpiMonthlyAvg").textContent = summary.avg_monthly_incidents;
    document.getElementById("kpiPeakLowMeta").textContent = summary.peak_month
      ? `Peak: ${summary.peak_month.year_month} (${summary.peak_month.count}) | Low: ${summary.lowest_month.year_month} (${summary.lowest_month.count})`
      : "";

    if (summary.top_category) {
      document.getElementById("kpiTopCat").textContent = summary.top_category.crime_type;
      document.getElementById("kpiTopCatMeta").textContent = `${summary.top_category.count.toLocaleString()} records (${summary.top_category.share_pct}%)`;
    }
    if (summary.top_area) {
      document.getElementById("kpiTopArea").textContent = summary.top_area.area;
      document.getElementById("kpiTopAreaMeta").textContent = `${summary.top_area.count.toLocaleString()} records (${summary.top_area.share_pct}%)`;
    }

    const yoy = summary.yoy_change_pct;
    document.getElementById("kpiYoY").textContent = yoy !== null ? `${yoy > 0 ? "+" : ""}${yoy}%` : "N/A";
    const ys = summary.yearly_series || [];
    document.getElementById("kpiYoYMeta").textContent =
      ys.length >= 2 ? `${ys[ys.length - 2].year} (${ys[ys.length - 2].count}) vs ${ys[ys.length - 1].year} (${ys[ys.length - 1].count})` : "Single year in dataset";

    if (forecast_summary) {
      document.getElementById("kpi2027Est").textContent = `${forecast_summary.estimated_total_2027.toLocaleString()} est.`;
      document.getElementById("kpi2027Meta").textContent = `~${forecast_summary.estimated_monthly_avg_2027}/mo (model estimate)`;
    } else {
      document.getElementById("kpi2027Est").textContent = "Unavailable";
    }

    window.CrimeCharts.renderDashboard(summary, forecast_2027_monthly);
  }

  function populateSelect(selectEl, items, includeAllLabel = null) {
    const prev = selectEl.value;
    selectEl.innerHTML = "";
    if (includeAllLabel) {
      const opt = document.createElement("option");
      opt.value = "All";
      opt.textContent = includeAllLabel;
      selectEl.appendChild(opt);
    }
    items.forEach((val) => {
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = val;
      selectEl.appendChild(opt);
    });
    if (prev && Array.from(selectEl.options).some((o) => o.value === prev)) {
      selectEl.value = prev;
    }
  }

  async function refreshCrimeMap(populateFilters = false) {
    const params = {
      search: document.getElementById("mapSearchInput").value,
      category: document.getElementById("mapCategorySelect").value,
      year: document.getElementById("mapYearSelect").value,
      date_from: document.getElementById("mapDateFrom").value,
      date_to: document.getElementById("mapDateTo").value,
    };
    const data = await window.CrimeAPI.getMap(params);
    if (populateFilters && data.filters) {
      populateSelect(document.getElementById("mapCategorySelect"), data.filters.categories, "All Categories");
      populateSelect(document.getElementById("mapYearSelect"), data.filters.years.map(String), "All Years");
    }
    window.CrimeMaps.renderCrimeMap(data);
  }

  async function refreshHeatmap(populateFilters = false) {
    if (populateFilters) {
      const info = state.dashboardData ? state.dashboardData.audit : (await window.CrimeAPI.getDatasetInfo()).audit;
      populateSelect(document.getElementById("heatCategorySelect"), info.crime_types || [], "All Categories");
      populateSelect(document.getElementById("heatYearSelect"), (info.years || []).map(String), "All Years");
    }
    const data = await window.CrimeAPI.getHeatmap({
      category: document.getElementById("heatCategorySelect").value,
      year: document.getElementById("heatYearSelect").value,
      month: document.getElementById("heatMonthSelect").value,
    });
    window.CrimeMaps.renderHeatmap(data);
  }

  async function refreshAnalysis() {
    const data = await window.CrimeAPI.getAnalysis();
    const { analysis } = data;
    window.CrimeCharts.renderAnalysis(analysis);

    const anom = analysis.anomalies || {};
    const flagged = anom.anomalies || [];
    document.getElementById("anomalyCountBadge").textContent = `${flagged.length} Anomalies Flagged`;

    const dn = analysis.day_night;
    document.getElementById("dayNightBadge").textContent = dn
      ? `Night: ${dn.night_pct}% (${dn.night}) | Day: ${dn.day}`
      : "Day/Night N/A";

    // Anomaly table
    const anomWrap = document.getElementById("anomalyTableWrap");
    if (flagged.length === 0) {
      anomWrap.innerHTML = `<p class="muted small">No historical months breached Z-score >= ${anom.stats?.z_threshold ?? 1.45}. Monthly variance stays within normal bounds.</p>`;
    } else {
      anomWrap.innerHTML = `
        <table class="data-table">
          <thead><tr><th>Month</th><th>Count</th><th>vs Mean</th><th>Z-Score</th><th>Driver</th></tr></thead>
          <tbody>
            ${flagged
              .map(
                (a) => `<tr>
                  <td class="mono">${a.year_month}</td>
                  <td><strong>${a.count}</strong></td>
                  <td><span class="badge ${a.direction === "spike" ? "badge-rose" : "badge-amber"}">${a.pct_vs_mean > 0 ? "+" : ""}${a.pct_vs_mean}%</span></td>
                  <td class="mono">${a.z_score > 0 ? "+" : ""}${a.z_score}</td>
                  <td>${a.top_category} (${a.top_area})</td>
                </tr>`
              )
              .join("")}
          </tbody>
        </table>`;
    }

    // Environmental metrics table
    const envWrap = document.getElementById("envMetricsWrap");
    const envRows = analysis.environmental_summary || [];
    if (!envRows.length) {
      envWrap.innerHTML = `<p class="muted small">No environmental score columns detected in active dataset.</p>`;
    } else {
      envWrap.innerHTML = `
        <table class="data-table">
          <thead><tr><th>Metric</th><th>Mean</th><th>Min</th><th>Max</th><th>Severity Corr.</th></tr></thead>
          <tbody>
            ${envRows
              .map(
                (r) => `<tr>
                  <td>${r.metric}</td>
                  <td class="mono">${r.mean}</td>
                  <td class="mono">${r.min}</td>
                  <td class="mono">${r.max}</td>
                  <td class="mono">${r.severity_corr !== null ? r.severity_corr : "N/A"}</td>
                </tr>`
              )
              .join("")}
          </tbody>
        </table>`;
    }

    // Area x Category matrix
    const matWrap = document.getElementById("matrixTableWrap");
    const mat = analysis.category_area_matrix;
    if (!mat || !mat.rows || !mat.rows.length) {
      matWrap.innerHTML = `<p class="muted small">Insufficient data for matrix.</p>`;
    } else {
      matWrap.innerHTML = `
        <table class="data-table">
          <thead><tr><th>Area</th>${mat.categories.map((c) => `<th>${c}</th>`).join("")}</tr></thead>
          <tbody>
            ${mat.rows
              .map((row) => `<tr><td><strong>${row.area}</strong></td>${row.counts.map((c) => `<td class="mono">${c}</td>`).join("")}</tr>`)
              .join("")}
          </tbody>
        </table>`;
    }
  }

  async function refreshForecast(category = "All") {
    const data = await window.CrimeAPI.getForecast(category);
    state.forecastData = data;

    if (data.eligible_categories) {
      const sel = document.getElementById("forecastCategorySelect");
      const current = category;
      sel.innerHTML = data.eligible_categories
        .map((c) => `<option value="${c}">${c === "All" ? "All Categories Combined" : c}</option>`)
        .join("");
      if (data.eligible_categories.includes(current)) sel.value = current;
    }

    if (!data.supported) {
      window.CrimeAPI.showToast(data.error || "Forecasting not supported for selected slice.", "error");
      return;
    }

    const { summary, metrics, monthly_2027 } = data;
    document.getElementById("forecastModelLabel").textContent = `${data.model_name} | ${metrics.evaluation_type}`;
    document.getElementById("forecastDisclaimerText").textContent = data.disclaimer;

    document.getElementById("fcTotal2027").textContent = `${summary.estimated_total_2027.toLocaleString()} est.`;
    document.getElementById("fcAvg2027").textContent = `~${summary.estimated_monthly_avg_2027} incidents/month`;
    document.getElementById("fcPeak2027").textContent = summary.peak_month_2027 ? summary.peak_month_2027.label : "--";
    document.getElementById("fcPeakMeta").textContent = summary.peak_month_2027
      ? `~${summary.peak_month_2027.estimated_count} est. | Low: ${summary.lowest_month_2027.label} (~${summary.lowest_month_2027.estimated_count})`
      : "";

    document.getElementById("fcMae").textContent = metrics.mae;
    document.getElementById("fcRmse").textContent = `${metrics.rmse}`;
    document.getElementById("fcMseMeta").textContent = `MSE: ${metrics.mse} | MAPE: ${metrics.mape_pct}%`;

    window.CrimeCharts.renderForecast2027(data);

    // Table Jan-Dec 2027
    document.getElementById("forecastTableWrap").innerHTML = `
      <table class="data-table">
        <thead><tr><th>Month (2027)</th><th>Estimated Count</th><th>Lower (80%)</th><th>Upper (80%)</th></tr></thead>
        <tbody>
          ${monthly_2027
            .map(
              (m) => `<tr>
                <td><strong>${m.label}</strong></td>
                <td class="mono">${m.estimated_count}</td>
                <td class="mono">${m.lower_bound}</td>
                <td class="mono">${m.upper_bound}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;

    const baselineTxt = metrics.baseline_comparison
      ? `<p><strong>Model Benchmark:</strong> ${data.model_name} achieved MAE = ${metrics.mae} (RMSE = ${metrics.rmse}), compared alongside ${metrics.baseline_comparison.model} (MAE = ${metrics.baseline_comparison.mae}, RMSE = ${metrics.baseline_comparison.rmse}) on ${metrics.evaluation_type}.</p>`
      : "";

    document.getElementById("forecastInterpretation").innerHTML = `
      <p><strong>Volume Outlook:</strong> Trained on <strong>${summary.historical_records_used.toLocaleString()}</strong> historical records spanning ${summary.historical_months_used} months, the model estimates approximately <strong>${summary.estimated_total_2027.toLocaleString()}</strong> incidents in 2027 for <em>${data.category}</em> (~${summary.estimated_monthly_avg_2027}/month).</p>
      <p><strong>Seasonal Range:</strong> Estimates peak in <strong>${summary.peak_month_2027.label}</strong> (${summary.peak_month_2027.estimated_count}, interval ${summary.peak_month_2027.lower_bound}–${summary.peak_month_2027.upper_bound}) and dip in <strong>${summary.lowest_month_2027.label}</strong> (${summary.lowest_month_2027.estimated_count}).</p>
      ${baselineTxt}
      <p><strong>Responsible Interpretation:</strong> Uncertainty intervals widen further from the historical training horizon. All 2027 figures represent statistical estimates, not confirmed future counts.</p>`;
  }

  async function refreshForecastMap() {
    if (!state.forecastData || state.forecastData.category !== "All") {
      await refreshForecast("All");
    }
    const monthKey = document.getElementById("fcMapMonthSelect").value || "2027-03";
    window.CrimeMaps.renderForecastMap(state.forecastData.area_forecast, monthKey);
  }

  async function refreshExplainer() {
    const data = await window.CrimeAPI.getExplainer();
    document.getElementById("explainerHeadline").textContent = data.headline || "";
    const grid = document.getElementById("explainerGrid");
    grid.innerHTML = (data.sections || [])
      .map(
        (s) => `
        <article class="glass-card explainer-card">
          <span class="badge badge-teal">${s.badge}</span>
          <h4>${s.title}</h4>
          <p>${s.narrative}</p>
        </article>`
      )
      .join("");
  }

  function appendChatBubble(text, role, evidence = []) {
    const box = document.getElementById("chatMessages");
    const wrap = document.createElement("div");
    wrap.className = `chat-msg ${role}`;
    const formatted = text.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>").replace(/_(.*?)_/g, "<em>$1</em>");
    const evHtml =
      evidence && evidence.length
        ? `<div class="evidence-row">${evidence.map((e) => `<span class="evidence-pill">${e}</span>`).join("")}</div>`
        : "";
    wrap.innerHTML = `<div class="msg-bubble">${formatted}${evHtml}</div>`;
    box.appendChild(wrap);
    box.scrollTop = box.scrollHeight;
  }

  async function sendChatQuery(queryText) {
    const q = queryText.trim();
    if (!q) return;
    appendChatBubble(q, "user");
    document.getElementById("chatInput").value = "";
    try {
      const resp = await window.CrimeAPI.askChat(q);
      appendChatBubble(resp.answer, "bot", resp.evidence || []);
    } catch {
      appendChatBubble("Unable to reach the analytics backend right now.", "bot");
    }
  }

  function populateCompareDropdowns(options) {
    state.compareOptions = options;
    const mode = document.getElementById("compareModeSelect").value;
    const leftEl = document.getElementById("compareLeftSelect");
    const rightEl = document.getElementById("compareRightSelect");

    if (mode === "years") {
      populateSelect(leftEl, options.years);
      populateSelect(rightEl, options.years);
      if (options.years.length >= 2) {
        leftEl.value = options.years[0];
        rightEl.value = options.years[options.years.length - 1];
      }
      rightEl.disabled = false;
    } else if (mode === "months") {
      populateSelect(leftEl, options.months);
      populateSelect(rightEl, options.months);
      if (options.months.length >= 2) {
        leftEl.value = options.months[0];
        rightEl.value = options.months[options.months.length - 1];
      }
      rightEl.disabled = false;
    } else if (mode === "categories") {
      populateSelect(leftEl, options.categories);
      populateSelect(rightEl, options.categories);
      if (options.categories.length >= 2) {
        leftEl.value = options.categories[0];
        rightEl.value = options.categories[1];
      }
      rightEl.disabled = false;
    } else if (mode === "historical_vs_2027") {
      populateSelect(leftEl, options.years);
      leftEl.value = options.years[options.years.length - 1] || "";
      rightEl.innerHTML = `<option value="2027">2027 (Prophet Estimates)</option>`;
      rightEl.disabled = true;
    }
  }

  async function refreshCompare(initial = false) {
    const mode = document.getElementById("compareModeSelect").value;
    if (initial && !state.compareOptions) {
      const initData = await window.CrimeAPI.getCompare({ mode });
      if (initData.options) populateCompareDropdowns(initData.options);
    }
    const left = document.getElementById("compareLeftSelect").value;
    const right = document.getElementById("compareRightSelect").value;
    const data = await window.CrimeAPI.getCompare({ mode, left, right });

    document.getElementById("compLeftTitle").textContent = data.left_label;
    document.getElementById("compRightTitle").textContent = data.right_label;
    document.getElementById("compLeftVal").textContent = Number(data.left_total).toLocaleString();
    document.getElementById("compRightVal").textContent = Number(data.right_total).toLocaleString();
    document.getElementById("compDeltaVal").textContent = `${data.delta > 0 ? "+" : ""}${data.delta}`;
    document.getElementById("compPctVal").textContent = data.pct_change !== null ? `${data.pct_change > 0 ? "+" : ""}${data.pct_change}%` : "N/A";
    document.getElementById("compChartTitle").textContent = `${data.left_label} vs ${data.right_label}`;
    document.getElementById("compNote").textContent = data.note || "Calculated from active dataset records";

    window.CrimeCharts.renderComparison(data);
  }

  async function refreshCalendar(year = null, month = null) {
    const data = await window.CrimeAPI.getCalendar({ year, month });
    state.calendarData = data;

    const yearSel = document.getElementById("calYearSelect");
    const monthSel = document.getElementById("calMonthSelect");
    const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

    yearSel.innerHTML = (data.years || []).map((y) => `<option value="${y}">${y}</option>`).join("");
    yearSel.value = String(data.year);

    monthSel.innerHTML = (data.months_available || [])
      .map((m) => `<option value="${m}">${monthNames[m - 1]}</option>`)
      .join("");
    monthSel.value = String(data.month);

    document.getElementById("calMonthTotalBadge").textContent = `${data.month_total} recorded incidents in ${monthNames[data.month - 1]} ${data.year}`;

    const grid = document.getElementById("calendarGrid");
    grid.innerHTML = "";
    if (!data.year || !data.month) return;

    const firstDay = new Date(data.year, data.month - 1, 1).getDay();
    const daysInMonth = new Date(data.year, data.month, 0).getDate();
    const dayValues = Object.values(data.days || {}).map((d) => d.count);
    const maxDayCount = Math.max(1, ...dayValues);

    for (let i = 0; i < firstDay; i += 1) {
      const empty = document.createElement("div");
      empty.className = "cal-cell empty";
      grid.appendChild(empty);
    }

    for (let day = 1; day <= daysInMonth; day += 1) {
      const iso = `${data.year}-${String(data.month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
      const info = data.days[iso];
      const cnt = info ? info.count : 0;
      let level = "s0";
      if (cnt > 0) {
        const ratio = cnt / maxDayCount;
        level = ratio > 0.75 ? "s4" : ratio > 0.5 ? "s3" : ratio > 0.25 ? "s2" : "s1";
      }

      const cell = document.createElement("div");
      cell.className = `cal-cell ${level}`;
      cell.innerHTML = `<span class="cal-day-num">${day}</span><span class="cal-day-cnt">${cnt > 0 ? `${cnt} inc` : "0"}</span>`;
      cell.addEventListener("click", () => {
        grid.querySelectorAll(".cal-cell").forEach((c) => c.classList.remove("selected"));
        cell.classList.add("selected");
        renderCalendarDayDetail(iso, info);
      });
      grid.appendChild(cell);
    }
  }

  function renderCalendarDayDetail(dateStr, info) {
    document.getElementById("calSelectedDateTitle").textContent = dateStr;
    const box = document.getElementById("calDayDetail");
    if (!info) {
      box.innerHTML = `<p class="muted">No recorded incidents in the active dataset on ${dateStr}.</p>`;
      return;
    }
    const cats = Object.entries(info.categories).map(([k, v]) => `${k} (${v})`).join(", ");
    const areas = Object.entries(info.areas).map(([k, v]) => `${k} (${v})`).join(", ");
    box.innerHTML = `
      <div><strong>Recorded Incidents:</strong> ${info.count}</div>
      <div><strong>Average Severity:</strong> ${info.avg_severity ?? "N/A"}</div>
      <div><strong>Categories:</strong> ${cats}</div>
      <div><strong>Areas:</strong> ${areas}</div>
      <div class="mt-8"><strong>Sample Records:</strong></div>
      <table class="data-table">
        <thead><tr><th>Category</th><th>Area</th><th>Time</th><th>Sev</th></tr></thead>
        <tbody>
          ${info.records
            .map((r) => `<tr><td>${r.crime_type}</td><td>${r.area}</td><td>${r.time}</td><td>${r.severity ?? "-"}</td></tr>`)
            .join("")}
        </tbody>
      </table>`;
  }

  async function refreshDatasetAudit() {
    const data = await window.CrimeAPI.getDatasetInfo();
    const a = data.audit;
    document.getElementById("datasetAuditPanel").innerHTML = `
      <table class="data-table">
        <tbody>
          <tr><td><strong>Active File</strong></td><td>${a.filename}</td></tr>
          <tr><td><strong>Source Type</strong></td><td>${a.source_type}</td></tr>
          <tr><td><strong>Raw Rows → Clean Rows</strong></td><td class="mono">${a.raw_rows} → ${a.clean_rows}</td></tr>
          <tr><td><strong>Duplicates Removed</strong></td><td class="mono">${a.duplicates_removed}</td></tr>
          <tr><td><strong>Invalid Dates Dropped</strong></td><td class="mono">${a.invalid_dates_dropped}</td></tr>
          <tr><td><strong>Valid Geo Rows</strong></td><td class="mono">${a.valid_geo_rows}</td></tr>
          <tr><td><strong>Date Span</strong></td><td class="mono">${a.date_min} to ${a.date_max}</td></tr>
        </tbody>
      </table>`;

    const hist = data.history || [];
    document.getElementById("datasetHistoryPanel").innerHTML = `
      <table class="data-table">
        <thead><tr><th>Filename</th><th>Clean Rows</th><th>Valid Geo</th><th>Loaded At</th></tr></thead>
        <tbody>
          ${hist
            .map(
              (h) => `<tr>
                <td>${h.filename}</td>
                <td class="mono">${h.clean_rows}</td>
                <td class="mono">${h.valid_geo_rows}</td>
                <td class="mono">${h.uploaded_at}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  }

  function downloadPdfReport() {
    window.CrimeAPI.showToast("Generating PDF report with charts & 2027 forecast...", "info");
    window.location.href = "/api/report/pdf";
  }

  // Dataset Upload Modal Logic
  function setupUploadModal() {
    const modal = document.getElementById("uploadModal");
    const openBtn = document.getElementById("openUploadModalBtn");
    const closeBtn = document.getElementById("closeUploadModalBtn");
    const inspectBtn = document.getElementById("inspectFileBtn");
    const applyBtn = document.getElementById("applyDatasetBtn");
    const resetBtn = document.getElementById("resetDefaultDatasetBtn");

    openBtn.addEventListener("click", () => modal.classList.remove("hidden"));
    closeBtn.addEventListener("click", () => modal.classList.add("hidden"));

    inspectBtn.addEventListener("click", async () => {
      const fileInput = document.getElementById("datasetFileInput");
      if (!fileInput.files || !fileInput.files.length) {
        window.CrimeAPI.showToast("Please select a CSV or Excel file first.", "error");
        return;
      }
      const fd = new FormData();
      fd.append("file", fileInput.files[0]);
      const info = await window.CrimeAPI.inspectDataset(fd);

      state.inspectedToken = info.file_token;
      state.inspectedColumns = info.columns;
      document.getElementById("uploadInspectResult").classList.remove("hidden");
      applyBtn.disabled = false;

      document.getElementById("inspectStatsBar").innerHTML = `
        <span class="badge badge-blue">File: ${info.filename}</span>
        <span class="badge badge-teal">Rows: ${info.row_count}</span>
        <span class="badge badge-amber">Duplicate Rows: ${info.duplicate_rows}</span>
        <span class="badge badge-blue">Columns: ${info.columns.length}</span>`;

      const mapGrid = document.getElementById("columnMappingGrid");
      mapGrid.innerHTML = CANONICAL_MAPPING_FIELDS.map(([key, label]) => {
        const suggested = info.suggested_mapping[key] || "";
        const opts = [`<option value="">-- Not Mapped --</option>`]
          .concat(info.columns.map((c) => `<option value="${c}" ${c === suggested ? "selected" : ""}>${c}</option>`))
          .join("");
        return `<div class="map-field"><label>${label}</label><select data-map-field="${key}">${opts}</select></div>`;
      }).join("");

      document.getElementById("nullSummaryBadges").innerHTML = Object.entries(info.null_counts)
        .map(([col, cnt]) => `<span class="badge ${cnt > 0 ? "badge-amber" : "badge-teal"}">${col}: ${cnt} nulls</span>`)
        .join("");

      const rows = info.sample_rows || [];
      const cols = info.columns.slice(0, 8);
      document.getElementById("samplePreviewWrap").innerHTML = `
        <table class="data-table">
          <thead><tr>${cols.map((c) => `<th>${c}</th>`).join("")}</tr></thead>
          <tbody>${rows.map((r) => `<tr>${cols.map((c) => `<td>${r[c] ?? ""}</td>`).join("")}</tr>`).join("")}</tbody>
        </table>`;
    });

    applyBtn.addEventListener("click", async () => {
      if (!state.inspectedToken) return;
      const mapping = {};
      document.querySelectorAll("[data-map-field]").forEach((sel) => {
        mapping[sel.dataset.mapField] = sel.value || null;
      });
      const res = await window.CrimeAPI.applyDataset({ file_token: state.inspectedToken, mapping });
      window.CrimeAPI.showToast(res.message, "success");
      modal.classList.add("hidden");
      await reloadAllAfterDatasetChange();
    });

    resetBtn.addEventListener("click", async () => {
      const res = await window.CrimeAPI.resetDataset();
      window.CrimeAPI.showToast(res.message, "success");
      modal.classList.add("hidden");
      await reloadAllAfterDatasetChange();
    });
  }

  async function reloadAllAfterDatasetChange() {
    state.loadedSections.clear();
    state.compareOptions = null;
    state.forecastData = null;
    await refreshDashboard();
    state.loadedSections.add("home");
    state.loadedSections.add("dashboard");
    if (!["home", "dashboard"].includes(state.activeSection)) {
      await loadSectionData(state.activeSection, true);
    }
  }

  function bindEvents() {
    // Navigation buttons & home cards
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => navigateTo(btn.dataset.section));
    });
    document.querySelectorAll("[data-goto]").forEach((el) => {
      el.addEventListener("click", () => navigateTo(el.dataset.goto));
    });

    // Mobile sidebar toggle
    document.getElementById("sidebarToggleBtn").addEventListener("click", () => {
      document.getElementById("sidebar").classList.add("open");
    });
    document.getElementById("sidebarCloseBtn").addEventListener("click", () => {
      document.getElementById("sidebar").classList.remove("open");
    });

    // Map filters
    document.getElementById("mapApplyBtn").addEventListener("click", () => refreshCrimeMap(false));
    document.getElementById("mapResetBtn").addEventListener("click", () => {
      document.getElementById("mapSearchInput").value = "";
      document.getElementById("mapCategorySelect").value = "All";
      document.getElementById("mapYearSelect").value = "All";
      document.getElementById("mapDateFrom").value = "";
      document.getElementById("mapDateTo").value = "";
      refreshCrimeMap(false);
    });

    // Heatmap filters
    document.getElementById("heatApplyBtn").addEventListener("click", () => refreshHeatmap(false));
    document.getElementById("heatResetBtn").addEventListener("click", () => {
      document.getElementById("heatCategorySelect").value = "All";
      document.getElementById("heatYearSelect").value = "All";
      document.getElementById("heatMonthSelect").value = "All";
      refreshHeatmap(false);
    });

    // Forecast category selector
    document.getElementById("forecastCategorySelect").addEventListener("change", (e) => {
      refreshForecast(e.target.value);
    });

    // Forecast Map controls
    document.getElementById("fcMapMonthSelect").addEventListener("change", (e) => {
      window.CrimeMaps.renderForecastMap(null, e.target.value, null);
    });
    document.getElementById("fcModeForecastBtn").addEventListener("click", () => {
      document.getElementById("fcModeForecastBtn").className = "btn btn-teal btn-sm";
      document.getElementById("fcModeHistoricalBtn").className = "btn btn-outline btn-sm";
      window.CrimeMaps.renderForecastMap(null, null, "forecast");
    });
    document.getElementById("fcModeHistoricalBtn").addEventListener("click", () => {
      document.getElementById("fcModeHistoricalBtn").className = "btn btn-teal btn-sm";
      document.getElementById("fcModeForecastBtn").className = "btn btn-outline btn-sm";
      window.CrimeMaps.renderForecastMap(null, null, "historical");
    });

    // AI Explainer refresh
    document.getElementById("refreshExplainerBtn").addEventListener("click", refreshExplainer);

    // Chatbot
    document.getElementById("chatForm").addEventListener("submit", (e) => {
      e.preventDefault();
      sendChatQuery(document.getElementById("chatInput").value);
    });
    document.querySelectorAll(".prompt-chip").forEach((chip) => {
      chip.addEventListener("click", () => sendChatQuery(chip.dataset.prompt));
    });

    // Smart Comparison
    document.getElementById("compareModeSelect").addEventListener("change", () => {
      if (state.compareOptions) populateCompareDropdowns(state.compareOptions);
      refreshCompare(false);
    });
    document.getElementById("compareRunBtn").addEventListener("click", () => refreshCompare(false));

    // Calendar
    document.getElementById("calYearSelect").addEventListener("change", (e) => {
      refreshCalendar(parseInt(e.target.value, 10), null);
    });
    document.getElementById("calMonthSelect").addEventListener("change", (e) => {
      const yr = parseInt(document.getElementById("calYearSelect").value, 10);
      refreshCalendar(yr, parseInt(e.target.value, 10));
    });

    // PDF report buttons
    document.getElementById("quickPdfBtn").addEventListener("click", downloadPdfReport);
    document.getElementById("downloadReportBtn").addEventListener("click", downloadPdfReport);

    setupUploadModal();
  }

  async function init() {
    bindEvents();
    await loadSectionData("home", true);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
