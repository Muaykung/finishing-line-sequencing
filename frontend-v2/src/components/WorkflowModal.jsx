import React, { useEffect } from 'react';

export default function WorkflowModal({ open, onClose, t }) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="workflow-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 backdrop-blur-[2px] p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-pop flex max-h-[86vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b-[3px] border-[#00c2ff] bg-gradient-to-r from-[#061325] via-[#0b2240] to-[#0b3558] px-6 py-4 text-white">
          <h2 id="workflow-modal-title" className="text-base sm:text-lg font-bold tracking-tight">
            {t.workflowTitle}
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

        <div className="flex-1 overflow-y-auto p-5 sm:p-6 space-y-4">
          <p className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm font-medium text-sky-950 leading-relaxed">
            {t.workflowIntro}
          </p>

          <ol className="space-y-3">
            {(t.workflowSteps || []).map((step, idx) => (
              <li
                key={idx}
                className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs transition-colors hover:border-sky-300"
              >
                <div className="flex items-center gap-2.5">
                  <span className="inline-flex rounded-md bg-[#0078a8] px-2.5 py-0.5 text-xs font-bold text-white">
                    {step.badge}
                  </span>
                  <h3 className="text-sm sm:text-base font-bold text-slate-900">
                    {step.title}
                  </h3>
                </div>
                <p className="mt-2 text-sm text-slate-700 leading-relaxed">
                  {step.detail}
                </p>
              </li>
            ))}
          </ol>

          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4">
            <h3 className="text-sm font-bold text-amber-950">
              {t.workflowBoundaryTitle}
            </h3>
            <ul className="mt-2 list-disc space-y-1.5 pl-5 text-xs sm:text-sm text-amber-950 leading-relaxed">
              {(t.workflowBoundaries || []).map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
