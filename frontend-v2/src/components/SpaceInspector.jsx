import React, { useEffect, useRef, useState } from 'react';
import {
  fetchSpaceHistory,
  generateRequestId,
  retryWriteColumnM,
  submitInitialCheck,
  supervisorReleaseBay,
} from '../api/trolleyApi';
import { formatBangkokTime, formatWaitDuration, getWaitHours } from '../i18n';

const NAMEPLATE_MAP = {
  available: {
    headerBg: 'bg-emerald-50/90 border-emerald-200',
    box: 'bg-emerald-600 text-white',
    badge: 'bg-emerald-100 text-emerald-900 border-emerald-300',
  },
  reserved: {
    headerBg: 'bg-amber-50/90 border-amber-200',
    box: 'bg-amber-500 text-slate-950',
    badge: 'bg-amber-100 text-amber-950 border-amber-300',
  },
  occupied: {
    headerBg: 'bg-sky-50/90 border-sky-200',
    box: 'bg-[#0078a8] text-white',
    badge: 'bg-sky-100 text-sky-900 border-sky-300',
  },
  'needs-check': {
    headerBg: 'bg-slate-100/90 border-slate-200',
    box: 'bg-slate-700 text-white',
    badge: 'bg-white text-slate-800 border-slate-300',
  },
};

