import React, { useEffect, useState } from 'react';
import { fetchFinishingSettings, saveFinishingSettings } from '../api/trolleyApi';

const STRATEGY_OPTIONS = [
  {
    value: 'oldest',
    th: { label: 'มาก่อนทำก่อน (Oldest-first)', desc: 'เรียงลำดับตามเวลาที่รถเข็นเข้าลานจอดก่อนหลัง (FIFO)' },
    en: { label: 'Oldest-first (FIFO)', desc: 'Prioritize trolleys that entered the parking zone earliest' },
  },
  {
    value: 'balanced',
    th: { label: 'สมดุล (Balanced)', desc: 'ดันรถที่จอดค้างเกินเวลาขึ้นก่อน แล้วเรียงตามอายุและจำนวนชุด' },
    en: { label: 'Balanced', desc: 'Boost overdue trolleys first, then balance wait age and quantity' },
  },
  {
    value: 'group_model',
    th: { label: 'รวมรุ่นเดียวกัน (Group Model)', desc: 'จัดกลุ่มรุ่นเดียวกันให้เจียรต่อเนื่อง ลดเวลาเปลี่ยนตั้งเครื่อง' },
    en: { label: 'Group by Model', desc: 'Batch identical models together to minimize changeover time' },
  },
  {
    value: 'finish',
    th: { label: 'จำนวนมากก่อน (Largest-first)', desc: 'เบิกรถเข็นที่มีจำนวนชุดมากที่สุดก่อน' },
    en: { label: 'Largest-first', desc: 'Prioritize trolleys with the highest set count first' },
  },
  {
    value: 'smallest',
    th: { label: 'จำนวนน้อยก่อน (Smallest-first)', desc: 'เบิกงานจำนวนน้อยก่อนเพื่อเคลียร์ช่องจอดไว' },
    en: { label: 'Smallest-first', desc: 'Clear smaller lots first to free parking bays quickly' },
  },
];

const COMMON_POLICY_OPTIONS = [
  {
    value: 'balance',
    th: { label: 'แบ่งคิวสมดุลอัตโนมัติ (แนะนำ)', desc: 'ส่งลงฝั่งที่คิวสั้นกว่า (OE ↔ IAM) เพื่อให้ทั้ง 2 ไลน์มีงานเท่ากัน' },
    en: { label: 'Auto-Balance OE / IAM (Recommended)', desc: 'Route to whichever line currently has fewer queued carts' },
  },
  {
    value: 'OE',
    th: { label: 'ส่งลง COMEC OE', desc: 'ให้งาน Common และรหัสใหม่ไปรอที่ฝั่ง COMEC OE ทั้งหมด' },
    en: { label: 'Route to COMEC OE', desc: 'Send Common and new-material carts to COMEC OE' },
  },
  {
    value: 'IAM',
    th: { label: 'ส่งลง COMEC IAM', desc: 'ให้งาน Common และรหัสใหม่ไปรอที่ฝั่ง COMEC IAM ทั้งหมด' },
    en: { label: 'Route to COMEC IAM', desc: 'Send Common and new-material carts to COMEC IAM' },
  },
];

const OVERDUE_PRESETS = [2, 4, 8, 12, 24];

