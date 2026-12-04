import React from 'react';
import { extractModelLabel } from '../api/trolleyApi';

export default function FinishingQueues({ finishing, onLocatePosition, horizontal = false, t }) {
  const isConnected =
    finishing &&
    finishing.status === 'available' &&
    finishing.collection?.status === 'available';
  const allItems = isConnected ? finishing.collection.items || [] : [];
  const oeQueue = allItems.filter((item) => item.line === 'OE');
  const iamQueue = allItems.filter((item) => item.line === 'IAM');

  const renderQueueCard = (title, code, items) => {
    const nextItem = items[0];
    const following = items.slice(1, 5);
    const isOe = code === 'OE';
    const headerTone = isOe
      ? 'bg-gradient-to-r from-[#005f87] to-[#0089c4] text-white'
      : 'bg-gradient-to-r from-[#0b5a53] to-[#0f766e] text-white';
    const countTone = isOe
      ? 'bg-white/20 text-white border-white/30'
      : 'bg-white/20 text-white border-white/30';

    return (
      <div className="flex-1 flex flex-col rounded-2xl border border-slate-200/90 bg-white overflow-hidden shadow-sm transition-shadow hover:shadow-md">
        <div className={['flex items-center justify-between px-4 py-3', headerTone].join(' ')}>
          <div className="flex items-center gap-2.5">
            <span className="inline-flex rounded-md bg-white/20 px-2 py-0.5 text-xs font-bold text-white tracking-wide">
              {code}
            </span>
            <h3 className="text-base font-bold text-white">{title}</h3>
          </div>
          <span
            className={[
              'rounded-md border px-2.5 py-0.5 text-xs font-bold tabular-nums',
              countTone,
            ].join(' ')}
          >
            {items.length}
          </span>
        </div>

        <div className="flex-1 flex flex-col justify-center p-4">
          {!isConnected ? (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-600 leading-relaxed">
              <p className="font-bold text-slate-800">{t.finishingOffline}</p>
              <p className="mt-1">{t.finishingOfflineHint}</p>
            </div>
          ) : items.length === 0 ? (
            <p className="text-sm text-slate-600">{t.finishingEmptyLine}</p>
          ) : (
            <div className="space-y-3">
              {/* Primary Next Pickup Callout (Hierarchical emphasis per R-14) */}
              {nextItem && (
                <div className="rounded-xl border-2 border-[#0099d6]/40 bg-sky-50/60 p-3.5 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <span className="inline-block rounded bg-[#0078a8] px-2 py-0.5 text-[11px] font-bold text-white">
                      {t.nextPickupBadge} #1
                    </span>
                    <div className="mt-1.5 flex items-baseline gap-2">
                      <span className="text-xl font-bold text-slate-950 tabular-nums">
                        {nextItem.positionId}
                      </span>
                      <span className="truncate text-sm font-bold text-slate-800">
                        {extractModelLabel(nextItem.description) || nextItem.workOrder}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-700 tabular-nums">
                      WO {nextItem.workOrder} · {nextItem.quantity} {nextItem.unit || ''}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onLocatePosition(nextItem.positionId)}
                    className="shrink-0 min-h-[40px] rounded-lg bg-[#0078a8] px-3 text-xs font-semibold text-white hover:bg-[#005f87] transition-colors"
                  >
                    {t.locateOnMap}
                  </button>
                </div>
              )}

              {/* Compact Following List */}
              {following.length > 0 && (
                <ol className="divide-y divide-slate-100 rounded-xl border border-slate-200">
                  {following.map((item, idx) => (
                    <li
                      key={`${item.positionId}-${item.workOrder}-${idx}`}
                      className="flex items-center justify-between gap-3 px-3 py-2.5 text-xs"
                    >
                      <div className="min-w-0">
                        <span className="font-bold text-slate-900 tabular-nums">
                          #{idx + 2} · {item.positionId}
                        </span>{' '}
                        <span className="font-semibold text-slate-700">
                          {extractModelLabel(item.description) || item.workOrder}
                        </span>
                        <p className="text-slate-500 tabular-nums">
                          WO {item.workOrder} · {item.quantity} {item.unit || ''}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => onLocatePosition(item.positionId)}
                        className="shrink-0 min-h-[34px] rounded-md border border-slate-300 bg-white px-2.5 font-semibold text-slate-700 hover:border-[#0078a8] hover:text-[#0078a8]"
                      >
                        {t.locateOnMap}
                      </button>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          )}
        </div>
      </div>
    );
  };

  return (
    <aside
      aria-labelledby="finishing-heading"
      className={
        horizontal
          ? 'grid grid-cols-1 md:grid-cols-2 gap-6'
          : 'flex-1 flex flex-col gap-4'
      }
    >
      <h2 id="finishing-heading" className="sr-only">
        {t.finishingTitle}
      </h2>
      {renderQueueCard(t.comecOe, 'OE', oeQueue)}
      {renderQueueCard(t.comecIam, 'IAM', iamQueue)}
    </aside>
  );
}
