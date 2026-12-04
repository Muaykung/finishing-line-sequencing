import React, { useEffect, useMemo, useState } from 'react';
import { extractModelLabel } from '../api/trolleyApi';
import { formatBangkokTime } from '../i18n';

export default function FindModelModal({ open, onClose, positions, onSelectBay, lang, t }) {
  const [selectedModel, setSelectedModel] = useState('all');

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  const activeLoads = useMemo(() => {
    return (positions || [])
      .filter((p) => (p.status === 'occupied' || p.status === 'reserved') && p.assignment)
      .map((p) => ({
        ...p,
        modelKey: extractModelLabel(p.assignment.description) || '?',
      }))
      .sort((a, b) => {
        const ta = a.assignment.startedAt ? new Date(a.assignment.startedAt).getTime() : Number.MAX_SAFE_INTEGER;
        const tb = b.assignment.startedAt ? new Date(b.assignment.startedAt).getTime() : Number.MAX_SAFE_INTEGER;
        return ta - tb;
      });
  }, [positions]);

  const models = useMemo(() => {
    return Array.from(new Set(activeLoads.map((item) => item.modelKey))).sort();
  }, [activeLoads]);

  const visible = useMemo(() => {
    if (selectedModel === 'all') return activeLoads;
    return activeLoads.filter((item) => item.modelKey === selectedModel);
  }, [activeLoads, selectedModel]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="find-model-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 backdrop-blur-[2px] p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-pop flex max-h-[86vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b-[3px] border-[#00c2ff] bg-gradient-to-r from-[#061325] via-[#0b2240] to-[#0b3558] px-6 py-4 text-white">
          <h2 id="find-model-title" className="text-base sm:text-lg font-bold tracking-tight">
            {t.findModelTitle}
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
          <p className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs sm:text-sm text-sky-950">
            {t.findModelHint}
          </p>

          <div>
            <label htmlFor="model-select" className="block text-xs font-bold text-slate-700 mb-1.5">
              {t.findModelSelectLabel}
            </label>
            <select
              id="model-select"
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              className="min-h-[44px] w-full rounded-xl border border-slate-300 bg-white px-3.5 text-sm font-semibold text-slate-900"
            >
              <option value="all">
                {t.filterAll} ({activeLoads.length})
              </option>
              {models.map((m) => (
                <option key={m} value={m}>
                  {m} ({activeLoads.filter((x) => x.modelKey === m).length})
                </option>
              ))}
            </select>
          </div>

          {visible.length === 0 ? (
            <p className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-600">
              {t.findModelEmpty}
            </p>
          ) : (
            <ol className="space-y-2.5">
              {visible.map((pos, idx) => (
                <li
                  key={pos.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-slate-900 text-xs font-bold text-white tabular-nums">
                        {idx + 1}
                      </span>
                      <span className="text-base font-extrabold text-slate-950 tabular-nums">
                        {pos.id}
                      </span>
                      <span className="rounded bg-sky-100 px-2 py-0.5 text-xs font-bold text-sky-900">
                        {pos.modelKey}
                      </span>
                      <span className="text-xs font-semibold text-slate-600">
                        ({pos.status === 'occupied' ? t.shortOccupied : t.shortReserved})
                      </span>
                    </div>
                    <p className="mt-1 text-xs font-medium text-slate-700 tabular-nums">
                      WO {pos.assignment.workOrder} · {pos.assignment.materialCode || '-'} ·{' '}
                      {pos.assignment.quantity} {pos.assignment.unit || ''}
                    </p>
                    <p className="text-[11px] text-slate-500 tabular-nums">
                      {formatBangkokTime(pos.assignment.startedAt, lang)}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      onClose();
                      onSelectBay(pos.id);
                    }}
                    className="min-h-[38px] rounded-lg bg-[#0078a8] px-3.5 text-xs font-semibold text-white hover:bg-[#005f87]"
                  >
                    {t.locateOnMap}
                  </button>
                </li>
              ))}
            </ol>
          )}
        </div>
      </div>
    </div>
  );
}
