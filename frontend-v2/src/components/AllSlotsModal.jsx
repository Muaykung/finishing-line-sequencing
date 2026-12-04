import React, { useEffect, useMemo, useState } from 'react';
import { extractModelLabel } from '../api/trolleyApi';
import { formatBangkokTime } from '../i18n';

const STATUS_BADGE = {
  available: 'bg-emerald-100 text-emerald-900 border-emerald-300',
  reserved: 'bg-amber-100 text-amber-950 border-amber-300',
  occupied: 'bg-sky-100 text-sky-900 border-sky-300',
  'needs-check': 'bg-slate-200 text-slate-800 border-slate-300',
};

function csvEscape(value) {
  const s = value == null ? '' : String(value);
  return `"${s.replace(/"/g, '""')}"`;
}

export default function AllSlotsModal({ open, onClose, positions, onSelectBay, lang, t }) {
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  const statusText = (status) =>
    status === 'available'
      ? t.statusAvailable
      : status === 'reserved'
      ? t.statusReserved
      : status === 'occupied'
      ? t.statusOccupied
      : t.statusNeedsCheck;

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (positions || [])
      .slice()
      .sort((a, b) => (a.lane === b.lane ? a.number - b.number : a.lane.localeCompare(b.lane)))
      .filter((pos) => {
        if (statusFilter !== 'all' && pos.status !== statusFilter) return false;
        if (!q) return true;
        if (pos.id.toLowerCase().includes(q)) return true;
        const a = pos.assignment;
        if (!a) return false;
        return (
          (a.workOrder && a.workOrder.toLowerCase().includes(q)) ||
          (a.materialCode && a.materialCode.toLowerCase().includes(q)) ||
          (a.description && a.description.toLowerCase().includes(q))
        );
      });
  }, [positions, query, statusFilter]);

  const handleExportCsv = () => {
    const headers = [
      'Position',
      'Lane',
      'Status',
      'WorkOrder',
      'MaterialCode',
      'Model',
      'Description',
      'Quantity',
      'Unit',
      'ColumnM',
      'UpdatedAt',
    ];
    const rows = filtered.map((p) => {
      const a = p.assignment;
      const m = a?.instruction ? `${a.instruction.status} (Row ${a.instruction.row})` : '';
      return [
        p.id,
        p.lane,
        p.status,
        a?.workOrder || '',
        a?.materialCode || '',
        a ? extractModelLabel(a.description) : '',
        a?.description || '',
        a?.quantity || '',
        a?.unit || '',
        m,
        formatBangkokTime(p.updatedAt, lang),
      ]
        .map(csvEscape)
        .join(',');
    });
    const csv = '\uFEFF' + [headers.join(','), ...rows].join('\r\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    const stamp = new Date().toISOString().slice(0, 10);
    a.href = url;
    a.download = `trolley-parking-slots-${stamp}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="all-slots-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 backdrop-blur-[2px] p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-pop flex max-h-[88vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b-[3px] border-[#00c2ff] bg-gradient-to-r from-[#061325] via-[#0b2240] to-[#0b3558] px-6 py-4 text-white">
          <div>
            <h2 id="all-slots-title" className="text-base sm:text-lg font-bold tracking-tight">
              {t.allSlotsTitle}
            </h2>
            <p className="text-xs text-sky-200/90 mt-0.5">
              {filtered.length} / {(positions || []).length} {t.positionsUnit}
            </p>
          </div>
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

        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-slate-50 px-5 py-3.5">
          <div className="flex flex-wrap items-center gap-2 flex-1">
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t.searchPlaceholder}
              aria-label={t.searchPlaceholder}
              className="min-h-[40px] w-full sm:w-72 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900"
            />
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Filter status"
              className="min-h-[40px] rounded-lg border border-slate-300 bg-white px-3 text-sm font-semibold text-slate-800"
            >
              <option value="all">{t.filterAll}</option>
              <option value="available">{t.statusAvailable}</option>
              <option value="reserved">{t.statusReserved}</option>
              <option value="occupied">{t.statusOccupied}</option>
              <option value="needs-check">{t.statusNeedsCheck}</option>
            </select>
          </div>

          <button
            type="button"
            onClick={handleExportCsv}
            className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg bg-emerald-700 px-4 text-sm font-semibold text-white hover:bg-emerald-800 active:scale-95 transition-all"
          >
            {t.exportCsvBtn}
          </button>
        </div>

        <div className="flex-1 overflow-auto">
          <table className="w-full text-left text-sm border-collapse">
            <thead className="sticky top-0 bg-slate-100 text-xs font-bold text-slate-700 border-b border-slate-200">
              <tr>
                <th className="px-4 py-2.5">{t.positionLabel}</th>
                <th className="px-4 py-2.5">{t.spaceStateLabel}</th>
                <th className="px-4 py-2.5">{t.workOrder}</th>
                <th className="px-4 py-2.5">{t.modelDesc}</th>
                <th className="px-4 py-2.5">{t.quantity}</th>
                <th className="px-4 py-2.5">{t.columnMStatus}</th>
                <th className="px-4 py-2.5 text-right">{t.updatedAt}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((pos) => {
                const a = pos.assignment;
                const inst = a?.instruction;
                return (
                  <tr
                    key={pos.id}
                    className="hover:bg-sky-50/60 transition-colors"
                  >
                    <td className="px-4 py-2.5 font-bold tabular-nums">
                      <button
                        type="button"
                        onClick={() => {
                          onClose();
                          onSelectBay(pos.id);
                        }}
                        className="rounded-md bg-slate-900 px-2.5 py-1 text-xs font-bold text-white hover:bg-[#0078a8]"
                      >
                        {pos.id}
                      </button>
                    </td>
                    <td className="px-4 py-2.5">
                      <span
                        className={[
                          'inline-flex rounded-md border px-2 py-0.5 text-xs font-semibold',
                          STATUS_BADGE[pos.status] || STATUS_BADGE['needs-check'],
                        ].join(' ')}
                      >
                        {statusText(pos.status)}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-semibold text-slate-900 tabular-nums">
                      {a?.workOrder || '-'}
                    </td>
                    <td className="px-4 py-2.5 text-slate-800">
                      {a?.description || '-'}
                    </td>
                    <td className="px-4 py-2.5 tabular-nums text-slate-800">
                      {a?.quantity ? `${a.quantity} ${a.unit || ''}` : '-'}
                    </td>
                    <td className="px-4 py-2.5 text-xs font-semibold text-slate-700">
                      {inst ? `${inst.status} (${t.mRow} ${inst.row})` : '-'}
                    </td>
                    <td className="px-4 py-2.5 text-right text-xs text-slate-500 tabular-nums">
                      {formatBangkokTime(pos.updatedAt, lang)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
