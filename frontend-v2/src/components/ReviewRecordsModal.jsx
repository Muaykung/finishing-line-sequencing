import React, { useCallback, useEffect, useState } from 'react';
import {
  approveReviewItem,
  fetchReviewDetail,
  fetchReviews,
  generateRequestId,
  resumeScanSource,
  saveReviewNote,
} from '../api/trolleyApi';
import { formatBangkokTime } from '../i18n';

export default function ReviewRecordsModal({ open, onClose, onOpenLiveStart, onApproved, lang, t }) {
  const [source, setSource] = useState('station1');
  const [scope, setScope] = useState('live');
  const [items, setItems] = useState([]);
  const [sourceStatus, setSourceStatus] = useState('monitoring');
  const [resuming, setResuming] = useState(false);
  const [resumeBanner, setResumeBanner] = useState({ type: '', text: '' });
  const [loading, setLoading] = useState(false);
  const [refreshedAt, setRefreshedAt] = useState('');
  const [error, setError] = useState('');

  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [decision, setDecision] = useState('investigate');
  const [reportedBy, setReportedBy] = useState('');
  const [reason, setReason] = useState('');
  const [saving, setSaving] = useState(false);
  const [noteMessage, setNoteMessage] = useState({ type: '', text: '' });

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  const loadList = useCallback(async (isManual = false) => {
    setLoading(true);
    setError('');
    const started = performance.now();
    try {
      const data = await fetchReviews(source, scope);
      if (isManual) {
        const elapsed = performance.now() - started;
        if (elapsed < 350) {
          await new Promise((r) => setTimeout(r, 350 - elapsed));
        }
      }
      setItems(data.items || []);
      setSourceStatus(data.status || 'monitoring');
      setRefreshedAt(new Date().toISOString());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [source, scope]);

  useEffect(() => {
    if (!open) return;
    setSelectedId(null);
    setDetail(null);
    setNoteMessage({ type: '', text: '' });
    loadList();
  }, [open, loadList]);

  const openDetail = async (eventId) => {
    setSelectedId(eventId);
    setDetailLoading(true);
    setNoteMessage({ type: '', text: '' });
    try {
      const data = await fetchReviewDetail(eventId);
      setDetail(data);
    } catch (err) {
      setNoteMessage({ type: 'error', text: err.message });
    } finally {
      setDetailLoading(false);
    }
  };

  const handleSaveNote = async (e) => {
    e.preventDefault();
    if (!detail) return;
    setSaving(true);
    setNoteMessage({ type: '', text: '' });
    try {
      await saveReviewNote(detail.eventId, {
        expectedEventId: detail.eventId,
        expectedReviewVersion: detail.reviewVersion,
        decision,
        reportedBy: reportedBy.trim(),
        reason: reason.trim(),
        requestId: generateRequestId(),
      });
      setReason('');
      setNoteMessage({ type: 'success', text: t.reviewNoteSaved });
      const refreshed = await fetchReviewDetail(detail.eventId);
      setDetail(refreshed);
    } catch (err) {
      setNoteMessage({ type: 'error', text: err.message });
    } finally {
      setSaving(false);
    }
  };

  const handleApproveQueue = async () => {
    if (!detail) return;
    if (reportedBy.trim().length < 2 || reason.trim().length < 5) {
      setNoteMessage({ type: 'error', text: t.approveQueueNeedFields });
      return;
    }
    setSaving(true);
    setNoteMessage({ type: '', text: '' });
    try {
      await approveReviewItem(detail.eventId, {
        expectedEventId: detail.eventId,
        expectedReviewVersion: detail.reviewVersion,
        reportedBy: reportedBy.trim(),
        reason: reason.trim(),
        requestId: generateRequestId(),
      });
      setReason('');
      setNoteMessage({ type: 'success', text: t.approveQueueOk });
      const refreshed = await fetchReviewDetail(detail.eventId);
      setDetail(refreshed);
      loadList();
      if (onApproved) onApproved();
    } catch (err) {
      setNoteMessage({ type: 'error', text: err.message });
    } finally {
      setSaving(false);
    }
  };

  const handleSafeResume = async () => {
    const reviewer = reportedBy.trim() || 'Supervisor';
    const why = reason.trim().length >= 5 ? reason.trim() : 'Supervisor safe resume for untouched slots';
    setResuming(true);
    setResumeBanner({ type: '', text: '' });
    try {
      const res = await resumeScanSource({
        source,
        reportedBy: reviewer,
        reason: why,
        requestId: generateRequestId(),
      });
      const count = (res.restoredSlots || []).length;
      setResumeBanner({
        type: 'success',
        text:
          lang === 'th'
            ? `ปลดล็อกระบบเรียบร้อยแล้ว${count > 0 ? ` (กู้คืนช่องที่ปลอดภัย ${count} ช่อง)` : ''}`
            : `Source resumed safely${count > 0 ? ` (${count} untouched slots restored)` : ''}`,
      });
      await loadList(false);
      if (onApproved) onApproved();
    } catch (err) {
      setResumeBanner({ type: 'error', text: err.message });
    } finally {
      setResuming(false);
    }
  };

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="reviews-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 backdrop-blur-[2px] p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-pop flex max-h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b-[3px] border-[#00c2ff] bg-gradient-to-r from-[#061325] via-[#0b2240] to-[#0b3558] px-6 py-4 text-white">
          <h2 id="reviews-modal-title" className="text-base sm:text-lg font-bold tracking-tight">
            {t.reviewsTitle}
          </h2>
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

        {/* Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-slate-200 bg-slate-50 px-5 py-3.5">
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={source}
              onChange={(e) => setSource(e.target.value)}
              aria-label="Scan point"
              className="min-h-[40px] rounded-lg border border-slate-300 bg-white px-3 text-sm font-semibold text-slate-800"
            >
              <option value="station1">Station 1 · Scan Mould</option>
              <option value="paint">Station 2 · PAINT IAM</option>
            </select>
            <select
              value={scope}
              onChange={(e) => setScope(e.target.value)}
              aria-label="Scope"
              className="min-h-[40px] rounded-lg border border-slate-300 bg-white px-3 text-sm font-semibold text-slate-800"
            >
              <option value="live">{t.reviewScopeLive}</option>
              <option value="history">{t.reviewScopeHistory}</option>
              <option value="all">{t.reviewScopeAll}</option>
            </select>
            <button
              type="button"
              disabled={loading}
              onClick={() => loadList(true)}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-sm font-semibold text-slate-700 hover:bg-slate-100 active:scale-95 disabled:opacity-60 transition-all"
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.4"
                strokeLinecap="round"
                strokeLinejoin="round"
                className={loading ? 'animate-spin' : ''}
                aria-hidden="true"
              >
                <path d="M21 12a9 9 0 1 1-2.64-6.36" />
                <path d="M21 3v6h-6" />
              </svg>
              <span>{loading ? t.refreshing : t.refresh}</span>
            </button>
            <button
              type="button"
              disabled={resuming}
              onClick={handleSafeResume}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg bg-emerald-600 px-3 text-sm font-semibold text-white hover:bg-emerald-500 active:scale-95 disabled:opacity-60 transition-all"
            >
              <span>
                {resuming
                  ? lang === 'th'
                    ? 'กำลังปลดล็อก...'
                    : 'Resuming...'
                  : lang === 'th'
                    ? 'ปลดล็อก & กู้คืนช่องปลอดภัย'
                    : 'Safe Resume'}
              </span>
            </button>
            {refreshedAt && !loading && (
              <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 border border-emerald-200 px-2 py-1 text-xs font-semibold text-emerald-800 tabular-nums">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" aria-hidden="true" />
                {formatBangkokTime(refreshedAt, lang)}
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={() => {
              onClose();
              onOpenLiveStart();
            }}
            className="min-h-[40px] rounded-lg bg-[#0078a8] px-4 text-sm font-semibold text-white hover:bg-[#005f87]"
          >
            {t.liveStartBtn}
          </button>
        </div>

        {(sourceStatus === 'review' || resumeBanner.text) && (
          <div
            className={`border-b px-5 py-2.5 text-xs font-semibold ${
              resumeBanner.type === 'error'
                ? 'border-rose-200 bg-rose-50 text-rose-800'
                : resumeBanner.type === 'success'
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                  : 'border-amber-200 bg-amber-50 text-amber-900'
            }`}
          >
            {resumeBanner.text ||
              (lang === 'th'
                ? 'พบรายการที่ต้องตรวจสอบ — เฉพาะแถวที่ถูกแก้ไขจะติดจุดแดง M ส่วนแถวใหม่ยังคงทำงานต่อได้ กดเลือกแถวที่ต้องการแล้วกด "อนุมัติเข้าคิว" หรือกด "ปลดล็อก & กู้คืนช่องปลอดภัย"'
                : 'Review items present — only edited rows are held; new rows continue automatically. Approve edited rows below or click Safe Resume.')}
          </div>
        )}

        <div className="flex-1 overflow-y-auto p-5">
          {selectedId && detail ? (
            <div className="space-y-4">
              <button
                type="button"
                onClick={() => {
                  setSelectedId(null);
                  setDetail(null);
                }}
                className="min-h-[36px] rounded-lg border border-slate-300 bg-white px-3 text-xs font-bold text-slate-700 hover:bg-slate-50"
              >
                {t.reviewBackToList}
              </button>

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-slate-900 tabular-nums">
                    WO {detail.record?.workOrder || '-'} · {detail.sheet} ({t.mRow} {detail.row})
                  </span>
                  <span className="rounded bg-slate-200 px-2 py-0.5 text-xs font-bold text-slate-800">
                    {detail.kind}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-700">
                  {detail.record?.materialCode || '-'} / {detail.record?.description || '-'} /{' '}
                  {detail.record?.quantity || '-'} {detail.record?.unit || ''}
                </p>
                <p className="mt-1 text-xs text-slate-500">{detail.reason}</p>
              </div>

              {detail.assignments?.length > 0 && (
                <div className="rounded-xl border border-slate-200 p-3.5">
                  <h3 className="text-xs font-bold text-slate-700 mb-2">{t.reviewLinkedParking}</h3>
                  <ul className="space-y-1.5 text-xs">
                    {detail.assignments.map((a) => (
                      <li key={a.assignmentId} className="flex items-center justify-between rounded bg-slate-50 px-3 py-1.5">
                        <span className="font-bold text-slate-900 tabular-nums">
                          {a.positionId} ({a.status})
                        </span>
                        <span className="text-slate-600 tabular-nums">
                          WO {a.workOrder} · {a.quantity} {a.unit}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Existing Review Notes */}
              <div className="rounded-xl border border-slate-200 p-3.5">
                <h3 className="text-xs font-bold text-slate-700 mb-2">
                  {t.reviewNotesHeading} ({detail.notes?.length || 0})
                </h3>
                {!detail.notes?.length ? (
                  <p className="text-xs text-slate-500">{t.reviewNoNotes}</p>
                ) : (
                  <ul className="space-y-2 text-xs">
                    {detail.notes.map((n) => (
                      <li key={n.id} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                        <div className="flex justify-between font-bold text-slate-900">
                          <span>
                            {n.decision} · {n.reportedBy}
                          </span>
                          <span className="font-normal text-slate-500 tabular-nums">
                            {formatBangkokTime(n.recordedAt, lang)}
                          </span>
                        </div>
                        <p className="mt-1 text-slate-700">{n.reason}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {/* Save Review Decision Form */}
              {detail.canSaveNote && (
                <form
                  onSubmit={handleSaveNote}
                  className="rounded-xl border border-sky-200 bg-sky-50/50 p-4 space-y-3"
                >
                  <h3 className="text-sm font-bold text-slate-900">{t.reviewAddNoteTitle}</h3>
                  {noteMessage.text && (
                    <p
                      role="status"
                      className={[
                        'rounded-lg border px-3 py-2 text-xs font-semibold',
                        noteMessage.type === 'success'
                          ? 'border-emerald-300 bg-emerald-50 text-emerald-900'
                          : 'border-rose-300 bg-rose-50 text-rose-900',
                      ].join(' ')}
                    >
                      {noteMessage.text}
                    </p>
                  )}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label htmlFor="rev-decision" className="block text-xs font-semibold text-slate-700">
                        {t.reviewDecisionLabel}
                      </label>
                      <select
                        id="rev-decision"
                        value={decision}
                        onChange={(e) => setDecision(e.target.value)}
                        className="mt-1 min-h-[42px] w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                      >
                        <option value="investigate">{t.reviewDecInvestigate}</option>
                        <option value="escalate">{t.reviewDecEscalate}</option>
                        <option value="checked">{t.reviewDecChecked}</option>
                      </select>
                    </div>
                    <div>
                      <label htmlFor="rev-staff" className="block text-xs font-semibold text-slate-700">
                        {t.staffNameLabel}
                      </label>
                      <input
                        id="rev-staff"
                        type="text"
                        required
                        minLength={2}
                        maxLength={80}
                        value={reportedBy}
                        onChange={(e) => setReportedBy(e.target.value)}
                        placeholder={t.staffPlaceholder}
                        className="mt-1 min-h-[42px] w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                      />
                    </div>
                  </div>
                  <div>
                    <label htmlFor="rev-reason" className="block text-xs font-semibold text-slate-700">
                      {t.reasonLabel}
                    </label>
                    <textarea
                      id="rev-reason"
                      rows={2}
                      required
                      minLength={5}
                      maxLength={1000}
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2.5 text-sm"
                    />
                  </div>
                  <div className="flex flex-wrap items-center justify-end gap-2">
                    {detail.kind === 'review' && !detail.historical && (
                      <button
                        type="button"
                        disabled={saving}
                        onClick={handleApproveQueue}
                        className="min-h-[42px] rounded-lg bg-emerald-700 px-4 text-sm font-bold text-white hover:bg-emerald-800 disabled:bg-slate-300 transition-colors"
                      >
                        {saving ? t.savingCheck : t.approveQueueBtn}
                      </button>
                    )}
                    <button
                      type="submit"
                      disabled={saving}
                      className="min-h-[42px] rounded-lg bg-[#0078a8] px-4 text-sm font-semibold text-white hover:bg-[#005f87] disabled:bg-slate-300"
                    >
                      {saving ? t.savingCheck : t.reviewSaveBtn}
                    </button>
                  </div>
                </form>
              )}
            </div>
          ) : loading || detailLoading ? (
            <p className="text-sm text-slate-600">{t.refreshing}</p>
          ) : error ? (
            <p className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-800">
              {error}
            </p>
          ) : items.length === 0 ? (
            <p className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-600">
              {t.noEvents}
            </p>
          ) : (
            <ul className="space-y-2">
              {items.map((ev) => {
                const rec = ev.record || {};
                return (
                  <li key={ev.id}>
                    <button
                      type="button"
                      onClick={() => openDetail(ev.id)}
                      className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-left hover:border-[#0078a8] hover:bg-sky-50/40 transition-colors"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-bold text-slate-900 tabular-nums">
                          WO {rec.workOrder || '-'} · {t.mRow} {rec.row || '-'}
                        </span>
                        <span className="text-xs text-slate-500 tabular-nums">
                          {formatBangkokTime(ev.observedAt, lang)}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-700">
                        {rec.materialCode || '-'} / {rec.description || '-'} / {rec.quantity || '-'}{' '}
                        {rec.unit || ''}
                      </p>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
