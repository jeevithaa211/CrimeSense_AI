/**
 * CrimeSense AI — Backend API Client & UI Feedback Helpers
 */
window.CrimeAPI = (function () {
  const loaderEl = () => document.getElementById("globalLoader");
  const loaderTextEl = () => document.getElementById("loaderText");
  const toastContainer = () => document.getElementById("toastContainer");

  let activeRequests = 0;

  function setLoading(show, message = "Processing dataset & models...") {
    const el = loaderEl();
    if (!el) return;
    if (show) {
      activeRequests += 1;
      if (loaderTextEl()) loaderTextEl().textContent = message;
      el.classList.remove("hidden");
    } else {
      activeRequests = Math.max(0, activeRequests - 1);
      if (activeRequests === 0) el.classList.add("hidden");
    }
  }

  function showToast(message, type = "info") {
    const box = toastContainer();
    if (!box) return;
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.textContent = message;
    box.appendChild(toast);
    setTimeout(() => toast.remove(), 4200);
  }

  async function request(url, options = {}, loadingMessage = null) {
    if (loadingMessage) setLoading(true, loadingMessage);
    try {
      const resp = await fetch(url, options);
      const isJson = (resp.headers.get("content-type") || "").includes("application/json");
      const data = isJson ? await resp.json() : await resp.text();
      if (!resp.ok) {
        const msg = (data && data.error) ? data.error : `Request failed (${resp.status})`;
        throw new Error(msg);
      }
      return data;
    } catch (err) {
      showToast(err.message || "Network error occurred.", "error");
      throw err;
    } finally {
      if (loadingMessage) setLoading(false);
    }
  }

  function qs(params) {
    const sp = new URLSearchParams();
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v).trim() !== "") {
        sp.set(k, String(v));
      }
    });
    const str = sp.toString();
    return str ? `?${str}` : "";
  }

  return {
    showToast,
    setLoading,
    getHealth: () => request("/api/health"),
    getDatasetInfo: () => request("/api/dataset/info"),
    inspectDataset: (formData) =>
      request("/api/dataset/inspect", { method: "POST", body: formData }, "Inspecting uploaded dataset..."),
    applyDataset: (payload) =>
      request(
        "/api/dataset/apply",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        },
        "Cleaning dataset & retraining 2027 forecast model..."
      ),
    resetDataset: () =>
      request("/api/dataset/reset", { method: "POST" }, "Restoring default Bengaluru dataset..."),
    getDashboard: () => request("/api/dashboard", {}, "Loading dashboard analytics..."),
    getMap: (filters) => request(`/api/map${qs(filters)}`, {}, "Loading crime map markers..."),
    getHeatmap: (filters) => request(`/api/heatmap${qs(filters)}`, {}, "Updating crime heatmap..."),
    getAnalysis: () => request("/api/analysis", {}, "Running statistical & anomaly analysis..."),
    getForecast: (category = "All") =>
      request(`/api/forecast${qs({ category })}`, {}, "Training 2027 Prophet forecasting model..."),
    getExplainer: () => request("/api/explainer", {}, "Generating AI trend explanations..."),
    askChat: (query) =>
      request("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query }),
      }),
    getCompare: (params) => request(`/api/compare${qs(params)}`, {}, "Computing comparison..."),
    getCalendar: (params) => request(`/api/calendar${qs(params)}`, {}, "Loading pattern calendar..."),
  };
})();
