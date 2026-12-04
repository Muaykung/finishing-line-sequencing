import React from 'react';
import { extractModelLabel } from '../api/trolleyApi';

const STATUS_STYLES = {
  available: {
    tile: 'bg-emerald-100/90 border-emerald-400 text-emerald-950 hover:bg-emerald-200/80 hover:border-emerald-600',
    topBar: 'bg-emerald-600',
    subText: 'text-emerald-900',
    cardIdle: 'bg-emerald-50 border-emerald-300 text-emerald-950 hover:border-emerald-500 hover:bg-emerald-100/70',
    cardActive: 'bg-emerald-600 border-emerald-700 text-white shadow-sm',
    countIdle: 'text-emerald-700',
    dot: 'bg-emerald-500',
  },
  reserved: {
    tile: 'bg-amber-100/95 border-amber-400 text-amber-950 hover:bg-amber-200/85 hover:border-amber-600',
    topBar: 'bg-amber-500',
    subText: 'text-amber-950',
    cardIdle: 'bg-amber-50 border-amber-300 text-amber-950 hover:border-amber-500 hover:bg-amber-100/70',
    cardActive: 'bg-amber-500 border-amber-600 text-slate-950 shadow-sm',
    countIdle: 'text-amber-700',
    dot: 'bg-amber-500',
  },
  occupied: {
    tile: 'bg-sky-100/95 border-sky-500 text-sky-950 hover:bg-sky-200/85 hover:border-sky-700',
    topBar: 'bg-[#0078a8]',
    subText: 'text-sky-950',
    cardIdle: 'bg-sky-50 border-sky-300 text-sky-950 hover:border-sky-500 hover:bg-sky-100/70',
    cardActive: 'bg-[#0078a8] border-[#005f87] text-white shadow-sm',
    countIdle: 'text-[#0078a8]',
    dot: 'bg-[#0089c4]',
  },
  'needs-check': {
    tile: 'bg-white border-slate-300 text-slate-700 hover:border-slate-500 hover:bg-slate-50',
    topBar: 'bg-slate-400',
    subText: 'text-slate-500',
    cardIdle: 'bg-slate-50 border-slate-300 text-slate-800 hover:border-slate-500 hover:bg-slate-100',
    cardActive: 'bg-slate-700 border-slate-800 text-white shadow-sm',
    countIdle: 'text-slate-700',
    dot: 'bg-slate-500',
  },
};

const PRIORITY_BADGE = {
  1: 'bg-red-600 text-white',
  2: 'bg-orange-500 text-white',
  3: 'bg-yellow-500 text-slate-950',
};

const ZONE_RANGES = ['01-05', '06-10', '11-15', '16-20', '21-25'];

function matchesSearch(pos, query) {
  if (!query) return true;
  const q = query.trim().toLowerCase();
  if (!q) return true;
  if (pos.id.toLowerCase() === q || pos.id.toLowerCase().includes(q)) return true;
  const a = pos.assignment;
  if (!a) return false;
  return (
    (a.workOrder && a.workOrder.toLowerCase().includes(q)) ||
    (a.materialCode && a.materialCode.toLowerCase().includes(q)) ||
    (a.description && a.description.toLowerCase().includes(q))
  );
}

