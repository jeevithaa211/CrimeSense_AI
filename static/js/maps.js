/**
 * CrimeSense AI — Interactive Leaflet Crime Map, Heatmap, and 2027 Forecast Map
 */
window.CrimeMaps = (function () {
  const BENGALURU_CENTER = [12.9716, 77.5946];

  const CATEGORY_COLORS = {
    Pickpocketing: "#38bdf8",
    Cybercrime: "#a855f7",
    Vandalism: "#f59e0b",
    Theft: "#2dd4bf",
    "Drug Offense": "#ec4899",
    "Chain Snatching": "#fb923c",
    Assault: "#f43f5e",
    Robbery: "#ef4444",
    "Eve Teasing": "#eab308",
    "Vehicle Theft": "#6366f1",
  };

  let crimeMap = null;
  let clusterLayer = null;

  let heatMap = null;
  let heatLayer = null;

  let fcMap = null;
  let fcLayer = null;
  let lastAreaForecast = null;
  let fcDisplayMode = "forecast"; // 'forecast' or 'historical'

  function getCategoryColor(cat) {
    if (CATEGORY_COLORS[cat]) return CATEGORY_COLORS[cat];
    let hash = 0;
    for (let i = 0; i < cat.length; i += 1) {
      hash = cat.charCodeAt(i) + ((hash << 5) - hash);
    }
    const palette = ["#38bdf8", "#14b8a6", "#f59e0b", "#a855f7", "#f43f5e", "#22c55e"];
    return palette[Math.abs(hash) % palette.length];
  }

  function buildTileLayers() {
    const dark = L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
      attribution: "&copy; OpenStreetMap &copy; CARTO",
      maxZoom: 19,
    });
    const osm = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    });
    return { dark, osm };
  }

  function ensureCrimeMap() {
    if (crimeMap) return crimeMap;
    const { dark, osm } = buildTileLayers();
    crimeMap = L.map("crimeMap", {
      center: BENGALURU_CENTER,
      zoom: 12,
      layers: [dark],
    });
    L.control.layers({ "Dark Tactical": dark, OpenStreetMap: osm }).addTo(crimeMap);
    clusterLayer = L.markerClusterGroup({
      chunkedLoading: true,
      maxClusterRadius: 48,
      spiderfyOnMaxZoom: true,
    });
    crimeMap.addLayer(clusterLayer);
    return crimeMap;
  }

  function ensureHeatMap() {
    if (heatMap) return heatMap;
    const { dark, osm } = buildTileLayers();
    heatMap = L.map("crimeHeatmap", {
      center: BENGALURU_CENTER,
      zoom: 12,
      layers: [dark],
    });
    L.control.layers({ "Dark Tactical": dark, OpenStreetMap: osm }).addTo(heatMap);
    return heatMap;
  }

  function ensureForecastMap() {
    if (fcMap) return fcMap;
    const { dark, osm } = buildTileLayers();
    fcMap = L.map("forecastMap", {
      center: BENGALURU_CENTER,
      zoom: 12,
      layers: [dark],
    });
    L.control.layers({ "Dark Tactical": dark, OpenStreetMap: osm }).addTo(fcMap);
    fcLayer = L.layerGroup().addTo(fcMap);
    return fcMap;
  }

  function invalidateAll() {
    setTimeout(() => {
      if (crimeMap) crimeMap.invalidateSize();
      if (heatMap) heatMap.invalidateSize();
      if (fcMap) fcMap.invalidateSize();
    }, 120);
  }

  function renderCrimeMap(payload) {
    ensureCrimeMap();
    clusterLayer.clearLayers();

    const noGeoBanner = document.getElementById("mapNoGeoBanner");
    const counterBadge = document.getElementById("mapCounterBadge");
    const legendEl = document.getElementById("mapLegend");
    const areaListEl = document.getElementById("mapAreaList");

    if (!payload.has_geo) {
      noGeoBanner.classList.remove("hidden");
      counterBadge.textContent = `${payload.total_filtered} records (no valid coordinates)`;
    } else {
      noGeoBanner.classList.add("hidden");
      counterBadge.textContent = `Showing ${payload.markers.length.toLocaleString()} mapped incidents (of ${payload.total_filtered.toLocaleString()} filtered)`;
    }

    const categoriesSeen = new Set();
    const boundsPts = [];

    payload.markers.forEach((m) => {
      categoriesSeen.add(m.crime_type);
      const color = getCategoryColor(m.crime_type);
      const marker = L.circleMarker([m.lat, m.lon], {
        radius: 7,
        fillColor: color,
        color: "#0f172a",
        weight: 1.5,
        opacity: 1,
        fillOpacity: 0.9,
      });

      const sevRow = m.severity !== null ? `<div class="popup-row"><strong>Severity:</strong> ${m.severity} / 10</div>` : "";
      const envRows =
        m.lighting_score !== null
          ? `<div class="popup-row"><strong>Lighting:</strong> ${m.lighting_score} | <strong>CCTV:</strong> ${m.cctv_score ?? "N/A"}</div>
             <div class="popup-row"><strong>Crowd:</strong> ${m.crowd_density ?? "N/A"} | <strong>Police Prox:</strong> ${m.police_proximity ?? "N/A"}</div>`
          : "";

      marker.bindPopup(
        `<div class="popup-title" style="color:${color}">${m.crime_type}</div>
         <div class="popup-row"><strong>Area:</strong> ${m.area}</div>
         <div class="popup-row"><strong>Date:</strong> ${m.date} (${m.time})</div>
         <div class="popup-row"><strong>Coords:</strong> ${m.lat.toFixed(4)}, ${m.lon.toFixed(4)}</div>
         ${sevRow}${envRows}`
      );
      clusterLayer.addLayer(marker);
      boundsPts.push([m.lat, m.lon]);
    });

    if (boundsPts.length > 0) {
      crimeMap.fitBounds(L.latLngBounds(boundsPts), { padding: [25, 25], maxZoom: 13 });
    }

    // Legend
    legendEl.innerHTML = Array.from(categoriesSeen)
      .sort()
      .slice(0, 10)
      .map(
        (c) =>
          `<span class="legend-chip"><span class="legend-dot" style="background:${getCategoryColor(c)}"></span>${c}</span>`
      )
      .join("");

    // Area distribution side panel (click to fly to area)
    const areas = payload.area_summary || [];
    const maxCount = areas.length ? areas[0].count : 1;
    areaListEl.innerHTML = areas
      .map((a) => {
        const pct = Math.round((a.count / Math.max(1, maxCount)) * 100);
        return `
          <div class="area-row" data-lat="${a.lat ?? ""}" data-lon="${a.lon ?? ""}">
            <div class="area-row-top">
              <span>${a.area}</span>
              <span>${a.count}</span>
            </div>
            <div class="area-row-sub">Avg Severity: ${a.avg_severity ?? "N/A"}</div>
            <div class="area-bar-track"><div class="area-bar-fill" style="width:${pct}%"></div></div>
          </div>`;
      })
      .join("");

    areaListEl.querySelectorAll(".area-row").forEach((row) => {
      row.addEventListener("click", () => {
        const lat = parseFloat(row.dataset.lat);
        const lon = parseFloat(row.dataset.lon);
        if (!Number.isNaN(lat) && !Number.isNaN(lon)) {
          crimeMap.flyTo([lat, lon], 14, { duration: 0.7 });
        }
      });
    });
  }

  function renderHeatmap(payload) {
    ensureHeatMap();
    if (heatLayer) {
      heatMap.removeLayer(heatLayer);
      heatLayer = null;
    }

    const counterBadge = document.getElementById("heatCounterBadge");
    const disclaimerEl = document.getElementById("heatDisclaimerText");
    const areaListEl = document.getElementById("heatAreaList");

    if (disclaimerEl && payload.disclaimer) disclaimerEl.textContent = payload.disclaimer;
    counterBadge.textContent = `${payload.mapped_count.toLocaleString()} geolocated incidents rendered`;

    if (payload.has_geo && payload.heat_points.length > 0 && L.heatLayer) {
      heatLayer = L.heatLayer(payload.heat_points, {
        radius: 26,
        blur: 18,
        maxZoom: 15,
        gradient: { 0.2: "#0ea5e9", 0.45: "#14b8a6", 0.65: "#facc15", 0.85: "#f97316", 1.0: "#ef4444" },
      }).addTo(heatMap);
      const pts = payload.heat_points.map((p) => [p[0], p[1]]);
      heatMap.fitBounds(L.latLngBounds(pts), { padding: [25, 25], maxZoom: 13 });
    }

    const areas = payload.area_summary || [];
    const maxCount = areas.length ? areas[0].count : 1;
    areaListEl.innerHTML = areas
      .map((a) => {
        const pct = Math.round((a.count / Math.max(1, maxCount)) * 100);
        return `
          <div class="area-row" data-lat="${a.lat ?? ""}" data-lon="${a.lon ?? ""}">
            <div class="area-row-top"><span>${a.area}</span><span>${a.count}</span></div>
            <div class="area-row-sub">Historical recorded count (${a.avg_severity ?? "N/A"} avg sev)</div>
            <div class="area-bar-track"><div class="area-bar-fill" style="width:${pct}%"></div></div>
          </div>`;
      })
      .join("");

    areaListEl.querySelectorAll(".area-row").forEach((row) => {
      row.addEventListener("click", () => {
        const lat = parseFloat(row.dataset.lat);
        const lon = parseFloat(row.dataset.lon);
        if (!Number.isNaN(lat) && !Number.isNaN(lon)) {
          heatMap.flyTo([lat, lon], 14, { duration: 0.7 });
        }
      });
    });
  }

  function renderForecastMap(areaForecast, monthKey, mode) {
    ensureForecastMap();
    if (areaForecast) lastAreaForecast = areaForecast;
    if (mode) fcDisplayMode = mode;

    fcLayer.clearLayers();
    const unsupportedEl = document.getElementById("fcMapUnsupported");
    const badgeEl = document.getElementById("fcMapBadge");
    const disclaimerEl = document.getElementById("fcMapDisclaimer");
    const tableWrap = document.getElementById("fcAreaTableWrap");

    if (!lastAreaForecast || !lastAreaForecast.supported) {
      unsupportedEl.textContent =
        (lastAreaForecast && lastAreaForecast.reason) ||
        "Geographical 2027 forecasting is not supported for this dataset.";
      unsupportedEl.classList.remove("hidden");
      tableWrap.innerHTML = "";
      return;
    }

    unsupportedEl.classList.add("hidden");
    if (disclaimerEl && lastAreaForecast.disclaimer) {
      disclaimerEl.textContent = lastAreaForecast.disclaimer;
    }

    const selectedMonth = monthKey || document.getElementById("fcMapMonthSelect").value || "2027-03";
    badgeEl.textContent =
      fcDisplayMode === "forecast"
        ? `2027 Area Estimate — ${selectedMonth}`
        : "Historical Area Monthly Avg";

    const areas = lastAreaForecast.areas || [];
    const values = areas.map((a) =>
      fcDisplayMode === "forecast"
        ? (a.monthly_2027[selectedMonth] ? a.monthly_2027[selectedMonth].estimated_count : a.estimated_2027_monthly_avg)
        : a.historical_monthly_avg
    );
    const maxVal = Math.max(1, ...values);
    const minVal = Math.min(...values);
    const boundsPts = [];

    areas.forEach((a, idx) => {
      const mData = a.monthly_2027[selectedMonth] || {};
      const val = values[idx];
      const norm = (val - minVal) / Math.max(0.01, maxVal - minVal);
      const color = norm > 0.66 ? "#f43f5e" : norm > 0.33 ? "#f59e0b" : "#14b8a6";
      const radius = 11 + norm * 17;

      const circle = L.circleMarker([a.lat, a.lon], {
        radius,
        fillColor: color,
        color: "#f8fafc",
        weight: 1.5,
        fillOpacity: 0.72,
      });

      circle.bindPopup(
        `<div class="popup-title">${a.area}</div>
         <div class="popup-row"><strong>${selectedMonth} Estimate:</strong> ${mData.estimated_count ?? "N/A"} incidents</div>
         <div class="popup-row"><strong>80% Interval:</strong> ${mData.lower_bound ?? "?"} – ${mData.upper_bound ?? "?"}</div>
         <div class="popup-row"><strong>Historical Monthly Avg:</strong> ${a.historical_monthly_avg} (${a.historical_total} total)</div>
         <div class="popup-row"><strong>Est. Monthly Change:</strong> ${a.monthly_change_pct > 0 ? "+" : ""}${a.monthly_change_pct}%</div>
         <div class="popup-row"><strong>Dominant Category:</strong> ${a.top_category}</div>`
      );
      fcLayer.addLayer(circle);
      boundsPts.push([a.lat, a.lon]);
    });

    if (boundsPts.length > 0) {
      fcMap.fitBounds(L.latLngBounds(boundsPts), { padding: [30, 30], maxZoom: 13 });
    }

    tableWrap.innerHTML = areas
      .map((a, idx) => {
        const val = values[idx];
        const mData = a.monthly_2027[selectedMonth] || {};
        return `
          <div class="area-row" data-lat="${a.lat}" data-lon="${a.lon}">
            <div class="area-row-top">
              <span>${a.area}</span>
              <span>${fcDisplayMode === "forecast" ? `${mData.estimated_count ?? val} est.` : `${a.historical_monthly_avg}/mo`}</span>
            </div>
            <div class="area-row-sub">
              Hist Avg: ${a.historical_monthly_avg}/mo | 2027 Est. Total: ${a.estimated_2027_total} (${a.monthly_change_pct >= 0 ? "+" : ""}${a.monthly_change_pct}%)
            </div>
          </div>`;
      })
      .join("");

    tableWrap.querySelectorAll(".area-row").forEach((row) => {
      row.addEventListener("click", () => {
        const lat = parseFloat(row.dataset.lat);
        const lon = parseFloat(row.dataset.lon);
        if (!Number.isNaN(lat) && !Number.isNaN(lon)) {
          fcMap.flyTo([lat, lon], 14, { duration: 0.7 });
        }
      });
    });
  }

  return {
    invalidateAll,
    renderCrimeMap,
    renderHeatmap,
    renderForecastMap,
  };
})();