export default function SpaceInspector({ position, lang, t, onCheckSaved }) {
  const [showCheckForm, setShowCheckForm] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [historyItems, setHistoryItems] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState('');

  const [checkStatus, setCheckStatus] = useState('available');
  const [staffName, setStaffName] = useState('');
  const [reason, setReason] = useState('');
  const [workOrder, setWorkOrder] = useState('');
  const [materialCode, setMaterialCode] = useState('');
  const [description, setDescription] = useState('');
  const [quantity, setQuantity] = useState('');
  const [unit, setUnit] = useState('sets');
  const [physicalConfirmed, setPhysicalConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formMessage, setFormMessage] = useState({ type: '', text: '' });
  const [supervisorAction, setSupervisorAction] = useState(null); // 'retry-m' | 'release' | null
  const [supName, setSupName] = useState('');
  const [supReason, setSupReason] = useState('');
  const [supSubmitting, setSupSubmitting] = useState(false);
  const checkFormRef = useRef(null);
  const historyRef = useRef(null);
  const supervisorFormRef = useRef(null);

  useEffect(() => {
    if (!supervisorAction) return;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const timer = setTimeout(() => {
      const formEl = supervisorFormRef.current;
      if (!formEl) return;
      const rect = formEl.getBoundingClientRect();
      const targetTop = window.scrollY + rect.bottom - window.innerHeight + 36;
      if (targetTop > window.scrollY) {
        window.scrollTo({
          top: targetTop,
          behavior: reduced ? 'auto' : 'smooth',
        });
      } else {
        formEl.scrollIntoView({
          behavior: reduced ? 'auto' : 'smooth',
          block: 'center',
        });
      }
    }, 60);
    return () => clearTimeout(timer);
  }, [supervisorAction]);

  useEffect(() => {
    if (!showCheckForm || !checkFormRef.current) return;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    checkFormRef.current.scrollIntoView({
      behavior: reduced ? 'auto' : 'smooth',
      block: 'start',
    });
  }, [showCheckForm]);

  useEffect(() => {
    if (!showHistory || !historyRef.current) return;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    historyRef.current.scrollIntoView({
      behavior: reduced ? 'auto' : 'smooth',
      block: 'start',
    });
  }, [showHistory]);

  useEffect(() => {
    setShowCheckForm(false);
    setShowHistory(false);
    setHistoryItems([]);
    setHistoryError('');
    setFormMessage({ type: '', text: '' });
    setSupervisorAction(null);
    setCheckStatus('available');
    setPhysicalConfirmed(false);
  }, [position?.id]);

  if (!position) return null;

  const canInitialCheck =
    position.status === 'needs-check' ||
    (position.status === 'available' && position.availabilityBasis === 'paint-scan');

  const nameplate = NAMEPLATE_MAP[position.status] || NAMEPLATE_MAP['needs-check'];

  const statusLabel =
    position.status === 'available'
      ? t.statusAvailable
      : position.status === 'reserved'
      ? t.statusReserved
      : position.status === 'occupied'
      ? t.statusOccupied
      : t.statusNeedsCheck;

  const handleToggleHistory = async () => {
    const next = !showHistory;
    setShowHistory(next);
    if (!next) return;
    setHistoryLoading(true);
    setHistoryError('');
    try {
      const data = await fetchSpaceHistory(position.id);
      setHistoryItems(data.items || data.history || []);
    } catch (err) {
      setHistoryError(err.message);
    } finally {
      setHistoryLoading(false);
    }
  };

  const handleSubmitCheck = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setFormMessage({ type: '', text: '' });
    try {
      const requestId =
        typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
          ? crypto.randomUUID()
          : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
              const r = (Math.random() * 16) | 0;
              return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16);
            });
      const payload = {
        expectedVersion: position.version,
        requestId,
        status: checkStatus,
        reportedBy: staffName.trim(),
        reason: reason.trim(),
        load:
          checkStatus === 'occupied'
            ? {
                workOrder: workOrder.trim(),
                materialCode: materialCode.trim() || null,
                description: description.trim() || null,
                quantity: quantity.trim(),
                unit,
              }
            : null,
      };
      await submitInitialCheck(position.id, payload);
      setFormMessage({ type: 'success', text: t.checkSavedOk });
      setShowCheckForm(false);
      setReason('');
      setWorkOrder('');
      setMaterialCode('');
      setDescription('');
      setQuantity('');
      setPhysicalConfirmed(false);
      await onCheckSaved();
    } catch (err) {
      setFormMessage({ type: 'error', text: err.message });
    } finally {
      setSubmitting(false);
    }
  };

  const handleOpenSupervisorAction = (kind) => {
    if (supervisorAction === kind) {
      setSupervisorAction(null);
      return;
    }
    setSupervisorAction(kind);
    setSupReason(kind === 'retry-m' ? t.retryWriteMDefaultReason : t.releaseDefaultReason);
    setFormMessage({ type: '', text: '' });
  };

  const handleSubmitSupervisorAction = async (e) => {
    e.preventDefault();
    if (!supervisorAction) return;
    setSupSubmitting(true);
    setFormMessage({ type: '', text: '' });
    try {
      const payload = {
        expectedVersion: position.version,
        requestId: generateRequestId(),
        reportedBy: supName.trim(),
        reason: supReason.trim(),
      };
      if (supervisorAction === 'retry-m') {
        await retryWriteColumnM(position.id, payload);
        setFormMessage({ type: 'success', text: t.retryWriteMOk });
      } else {
        await supervisorReleaseBay(position.id, payload);
        setFormMessage({ type: 'success', text: t.supervisorReleaseOk });
      }
      setSupervisorAction(null);
      await onCheckSaved();
    } catch (err) {
      setFormMessage({ type: 'error', text: err.message });
    } finally {
      setSupSubmitting(false);
    }
  };

  const assignment = position.assignment;
  const instruction = assignment?.instruction;
  const waitHours = assignment?.startedAt ? getWaitHours(assignment.startedAt) : null;
  const agingBadge =
    waitHours === null
      ? null
      : waitHours >= 24
      ? { label: t.agingOverdue, cls: 'bg-rose-100 text-rose-900 border-rose-300' }
      : waitHours >= 12
      ? { label: t.agingWarn, cls: 'bg-amber-100 text-amber-950 border-amber-300' }
      : { label: t.agingNormal, cls: 'bg-emerald-100 text-emerald-900 border-emerald-300' };

  return (
    <section
      key={position.id}
      aria-labelledby="inspector-heading"
      className="panel-enter flex-1 flex flex-col rounded-2xl border border-slate-200/90 bg-white overflow-hidden shadow-sm"
    >
      {/* Bay Nameplate Header */}
      <div
        className={[
          'flex flex-wrap items-center justify-between gap-4 border-b px-5 py-4 transition-colors',
          nameplate.headerBg,
        ].join(' ')}
      >
        <div className="flex items-center gap-3.5">
          <div
            className={[
              'flex h-14 w-16 shrink-0 items-center justify-center rounded-xl text-2xl font-bold tracking-tight tabular-nums shadow-xs',
              nameplate.box,
            ].join(' ')}
          >
            {position.id}
          </div>
          <div>
            <p className="text-xs font-semibold text-slate-500">{t.selectedSpaceTitle}</p>
            <div className="mt-0.5 flex flex-wrap items-center gap-2">
              <h2 id="inspector-heading" className="text-lg font-bold text-slate-900">
                {t.laneLabel} {position.lane} · {t.positionLabel} {position.number}
              </h2>
              <span
                className={[
                  'inline-flex items-center rounded-md border px-2.5 py-0.5 text-xs font-bold',
                  nameplate.badge,
                ].join(' ')}
              >
                {statusLabel}
              </span>
              {agingBadge && (
                <span
                  className={[
                    'inline-flex items-center rounded-md border px-2.5 py-0.5 text-xs font-bold tabular-nums',
                    agingBadge.cls,
                  ].join(' ')}
                >
                  {t.dwellTimeLabel}: {formatWaitDuration(assignment.startedAt, lang)} ({agingBadge.label})
                </span>
              )}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={!canInitialCheck}
            onClick={() => {
              setShowCheckForm((prev) => !prev);
              setFormMessage({ type: '', text: '' });
            }}
            className="min-h-[44px] rounded-xl bg-[#0078a8] px-4 py-2 text-sm font-semibold text-white hover:bg-[#005f87] disabled:bg-slate-200 disabled:text-slate-500 transition-colors"
          >
            {showCheckForm ? t.closeFormBtn : t.checkSpaceBtn}
          </button>
          <button
            type="button"
            onClick={handleToggleHistory}
            className="min-h-[44px] rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100 transition-colors"
          >
            {showHistory ? t.hideHistoryBtn : t.historyBtn}
          </button>
        </div>
      </div>

      <div className="p-5">
        {/* Contextual Honesty Notice */}
        {position.status === 'needs-check' && (
          <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700">
            {t.needsCheckNotice}
          </div>
        )}
        {position.status === 'reserved' && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
            {t.reservedNotice}
          </div>
        )}
        {position.status === 'available' && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-950">
            {position.availabilityBasis === 'paint-scan' ? t.basisPaintScan : t.basisPhysical}
          </div>
        )}

        {formMessage.text && (
          <div
            role="status"
            className={[
              'mt-4 rounded-xl border px-4 py-3 text-sm font-semibold',
              formMessage.type === 'success'
                ? 'border-emerald-300 bg-emerald-50 text-emerald-900'
                : 'border-rose-300 bg-rose-50 text-rose-900',
            ].join(' ')}
          >
            {formMessage.text}
          </div>
        )}

        {/* Load Telemetry Grid */}
        <dl className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
          <div className="rounded-xl border border-slate-200/80 bg-white p-3.5">
            <dt className="text-xs font-semibold text-slate-500">{t.workOrder}</dt>
            <dd className="mt-1 text-base font-bold text-slate-900 tabular-nums">
              {assignment?.workOrder || t.notAssigned}
            </dd>
          </div>
          <div className="rounded-xl border border-slate-200/80 bg-white p-3.5">
            <dt className="text-xs font-semibold text-slate-500">{t.modelDesc}</dt>
            <dd className="mt-1 text-base font-bold text-slate-900">
              {assignment?.description || '-'}
            </dd>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
            <dt className="text-xs font-medium text-slate-500">{t.materialCode}</dt>
            <dd className="mt-1 font-semibold text-slate-900 tabular-nums">
              {assignment?.materialCode || '-'}
            </dd>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
            <dt className="text-xs font-medium text-slate-500">{t.quantity}</dt>
            <dd className="mt-1 font-semibold text-slate-900 tabular-nums">
              {assignment?.quantity ? `${assignment.quantity} ${assignment.unit || ''}` : '-'}
            </dd>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
            <dt className="text-xs font-medium text-slate-500">{t.columnMStatus}</dt>
            <dd className="mt-1 font-semibold text-slate-900">
              {instruction ? (
                <span className="inline-flex items-center gap-1.5">
                  <span
                    className={[
                      'h-2 w-2 rounded-full',
                      instruction.status === 'saved'
                        ? 'bg-emerald-600'
                        : instruction.status === 'review'
                        ? 'bg-rose-600'
                        : 'bg-amber-500',
                    ].join(' ')}
                    aria-hidden="true"
                  />
                  {instruction.status === 'saved'
                    ? t.mSaved
                    : instruction.status === 'review'
                    ? t.mReview
                    : t.mPending}{' '}
                  ({t.mRow} {instruction.row})
                </span>
              ) : (
                '-'
              )}
            </dd>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
            <dt className="text-xs font-medium text-slate-500">{t.updatedAt}</dt>
            <dd className="mt-1 font-medium text-slate-800 tabular-nums">
              {formatBangkokTime(position.updatedAt, lang)}
            </dd>
          </div>
        </dl>

        {/* Supervisor Resolution Actions (for reserved / occupied / M-review bays) */}
        {(position.status === 'reserved' || position.status === 'occupied') && (
          <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-bold text-slate-700">
                {t.supervisorActionsTitle}
                {instruction?.status === 'review' && instruction.reason && (
                  <span className="ml-2 rounded bg-rose-100 px-2 py-0.5 text-[11px] font-bold text-rose-800">
                    {instruction.reason}
                  </span>
                )}
              </span>
              <div className="flex flex-wrap gap-2">
                {instruction?.status === 'review' && (
                  <button
                    type="button"
                    onClick={() => handleOpenSupervisorAction('retry-m')}
                    className={[
                      'min-h-[38px] rounded-lg px-3.5 text-xs font-bold transition-all active:scale-95',
                      supervisorAction === 'retry-m'
                        ? 'bg-emerald-800 text-white'
                        : 'bg-emerald-700 text-white hover:bg-emerald-800',
                    ].join(' ')}
                  >
                    {t.retryWriteMBtn}
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => handleOpenSupervisorAction('release')}
                  className={[
                    'min-h-[38px] rounded-lg border px-3.5 text-xs font-bold transition-all active:scale-95',
                    supervisorAction === 'release'
                      ? 'border-rose-700 bg-rose-700 text-white'
                      : 'border-rose-300 bg-white text-rose-800 hover:bg-rose-50',
                  ].join(' ')}
                >
                  {t.supervisorReleaseBtn}
                </button>
              </div>
            </div>

            {supervisorAction && (
              <form
                ref={supervisorFormRef}
                onSubmit={handleSubmitSupervisorAction}
                className="scroll-mb-6 rounded-xl border border-slate-300 bg-white p-3.5 space-y-3"
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label
                      htmlFor="sup-name"
                      className="block text-xs font-bold text-slate-700 mb-1"
                    >
                      {t.supervisorNameLabel}
                    </label>
                    <input
                      id="sup-name"
                      type="text"
                      required
                      minLength={2}
                      maxLength={80}
                      value={supName}
                      onChange={(e) => setSupName(e.target.value)}
                      placeholder={t.staffPlaceholder}
                      className="w-full min-h-[40px] rounded-lg border border-slate-300 px-3 text-sm text-slate-900 focus:border-[#0099d6] focus:outline-none"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="sup-reason"
                      className="block text-xs font-bold text-slate-700 mb-1"
                    >
                      {t.supervisorReasonLabel}
                    </label>
                    <input
                      id="sup-reason"
                      type="text"
                      required
                      minLength={5}
                      maxLength={1000}
                      value={supReason}
                      onChange={(e) => setSupReason(e.target.value)}
                      className="w-full min-h-[40px] rounded-lg border border-slate-300 px-3 text-sm text-slate-900 focus:border-[#0099d6] focus:outline-none"
                    />
                  </div>
                </div>
                <div className="flex flex-wrap items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setSupervisorAction(null)}
                    className="min-h-[38px] rounded-lg border border-slate-300 bg-white px-3.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    {t.closeFormBtn}
                  </button>
                  <button
                    type="submit"
                    disabled={supSubmitting}
                    className={[
                      'min-h-[38px] rounded-lg px-4 text-xs font-bold text-white disabled:opacity-60 transition-colors',
                      supervisorAction === 'retry-m'
                        ? 'bg-emerald-700 hover:bg-emerald-800'
                        : 'bg-rose-700 hover:bg-rose-800',
                    ].join(' ')}
                  >
                    {supSubmitting
                      ? t.savingCheck
                      : supervisorAction === 'retry-m'
                      ? t.confirmRetryWriteMBtn
                      : t.confirmReleaseBtn}
                  </button>
                </div>
              </form>
            )}
          </div>
        )}

        {/* Inline Physical Check Form */}
        {showCheckForm && canInitialCheck && (
          <form
            ref={checkFormRef}
            onSubmit={handleSubmitCheck}
            className="mt-5 scroll-mt-24 rounded-xl border-2 border-[#0099d6]/40 bg-sky-50/50 p-4 sm:p-5 space-y-3.5"
          >
            <h3 className="text-base font-bold text-slate-900">
              {t.checkFormTitle}: {position.id}
            </h3>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor="check-status" className="block text-xs font-semibold text-slate-700">
                  {t.spaceStateLabel}
                </label>
                <select
                  id="check-status"
                  value={checkStatus}
                  onChange={(e) => setCheckStatus(e.target.value)}
                  className="mt-1 w-full min-h-[44px] rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900"
                >
                  <option value="available">{t.optEmpty}</option>
                  <option value="occupied">{t.optOccupied}</option>
                </select>
              </div>

              <div>
                <label htmlFor="check-staff" className="block text-xs font-semibold text-slate-700">
                  {t.staffNameLabel}
                </label>
                <input
                  id="check-staff"
                  type="text"
                  required
                  minLength={2}
                  maxLength={80}
                  value={staffName}
                  onChange={(e) => setStaffName(e.target.value)}
                  placeholder={t.staffPlaceholder}
                  className="mt-1 w-full min-h-[44px] rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900"
                />
              </div>
            </div>

            {checkStatus === 'occupied' && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-white p-3.5">
                <div>
                  <label htmlFor="check-wo" className="block text-xs font-semibold text-slate-700">
                    {t.woLabel}
                  </label>
                  <input
                    id="check-wo"
                    type="text"
                    required
                    value={workOrder}
                    onChange={(e) => setWorkOrder(e.target.value)}
                    placeholder={t.woPlaceholder}
                    className="mt-1 w-full min-h-[44px] rounded-lg border border-slate-300 px-3 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="check-mat" className="block text-xs font-semibold text-slate-700">
                    {t.materialLabel}
                  </label>
                  <input
                    id="check-mat"
                    type="text"
                    value={materialCode}
                    onChange={(e) => setMaterialCode(e.target.value)}
                    placeholder={t.materialPlaceholder}
                    className="mt-1 w-full min-h-[44px] rounded-lg border border-slate-300 px-3 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="check-desc" className="block text-xs font-semibold text-slate-700">
                    {t.descLabel}
                  </label>
                  <input
                    id="check-desc"
                    type="text"
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    placeholder={t.descPlaceholder}
                    className="mt-1 w-full min-h-[44px] rounded-lg border border-slate-300 px-3 text-sm"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label htmlFor="check-qty" className="block text-xs font-semibold text-slate-700">
                      {t.qtyLabel}
                    </label>
                    <input
                      id="check-qty"
                      type="number"
                      required
                      min="0.001"
                      step="0.001"
                      value={quantity}
                      onChange={(e) => setQuantity(e.target.value)}
                      className="mt-1 w-full min-h-[44px] rounded-lg border border-slate-300 px-3 text-sm"
                    />
                  </div>
                  <div>
                    <label htmlFor="check-unit" className="block text-xs font-semibold text-slate-700">
                      {t.unitLabel}
                    </label>
                    <select
                      id="check-unit"
                      value={unit}
                      onChange={(e) => setUnit(e.target.value)}
                      className="mt-1 w-full min-h-[44px] rounded-lg border border-slate-300 bg-white px-2 text-sm"
                    >
                      <option value="sets">{t.unitSets}</option>
                      <option value="pcs">{t.unitPcs}</option>
                    </select>
                  </div>
                </div>
              </div>
            )}

            <div>
              <label htmlFor="check-reason" className="block text-xs font-semibold text-slate-700">
                {t.reasonLabel}
              </label>
              <input
                id="check-reason"
                type="text"
                required
                minLength={5}
                maxLength={1000}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder={t.reasonPlaceholder}
                className="mt-1 w-full min-h-[44px] rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900"
              />
            </div>

            <label className="flex items-start gap-2.5 text-sm text-slate-800 pt-1">
              <input
                type="checkbox"
                required
                checked={physicalConfirmed}
                onChange={(e) => setPhysicalConfirmed(e.target.checked)}
                className="mt-1 h-4 w-4 accent-[#0078a8]"
              />
              <span>{t.physicalConfirm}</span>
            </label>

            <div className="pt-1 flex justify-end">
              <button
                type="submit"
                disabled={submitting}
                className="min-h-[44px] rounded-xl bg-[#0078a8] px-5 py-2 text-sm font-semibold text-white hover:bg-[#005f87] disabled:bg-slate-300 transition-colors"
              >
                {submitting ? t.savingCheck : t.saveCheckBtn}
              </button>
            </div>
          </form>
        )}

        {/* Vertical Audit Timeline */}
        {showHistory && (
          <div ref={historyRef} className="mt-5 scroll-mt-24 border-t border-slate-200 pt-4">
            <h3 className="text-sm font-bold text-slate-900 mb-3">{t.historyBtn}</h3>
            {historyLoading ? (
              <p className="text-sm text-slate-600">{t.historyLoading}</p>
            ) : historyError ? (
              <p className="text-sm text-rose-700">{historyError}</p>
            ) : historyItems.length === 0 ? (
              <p className="text-sm text-slate-600">{t.historyEmpty}</p>
            ) : (
              <ol className="relative ml-2 border-l-2 border-slate-200 space-y-3 max-h-72 overflow-y-auto pl-5 pr-1">
                {historyItems.map((entry, idx) => (
                  <li key={entry.id || entry.auditId || idx} className="relative">
                    <span
                      className="absolute -left-[25px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-white bg-[#0099d6]"
                      aria-hidden="true"
                    />
                    <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2 font-bold text-slate-900">
                        <span>{entry.action || entry.eventType || entry.newStatus}</span>
                        <span className="font-normal text-slate-500 tabular-nums">
                          {formatBangkokTime(entry.createdAt || entry.recordedAt, lang)}
                        </span>
                      </div>
                      {(entry.reportedBy || entry.staffName || entry.reason) && (
                        <p className="mt-1 text-slate-700">
                          {entry.reportedBy || entry.staffName
                            ? `${entry.reportedBy || entry.staffName}: `
                            : ''}
                          {entry.reason || ''}
                        </p>
                      )}
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
