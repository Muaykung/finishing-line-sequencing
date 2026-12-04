async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    headers: {
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...options.headers,
    },
    ...options,
  });
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const message = data?.error || `Request failed (${response.status})`;
    throw new Error(message);
  }
  return data;
}

export function fetchParkingSnapshot() {
  return requestJson('/api/parking');
}

export function fetchExcelWritebackStatus() {
  return requestJson('/api/excel-writeback');
}

export function fetchFinishingQueues() {
  return requestJson('/api/finishing');
}

export function fetchSpaceHistory(positionId) {
  return requestJson(`/api/parking/${encodeURIComponent(positionId)}/history`);
}

export function submitInitialCheck(positionId, payload) {
  return requestJson(`/api/parking/${encodeURIComponent(positionId)}/initial-check`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchIncomingScans() {
  return requestJson('/api/incoming');
}

export function fetchOutgoingReleases() {
  return requestJson('/api/releases');
}

export function extractModelLabel(description) {
  if (!description || typeof description !== 'string') return '';
  const match = description.match(/\bDB\s?\d{3,5}[A-Z]?\b/i);
  if (match) return match[0].replace(/\s+/g, '').toUpperCase();
  const trimmed = description.trim();
  return trimmed.length > 10 ? trimmed.slice(0, 10) : trimmed;
}
