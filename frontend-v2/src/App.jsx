import React, { useCallback, useEffect, useMemo, useState } from 'react';
import bendixLogo from './assets/bendix-logo.svg';
import {
  fetchExcelWritebackStatus,
  fetchFinishingQueues,
  fetchParkingSnapshot,
} from './api/trolleyApi';
import { formatBangkokTime, MESSAGES } from './i18n';
import ParkingBoard from './components/ParkingBoard';
import SpaceInspector from './components/SpaceInspector';
import FinishingQueues from './components/FinishingQueues';
import OperationsModal from './components/OperationsModal';
import WorkflowModal from './components/WorkflowModal';

export default function App() {
  const [lang, setLang] = useState('th');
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

  const t = MESSAGES[lang] || MESSAGES.th;

  const loadAll = useCallback(async (isInitial = false) => {
    if (isInitial) setLoading(true);
    else setRefreshing(true);
    try {
      const [parkingData, writebackData, finishingData] = await Promise.all([
        fetchParkingSnapshot(),
        fetchExcelWritebackStatus().catch(() => null),
        fetchFinishingQueues().catch(() => null),
      ]);
      setParking(parkingData);
      setWriteback(writebackData);
      setFinishing(finishingData);
      setError('');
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
  }, []);

  useEffect(() => {
    loadAll(true);
    const timer = setInterval(() => {
      loadAll(false);
    }, 10000);
    return () => clearInterval(timer);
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
    if (writeback.enabled && writeback.access === 'available') {
      return {
        text: t.excelReady,
        tone: 'bg-emerald-950/80 text-emerald-200 border-emerald-700',
        dot: 'bg-emerald-400',
      };
    }
    if (writeback.enabled && writeback.access !== 'available') {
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
    <div className="min-h-screen bg-[#f1f4f8] text-slate-900 flex flex-col">
      {/* Bendix Navy Command Header with Bright Cyan Accent */}
      <header className="sticky top-0 z-30 border-b-[3px] border-[#00c2ff] bg-gradient-to-r from-[#081a33] via-[#0d2b4e] to-[#0b395c] text-white shadow-sm">
        <div className="mx-auto flex max-w-[1480px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3.5">
            <div className="rounded-lg bg-white px-2 py-1">
              <img
                src={bendixLogo}
                width="58"
                height="35"
                alt="Bendix"
                className="block shrink-0"
              />
            </div>
            <div>
              <h1 className="text-base sm:text-lg font-bold leading-tight text-white tracking-tight">
                {t.appTitle}
              </h1>
              <p className="text-xs text-slate-300">{t.appSubtitle}</p>
            </div>
          </div>

          <nav aria-label="Primary actions" className="flex flex-wrap items-center gap-2">
            <span
              className={[
                'inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-semibold',
                excelBadge.tone,
              ].join(' ')}
            >
              <span
                className={['h-2 w-2 rounded-full', excelBadge.dot].join(' ')}
                aria-hidden="true"
              />
              {excelBadge.text}
            </span>

            <button
              type="button"
              onClick={() => setOpsOpen(true)}
              className="min-h-[40px] rounded-lg border border-slate-600 bg-slate-800 px-3 text-xs sm:text-sm font-semibold text-white hover:bg-slate-700 transition-colors"
            >
              {t.operationsBtn}
            </button>

            <button
              type="button"
              onClick={() => setWorkflowOpen(true)}
              className="min-h-[40px] rounded-lg border border-slate-600 bg-slate-800 px-3 text-xs sm:text-sm font-semibold text-white hover:bg-slate-700 transition-colors"
            >
              {t.workflowBtn}
            </button>

            <button
              type="button"
              onClick={() => loadAll(false)}
              disabled={refreshing}
              className="min-h-[40px] rounded-lg border border-slate-600 bg-slate-800 px-3 text-xs sm:text-sm font-semibold text-white hover:bg-slate-700 disabled:opacity-60 transition-colors"
            >
              {refreshing ? t.refreshing : t.refresh}
            </button>

            <a
              href="http://127.0.0.1:4180/"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-[40px] items-center rounded-lg border border-slate-700 bg-slate-900 px-3 text-xs sm:text-sm font-semibold text-slate-200 hover:bg-slate-800 hover:text-white transition-colors"
            >
              {t.classicUiLink}
            </a>

            <div className="inline-flex rounded-lg border border-slate-600 bg-slate-900 p-0.5">
              <button
                type="button"
                onClick={() => setLang('th')}
                aria-pressed={lang === 'th'}
                className={[
                  'min-h-[34px] rounded-md px-2.5 text-xs font-bold transition-colors',
                  lang === 'th' ? 'bg-[#0099d6] text-white' : 'text-slate-300 hover:text-white',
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
                  lang === 'en' ? 'bg-[#0099d6] text-white' : 'text-slate-300 hover:text-white',
                ].join(' ')}
              >
                EN
              </button>
            </div>
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto w-full max-w-[1480px] flex-1 px-4 py-6 sm:px-6 space-y-6">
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
              onSelect={setSelectedId}
              statusFilter={statusFilter}
              onStatusFilterChange={setStatusFilter}
              searchQuery={searchQuery}
              onSearchChange={setSearchQuery}
              priorityByPosition={priorityByPosition}
              t={t}
            />

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              <div className="lg:col-span-7">
                <SpaceInspector
                  position={selectedPosition}
                  lang={lang}
                  t={t}
                  onCheckSaved={() => loadAll(false)}
                />
              </div>
              <div className="lg:col-span-5">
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
          </>
        )}
      </main>

      <footer className="border-t border-slate-200 bg-white px-4 py-3 text-xs text-slate-600 sm:px-6">
        <div className="mx-auto flex max-w-[1480px] flex-wrap items-center justify-between gap-2">
          <span className="font-medium text-slate-700">
            {parking?.storage === 'sqlserver' ? t.sqlConnected : t.sqlError}
          </span>
          <span className="tabular-nums">
            {t.lastUpdated}: {formatBangkokTime(parking?.checkedAt, lang)}
          </span>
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
    </div>
  );
}
