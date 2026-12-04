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
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/45 backdrop-blur-[2px]"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="drawer-enter flex h-full w-full max-w-xl flex-col border-l border-slate-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b-[3px] border-[#00c2ff] bg-gradient-to-r from-[#081a33] via-[#0d2b4e] to-[#0b395c] px-5 py-4 text-white">
          <h2 id="workflow-modal-title" className="text-base sm:text-lg font-bold">
            {t.workflowTitle}
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="min-h-[40px] rounded-lg border border-slate-500 bg-slate-800/80 px-3.5 text-sm font-semibold text-white hover:bg-slate-700 transition-colors"
          >
            {t.closeModal}
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          <p className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm font-medium text-sky-950 leading-relaxed">
            {t.workflowIntro}
          </p>

          <ol className="space-y-3">
            {(t.workflowSteps || []).map((step, idx) => (
              <li
                key={idx}
                className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs"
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
