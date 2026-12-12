import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import bendixLogo from './assets/bendix-logo.svg';
import {
  fetchExcelWritebackStatus,
  fetchFinishingQueues,
  fetchParkingSnapshot,
  openAllAvailableBays,
} from './api/trolleyApi';
import { formatBangkokTime, MESSAGES } from './i18n';
import ParkingBoard from './components/ParkingBoard';
import SpaceInspector from './components/SpaceInspector';
import FinishingQueues from './components/FinishingQueues';
import OperationsModal from './components/OperationsModal';
import WorkflowModal from './components/WorkflowModal';
import AllSlotsModal from './components/AllSlotsModal';
import FindModelModal from './components/FindModelModal';
import ReviewRecordsModal from './components/ReviewRecordsModal';
import LiveStartModal from './components/LiveStartModal';
import AnalyticsModal from './components/AnalyticsModal';
import PrioritySettingsModal from './components/PrioritySettingsModal';

export default function App() {
  const isTvGateway = useMemo(() => {
    try {
      return (
        window.location.port === '4185' ||
        document.documentElement.dataset.tvDisplay === 'true' ||
        Boolean(document.querySelector('script[src="/tv/client.js"]'))
      );
    } catch {
      return false;
    }
  }, []);

  const [lang, setLang] = useState(() => {
    try {
      return new URLSearchParams(window.location.search).get('lang') === 'en' ? 'en' : 'th';
    } catch {
      return 'th';
    }
  });
  const [parking, setParking] = useState(null);
  const [writeback, setWriteback] = useState(null);
  const [finishing, setFinishing] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const [selectedId, setSelectedId] = useState('A1');
  const [statusFilter, setStatusFilter] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [opsOpen, setOpsOpen] = useState(false);
  const [workflowOpen, setWorkflowOpen] = useState(false);
  const [allSlotsOpen, setAllSlotsOpen] = useState(false);
  const [findModelOpen, setFindModelOpen] = useState(false);
  const [reviewsOpen, setReviewsOpen] = useState(false);
  const [liveStartOpen, setLiveStartOpen] = useState(false);
  const [analyticsOpen, setAnalyticsOpen] = useState(false);
  const [prioritySettingsOpen, setPrioritySettingsOpen] = useState(false);
  const [tvMode, setTvMode] = useState(() => {
    try {
      return isTvGateway || new URLSearchParams(window.location.search).get('tv') === '1';
    } catch {
      return isTvGateway;
    }
  });
  const [clockText, setClockText] = useState('');
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [toastText, setToastText] = useState('');
  const [stableExcelBlocked, setStableExcelBlocked] = useState(false);
  const blockedStreakRef = useRef(0);
  const inspectorRef = useRef(null);

  useEffect(() => {
    const onFsChange = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener('fullscreenchange', onFsChange);
    return () => document.removeEventListener('fullscreenchange', onFsChange);
  }, []);

  const toggleFullscreen = useCallback(() => {
    try {
      if (!document.fullscreenElement) {
        document.documentElement.requestFullscreen?.();
      } else {
        document.exitFullscreen?.();
      }
    } catch {
      // Ignore if browser blocks fullscreen API
    }
  }, []);

  const serverOffsetRef = useRef(0);

  useEffect(() => {
    if (finishing?.checkedAt) {
      const serverTs = Date.parse(finishing.checkedAt);
      if (Number.isFinite(serverTs)) {
        serverOffsetRef.current = serverTs - Date.now();
      }
    }
  }, [finishing?.checkedAt]);

  useEffect(() => {
    if (!tvMode) return;
    const tick = () => {
      const now = new Date(Date.now() + serverOffsetRef.current);
      const dateStr = new Intl.DateTimeFormat('en-GB', {
        timeZone: 'Asia/Bangkok',
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
      }).format(now);
      const timeStr = new Intl.DateTimeFormat('en-GB', {
        timeZone: 'Asia/Bangkok',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
      }).format(now);
      setClockText(`${dateStr} · ${timeStr}`);
    };
    tick();
    const id = setInterval(tick, 500);
    const onKey = (e) => {
      if (e.key === 'Escape' && !isTvGateway) setTvMode(false);
    };
    window.addEventListener('keydown', onKey);
    return () => {
      clearInterval(id);
      window.removeEventListener('keydown', onKey);
    };
  }, [tvMode, isTvGateway]);

  const handleSelectBay = useCallback((posId) => {
    setSelectedId(posId);
    requestAnimationFrame(() => {
      if (!inspectorRef.current) return;
      const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      inspectorRef.current.scrollIntoView({
        behavior: reduced ? 'auto' : 'smooth',
        block: 'start',
      });
    });
  }, []);

  const t = MESSAGES[lang] || MESSAGES.th;

  const loadAll = useCallback(
    async (isInitial = false, isManual = false) => {
      if (isInitial) setLoading(true);
      else setRefreshing(true);
      const started = performance.now();
      try {
        const [parkingData, writebackData, finishingData] = await Promise.all([
          fetchParkingSnapshot(),
          fetchExcelWritebackStatus().catch(() => null),
          fetchFinishingQueues().catch(() => null),
        ]);
        if (isManual) {
          const elapsed = performance.now() - started;
          if (elapsed < 350) {
            await new Promise((r) => setTimeout(r, 350 - elapsed));
          }
        }
        setParking(parkingData);
        setWriteback(writebackData);
        if (writebackData?.enabled && writebackData?.access === 'available') {
          blockedStreakRef.current = 0;
          setStableExcelBlocked(false);
        } else if (writebackData?.enabled && writebackData?.access !== 'available') {
          blockedStreakRef.current = isInitial ? 2 : blockedStreakRef.current + 1;
          if (blockedStreakRef.current >= 2) {
            setStableExcelBlocked(true);
          }
        } else {
          blockedStreakRef.current = 0;
          setStableExcelBlocked(false);
        }
        setFinishing(finishingData);
        setError('');
        if (isManual) {
          const ts = formatBangkokTime(parkingData?.checkedAt || new Date().toISOString(), lang);
          setToastText(`${(MESSAGES[lang] || MESSAGES.th).refreshedToast} (${ts})`);
        }
        if (isInitial && parkingData?.positions?.length) {
          const firstActive =
            parkingData.positions.find((p) => p.status === 'reserved' || p.status === 'occupied') ||
            parkingData.positions.find((p) => p.status === 'available') ||
            parkingData.positions[0];
          setSelectedId(firstActive.id);
        }
      } catch (err) {
        setError(err.message || 'Connection failed');
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [lang]
  );

  const [bulkOpening, setBulkOpening] = useState(false);

  const needsCheckCount = useMemo(() => {
    if (!parking?.positions) return 0;
    return parking.positions.filter((p) => p.status === 'needs-check').length;
  }, [parking]);

  const handleOpenAllAvailable = async () => {
    if (bulkOpening || needsCheckCount === 0) return;
    const ok = window.confirm(
      lang === 'en'
        ? `Mark all ${needsCheckCount} unchecked bays as Available? (Occupied and reserved bays will NOT be changed.)`
        : `ยืนยันเปิดช่องที่ยังไม่ตรวจทั้งหมด ${needsCheckCount} ช่อง เป็น "ช่องว่าง" หรือไม่?\n(ช่องที่มีรถเข็นจอด/จองไว้จะไม่ถูกแตะต้อง)`
    );
    if (!ok) return;
    setBulkOpening(true);
    try {
      const res = await openAllAvailableBays({
        reportedBy: 'Supervisor',
        reason: 'เปิดช่องว่างทั้งหมดพร้อมกันจากหน้าเว็บ',
      });
      await loadAll(false, true);
      setToastText(
        lang === 'en'
          ? `Opened ${res.openedCount || 0} available bays`
          : `เปิดช่องว่างทั้งหมด ${res.openedCount || 0} ช่องเรียบร้อยแล้ว`
      );
    } catch (err) {
      setToastText(err.message || (lang === 'en' ? 'Failed to open bays' : 'เปิดช่องว่างไม่สำเร็จ'));
    } finally {
      setBulkOpening(false);
    }
  };

  useEffect(() => {
    if (!toastText) return;
    const id = setTimeout(() => setToastText(''), 2400);
    return () => clearTimeout(id);
  }, [toastText]);

  useEffect(() => {
    loadAll(true);
    let timeoutId = null;
    let cancelled = false;
    const scheduleNext = () => {
      const nowMs = Date.now() + serverOffsetRef.current;
      const delay = Math.max(1000, 10000 - (nowMs % 10000));
      timeoutId = setTimeout(async () => {
        if (cancelled) return;
        await loadAll(false);
        if (!cancelled) scheduleNext();
      }, delay);
    };
    scheduleNext();
    return () => {
      cancelled = true;
      if (timeoutId) clearTimeout(timeoutId);
    };
  }, [loadAll]);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const selectedPosition = useMemo(() => {
    if (!parking?.positions) return null;
    return parking.positions.find((p) => p.id === selectedId) || parking.positions[0];
  }, [parking, selectedId]);

  const priorityByPosition = useMemo(() => {
    const map = {};
    if (finishing?.status !== 'available' || !parking?.positions) return map;
    const list = finishing.priorities || [];
    for (const item of list) {
      if (!item.rank || !item.workOrder || !item.materialCode) continue;
      for (const pos of parking.positions) {
        const a = pos.assignment;
        if (
          a &&
          (pos.status === 'occupied' ||
            (pos.status === 'reserved' && a.instruction?.status === 'saved')) &&
          a.workOrder === item.workOrder &&
          a.materialCode === item.materialCode &&
          !map[pos.id]
        ) {
          map[pos.id] = item.rank;
        }
      }
    }
    return map;
  }, [finishing, parking]);

  const excelBadge = useMemo(() => {
    if (!writeback) {
      return {
        text: t.excelPaused,
        tone: 'bg-slate-800 text-slate-200 border-slate-600',
        dot: 'bg-slate-400',
      };
    }
    if (writeback.enabled && (writeback.access === 'available' || !stableExcelBlocked)) {
      return {
        text: t.excelReady,
        tone: 'bg-emerald-950/80 text-emerald-200 border-emerald-700',
        dot: 'bg-emerald-400',
      };
    }
    if (writeback.enabled && writeback.access !== 'available' && stableExcelBlocked) {
      return {
        text: t.excelBlocked,
        tone: 'bg-amber-950/80 text-amber-200 border-amber-700',
        dot: 'bg-amber-400',
      };
    }
    return {
      text: t.excelPaused,
      tone: 'bg-slate-800 text-slate-200 border-slate-600',
      dot: 'bg-slate-400',
    };
  }, [writeback, t]);

  return (
    <div
      className={[
        'bg-[#eef2f6] text-slate-900 flex flex-col',
        tvMode ? 'min-h-screen lg:h-screen lg:overflow-hidden' : 'min-h-screen',
      ].join(' ')}
    >
      {/* Obsidian-Navy Metallic Command Header with Specular Cyan Accent */}
      <header className="sticky top-0 z-30 shrink-0 bg-gradient-to-r from-[#061325] via-[#0b2240] to-[#0b3558] text-white shadow-md">
        <div
          className={[
            'mx-auto flex flex-wrap items-center justify-between gap-2.5',
            tvMode ? 'w-full max-w-none px-4 py-1.5' : 'max-w-[1480px] px-4 py-3 sm:px-6',
          ].join(' ')}
        >
          <div className="flex items-center gap-3">
            <div
              className={[
                'rounded-xl bg-white shadow-sm ring-1 ring-white/40',
                tvMode ? 'px-2 py-1' : 'px-2.5 py-1.5',
              ].join(' ')}
            >
              <img
                src={bendixLogo}
                width={tvMode ? '46' : '58'}
                height={tvMode ? '28' : '35'}
                alt="Bendix"
                className="block shrink-0"
              />
            </div>
            <div>
              <h1
                className={[
                  'font-bold leading-tight text-white tracking-tight',
                  tvMode ? 'text-base' : 'text-base sm:text-lg',
                ].join(' ')}
              >
                {t.appTitle}
              </h1>
              {!tvMode && (
                <p className="text-xs font-medium text-sky-200/90">{t.appSubtitle}</p>
              )}
            </div>
          </div>

          <nav aria-label="Primary actions" className="flex flex-wrap items-center gap-2">
            {tvMode ? (
              <>
                <span className="inline-flex items-center gap-2 rounded-lg border border-sky-400/40 bg-sky-950/60 px-3 py-1.5 text-xs font-bold text-sky-200">
                  {t.tvReadOnlyBadge}
                </span>
                <span className="inline-flex items-center gap-2 rounded-lg border border-emerald-400/40 bg-slate-950/60 px-3.5 py-1.5 text-sm sm:text-base font-extrabold text-white tabular-nums shadow-xs">
                  <span className="h-2.5 w-2.5 rounded-full bg-emerald-400 animate-pulse" aria-hidden="true" />
                  {clockText} {lang === 'th' ? 'น.' : 'BKK'}
                </span>
                <button
                  type="button"
                  onClick={toggleFullscreen}
                  className="min-h-[40px] rounded-lg border border-sky-400/40 bg-[#0078a8]/90 px-3.5 text-xs sm:text-sm font-semibold text-white hover:bg-[#0089c4] active:scale-95 transition-all"
                >
                  {isFullscreen
                    ? lang === 'th'
                      ? 'ออกจากเต็มจอ'
                      : 'Exit Fullscreen'
                    : lang === 'th'
                      ? 'ขยายเต็มจอ'
                      : 'Fullscreen'}
                </button>
                {!isTvGateway && (
                  <button
                    type="button"
                    onClick={() => setTvMode(false)}
                    className="min-h-[40px] rounded-lg bg-rose-600 px-3.5 text-xs sm:text-sm font-semibold text-white hover:bg-rose-500 active:scale-95 transition-all"
                  >
                    {t.exitTvModeBtn}
                  </button>
                )}
              </>
            ) : (
              <>
                <span
                  className={[
                    'inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold backdrop-blur-xs',
                    excelBadge.tone,
                  ].join(' ')}
                >
                  <span
                    className={['h-2 w-2 rounded-full', excelBadge.dot].join(' ')}
                    aria-hidden="true"
                  />
                  {excelBadge.text}
                </span>

                {needsCheckCount > 0 && (
                  <button
                    type="button"
                    disabled={bulkOpening}
                    onClick={handleOpenAllAvailable}
                    className="min-h-[40px] rounded-lg border border-emerald-400/50 bg-emerald-600 px-3.5 text-xs sm:text-sm font-bold text-white hover:bg-emerald-500 disabled:opacity-50 active:scale-95 transition-all"
                  >
                    {bulkOpening
                      ? lang === 'en'
                        ? 'Opening...'
                        : 'กำลังเปิดช่อง...'
                      : lang === 'en'
                        ? `Open All Free (${needsCheckCount})`
                        : `เปิดช่องว่างทั้งหมด (${needsCheckCount})`}
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => setPrioritySettingsOpen(true)}
                  className="min-h-[40px] rounded-lg border border-sky-400/40 bg-[#006f91]/90 px-3.5 text-xs sm:text-sm font-semibold text-white hover:bg-[#0082ab] active:scale-95 transition-all"
                >
                  {t.prioritySettingsBtn}
                </button>

                <button
                  type="button"
                  onClick={() => setAnalyticsOpen(true)}
                  className="min-h-[40px] rounded-lg border border-white/15 bg-white/10 px-3.5 text-xs sm:text-sm font-semibold text-white backdrop-blur-xs hover:bg-white/20 active:scale-95 transition-all"
                >
                  {t.analyticsBtn}
                </button>

                <button
                  type="button"
                  onClick={() => setReviewsOpen(true)}
                  className="min-h-[40px] rounded-lg border border-white/15 bg-white/10 px-3.5 text-xs sm:text-sm font-semibold text-white backdrop-blur-xs hover:bg-white/20 active:scale-95 transition-all"
                >
                  {t.reviewsBtn}
                </button>

                <button
                  type="button"
                  onClick={() => setOpsOpen(true)}
                  className="min-h-[40px] rounded-lg border border-white/15 bg-white/10 px-3.5 text-xs sm:text-sm font-semibold text-white backdrop-blur-xs hover:bg-white/20 active:scale-95 transition-all"
                >
                  {t.operationsBtn}
                </button>

                <button
                  type="button"
                  onClick={() => setWorkflowOpen(true)}
                  className="min-h-[40px] rounded-lg border border-white/15 bg-white/10 px-3.5 text-xs sm:text-sm font-semibold text-white backdrop-blur-xs hover:bg-white/20 active:scale-95 transition-all"
                >
                  {t.workflowBtn}
                </button>

                <button
                  type="button"
                  onClick={() => setTvMode(true)}
                  className="min-h-[40px] rounded-lg border border-sky-400/40 bg-[#0078a8]/80 px-3.5 text-xs sm:text-sm font-semibold text-white hover:bg-[#0089c4] active:scale-95 transition-all"
                >
                  {t.tvModeBtn}
                </button>

                <button
                  type="button"
                  onClick={() => loadAll(false, true)}
                  disabled={refreshing}
                  className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border border-white/15 bg-white/10 px-3.5 text-xs sm:text-sm font-semibold text-white backdrop-blur-xs hover:bg-white/20 active:scale-95 disabled:opacity-70 transition-all"
                >
                  <svg
                    width="15"
                    height="15"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    className={refreshing ? 'animate-spin' : ''}
                    aria-hidden="true"
                  >
                    <path d="M21 12a9 9 0 1 1-2.64-6.36" />
                    <path d="M21 3v6h-6" />
                  </svg>
                  <span>{refreshing ? t.refreshing : t.refresh}</span>
                </button>

                <div className="inline-flex rounded-lg border border-white/20 bg-slate-950/45 p-0.5">
                  <button
                    type="button"
                    onClick={() => setLang('th')}
                    aria-pressed={lang === 'th'}
                    className={[
                      'min-h-[34px] rounded-md px-2.5 text-xs font-bold transition-colors',
                      lang === 'th' ? 'bg-[#00a8e8] text-slate-950 shadow-xs' : 'text-slate-200 hover:text-white',
                    ].join(' ')}
                  >
                    ไทย
                  </button>
                  <button
                    type="button"
                    onClick={() => setLang('en')}
                    aria-pressed={lang === 'en'}
                    className={[
                      'min-h-[34px] rounded-md px-2.5 text-xs font-bold transition-colors',
                      lang === 'en' ? 'bg-[#00a8e8] text-slate-950 shadow-xs' : 'text-slate-200 hover:text-white',
                    ].join(' ')}
                  >
                    EN
                  </button>
                </div>
              </>
            )}
          </nav>
        </div>
        {/* Specular Bendix Cyan Accent Line */}
        <div
          className="h-[3px] w-full bg-gradient-to-r from-[#0078a8] via-[#00d2ff] to-[#0078a8]"
          aria-hidden="true"
        />
      </header>

      {/* Main Content */}
      <main
        className={[
          'mx-auto w-full flex-1',
          tvMode
            ? 'max-w-none min-h-0 flex flex-col gap-2.5 px-3.5 py-2.5'
            : 'max-w-[1480px] px-4 py-6 sm:px-6 space-y-6',
        ].join(' ')}
      >
        {loading ? (
          <div
            role="status"
            className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-sm font-semibold text-slate-700"
          >
            {t.loadingApp}
          </div>
        ) : error && !parking ? (
          <div
            role="alert"
            className="rounded-2xl border border-rose-300 bg-rose-50 p-6 text-rose-950 space-y-3"
          >
            <h2 className="text-base font-bold">{t.errorAppTitle}</h2>
            <p className="text-sm text-rose-900">{error}</p>
            <p className="text-xs text-rose-800">{t.errorAppHint}</p>
            <button
              type="button"
              onClick={() => loadAll(true)}
              className="min-h-[44px] rounded-xl bg-rose-700 px-4 text-sm font-semibold text-white hover:bg-rose-800"
            >
              {t.retryBtn}
            </button>
          </div>
        ) : (
          <>
            {error && (
              <div
                role="alert"
                className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 text-sm font-medium text-amber-950"
              >
                {t.sqlError}: {error}
              </div>
            )}

            <ParkingBoard
              positions={parking.positions || []}
              counts={parking.counts || {}}
              selectedId={selectedId}
              onSelect={tvMode ? setSelectedId : handleSelectBay}
              statusFilter={statusFilter}
              onStatusFilterChange={setStatusFilter}
              searchQuery={searchQuery}
              onSearchChange={setSearchQuery}
              priorityByPosition={priorityByPosition}
              onOpenAllSlots={() => setAllSlotsOpen(true)}
              onOpenFindModel={() => setFindModelOpen(true)}
              tvMode={tvMode}
              lang={lang}
              t={t}
            />

            {tvMode ? (
              <FinishingQueues
                finishing={finishing}
                onLocatePosition={(posId) => setSelectedId(posId)}
                horizontal
                compactTv
                t={t}
              />
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
                <div ref={inspectorRef} className="lg:col-span-7 flex flex-col scroll-mt-24">
                  <SpaceInspector
                    position={selectedPosition}
                    lang={lang}
                    t={t}
                    onCheckSaved={() => loadAll(false)}
                  />
                </div>
                <div className="lg:col-span-5 flex flex-col">
                  <FinishingQueues
                    finishing={finishing}
                    onLocatePosition={(posId) => {
                      setSelectedId(posId);
                      setStatusFilter('all');
                      setSearchQuery('');
                      window.scrollTo({ top: 0, behavior: 'smooth' });
                    }}
                    t={t}
                  />
                </div>
              </div>
            )}
          </>
        )}
      </main>

      <footer className="border-t border-slate-200 bg-white px-4 py-3 text-xs text-slate-600 sm:px-6">
        <div className="mx-auto flex max-w-[1480px] flex-wrap items-center justify-between gap-2">
          <span className="font-medium text-slate-700">
            {parking?.storage === 'sqlserver' ? t.sqlConnected : t.sqlError}
          </span>
          <button
            type="button"
            onClick={() => loadAll(false, true)}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:border-sky-400 hover:bg-sky-50 hover:text-sky-800 disabled:opacity-70 transition-colors tabular-nums"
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
              className={refreshing ? 'animate-spin text-sky-600' : 'text-slate-500'}
              aria-hidden="true"
            >
              <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8" />
              <path d="M21 3v5h-5" />
            </svg>
            <span>
              {refreshing
                ? t.refreshing
                : `${t.lastUpdated}: ${formatBangkokTime(parking?.checkedAt, lang)}`}
            </span>
          </button>
        </div>
      </footer>

      <OperationsModal
        open={opsOpen}
        onClose={() => setOpsOpen(false)}
        writeback={writeback}
        lang={lang}
        t={t}
      />

      <WorkflowModal
        open={workflowOpen}
        onClose={() => setWorkflowOpen(false)}
        t={t}
      />

      <AllSlotsModal
        open={allSlotsOpen}
        onClose={() => setAllSlotsOpen(false)}
        positions={parking?.positions || []}
        onSelectBay={handleSelectBay}
        lang={lang}
        t={t}
      />

      <FindModelModal
        open={findModelOpen}
        onClose={() => setFindModelOpen(false)}
        positions={parking?.positions || []}
        onSelectBay={handleSelectBay}
        lang={lang}
        t={t}
      />

      <ReviewRecordsModal
        open={reviewsOpen}
        onClose={() => setReviewsOpen(false)}
        onOpenLiveStart={() => setLiveStartOpen(true)}
        onApproved={() => loadAll(false)}
        lang={lang}
        t={t}
      />

      <LiveStartModal
        open={liveStartOpen}
        onClose={() => setLiveStartOpen(false)}
        onStarted={() => loadAll(false)}
        lang={lang}
        t={t}
      />

      <AnalyticsModal
        open={analyticsOpen}
        onClose={() => setAnalyticsOpen(false)}
        positions={parking?.positions || []}
        onSelectBay={handleSelectBay}
        lang={lang}
        t={t}
      />

      <PrioritySettingsModal
        open={prioritySettingsOpen}
        onClose={() => {
          setPrioritySettingsOpen(false);
          loadAll(false, true);
        }}
        finishing={finishing}
        lang={lang}
        t={t}
      />

      {toastText && (
        <div
          role="status"
          aria-live="polite"
          className="panel-enter fixed bottom-5 right-5 z-50 flex items-center gap-2 rounded-xl border border-emerald-400/50 bg-[#0b2240] px-4 py-2.5 text-xs sm:text-sm font-semibold text-white shadow-xl"
        >
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" aria-hidden="true" />
          <span className="tabular-nums">{toastText}</span>
        </div>
      )}
    </div>
  );
}
