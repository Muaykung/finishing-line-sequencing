import React, { useCallback, useEffect, useState } from 'react';
import {
  applyLiveStart,
  fetchLiveStartHistory,
  fetchLiveStartPreview,
  generateRequestId,
} from '../api/trolleyApi';
import { formatBangkokTime } from '../i18n';

export default function LiveStartModal({ open, onClose, onStarted, lang, t }) {
  const [preview, setPreview] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [reportedBy, setReportedBy] = useState('');
  const [reason, setReason] = useState('');
  const [acks, setAcks] = useState({
    historicalOnly: false,
    wholeLoad: false,
    authoritativeSources: false,
    inventoryAcknowledged: false,
  });
  const [submitting, setSubmitting] = useState(false);
  const [resultMsg, setResultMsg] = useState({ type: '', text: '' });

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  const loadData = useCallback(async (isManual = false) => {
    setLoading(true);
    setError('');
    const started = performance.now();
    try {
      const [prev, hist] = await Promise.all([
        fetchLiveStartPreview(),
        fetchLiveStartHistory().catch(() => ({ items: [] })),
      ]);
      if (isManual) {
        const elapsed = performance.now() - started;
        if (elapsed < 350) {
          await new Promise((r) => setTimeout(r, 350 - elapsed));
        }
      }
      setPreview(prev);
      setHistory(hist.items || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    setResultMsg({ type: '', text: '' });
    setAcks({
      historicalOnly: false,
      wholeLoad: false,
      authoritativeSources: false,
      inventoryAcknowledged: false,
    });
    loadData();
  }, [open, loadData]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!preview?.token) return;
    setSubmitting(true);
    setResultMsg({ type: '', text: '' });
    try {
      await applyLiveStart({
        token: preview.token,
        requestId: generateRequestId(),
        reportedBy: reportedBy.trim(),
        reason: reason.trim(),
        ...acks,
      });
      setResultMsg({ type: 'success', text: t.liveStartSuccess });
      setReason('');
      await loadData();
      if (onStarted) onStarted();
    } catch (err) {
      setResultMsg({ type: 'error', text: err.message });
    } finally {
      setSubmitting(false);
    }
  };

  if (!open) return null;

  const canApply = Boolean(
    preview?.enabled &&
      (!preview?.blockers || preview.blockers.length === 0) &&
      preview?.token
  );

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="live-start-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 backdrop-blur-[2px] p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-pop flex max-h-[88vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b-[3px] border-[#00c2ff] bg-gradient-to-r from-[#061325] via-[#0b2240] to-[#0b3558] px-6 py-4 text-white">
          <h2 id="live-start-modal-title" className="text-base sm:text-lg font-bold tracking-tight">
            {t.liveStartTitle}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={t.closeModal}
            title={t.closeModal}
            className="close-btn-red inline-flex h-10 w-10 items-center justify-center rounded-xl bg-rose-600 text-white hover:bg-rose-500"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M18 6 6 18" />
              <path d="m6 6 12 12" />
            </svg>
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 sm:p-6 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs sm:text-sm text-slate-600">{t.liveStartIntro}</p>
            <button
              type="button"
              disabled={loading}
              onClick={() => loadData(true)}
              className="inline-flex shrink-0 min-h-[38px] items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-xs font-bold text-slate-800 hover:bg-slate-50 active:scale-95 disabled:opacity-60 transition-all"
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
                className={loading ? 'animate-spin' : ''}
                aria-hidden="true"
              >
                <path d="M21 12a9 9 0 1 1-2.64-6.36" />
                <path d="M21 3v6h-6" />
              </svg>
              <span>{loading ? t.refreshing : t.liveStartReload}</span>
            </button>
          </div>

          {loading ? (
            <p className="text-sm text-slate-600">{t.refreshing}</p>
          ) : error ? (
            <p className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-800">
              {error}
            </p>
          ) : preview ? (
            <>
              {/* Source snapshots */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {(preview.sources || []).map((s) => (
                  <div
                    key={s.source}
                    className={[
                      'rounded-xl border p-3.5 text-xs',
                      s.available
                        ? 'border-emerald-200 bg-emerald-50/70 text-emerald-950'
                        : 'border-rose-200 bg-rose-50 text-rose-950',
                    ].join(' ')}
                  >
                    <p className="font-bold text-sm">{s.sheet}</p>
                    <p className="mt-0.5 truncate text-slate-700">{s.filename || '-'}</p>
                    <p className="mt-1 tabular-nums">
                      Rows: {s.historicalRows ?? 0} · High row: {s.snapshotHighRow ?? 0}
                    </p>
                  </div>
                ))}
              </div>

              {/* Blockers if any */}
              {preview.blockers?.length > 0 && (
                <div className="rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-950">
                  <p className="font-bold mb-1">{t.liveStartBlockedTitle}</p>
                  <ul className="list-disc pl-5 space-y-1">
                    {preview.blockers.map((b, i) => (
                      <li key={i}>{b}</li>
                    ))}
                  </ul>
                </div>
              )}

              {resultMsg.text && (
                <p
                  role="status"
                  className={[
                    'rounded-xl border px-4 py-3 text-sm font-semibold',
                    resultMsg.type === 'success'
                      ? 'border-emerald-300 bg-emerald-50 text-emerald-900'
                      : 'border-rose-300 bg-rose-50 text-rose-900',
                  ].join(' ')}
                >
                  {resultMsg.text}
                </p>
              )}

              {/* Confirmation Form */}
              <form
                onSubmit={handleSubmit}
                className="rounded-xl border border-slate-200 bg-slate-50 p-4 space-y-3"
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label htmlFor="ls-staff" className="block text-xs font-semibold text-slate-700">
                      {t.staffNameLabel}
                    </label>
                    <input
                      id="ls-staff"
                      type="text"
                      required
                      disabled={!canApply}
                      minLength={2}
                      maxLength={80}
                      value={reportedBy}
                      onChange={(e) => setReportedBy(e.target.value)}
                      placeholder={t.staffPlaceholder}
                      className="mt-1 min-h-[42px] w-full rounded-lg border border-slate-300 bg-white px-3 text-sm disabled:bg-slate-100"
                    />
                  </div>
                  <div>
                    <label htmlFor="ls-reason" className="block text-xs font-semibold text-slate-700">
                      {t.reasonLabel}
                    </label>
                    <input
                      id="ls-reason"
                      type="text"
                      required
                      disabled={!canApply}
                      minLength={5}
                      maxLength={1000}
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                      placeholder={t.liveStartReasonPlaceholder}
                      className="mt-1 min-h-[42px] w-full rounded-lg border border-slate-300 bg-white px-3 text-sm disabled:bg-slate-100"
                    />
                  </div>
                </div>

                <div className="space-y-2 text-xs text-slate-800 pt-1">
                  {[
                    ['historicalOnly', t.ackHistorical],
                    ['wholeLoad', t.ackWholeLoad],
                    ['authoritativeSources', t.ackSources],
                    ['inventoryAcknowledged', t.ackInventory],
                  ].map(([key, label]) => (
                    <label key={key} className="flex items-start gap-2">
                      <input
                        type="checkbox"
                        required
                        disabled={!canApply}
                        checked={acks[key]}
                        onChange={(e) =>
                          setAcks((prev) => ({ ...prev, [key]: e.target.checked }))
                        }
                        className="mt-0.5 h-4 w-4 accent-[#0078a8]"
                      />
                      <span>{label}</span>
                    </label>
                  ))}
                </div>

                <div className="flex justify-end pt-1">
                  <button
                    type="submit"
                    disabled={!canApply || submitting}
                    className="min-h-[42px] rounded-xl bg-[#0078a8] px-5 text-sm font-semibold text-white hover:bg-[#005f87] disabled:bg-slate-300 disabled:text-slate-500"
                  >
                    {submitting ? t.savingCheck : t.liveStartSubmit}
                  </button>
                </div>
              </form>

              {/* Recorded Start History */}
              {history.length > 0 && (
                <div className="border-t border-slate-200 pt-3">
                  <h3 className="text-xs font-bold text-slate-700 mb-2">
                    {t.liveStartHistoryTitle} ({history.length})
                  </h3>
                  <ul className="space-y-1.5 text-xs">
                    {history.slice(0, 5).map((h, i) => (
                      <li
                        key={h.startId || i}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2"
                      >
                        <span className="font-bold text-slate-900">
                          {h.reportedBy}: <span className="font-normal text-slate-700">{h.reason}</span>
                        </span>
                        <span className="text-slate-500 tabular-nums">
                          {formatBangkokTime(h.startedAt, lang)}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
