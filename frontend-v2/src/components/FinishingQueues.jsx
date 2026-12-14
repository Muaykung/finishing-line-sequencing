import React from 'react';
import { extractModelLabel } from '../api/trolleyApi';

export default function FinishingQueues({
  finishing,
  onLocatePosition,
  horizontal = false,
  compactTv = false,
  t,
}) {
  const isConnected =
    finishing &&
    finishing.status === 'available' &&
    finishing.collection?.status === 'available';
  const allItems = isConnected ? finishing.collection.items || [] : [];
  const oeQueue = allItems.filter((item) => item.line === 'OE');
  const iamQueue = allItems.filter((item) => item.line === 'IAM');

  const renderRouteBadge = (item, compact = false) => {
    if (item?.routeGroup === 'COMMON' || item?.routingReason === 'common-route') {
      return (
        <span
          className={[
            'inline-flex items-center rounded border border-indigo-200 bg-indigo-50 font-bold text-indigo-700 shrink-0',
            compact ? 'px-1.5 py-0.2 text-[10px]' : 'px-1.5 py-0.5 text-[10px]',
          ].join(' ')}
          title="ทำได้ทั้ง OE และ IAM (ระบบแบ่งคิวให้อัตโนมัติ)"
        >
          Common
        </span>
      );
    }
    if (item?.routingReason === 'unknown-material') {
      return (
        <span
          className={[
            'inline-flex items-center rounded border border-amber-200 bg-amber-50 font-bold text-amber-800 shrink-0',
            compact ? 'px-1.5 py-0.2 text-[10px]' : 'px-1.5 py-0.5 text-[10px]',
          ].join(' ')}
          title="รหัสใหม่ที่ยังไม่มีในไฟล์ Master (แบ่งคิว OE/IAM อัตโนมัติเหมือน Common)"
        >
          รหัสใหม่
        </span>
      );
    }
    return null;
  };

  const renderQueueCard = (title, code, items) => {
    const nextItem = items[0];
    const following = items.slice(1, 11);
    const isOe = code === 'OE';
    const headerTone = isOe
      ? 'bg-gradient-to-r from-[#005f87] to-[#0089c4] text-white'
      : 'bg-gradient-to-r from-[#0b5a53] to-[#0f766e] text-white';
    const countTone = 'bg-white/20 text-white border-white/30';

    return (
      <div className="flex-1 min-h-0 flex flex-col">
        {/* Industrial Trapezoid Machine Header — full-width base flush with the queue body */}
        <div className="w-full shrink-0">
          <div
            className={[
              'relative flex items-center justify-between gap-3 w-full shadow-sm border-t',
              isOe ? 'border-sky-300/70' : 'border-teal-300/70',
              compactTv ? 'px-8 py-2' : 'px-10 py-2.5',
              headerTone,
            ].join(' ')}
            style={{ clipPath: 'polygon(4% 0%, 96% 0%, 100% 100%, 0% 100%)' }}
          >
            <div className="flex items-center gap-2">
              <span className="inline-flex rounded-md bg-white/20 px-2 py-0.5 text-xs font-extrabold text-white tracking-wide">
                {code}
              </span>
              <h3 className={[compactTv ? 'text-sm' : 'text-base', 'font-extrabold tracking-wider text-white'].join(' ')}>
                {title}
              </h3>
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
        </div>

        <div className="flex-1 min-h-0 flex flex-col rounded-b-2xl rounded-t-none border border-t-0 border-slate-200/90 bg-white overflow-hidden shadow-sm transition-shadow hover:shadow-md">

        <div
          className={[
            'flex-1 min-h-0 flex flex-col',
            compactTv
              ? 'p-2.5 justify-start overflow-y-auto'
              : items.length === 0
                ? 'p-4 justify-center'
                : 'p-4 justify-start overflow-y-auto',
          ].join(' ')}
        >
          {!isConnected ? (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600 leading-relaxed">
              <p className="font-bold text-slate-800">{t.finishingOffline}</p>
              <p className="mt-1">{t.finishingOfflineHint}</p>
            </div>
          ) : items.length === 0 ? (
            <p className="text-sm font-medium text-slate-600">{t.finishingEmptyLine}</p>
          ) : compactTv ? (
            <div className="grid grid-cols-1 xl:grid-cols-[0.68fr_1.75fr] gap-2 items-stretch h-full min-h-0">
              {nextItem && (
                <button
                  type="button"
                  onClick={() => onLocatePosition(nextItem.positionId)}
                  className="rounded-xl border-2 border-[#0099d6]/50 bg-sky-50/70 p-3 text-left flex flex-col justify-center hover:bg-sky-100/70 transition-colors"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span className="inline-block rounded bg-[#0078a8] px-2 py-0.5 text-[11px] font-bold text-white">
                        {t.nextPickupBadge} #1
                      </span>
                      {renderRouteBadge(nextItem, true)}
                    </div>
                    <span className="text-xs font-bold text-[#0078a8] tabular-nums">
                      {nextItem.quantity} {nextItem.unit || ''}
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-baseline gap-2.5 min-w-0">
                    <span className="text-2xl font-extrabold text-slate-950 tabular-nums shrink-0">
                      {nextItem.positionId}
                    </span>
                    <span className="truncate text-base font-bold text-slate-800">
                      {extractModelLabel(nextItem.description) || nextItem.workOrder}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs font-medium text-slate-700 tabular-nums truncate">
                    WO {nextItem.workOrder}
                  </p>
                </button>
              )}

              {following.length > 0 ? (
                <ol className="grid grid-flow-col grid-rows-5 auto-cols-fr gap-1.5 rounded-xl border border-slate-200 bg-slate-50/50 p-1.5 overflow-hidden">
                  {following.map((item, idx) => (
                    <li
                      key={`${item.positionId}-${item.workOrder}-${idx}`}
                      className="min-w-0 rounded-lg border border-slate-200/80 bg-white flex items-center"
                    >
                      <button
                        type="button"
                        onClick={() => onLocatePosition(item.positionId)}
                        className="w-full h-full min-w-0 flex items-center justify-between gap-1 px-2 py-1 text-left text-xs hover:bg-sky-50 transition-colors"
                      >
                        <div className="min-w-0 flex items-center gap-1">
                          <span className="font-extrabold text-slate-900 tabular-nums shrink-0">
                            #{idx + 2}·{item.positionId}
                          </span>
                          <span className="truncate font-semibold text-slate-700">
                            {extractModelLabel(item.description) || item.workOrder}
                          </span>
                          {renderRouteBadge(item, true)}
                        </div>
                        <span className="text-[10px] font-semibold text-slate-500 tabular-nums shrink-0">
                          {item.workOrder}
                        </span>
                      </button>
                    </li>
                  ))}
                </ol>
              ) : (
                <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50/50 flex items-center justify-center px-3 py-2 text-xs text-slate-500">
                  {t.finishingEmptyLine}
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              {/* Primary Next Pickup Callout (Hierarchical emphasis per R-14) */}
              {nextItem && (
                <div className="rounded-xl border-2 border-[#0099d6]/40 bg-sky-50/60 p-3.5 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="inline-block rounded bg-[#0078a8] px-2 py-0.5 text-[11px] font-bold text-white">
                        {t.nextPickupBadge} #1
                      </span>
                      {renderRouteBadge(nextItem)}
                    </div>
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
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="font-bold text-slate-900 tabular-nums">
                            #{idx + 2} · {item.positionId}
                          </span>
                          <span className="font-semibold text-slate-700">
                            {extractModelLabel(item.description) || item.workOrder}
                          </span>
                          {renderRouteBadge(item)}
                        </div>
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
      </div>
    );
  };

  return (
    <aside
      aria-labelledby="finishing-heading"
      className={
        compactTv
          ? 'flex-1 min-h-0 grid grid-cols-1 md:grid-cols-2 gap-3'
          : horizontal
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
