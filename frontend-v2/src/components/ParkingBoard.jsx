import React from 'react';
import { extractModelLabel } from '../api/trolleyApi';
import { formatWaitDuration, getWaitHours } from '../i18n';

const STATUS_STYLES = {
  available: {
    tile: 'bg-emerald-500/20 border-emerald-400/90 text-emerald-50 hover:bg-emerald-500/30 hover:border-emerald-300',
    topBar: 'bg-emerald-400',
    subText: 'text-emerald-300',
    cardIdle: 'bg-white border-emerald-200 text-slate-900 hover:border-emerald-400 hover:bg-emerald-50/40',
    cardActive: 'bg-emerald-600 border-emerald-700 text-white shadow-md',
    iconIdle: 'bg-emerald-100 text-emerald-700',
    iconActive: 'bg-white/20 text-white',
    countIdle: 'text-emerald-700',
    meterIdle: 'bg-emerald-500',
  },
  reserved: {
    tile: 'bg-amber-500/25 border-amber-400/90 text-amber-50 hover:bg-amber-500/35 hover:border-amber-300',
    topBar: 'bg-amber-400',
    subText: 'text-amber-300',
    cardIdle: 'bg-white border-amber-200 text-slate-900 hover:border-amber-400 hover:bg-amber-50/40',
    cardActive: 'bg-amber-500 border-amber-600 text-slate-950 shadow-md',
    iconIdle: 'bg-amber-100 text-amber-700',
    iconActive: 'bg-slate-950/15 text-slate-950',
    countIdle: 'text-amber-700',
    meterIdle: 'bg-amber-500',
  },
  occupied: {
    tile: 'bg-sky-500/25 border-sky-400/90 text-sky-50 hover:bg-sky-500/35 hover:border-sky-300',
    topBar: 'bg-[#00c2ff]',
    subText: 'text-sky-200',
    cardIdle: 'bg-white border-sky-200 text-slate-900 hover:border-sky-400 hover:bg-sky-50/40',
    cardActive: 'bg-[#0078a8] border-[#005f87] text-white shadow-md',
    iconIdle: 'bg-sky-100 text-[#0078a8]',
    iconActive: 'bg-white/20 text-white',
    countIdle: 'text-[#0078a8]',
    meterIdle: 'bg-[#0089c4]',
  },
  'needs-check': {
    tile: 'bg-slate-800/80 border-slate-700/90 text-slate-300 hover:bg-slate-800 hover:border-slate-500 hover:text-white',
    topBar: 'bg-slate-600',
    subText: 'text-slate-400',
    cardIdle: 'bg-white border-slate-200 text-slate-900 hover:border-slate-400 hover:bg-slate-50',
    cardActive: 'bg-slate-800 border-slate-900 text-white shadow-md',
    iconIdle: 'bg-slate-100 text-slate-600',
    iconActive: 'bg-white/15 text-white',
    countIdle: 'text-slate-800',
    meterIdle: 'bg-slate-500',
  },
};

const PRIORITY_BADGE = {
  1: 'bg-red-600 text-white',
  2: 'bg-orange-500 text-white',
  3: 'bg-yellow-400 text-slate-950',
};

const ZONE_RANGES = ['01-05', '06-10', '11-15', '16-20', '21-25'];

