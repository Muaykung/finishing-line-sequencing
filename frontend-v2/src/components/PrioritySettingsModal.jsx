import React, { useEffect } from 'react';

const STRATEGY_LABELS = {
  th: {
    balanced: 'สมดุล (Balanced)',
    oldest_first: 'มาก่อนทำก่อน (Oldest-first)',
    earliest_finish: 'เสร็จเร็วที่สุด (Earliest-finish)',
  },
  en: {
    balanced: 'Balanced',
    oldest_first: 'Oldest-first',
    earliest_finish: 'Earliest-finish',
  },
};

export default function PrioritySettingsModal({
  open,
  onClose,
  finishing,
  lang = 'th',
  t,
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const editorUrl = `http://127.0.0.1:8000/modules/planning/live.php?lang=${
    lang === 'en' ? 'en' : 'th'
  }#priorityStrategy`;

  const rawStrategy = finishing?.strategy || '';
  const strategyLabel =
    STRATEGY_LABELS[lang]?.[rawStrategy] || rawStrategy || '-';
  const isConnected = finishing?.status === 'available';

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 backdrop-blur-xs p-3 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="priority-settings-title"
      onClick={onClose}
    >
      <div
        className="modal-pop flex max-h-[92vh] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Obsidian-Navy Header */}
        <div className="flex items-center justify-between gap-3 bg-gradient-to-r from-[#061325] via-[#0b2240] to-[#0b3558] px-5 py-4 text-white">
          <div className="min-w-0">
            <h2 id="priority-settings-title" className="text-lg font-bold tracking-tight">
              {t.prioritySettingsTitle}
            </h2>
            <p className="mt-0.5 text-xs text-sky-200/90">
              {t.prioritySettingsSubtitle}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t.close}
            className="close-btn-red inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-white"
          >
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.6"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M18 6 6 18" />
              <path d="m6 6 12 12" />
            </svg>
          </button>
        </div>

        {/* Status & Strategy Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-slate-50 px-5 py-3">
          <div className="flex flex-wrap items-center gap-2 text-xs sm:text-sm">
            <span
              className={[
                'inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-bold',
                isConnected
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                  : 'border-amber-200 bg-amber-50 text-amber-950',
              ].join(' ')}
            >
              <span
                className={[
                  'h-2 w-2 rounded-full',
                  isConnected ? 'bg-emerald-500' : 'bg-amber-500',
                ].join(' ')}
                aria-hidden="true"
              />
              {t.priorityCurrentStrategy}: {strategyLabel}
            </span>
            <span className="text-xs text-slate-600">
              {t.prioritySettingsHint}
            </span>
          </div>

          <a
            href={editorUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 text-xs font-bold text-[#0078a8] hover:border-[#0078a8] hover:bg-sky-50 transition-colors shrink-0"
          >
            <span>{t.priorityOpenNewTab}</span>
            <svg
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
              <polyline points="15 3 21 3 21 9" />
              <line x1="10" y1="14" x2="21" y2="3" />
            </svg>
          </a>
        </div>

        {/* Embedded Authoritative Scheduling Editor (Loopback Port 8000) */}
        <div className="flex-1 overflow-hidden bg-slate-100 p-4">
          <div className="mb-2.5 rounded-xl border border-sky-200 bg-sky-50 px-3.5 py-2 text-xs text-sky-950">
            {t.priorityPort8000Note}
          </div>
          <iframe
            title={t.prioritySettingsTitle}
            src={editorUrl}
            referrerPolicy="no-referrer"
            className="h-[62vh] w-full rounded-xl border border-slate-300 bg-white shadow-xs"
          />
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-2 border-t border-slate-200 bg-white px-5 py-3">
          <button
            type="button"
            onClick={onClose}
            className="min-h-[42px] rounded-xl bg-[#0078a8] px-5 text-sm font-bold text-white hover:bg-[#005f87] active:scale-95 transition-all"
          >
            {t.priorityCloseAndRefresh}
          </button>
        </div>
      </div>
    </div>
  );
}
