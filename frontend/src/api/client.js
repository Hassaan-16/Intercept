/** Lightweight REST client for the Intercept FastAPI backend. */

const API_BASE = "";

async function jsonFetch(url, options = {}) {
  const res = await fetch(`${API_BASE}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`HTTP ${res.status}: ${text}`);
  }
  return res.json();
}

export function fetchCatalog() {
  return jsonFetch("/api/catalog");
}

export function fetchScenarios() {
  return jsonFetch("/api/scenarios");
}

export function fetchScenarioDetail(filename) {
  return jsonFetch(`/api/scenarios/${encodeURIComponent(filename)}`);
}

export function saveCustomScenario(payload) {
  return jsonFetch("/api/scenarios", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function previewCustomScenario(payload) {
  return jsonFetch("/api/scenarios/preview", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteCustomScenario(filename) {
  return jsonFetch(`/api/scenarios/${encodeURIComponent(filename)}`, {
    method: "DELETE",
  });
}

export function fetchPolicies() {
  return jsonFetch("/api/policies");
}

export function runSimulation(payload) {
  return jsonFetch("/api/sim/run", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function comparePolicies(payload) {
  return jsonFetch("/api/sim/compare", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function startTraining(payload) {
  return jsonFetch("/api/training/start", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getTrainingJob(jobId) {
  return jsonFetch(`/api/training/jobs/${jobId}`);
}