function StatusIcon({ kind }) {
  if (kind === 'available') {
    return (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M20 6 9 17l-5-5" />
      </svg>
    );
  }
  if (kind === 'reserved') {
    return (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v5l3 2" />
      </svg>
    );
  }
  if (kind === 'occupied') {
    return (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M3 7h18v10H3z" />
        <path d="M7 17v2" />
        <path d="M17 17v2" />
        <path d="M7 7V5h10v2" />
      </svg>
    );
  }
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="4" y="4" width="16" height="16" rx="3" />
      <path d="M9.5 9.5a2.5 2.5 0 0 1 4.5 1.5c0 1.5-2 2-2 3" />
      <circle cx="12" cy="17" r="0.8" fill="currentColor" />
    </svg>
  );
}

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
  onOpenAllSlots,
  onOpenFindModel,
  tvMode = false,
  lang = 'th',
  t,
}) {
  const laneA = positions
    .filter((p) => p.lane === 'A')
    .sort((a, b) => a.number - b.number);
  const laneB = positions
    .filter((p) => p.lane === 'B')
    .sort((a, b) => a.number - b.number);
  const laneC = positions
    .filter((p) => p.lane === 'C')
    .sort((a, b) => a.number - b.number);

  const total = positions.length || 52;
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

  const agingCarts = positions
    .filter((p) => (p.status === 'occupied' || p.status === 'reserved') && p.assignment?.startedAt)
    .map((p) => ({ pos: p, hours: getWaitHours(p.assignment.startedAt) }))
    .filter((x) => x.hours !== null && x.hours >= 12)
    .sort((a, b) => b.hours - a.hours);

  const renderLane = (lanePositions, title, laneCode, gridColsClass) => {
    const laneBadgeColor =
      laneCode === 'A'
        ? 'bg-[#00a8e8] text-slate-950'
        : laneCode === 'B'
        ? 'bg-sky-300 text-slate-950'
        : 'bg-teal-300 text-slate-950';
    const maxNum = lanePositions.length ? lanePositions[lanePositions.length - 1].number : laneCode === 'A' ? 20 : 16;

    return (
      <div className={tvMode ? 'space-y-1' : 'space-y-2'}>
        <div className="flex items-center justify-between px-0.5">
          <div className="flex items-center gap-2">
            <span
              className={[
                'inline-flex items-center justify-center rounded-md font-extrabold shadow-xs',
                tvMode ? 'h-5 w-5 text-[11px]' : 'h-6 w-6 text-xs',
                laneBadgeColor,
              ].join(' ')}
            >
              {laneCode}
            </span>
            <h3 className={[tvMode ? 'text-xs' : 'text-sm', 'font-bold text-white tracking-tight'].join(' ')}>
              {title}{' '}
              <span className="font-medium text-slate-300">
                ({lanePositions.length} {t.positionsUnit})
              </span>
            </h3>
          </div>
          <span className="text-[11px] font-semibold text-slate-400 tabular-nums">
            {laneCode}1 .. {laneCode}{maxNum}
          </span>
        </div>

        <div
          className={[
            'grid',
            gridColsClass,
            tvMode ? 'gap-1' : 'gap-1.5',
          ].join(' ')}
        >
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
                  'bay-tile relative flex flex-col items-center justify-between overflow-hidden rounded-lg border border-b-2 px-1 text-center',
                  tvMode ? 'pb-1 pt-1.5 min-h-[40px] 2xl:min-h-[46px]' : 'pb-1.5 pt-2 min-h-[58px]',
                  style.tile,
                  isSelected
                    ? 'bay-selected-sheen ring-2 ring-[#00d2ff] ring-offset-2 ring-offset-[#0f1f38] border-[#00d2ff] -translate-y-1 z-10'
                    : 'hover:-translate-y-0.5',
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
                          ? 'bg-emerald-500'
                          : mState === 'review'
                          ? 'bg-rose-500'
                          : 'bg-amber-500',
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
      className={[
        'rounded-2xl border border-slate-200/90 bg-white shadow-sm',
        tvMode ? 'shrink-0 p-2.5 sm:p-3' : 'p-4 sm:p-6',
      ].join(' ')}
    >
      {tvMode ? (
        /* Compact Single-Row TV Telemetry Bar (KPI Pills + Priority Legend) */
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="floor-map-heading" className="text-sm font-bold text-slate-900 tracking-tight pr-1">
              {t.floorMapTitle}
            </h2>
            <div role="group" aria-label="Filter parking status" className="flex flex-wrap items-center gap-1.5">
              {statusCards.map((card) => {
                const active = statusFilter === card.key;
                return (
                  <button
                    key={card.key}
                    type="button"
                    onClick={() => onStatusFilterChange(active ? 'all' : card.key)}
                    aria-pressed={active}
                    className={[
                      'inline-flex items-center gap-2 rounded-lg border px-2.5 py-1 text-xs font-bold transition-colors',
                      active ? card.style.cardActive : card.style.cardIdle,
                    ].join(' ')}
                  >
                    <span
                      className={[
                        'h-2.5 w-2.5 rounded-full shrink-0',
                        active ? 'bg-white' : card.style.meterIdle,
                      ].join(' ')}
                      aria-hidden="true"
                    />
                    <span>{card.label}</span>
                    <span
                      className={[
                        'text-sm font-extrabold tabular-nums leading-none',
                        active ? '' : card.style.countIdle,
                      ].join(' ')}
                    >
                      {card.count}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-semibold text-slate-700 shrink-0">
            <span className="inline-flex items-center gap-1 rounded-md bg-red-50 border border-red-200 px-2 py-0.5 text-red-900">
              <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-red-600 text-[10px] font-bold text-white">1</span>
              {t.priority1}
            </span>
            <span className="inline-flex items-center gap-1 rounded-md bg-orange-50 border border-orange-200 px-2 py-0.5 text-orange-900">
              <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-orange-500 text-[10px] font-bold text-white">2</span>
              {t.priority2}
            </span>
            <span className="inline-flex items-center gap-1 rounded-md bg-yellow-50 border border-yellow-300 px-2 py-0.5 text-yellow-950">
              <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-yellow-400 text-[10px] font-bold text-slate-950">3</span>
              {t.priority3}
            </span>
          </div>
        </div>
      ) : (
        <>
          {/* Top Control Header */}
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <h2 id="floor-map-heading" className="text-lg sm:text-xl font-bold text-slate-900 tracking-tight">
                {t.floorMapTitle}
              </h2>
              <p className="text-sm text-slate-600 mt-0.5">{t.floorMapHint}</p>
            </div>

            <div className="flex flex-col sm:flex-row gap-2 w-full lg:w-auto">
              <div className="relative flex-1 sm:w-96">
                <label htmlFor="floor-search" className="sr-only">
                  {t.searchPlaceholder}
                </label>
                <svg
                  width="17"
                  height="17"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                  className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400"
                >
                  <circle cx="11" cy="11" r="8" />
                  <path d="m21 21-4.3-4.3" />
                </svg>
                <input
                  id="floor-search"
                  type="search"
                  value={searchQuery}
                  onChange={(e) => onSearchChange(e.target.value)}
                  placeholder={t.searchPlaceholder}
                  className="w-full min-h-[44px] rounded-xl border border-slate-300 bg-slate-50 pl-10 pr-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-500 focus:bg-white focus:border-[#0099d6] focus:outline-none"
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
              <button
                type="button"
                onClick={onOpenFindModel}
                className="min-h-[44px] rounded-xl border border-slate-300 bg-white px-3.5 text-xs sm:text-sm font-semibold text-slate-800 hover:border-[#0078a8] hover:text-[#0078a8] transition-colors shrink-0"
              >
                {t.findModelBtn}
              </button>
              <button
                type="button"
                onClick={onOpenAllSlots}
                className="min-h-[44px] rounded-xl bg-slate-900 px-3.5 text-xs sm:text-sm font-semibold text-white hover:bg-[#0078a8] transition-colors shrink-0"
              >
                {t.allSlotsBtn}
              </button>
            </div>
          </div>

          {/* Executive 4-Status KPI Cards with Semantic Icons */}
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
                    'kpi-card relative overflow-hidden flex flex-col justify-between rounded-xl border-2 px-4 py-3.5 text-left min-h-[88px]',
                    active ? card.style.cardActive : card.style.cardIdle,
                  ].join(' ')}
                >
                  <div className="flex w-full items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span
                        className={[
                          'inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg',
                          active ? card.style.iconActive : card.style.iconIdle,
                        ].join(' ')}
                      >
                        <StatusIcon kind={card.key} />
                      </span>
                      <div>
                        <span className="block text-xs sm:text-sm font-bold leading-tight">
                          {card.label}
                        </span>
                        <span
                          className={[
                            'text-[11px] font-semibold tabular-nums',
                            active ? 'opacity-90' : 'text-slate-500',
                          ].join(' ')}
                        >
                          {pct}% ({card.count}/{total})
                        </span>
                      </div>
                    </div>
                    <span
                      className={[
                        'text-2xl sm:text-3xl font-extrabold tabular-nums leading-none',
                        active ? '' : card.style.countIdle,
                      ].join(' ')}
                    >
                      {card.count}
                    </span>
                  </div>

                  <div
                    className={[
                      'mt-3 h-1.5 w-full overflow-hidden rounded-full',
                      active ? 'bg-white/25' : 'bg-slate-100',
                    ].join(' ')}
                    aria-hidden="true"
                  >
                    <div
                      className={[
                        'h-full rounded-full transition-all duration-300',
                        active ? 'bg-white' : card.style.meterIdle,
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
                    className="bg-[#0099d6] transition-all duration-300"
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
              <span className="inline-flex items-center gap-1.5 rounded-md bg-red-50 border border-red-200 px-2.5 py-1 text-red-900">
                <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-red-600 text-[10px] font-bold text-white">1</span>
                {t.priority1}
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-md bg-orange-50 border border-orange-200 px-2.5 py-1 text-orange-900">
                <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-orange-500 text-[10px] font-bold text-white">2</span>
                {t.priority2}
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-md bg-yellow-50 border border-yellow-300 px-2.5 py-1 text-yellow-950">
                <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-yellow-400 text-[10px] font-bold text-slate-950">3</span>
                {t.priority3}
              </span>
            </div>
          </div>
        </>
      )}

      {!hasAnyMatch && (
        <div
          role="status"
          className="mt-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2 text-sm font-medium text-amber-950"
        >
          {t.noSearchMatch}
        </div>
      )}

      {/* B1: Aging / Long-Waiting Carts Alert Strip */}
      {agingCarts.length > 0 && (
        <div
          role="status"
          className={[
            'flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-300 bg-amber-50 text-amber-950',
            tvMode ? 'mt-2 px-3 py-1 text-xs' : 'mt-4 px-4 py-2.5 text-xs sm:text-sm',
          ].join(' ')}
        >
          <span className="font-bold">{t.agingBannerTitle}:</span>
          <div className="flex flex-wrap items-center gap-1.5">
            {(tvMode ? agingCarts.slice(0, 6) : agingCarts).map(({ pos, hours }) => (
              <button
                key={pos.id}
                type="button"
                onClick={() => onSelect(pos.id)}
                className={[
                  'inline-flex items-center gap-1 rounded-lg border font-bold tabular-nums transition-colors',
                  tvMode ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs',
                  hours >= 24
                    ? 'border-rose-300 bg-rose-100 text-rose-900 hover:bg-rose-200'
                    : 'border-amber-400 bg-white text-amber-950 hover:bg-amber-100',
                ].join(' ')}
              >
                <span>{pos.id}</span>
                <span>({formatWaitDuration(pos.assignment.startedAt, lang)})</span>
              </button>
            ))}
            {tvMode && agingCarts.length > 6 && (
              <span className="text-[11px] font-bold text-amber-900">
                +{agingCarts.length - 6}
              </span>
            )}
          </div>
        </div>
      )}

      {/* Dark Obsidian 52-Bay Factory Floor Stage (Top: A20 | B16 -> Full Horizontal Main Aisle -> Bottom: OE | C16 + IAM) */}
      <div
        className={[
          'rounded-2xl border border-[#1e3a5f] bg-gradient-to-b from-[#0b1628] via-[#0f1f38] to-[#122642] shadow-lg',
          tvMode ? 'mt-2 p-2.5 space-y-2' : 'mt-5 p-4 sm:p-5 space-y-3',
        ].join(' ')}
      >
        {/* TOP ROW: Lane A (20 bays) on Left | Lane B (16 bays) on Right */}
        <div className="grid grid-cols-1 lg:grid-cols-[1.18fr_1fr] items-stretch gap-3">
          <div className="rounded-xl border border-sky-400/20 bg-white/[0.03] p-2.5 sm:p-3">
            {renderLane(laneA, t.laneA, 'A', 'grid-cols-5 sm:grid-cols-10')}
          </div>
          <div className="rounded-xl border border-sky-300/20 bg-white/[0.03] p-2.5 sm:p-3">
            {renderLane(laneB, t.laneB, 'B', 'grid-cols-4 sm:grid-cols-8')}
          </div>
        </div>

        {/* STRAIGHT HORIZONTAL MAIN WALKWAY (Runs straight from under Lane A through the gap between Lane B and Lane C) */}
        <div
          className={[
            'relative flex items-center justify-center rounded-lg border border-sky-400/25 bg-[#091324]/90',
            tvMode ? 'py-1.5' : 'py-2.5',
          ].join(' ')}
          aria-hidden="true"
        >
          <div className="absolute inset-x-4 border-t-2 border-dashed border-sky-400/40" />
          <span
            className={[
              'relative rounded-md border border-sky-400/40 bg-[#0d1c33] font-bold tracking-widest text-sky-200 shadow-xs',
              tvMode ? 'px-4 py-0.5 text-[10px]' : 'px-5 py-0.5 text-[11px]',
            ].join(' ')}
          >
            {t.aisleLabel}
          </span>
        </div>

        {/* BOTTOM ROW: Open OE Staging on Left | Lane C (16 bays) on Right */}
        <div className="grid grid-cols-1 lg:grid-cols-[1.18fr_1fr] items-stretch gap-3">
          {/* Left Bottom: Open Floor Staging leading to COMEC OE Queue below */}
          <div className="hidden lg:flex flex-col items-center justify-center rounded-xl border border-dashed border-sky-400/20 bg-white/[0.015] p-2.5 sm:p-3 text-center">
            <span className="text-[11px] font-bold tracking-widest uppercase text-sky-300/60">
              COMEC OE ZONE
            </span>
          </div>

          {/* Right Bottom: Lane C (16 bays) */}
          <div className="rounded-xl border border-teal-400/20 bg-white/[0.03] p-2.5 sm:p-3">
            {renderLane(laneC, t.laneC || 'แถว C', 'C', 'grid-cols-4 sm:grid-cols-8')}
          </div>
        </div>
      </div>
    </section>
  );
}
