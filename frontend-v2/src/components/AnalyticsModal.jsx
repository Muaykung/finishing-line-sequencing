import React, { useEffect, useMemo } from 'react';
import { extractModelLabel } from '../api/trolleyApi';
import { formatWaitDuration, getWaitHours } from '../i18n';

export default function AnalyticsModal({ open, onClose, positions, onSelectBay, lang, t }) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  const stats = useMemo(() => {
    const all = positions || [];
    const laneA = all.filter((p) => p.lane === 'A');
    const laneB = all.filter((p) => p.lane === 'B');
    const countLane = (arr) => ({
      active: arr.filter((p) => p.status === 'occupied' || p.status === 'reserved').length,
      available: arr.filter((p) => p.status === 'available').length,
      unchecked: arr.filter((p) => p.status === 'needs-check').length,
      total: arr.length || 25,
    });

    const activePositions = all
      .filter((p) => (p.status === 'occupied' || p.status === 'reserved') && p.assignment)
      .map((p) => ({
        ...p,
        model: extractModelLabel(p.assignment.description) || '?',
        waitHours: getWaitHours(p.assignment.startedAt),
      }))
      .sort((a, b) => (b.waitHours ?? -1) - (a.waitHours ?? -1));

    const modelMap = new Map();
    for (const p of activePositions) {
      const prev = modelMap.get(p.model) || { model: p.model, carts: 0, qty: 0 };
      prev.carts += 1;
      prev.qty += Number.parseFloat(p.assignment.quantity) || 0;
      modelMap.set(p.model, prev);
    }
    const models = Array.from(modelMap.values()).sort((a, b) => b.carts - a.carts);

    return {
      laneA: countLane(laneA),
      laneB: countLane(laneB),
      activePositions,
      models,
    };
  }, [positions]);

  if (!open) return null;

  const maxModelCarts = Math.max(1, ...stats.models.map((m) => m.carts));

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="analytics-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 backdrop-blur-[2px] p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-pop flex max-h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b-[3px] border-[#00c2ff] bg-gradient-to-r from-[#061325] via-[#0b2240] to-[#0b3558] px-6 py-4 text-white">
          <h2 id="analytics-modal-title" className="text-base sm:text-lg font-bold tracking-tight">
            {t.analyticsTitle}
          </h2>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => window.print()}
              className="min-h-[38px] rounded-lg border border-white/20 bg-white/10 px-3 text-xs font-semibold text-white hover:bg-white/20 transition-colors"
            >
              {t.printReportBtn}
            </button>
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
        </div>

        <div className="flex-1 overflow-y-auto p-5 sm:p-6 space-y-6">
          {/* 1. Lane A vs Lane B Comparison */}
          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">{t.analyticsLaneComp}</h3>
            {[
              { label: t.laneA, data: stats.laneA, badge: 'bg-[#0089c4]' },
              { label: t.laneB, data: stats.laneB, badge: 'bg-[#0f3d66]' },
            ].map(({ label, data, badge }) => (
              <div key={label} className="space-y-1">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                  <span className="inline-flex items-center gap-2">
                    <span className={['h-2.5 w-2.5 rounded-sm', badge].join(' ')} aria-hidden="true" />
                    {label}
                  </span>
                  <span className="tabular-nums">
                    {data.available} {t.shortAvailable} · {data.active} active · {data.unchecked} {t.shortNeedsCheck}
                  </span>
                </div>
                <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-200">
                  {data.available > 0 && (
                    <div
                      className="bg-emerald-500"
                      style={{ width: `${(data.available / data.total) * 100}%` }}
                    />
                  )}
                  {data.active > 0 && (
                    <div
                      className="bg-[#0089c4]"
                      style={{ width: `${(data.active / data.total) * 100}%` }}
                    />
                  )}
                </div>
              </div>
            ))}
          </div>

          {/* 2. Active Models Breakdown */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">{t.analyticsModelsTitle}</h3>
            {stats.models.length === 0 ? (
              <p className="text-sm text-slate-600">{t.analyticsNoActive}</p>
            ) : (
              <div className="space-y-2.5">
                {stats.models.map((m) => (
                  <div key={m.model} className="space-y-1">
                    <div className="flex items-center justify-between text-xs font-bold text-slate-800">
                      <span>{m.model}</span>
                      <span className="tabular-nums text-slate-600">
                        {m.carts} {t.analyticsCartsUnit} · Qty {m.qty}
                      </span>
                    </div>
                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-[#0078a8] to-[#00b4ee]"
                        style={{ width: `${(m.carts / maxModelCarts) * 100}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* 3. Aging / Dwell Time Ranking */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">{t.analyticsAgingTitle}</h3>
            {stats.activePositions.length === 0 ? (
              <p className="text-sm text-slate-600">{t.analyticsNoActive}</p>
            ) : (
              <ol className="space-y-2">
                {stats.activePositions.map((pos) => {
                  const hrs = pos.waitHours ?? 0;
                  const level =
                    hrs >= 24
                      ? { label: t.agingOverdue, cls: 'bg-rose-100 text-rose-900 border-rose-300' }
                      : hrs >= 12
                      ? { label: t.agingWarn, cls: 'bg-amber-100 text-amber-950 border-amber-300' }
                      : { label: t.agingNormal, cls: 'bg-emerald-100 text-emerald-900 border-emerald-300' };
                  return (
                    <li
                      key={pos.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm"
                    >
                      <div className="flex items-center gap-3">
                        <button
                          type="button"
                          onClick={() => {
                            onClose();
                            onSelectBay(pos.id);
                          }}
                          className="rounded-md bg-slate-900 px-2.5 py-1 text-xs font-bold text-white hover:bg-[#0078a8] tabular-nums"
                        >
                          {pos.id}
                        </button>
                        <div>
                          <p className="font-bold text-slate-900 text-xs sm:text-sm">
                            {pos.model} · WO {pos.assignment.workOrder}
                          </p>
                          <p className="text-xs text-slate-600 tabular-nums">
                            {pos.assignment.quantity} {pos.assignment.unit}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-bold text-slate-800 tabular-nums">
                          {formatWaitDuration(pos.assignment.startedAt, lang)}
                        </span>
                        <span
                          className={[
                            'rounded-md border px-2 py-0.5 text-[11px] font-bold',
                            level.cls,
                          ].join(' ')}
                        >
                          {level.label}
                        </span>
                      </div>
                    </li>
                  );
                })}
              </ol>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
