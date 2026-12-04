import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  fetchExcelRecords,
  fetchIncomingScans,
  fetchOutgoingReleases,
} from '../api/trolleyApi';
import { formatBangkokTime } from '../i18n';

const EXCEL_FILES = [
  { id: 'station1', sheet: 'Scan Mould', label: '02.Scan_WO_Moulding (Scan Mould)' },
  { id: 'paint', sheet: 'PAINT IAM', label: '04.Scan_WO_PAINT (PAINT IAM)' },
];

export default function OperationsModal({ open, onClose, writeback, lang, t }) {
  const [activeTab, setActiveTab] = useState('incoming');
  const [incoming, setIncoming] = useState([]);
  const [outgoing, setOutgoing] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [excelKey, setExcelKey] = useState('station1');
  const [excelData, setExcelData] = useState(null);
  const [excelLoading, setExcelLoading] = useState(false);
  const [excelError, setExcelError] = useState('');
  const [excelQuery, setExcelQuery] = useState('');
  const [excelNotice, setExcelNotice] = useState('');
  const [excelPickerOpen, setExcelPickerOpen] = useState(false);
  const [configuredFiles, setConfiguredFiles] = useState([]);

  const handleToggleExcelPicker = async () => {
    const next = !excelPickerOpen;
    setExcelPickerOpen(next);
    setExcelNotice('');
    if (!next) return;
    try {
      const resp = await fetch('/local-excel-files');
      const data = await resp.json();
      if (!resp.ok) throw new Error(data?.error || 'Could not load file list');
      setConfiguredFiles(data.files || []);
    } catch (err) {
      setExcelError(err.message);
    }
  };

  const handleCopyPath = async (filePath, filename) => {
    try {
      await navigator.clipboard.writeText(filePath);
      setExcelNotice(`${t.copiedPathMsg}: ${filename}`);
    } catch {
      setExcelNotice(filePath);
    }
  };

  const handleOpenOnDesktop = async (key, filename) => {
    setExcelNotice('');
    setExcelError('');
    try {
      const resp = await fetch(`/local-open-excel-desktop?key=${encodeURIComponent(key)}`, {
        method: 'POST',
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data?.error || 'Could not open file');
      setExcelNotice(`กำลังเปิด ${data.filename || filename} ใน Microsoft Excel บนเครื่อง...`);
    } catch (err) {
      setExcelError(err.message);
    }
  };

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setLoading(true);
    setError('');
    Promise.all([fetchIncomingScans(), fetchOutgoingReleases()])
      .then(([inc, out]) => {
        if (cancelled) return;
        setIncoming(inc?.events || inc?.items || []);
        setOutgoing(out?.events || out?.items || []);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open]);

  const loadExcelFile = useCallback(async (fileId) => {
    const target = EXCEL_FILES.find((f) => f.id === fileId) || EXCEL_FILES[0];
    setExcelLoading(true);
    setExcelError('');
    try {
      const data = await fetchExcelRecords(target.id, target.sheet);
      setExcelData(data);
    } catch (err) {
      setExcelError(err.message);
      setExcelData(null);
    } finally {
      setExcelLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!open || activeTab !== 'excel') return;
    loadExcelFile(excelKey);
  }, [open, activeTab, excelKey, loadExcelFile]);

  const filteredExcelRows = useMemo(() => {
    const rows = excelData?.records || [];
    const q = excelQuery.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(
      (r) =>
        String(r.row).includes(q) ||
        (r.workOrder && r.workOrder.toLowerCase().includes(q)) ||
        (r.materialCode && r.materialCode.toLowerCase().includes(q)) ||
        (r.description && r.description.toLowerCase().includes(q))
    );
  }, [excelData, excelQuery]);

  if (!open) return null;

  const list = activeTab === 'incoming' ? incoming : outgoing;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="ops-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 backdrop-blur-[2px] p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-pop flex max-h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b-[3px] border-[#00c2ff] bg-gradient-to-r from-[#061325] via-[#0b2240] to-[#0b3558] px-6 py-4 text-white">
          <h2 id="ops-modal-title" className="text-base sm:text-lg font-bold tracking-tight">
            {t.opsModalTitle}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={t.closeModal}
            title={t.closeModal}
            className="close-btn-red inline-flex h-10 w-10 items-center justify-center rounded-xl bg-rose-600 text-white hover:bg-rose-500"
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M18 6 6 18" />
              <path d="m6 6 12 12" />
            </svg>
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          {/* Real Excel Column M Writer Metrics */}
          <div className="grid grid-cols-3 gap-3">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5">
              <p className="text-xs font-semibold text-emerald-900">{t.opsSummarySaved}</p>
              <p className="mt-1 text-2xl font-bold text-emerald-950 tabular-nums">
                {writeback?.saved ?? 0}
              </p>
            </div>
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5">
              <p className="text-xs font-semibold text-amber-900">{t.opsSummaryPending}</p>
              <p className="mt-1 text-2xl font-bold text-amber-950 tabular-nums">
                {writeback?.pending ?? 0}
              </p>
            </div>
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-3.5">
              <p className="text-xs font-semibold text-rose-900">{t.opsSummaryReview}</p>
              <p className="mt-1 text-2xl font-bold text-rose-950 tabular-nums">
                {writeback?.review ?? 0}
              </p>
            </div>
          </div>

          {/* Tabs */}
          <div role="tablist" className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'incoming'}
              onClick={() => setActiveTab('incoming')}
              className={[
                'min-h-[40px] rounded-lg px-3.5 text-sm font-semibold transition-colors',
                activeTab === 'incoming'
                  ? 'bg-slate-900 text-white'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200',
              ].join(' ')}
            >
              {t.tabIncoming} ({incoming.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'outgoing'}
              onClick={() => setActiveTab('outgoing')}
              className={[
                'min-h-[40px] rounded-lg px-3.5 text-sm font-semibold transition-colors',
                activeTab === 'outgoing'
                  ? 'bg-slate-900 text-white'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200',
              ].join(' ')}
            >
              {t.tabOutgoing} ({outgoing.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'excel'}
              onClick={() => setActiveTab('excel')}
              className={[
                'min-h-[40px] rounded-lg px-3.5 text-sm font-semibold transition-colors',
                activeTab === 'excel'
                  ? 'bg-[#0078a8] text-white'
                  : 'bg-sky-50 text-sky-900 border border-sky-200 hover:bg-sky-100',
              ].join(' ')}
            >
              {t.tabExcelViewer}
            </button>
          </div>

          {activeTab === 'excel' ? (
            <div className="space-y-3.5">
              <p className="rounded-xl border border-sky-200 bg-sky-50 px-3.5 py-2.5 text-xs font-medium text-sky-950">
                {t.excelViewerReadOnly}
              </p>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-2">
                  {EXCEL_FILES.map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setExcelKey(f.id)}
                      aria-pressed={excelKey === f.id}
                      className={[
                        'min-h-[38px] rounded-lg border px-3 text-xs font-bold transition-colors',
                        excelKey === f.id
                          ? 'bg-slate-900 text-white border-slate-900'
                          : 'bg-white text-slate-700 border-slate-300 hover:border-slate-500',
                      ].join(' ')}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>

                <div className="flex items-center gap-2">
                  <input
                    type="search"
                    value={excelQuery}
                    onChange={(e) => setExcelQuery(e.target.value)}
                    placeholder={t.excelViewerSearch}
                    aria-label={t.excelViewerSearch}
                    className="min-h-[38px] w-56 rounded-lg border border-slate-300 bg-white px-3 text-xs text-slate-900"
                  />
                  <button
                    type="button"
                    disabled={excelLoading}
                    onClick={() => loadExcelFile(excelKey)}
                    className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-xs font-bold text-slate-700 hover:bg-slate-50 active:scale-95 disabled:opacity-60 transition-all"
                  >
                    <svg
                      width="13"
                      height="13"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2.4"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      className={excelLoading ? 'animate-spin' : ''}
                      aria-hidden="true"
                    >
                      <path d="M21 12a9 9 0 1 1-2.64-6.36" />
                      <path d="M21 3v6h-6" />
                    </svg>
                    <span>{t.refresh}</span>
                  </button>
                  <button
                    type="button"
                    onClick={handleToggleExcelPicker}
                    aria-expanded={excelPickerOpen}
                    className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg bg-emerald-700 px-3 text-xs font-bold text-white hover:bg-emerald-800 active:scale-95 transition-all"
                  >
                    <span>{t.openInExcelBtn}</span>
                  </button>
                </div>
              </div>

              {excelPickerOpen && (
                <div className="panel-enter rounded-xl border border-emerald-300 bg-emerald-50/70 p-3.5 space-y-2">
                  <p className="text-xs font-bold text-emerald-950">{t.excelMenuTitle}</p>
                  <ul className="space-y-1.5">
                    {configuredFiles.map((file) => (
                      <li
                        key={file.key}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-white px-3 py-2 text-xs"
                      >
                        <div className="min-w-0">
                          <span className="font-bold text-slate-900">{file.filename}</span>{' '}
                          <span className="text-slate-500">({file.label})</span>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <span
                            className={[
                              'rounded px-2 py-0.5 text-[11px] font-bold',
                              file.available
                                ? 'bg-emerald-100 text-emerald-800'
                                : 'bg-rose-100 text-rose-800',
                            ].join(' ')}
                          >
                            {file.available ? t.excelFileReady : t.excelFileMissing}
                          </span>
                          {file.available && (
                            <a
                              href={`/local-download-excel?key=${encodeURIComponent(file.key)}`}
                              download={file.filename}
                              className="inline-flex min-h-[30px] items-center rounded-md bg-emerald-700 px-2.5 text-[11px] font-bold text-white hover:bg-emerald-800 active:scale-95 transition-all"
                            >
                              Excel
                            </a>
                          )}
                          <button
                            type="button"
                            onClick={() => handleCopyPath(file.path, file.filename)}
                            className="min-h-[30px] rounded-md border border-slate-300 bg-slate-50 px-2 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                          >
                            {t.copyPathBtn}
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {excelNotice && (
                <p
                  role="status"
                  className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-900"
                >
                  {excelNotice}
                </p>
              )}

              {excelData && (
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 tabular-nums">
                  <span>
                    {excelData.filename} ({excelData.sheet}) · {t.excelTotalRows}:{' '}
                    <strong className="text-slate-900">{excelData.totalValidRows}</strong>
                  </span>
                  <span>
                    {t.updatedAt}: {formatBangkokTime(excelData.fileModifiedAt, lang)}
                  </span>
                </div>
              )}

              {excelLoading && !excelData ? (
                <p className="text-sm text-slate-600">{t.refreshing}</p>
              ) : excelError ? (
                <p className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-800">
                  {excelError}
                </p>
              ) : (
                <div
                  className={[
                    'overflow-auto rounded-xl border border-slate-200 max-h-80 transition-opacity duration-150',
                    excelLoading ? 'opacity-60' : 'opacity-100',
                  ].join(' ')}
                >
                  <table className="w-full text-left text-xs border-collapse">
                    <thead className="sticky top-0 bg-slate-100 text-slate-700 font-bold border-b border-slate-200">
                      <tr>
                        <th className="px-3 py-2">{t.mRow}</th>
                        <th className="px-3 py-2">{t.workOrder}</th>
                        <th className="px-3 py-2">{t.materialCode}</th>
                        <th className="px-3 py-2">{t.modelDesc}</th>
                        <th className="px-3 py-2 text-right">{t.quantity}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {filteredExcelRows.map((r) => (
                        <tr key={`${r.row}-${r.workOrder}`} className="hover:bg-sky-50/50">
                          <td className="px-3 py-2 font-bold text-slate-600 tabular-nums">
                            {r.row}
                          </td>
                          <td className="px-3 py-2 font-bold text-slate-900 tabular-nums">
                            {r.workOrder}
                          </td>
                          <td className="px-3 py-2 text-slate-700 tabular-nums">
                            {r.materialCode}
                          </td>
                          <td className="px-3 py-2 text-slate-800">{r.description}</td>
                          <td className="px-3 py-2 text-right font-semibold text-slate-900 tabular-nums">
                            {r.quantity} {r.unit}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          ) : loading ? (
            <p className="text-sm text-slate-600">{t.refreshing}</p>
          ) : error ? (
            <p className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-800">
              {error}
            </p>
          ) : list.length === 0 ? (
            <p className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-600">
              {t.noEvents}
            </p>
          ) : (
            <ul className="space-y-2.5">
              {list.slice(0, 20).map((ev, idx) => {
                const rec = ev.record || ev;
                return (
                  <li
                    key={ev.eventId || ev.id || idx}
                    className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-slate-900 tabular-nums">
                        WO {rec.workOrder || '-'}
                      </span>
                      <span className="text-xs font-medium text-slate-500 tabular-nums">
                        {t.mRow} {rec.row || ev.rowNumber || '-'} ·{' '}
                        {formatBangkokTime(
                          ev.observedAt || rec.sourceSavedAt || ev.recordedAt,
                          lang
                        )}
                      </span>
                    </div>
                    <p className="mt-1 text-xs font-medium text-slate-700">
                      {rec.materialCode || '-'} / {rec.description || '-'} / {rec.quantity || '-'}{' '}
                      {rec.unit || ''}
                    </p>
                    {ev.reason && (
                      <p className="mt-1 text-[11px] text-slate-500">{ev.reason}</p>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
