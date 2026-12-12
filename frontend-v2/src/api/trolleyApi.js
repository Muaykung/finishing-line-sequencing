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

export function generateRequestId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16);
  });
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

export function retryWriteColumnM(positionId, payload) {
  return requestJson(`/api/parking/${encodeURIComponent(positionId)}/retry-write-m`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function supervisorReleaseBay(positionId, payload) {
  return requestJson(`/api/parking/${encodeURIComponent(positionId)}/supervisor-release`, {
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

export function fetchExcelSources() {
  return requestJson('/api/excel/sources');
}

export function fetchExcelRecords(source, sheet) {
  return requestJson(
    `/api/excel/records?source=${encodeURIComponent(source)}&sheet=${encodeURIComponent(sheet)}`
  );
}

export function fetchReviews(source = 'station1', scope = 'live') {
  return requestJson(
    `/api/reviews?source=${encodeURIComponent(source)}&scope=${encodeURIComponent(scope)}`
  );
}

export function fetchReviewDetail(eventId) {
  return requestJson(`/api/reviews/${encodeURIComponent(eventId)}`);
}

export function saveReviewNote(eventId, payload) {
  return requestJson(`/api/reviews/${encodeURIComponent(eventId)}/notes`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function approveReviewItem(eventId, payload) {
  return requestJson(`/api/reviews/${encodeURIComponent(eventId)}/approve`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function resumeScanSource(payload) {
  return requestJson('/api/reviews/resume', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchLiveStartPreview() {
  return requestJson('/api/live-start');
}

export function fetchLiveStartHistory() {
  return requestJson('/api/live-start/history');
}

export function applyLiveStart(payload) {
  return requestJson('/api/live-start', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchFinishingSettings() {
  return requestJson('/api/finishing/settings');
}

export function saveFinishingSettings(payload) {
  return requestJson('/api/finishing/settings', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function openAllAvailableBays(payload = {}) {
  return requestJson('/api/parking/open-all-available', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function extractModelLabel(description) {
  if (!description || typeof description !== 'string') return '';
  const match = description.match(/\bDB\s?\d{3,5}[A-Z]?\b/i);
  if (match) return match[0].replace(/\s+/g, '').toUpperCase();
  const trimmed = description.trim();
  return trimmed.length > 10 ? trimmed.slice(0, 10) : trimmed;
}
