import React, { useEffect, useState } from 'react';
import { fetchIncomingScans, fetchOutgoingReleases } from '../api/trolleyApi';
import { formatBangkokTime } from '../i18n';

export default function OperationsModal({ open, onClose, writeback, lang, t }) {
  const [activeTab, setActiveTab] = useState('incoming');
  const [incoming, setIncoming] = useState([]);
  const [outgoing, setOutgoing] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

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
      <div className="modal-pop flex max-h-[86vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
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
          </div>

          {loading ? (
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