export default function ParkingBoard({
  positions,
  counts,
  selectedId,
  onSelect,
  statusFilter,
  onStatusFilterChange,
  searchQuery,
  onSearchChange,
  priorityByPosition,
  t,
}) {
  const laneA = positions
    .filter((p) => p.lane === 'A')
    .sort((a, b) => a.number - b.number);
  const laneB = positions
    .filter((p) => p.lane === 'B')
    .sort((a, b) => a.number - b.number);

  const total = positions.length || 50;
  const availCount = counts.available ?? 0;
  const resCount = counts.reserved ?? 0;
  const occCount = counts.occupied ?? 0;
  const checkCount = counts.needsCheck ?? counts['needs-check'] ?? 0;

  const statusCards = [
    { key: 'available', label: t.statusAvailable, count: availCount, style: STATUS_STYLES.available },
    { key: 'reserved', label: t.statusReserved, count: resCount, style: STATUS_STYLES.reserved },
    { key: 'occupied', label: t.statusOccupied, count: occCount, style: STATUS_STYLES.occupied },
    { key: 'needs-check', label: t.statusNeedsCheck, count: checkCount, style: STATUS_STYLES['needs-check'] },
  ];

  const hasAnyMatch = positions.some(
    (p) =>
      (statusFilter === 'all' || p.status === statusFilter) &&
      matchesSearch(p, searchQuery)
  );

  const renderLane = (lanePositions, title, laneCode) => {
    const laneBadgeColor =
      laneCode === 'A'
        ? 'bg-[#0089c4] text-white'
        : 'bg-[#0f3d66] text-white';

    return (
      <div className="space-y-2">
        <div className="flex items-center justify-between px-0.5">
          <div className="flex items-center gap-2">
            <span
              className={[
                'inline-flex h-6 w-6 items-center justify-center rounded-md text-xs font-bold shadow-2xs',
                laneBadgeColor,
              ].join(' ')}
            >
              {laneCode}
            </span>
            <h3 className="text-sm font-bold text-slate-900 tracking-tight">
              {title}{' '}
              <span className="font-medium text-slate-600">
                ({lanePositions.length} {t.positionsUnit})
              </span>
            </h3>
          </div>
          <div className="hidden xl:grid xl:grid-cols-5 gap-2 w-1/2 text-center text-[11px] font-bold text-slate-600 tabular-nums">
            {ZONE_RANGES.map((z) => (
              <span key={z} className="rounded-md bg-white/80 px-1.5 py-0.5 border border-slate-300/70">
                {laneCode}{z}
              </span>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-5 sm:grid-cols-5 md:grid-cols-10 xl:grid-cols-[repeat(25,minmax(0,1fr))] gap-1.5">
          {lanePositions.map((pos) => {
            const style = STATUS_STYLES[pos.status] || STATUS_STYLES['needs-check'];
            const isSelected = pos.id === selectedId;
            const isMatch =
              (statusFilter === 'all' || pos.status === statusFilter) &&
              matchesSearch(pos, searchQuery);
            const modelLabel = pos.assignment ? extractModelLabel(pos.assignment.description) : '';
            const mState = pos.assignment?.instruction?.status;
            const rank = priorityByPosition?.[pos.id];

            return (
              <button
                key={pos.id}
                type="button"
                onClick={() => onSelect(pos.id)}
                aria-pressed={isSelected}
                aria-label={`${pos.id}, ${pos.status}${modelLabel ? `, ${modelLabel}` : ''}`}
                className={[
                  'bay-tile relative flex flex-col items-center justify-between overflow-hidden rounded-lg border border-b-2 px-1 pb-1.5 pt-2 min-h-[62px] text-center shadow-2xs',
                  style.tile,
                  isSelected
                    ? 'bay-selected-sheen border-[#0078a8] -translate-y-1 z-10'
                    : 'hover:-translate-y-0.5 hover:shadow-sm',
                  !isMatch ? 'opacity-20' : '',
                ].join(' ')}
              >
                <span
                  className={['absolute inset-x-0 top-0 h-1.5', style.topBar].join(' ')}
                  aria-hidden="true"
                />

                <div className="flex w-full items-center justify-between gap-0.5 pt-0.5">
                  <span className="text-xs font-bold leading-none tabular-nums">{pos.id}</span>
                  {rank && rank <= 3 ? (
                    <span
                      className={[
                        'inline-flex h-4 w-4 items-center justify-center rounded text-[10px] font-bold tabular-nums',
                        PRIORITY_BADGE[rank] || PRIORITY_BADGE[1],
                      ].join(' ')}
                      title={`Priority ${rank}`}
                    >
                      {rank}
                    </span>
                  ) : mState ? (
                    <span
                      className={[
                        'inline-flex h-3.5 min-w-[14px] items-center justify-center rounded px-0.5 text-[9px] font-bold text-white leading-none',
                        mState === 'saved'
                          ? 'bg-emerald-600'
                          : mState === 'review'
                          ? 'bg-rose-600'
                          : 'bg-amber-600',
                      ].join(' ')}
                      title={`Excel Column M: ${mState}`}
                    >
                      M
                    </span>
                  ) : null}
                </div>

                <span
                  className={[
                    'mt-1 w-full truncate text-[10px] font-bold leading-tight',
                    style.subText,
                  ].join(' ')}
                >
                  {modelLabel ||
                    (pos.status === 'available'
                      ? t.shortAvailable
                      : pos.status === 'needs-check'
                      ? ''
                      : '?')}
                </span>
              </button>
            );
          })}
        </div>
      </div>
    );
  };

  return (
    <section
      aria-labelledby="floor-map-heading"
      className="rounded-2xl border border-slate-200/90 bg-white p-4 sm:p-6 shadow-xs"
    >
      {/* Top Control Header */}
      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h2 id="floor-map-heading" className="text-lg sm:text-xl font-bold text-slate-900 tracking-tight">
            {t.floorMapTitle}
          </h2>
          <p className="text-sm text-slate-600 mt-0.5">{t.floorMapHint}</p>
        </div>

        <div className="flex flex-col sm:flex-row gap-2 w-full lg:w-auto">
          <div className="relative flex-1 sm:w-80">
            <label htmlFor="floor-search" className="sr-only">
              {t.searchPlaceholder}
            </label>
            <input
              id="floor-search"
              type="search"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder={t.searchPlaceholder}
              className="w-full min-h-[44px] rounded-xl border border-slate-300 bg-slate-50 px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-500 focus:bg-white focus:border-[#0099d6] focus:outline-none"
            />
          </div>
          {searchQuery && (
            <button
              type="button"
              onClick={() => onSearchChange('')}
              className="min-h-[44px] rounded-xl border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              {t.clearSearch}
            </button>
          )}
        </div>
      </div>

      {/* Colorful Executive 4-Status Summary Cards */}
      <div
        role="group"
        aria-label="Filter parking status"
        className="mt-5 grid grid-cols-2 lg:grid-cols-4 gap-3.5"
      >
        {statusCards.map((card) => {
          const active = statusFilter === card.key;
          const pct = Math.round((card.count / total) * 100);
          return (
            <button
              key={card.key}
              type="button"
              onClick={() => onStatusFilterChange(active ? 'all' : card.key)}
              aria-pressed={active}
              className={[
                'kpi-card relative overflow-hidden flex flex-col justify-between rounded-xl border-2 px-4 py-3.5 text-left min-h-[82px]',
                active ? card.style.cardActive : card.style.cardIdle,
              ].join(' ')}
            >
              <div className="flex w-full items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span
                      className={[
                        'h-2.5 w-2.5 rounded-full',
                        active ? 'bg-white' : card.style.dot,
                      ].join(' ')}
                      aria-hidden="true"
                    />
                    <span className="text-xs sm:text-sm font-bold">{card.label}</span>
                  </div>
                  <p
                    className={[
                      'mt-0.5 text-[11px] font-semibold tabular-nums',
                      active ? 'opacity-90' : 'text-slate-600',
                    ].join(' ')}
                  >
                    {pct}% ({card.count}/{total})
                  </p>
                </div>
                <span
                  className={[
                    'text-2xl sm:text-3xl font-bold tabular-nums leading-none',
                    active ? '' : card.style.countIdle,
                  ].join(' ')}
                >
                  {card.count}
                </span>
              </div>

              {/* Subtle proportional meter inside each KPI card */}
              <div
                className={[
                  'mt-2.5 h-1 w-full overflow-hidden rounded-full',
                  active ? 'bg-white/25' : 'bg-slate-200/80',
                ].join(' ')}
                aria-hidden="true"
              >
                <div
                  className={[
                    'h-full rounded-full transition-all duration-300',
                    active ? 'bg-white' : card.style.topBar,
                  ].join(' ')}
                  style={{ width: `${Math.max(pct, card.count > 0 ? 4 : 0)}%` }}
                />
              </div>
            </button>
          );
        })}
      </div>

      {/* Live Capacity Bar + Priority Legend */}
      <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex-1 space-y-1.5">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-600">
            <span>{t.capacityLabel}</span>
            {statusFilter !== 'all' && (
              <button
                type="button"
                onClick={() => onStatusFilterChange('all')}
                className="text-[#0078a8] hover:underline font-bold"
              >
                {t.filterAll} ({total})
              </button>
            )}
          </div>
          <div
            className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-200"
            role="img"
            aria-label={`${t.capacityLabel}: ${availCount} ${t.statusAvailable}, ${resCount} ${t.statusReserved}, ${occCount} ${t.statusOccupied}, ${checkCount} ${t.statusNeedsCheck}`}
          >
            {availCount > 0 && (
              <div
                className="bg-emerald-500 transition-all duration-300"
                style={{ width: `${(availCount / total) * 100}%` }}
              />
            )}
            {resCount > 0 && (
              <div
                className="bg-amber-400 transition-all duration-300"
                style={{ width: `${(resCount / total) * 100}%` }}
              />
            )}
            {occCount > 0 && (
              <div
                className="bg-[#0089c4] transition-all duration-300"
                style={{ width: `${(occCount / total) * 100}%` }}
              />
            )}
            {checkCount > 0 && (
              <div
                className="bg-slate-300 transition-all duration-300"
                style={{ width: `${(checkCount / total) * 100}%` }}
              />
            )}
          </div>
        </div>

        {/* Priority Legend (1 Red / 2 Orange / 3 Yellow) */}
        <div className="flex flex-wrap items-center gap-2 text-xs font-semibold text-slate-700 shrink-0">
          <span className="inline-flex items-center gap-1.5 rounded-md bg-red-50 border border-red-200 px-2 py-1 text-red-900">
            <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-red-600 text-[10px] font-bold text-white">1</span>
            {t.priority1}
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-md bg-orange-50 border border-orange-200 px-2 py-1 text-orange-900">
            <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-orange-500 text-[10px] font-bold text-white">2</span>
            {t.priority2}
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-md bg-yellow-50 border border-yellow-300 px-2 py-1 text-yellow-950">
            <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-yellow-500 text-[10px] font-bold text-slate-950">3</span>
            {t.priority3}
          </span>
        </div>
      </div>

      {!hasAnyMatch && (
        <div
          role="status"
          className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-medium text-amber-950"
        >
          {t.noSearchMatch}
        </div>
      )}

      {/* Recessed Anodized Industrial Floor Deck */}
      <div className="mt-5 rounded-2xl border border-slate-300/90 bg-[#dce4ee] p-3.5 sm:p-5 shadow-inner space-y-4">
        {renderLane(laneA, t.laneA, 'A')}

        {/* Physical Center Trolley Aisle Divider */}
        <div className="relative flex items-center justify-center py-1" aria-hidden="true">
          <div className="absolute inset-x-0 border-t-2 border-dashed border-slate-500/40" />
          <span className="relative rounded-md border border-slate-400/50 bg-[#dce5f0] px-3 py-0.5 text-[11px] font-bold tracking-wide text-slate-700">
            {t.aisleLabel}
          </span>
        </div>

        {renderLane(laneB, t.laneB, 'B')}
      </div>
    </section>
  );
}
