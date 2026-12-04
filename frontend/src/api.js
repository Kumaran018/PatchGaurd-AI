const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export async function fetchHealth() {
  const res = await fetch(`${API_BASE_URL}/api/health`);
  if (!res.ok) {
    throw new Error(`Health check failed (${res.status})`);
  }
  return res.json();
}

export async function submitReview({ source_code, filename }) {
  const res = await fetch(`${API_BASE_URL}/api/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source_code, filename }),
  });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `Review request failed (${res.status})`);
  }
  return res.json();
}

export async function fetchHistory(limit = 50) {
  const res = await fetch(`${API_BASE_URL}/api/history?limit=${limit}`);
  if (!res.ok) {
    throw new Error(`History request failed (${res.status})`);
  }
  return res.json();
}