export default function PrioritySettingsModal({
  open,
  onClose,
  finishing,
  lang = 'th',
  t,
}) {
  const isEn = lang === 'en';
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [savedMsg, setSavedMsg] = useState('');
  const [routingFile, setRoutingFile] = useState('');

  const [strategy, setStrategy] = useState('oldest');
  const [commonPolicy, setCommonPolicy] = useState('balance');
  const [chainOeToIam, setChainOeToIam] = useState(false);
  const [overdueHours, setOverdueHours] = useState(4);

  useEffect(() => {
    if (!open) return;
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return;
    let active = true;
    setLoading(true);
    setError('');
    setSavedMsg('');
    fetchFinishingSettings()
      .then((data) => {
        if (!active) return;
        if (data?.strategy) setStrategy(data.strategy);
        if (data?.commonPolicy) setCommonPolicy(data.commonPolicy);
        if (typeof data?.chainOeToIam === 'boolean') setChainOeToIam(data.chainOeToIam);
        if (typeof data?.overdueHours === 'number') setOverdueHours(data.overdueHours);
        setRoutingFile(data?.routingFile || finishing?.collection?.routingFile || '');
      })
      .catch((err) => {
        if (!active) return;
        setError(err.message || (isEn ? 'Failed to load settings' : 'โหลดการตั้งค่าไม่สำเร็จ'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [open, finishing?.collection?.routingFile, isEn]);

  if (!open) return null;

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setSavedMsg('');
    try {
      const hours = Math.max(1, Math.min(168, Number.parseInt(overdueHours, 10) || 4));
      await saveFinishingSettings({
        strategy,
        commonPolicy,
        chainOeToIam,
        overdueHours: hours,
      });
      setOverdueHours(hours);
      setSavedMsg(
        isEn
          ? 'Settings saved! Queue order updated immediately.'
          : 'บันทึกการตั้งค่าเรียบร้อยแล้ว! ลำดับคิวอัปเดตทันที'
      );
    } catch (err) {
      setError(err.message || (isEn ? 'Failed to save settings' : 'บันทึกการตั้งค่าไม่สำเร็จ'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 backdrop-blur-xs p-3 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="priority-settings-title"
      onClick={onClose}
    >
      <div
        className="modal-pop flex max-h-[92vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Obsidian-Navy Header */}
        <div className="flex items-center justify-between gap-3 border-b-[3px] border-[#00c2ff] bg-gradient-to-r from-[#061325] via-[#0b2240] to-[#0b3558] px-5 py-4 text-white">
          <div className="min-w-0">
            <h2 id="priority-settings-title" className="text-lg font-bold tracking-tight">
              {t.prioritySettingsTitle}
            </h2>
            <p className="mt-0.5 text-xs text-sky-200/90">
              {isEn
                ? 'Configure COMEC OE / COMEC IAM queue priority and Common balancing directly'
                : 'ตั้งค่าลำดับคิว COMEC OE / COMEC IAM และการแบ่งคิวงาน Common ได้โดยตรงจากหน้าเว็บ'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t.close}
            className="close-btn-red inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-white"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M18 6 6 18" />
              <path d="m6 6 12 12" />
            </svg>
          </button>
        </div>

        {/* Status Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-5 py-2.5 text-xs">
          <span className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-bold text-emerald-900">
            <span className="h-2 w-2 rounded-full bg-emerald-500" aria-hidden="true" />
            {isEn ? 'Local Live Sequencing Active' : 'โหมดจัดคิวอัตโนมัติพร้อมใช้งาน'}
          </span>
          {routingFile && (
            <span className="text-slate-600 font-medium">
              Master: <strong className="text-slate-900">{routingFile}</strong>
            </span>
          )}
        </div>

        {/* Form Body */}
        <form onSubmit={handleSave} className="flex-1 overflow-y-auto p-5 space-y-5">
          {loading ? (
            <div className="py-10 text-center text-sm font-medium text-slate-500">
              {isEn ? 'Loading settings...' : 'กำลังโหลดการตั้งค่า...'}
            </div>
          ) : (
            <>
              {error && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-semibold text-rose-800">
                  {error}
                </div>
              )}
              {savedMsg && (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-800">
                  {savedMsg}
                </div>
              )}

              {/* 1. Queue Priority Strategy */}
              <section className="space-y-2.5">
                <h3 className="text-sm font-bold text-slate-900">
                  {isEn ? '1. Queue Priority Strategy' : '1. กลยุทธ์การจัดลำดับคิวเบิกงาน'}
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {STRATEGY_OPTIONS.map((opt) => {
                    const selected = strategy === opt.value;
                    const text = isEn ? opt.en : opt.th;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => {
                          setStrategy(opt.value);
                          setSavedMsg('');
                        }}
                        className={[
                          'rounded-xl border-2 p-3 text-left transition-all',
                          selected
                            ? 'border-[#0078a8] bg-sky-50/70 shadow-xs'
                            : 'border-slate-200 bg-white hover:border-slate-300',
                        ].join(' ')}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs sm:text-sm font-bold text-slate-900">
                            {text.label}
                          </span>
                          <span
                            className={[
                              'h-4 w-4 rounded-full border-2 flex items-center justify-center shrink-0',
                              selected ? 'border-[#0078a8]' : 'border-slate-300',
                            ].join(' ')}
                          >
                            {selected && <span className="h-2 w-2 rounded-full bg-[#0078a8]" />}
                          </span>
                        </div>
                        <p className="mt-1 text-[11px] leading-relaxed text-slate-600">
                          {text.desc}
                        </p>
                      </button>
                    );
                  })}
                </div>
              </section>

              {/* 2. Common & New Material Policy */}
              <section className="space-y-2.5">
                <h3 className="text-sm font-bold text-slate-900">
                  {isEn
                    ? '2. Common & New Material Line Assignment'
                    : '2. การแบ่งคิวงาน Common และรหัสใหม่'}
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                  {COMMON_POLICY_OPTIONS.map((opt) => {
                    const selected = commonPolicy === opt.value;
                    const text = isEn ? opt.en : opt.th;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => {
                          setCommonPolicy(opt.value);
                          setSavedMsg('');
                        }}
                        className={[
                          'rounded-xl border-2 p-3 text-left transition-all',
                          selected
                            ? 'border-indigo-600 bg-indigo-50/60 shadow-xs'
                            : 'border-slate-200 bg-white hover:border-slate-300',
                        ].join(' ')}
                      >
                        <span className="block text-xs font-bold text-slate-900">
                          {text.label}
                        </span>
                        <p className="mt-1 text-[11px] leading-relaxed text-slate-600">
                          {text.desc}
                        </p>
                      </button>
                    );
                  })}
                </div>
              </section>

              {/* 3. Overdue Threshold & OE->IAM Chaining */}
              <section className="grid grid-cols-1 sm:grid-cols-2 gap-4 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
                <div className="space-y-2">
                  <label htmlFor="overdue-hours-input" className="block text-xs font-bold text-slate-900">
                    {isEn ? '3. Overdue Wait Threshold (hours)' : '3. เกณฑ์รถเข็นจอดค้างนาน (ชั่วโมง)'}
                  </label>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {OVERDUE_PRESETS.map((h) => (
                      <button
                        key={h}
                        type="button"
                        onClick={() => {
                          setOverdueHours(h);
                          setSavedMsg('');
                        }}
                        className={[
                          'rounded-lg border px-2.5 py-1 text-xs font-bold tabular-nums transition-colors',
                          Number(overdueHours) === h
                            ? 'border-[#0078a8] bg-[#0078a8] text-white'
                            : 'border-slate-300 bg-white text-slate-700 hover:border-[#0078a8]',
                        ].join(' ')}
                      >
                        {h} {isEn ? 'h' : 'ชม.'}
                      </button>
                    ))}
                    <input
                      id="overdue-hours-input"
                      type="number"
                      min={1}
                      max={168}
                      value={overdueHours}
                      onChange={(e) => {
                        setOverdueHours(e.target.value);
                        setSavedMsg('');
                      }}
                      className="w-16 rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs font-bold text-slate-900 tabular-nums"
                    />
                  </div>
                </div>

                <div className="space-y-2">
                  <span className="block text-xs font-bold text-slate-900">
                    {isEn ? '4. Chain COMEC OE → COMEC IAM' : '4. โหมดส่งต่อ COMEC OE → COMEC IAM'}
                  </span>
                  <label className="flex items-start gap-2.5 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={chainOeToIam}
                      onChange={(e) => {
                        setChainOeToIam(e.target.checked);
                        setSavedMsg('');
                      }}
                      className="mt-0.5 h-4 w-4 rounded border-slate-300 text-[#0078a8] focus:ring-[#0078a8]"
                    />
                    <span className="text-[11px] leading-relaxed text-slate-700">
                      {isEn
                        ? 'After scanning in COMEC OE, automatically queue the cart for COMEC IAM (keep OFF when using OE/IAM master file).'
                        : 'หลังสแกนเข้า COMEC OE ให้ส่งต่อไปรอคิว COMEC IAM อัตโนมัติ (แนะนำให้ปิดเมื่อใช้ไฟล์ Master แยก OE/IAM)'}
                    </span>
                  </label>
                </div>
              </section>
            </>
          )}

          {/* Footer Buttons */}
          <div className="flex items-center justify-end gap-2.5 border-t border-slate-200 pt-4">
            <button
              type="button"
              onClick={onClose}
              className="min-h-[42px] rounded-xl border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              {t.priorityCloseAndRefresh || (isEn ? 'Close' : 'ปิดและรีเฟรช')}
            </button>
            <button
              type="submit"
              disabled={loading || saving}
              className="min-h-[42px] rounded-xl bg-[#0078a8] px-5 text-sm font-bold text-white hover:bg-[#005f87] disabled:opacity-50 active:scale-95 transition-all"
            >
              {saving
                ? isEn
                  ? 'Saving...'
                  : 'กำลังบันทึก...'
                : isEn
                ? 'Save Settings'
                : 'บันทึกการตั้งค่า'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
