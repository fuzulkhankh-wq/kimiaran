'use strict';

/* ==========================================================================
   سامانه آزمایشگاه کیمیاآران — رابط کاربری
   ========================================================================== */

const ROLE_LABEL = {
  qc: 'QC (کنترل کیفیت)', rd: 'تحقیق و توسعه', se: 'مهندسی فروش',
  sup: 'سرپرست آزمایشگاه', off: 'مسئول آزمون', an: 'کارشناس آزمایشگاه'
};
const ROLE_SHORT = {
  qc: 'QC', rd: 'R&D', se: 'مهندسی فروش', sup: 'سرپرست', off: 'مسئول آزمون', an: 'کارشناس'
};
const CUST_ROLES = ['qc', 'rd', 'se'];
const PRIORITIES = ['عادی', 'فوری'];
const STEPS = ['ثبت درخواست', 'بررسی سرپرست', 'ارجاع به کارشناس', 'ثبت نتیجه',
  'بررسی مسئول آزمون', 'بررسی سرپرست', 'مشاهده نتیجه'];
const STATUS = {
  draft: { t: 'پیش‌نویس', c: 'gray', step: 0 },
  sup: { t: 'نزد سرپرست', c: 'amber', step: 1 },
  off: { t: 'نزد مسئول آزمون', c: 'blue', step: 2 },
  an: { t: 'نزد کارشناس', c: 'purple', step: 3 },
  offR: { t: 'بررسی نتیجه (مسئول)', c: 'blue', step: 4 },
  supR: { t: 'بررسی نتیجه (سرپرست)', c: 'amber', step: 5 },
  cust: { t: 'منتظر تایید مشتری', c: 'green', step: 6 },
  done: { t: 'بایگانی', c: 'gray', step: 7 }
};
const INVOICE_STATUS = { unpaid: 'پرداخت نشده', paid: 'پرداخت شده', canceled: 'لغو شده' };

const app = document.getElementById('app');
const toastBox = document.getElementById('toast');

const S = {
  me: null, csrf: '', cat: [], users: [], analysts: [], notifs: [], unread: 0,
  stats: null, active: '', navTok: 0, jump: '', poll: null,
  roles: {}, roleLabels: {}, permMeta: null, roleList: [], units: [],
  opts: { salons: [], grades: [], materials: [] }, suggest: {}, rawMap: {}
};
const can = p => !!(S.me && S.me.perms && S.me.perms[p]);
const canAny = list => list.some(can);
const myBase = () => (S.me && (S.me.base || S.me.role)) || '';
function applyMe(r) {
  if (r && r.user) S.me = r.user;
  if (r) {
    S.csrf = r.csrf || S.csrf || '';
    if (r.roles) S.roles = r.roles;
    if (r.roleLabels) S.roleLabels = r.roleLabels;
  }
  if (S.roles && Object.keys(S.roles).length) {
    Object.keys(S.roles).forEach(k => { ROLE_LABEL[k] = S.roles[k].name; if (!ROLE_SHORT[k]) ROLE_SHORT[k] = S.roles[k].name; });
  }
}

/* --------------------------------------------------------------------------
   آیکن‌ها
   -------------------------------------------------------------------------- */
const ICON = {
  home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M9.5 21v-6h5v6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13"/><path d="M3.5 6h.01M3.5 12h.01M3.5 18h.01"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 8-3 8h18s-3-1-3-8"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/>',
  wallet: '<path d="M3 7a2 2 0 0 1 2-2h13a1 1 0 0 1 1 1v2"/><path d="M3 7v11a2 2 0 0 0 2 2h14a1 1 0 0 0 1-1V9H5a2 2 0 0 1-2-2Z"/><path d="M16 13h.01"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  flask: '<path d="M9 3h6M10 3v6L4.5 18a2 2 0 0 0 1.8 3h11.4a2 2 0 0 0 1.8-3L14 9V3"/><path d="M7.5 15h9"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21v-1a7 7 0 0 1 14 0v1"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  download: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 21h16"/>',
  upload: '<path d="M12 21V9"/><path d="m7 14 5-5 5 5"/><path d="M4 3h16"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6"/>',
  trash: '<path d="M3 6h18"/><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M10 11v6M14 11v6"/>',
  send: '<path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>',
  check: '<path d="m5 12 4.5 4.5L19 7"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  printer: '<path d="M6 9V3h12v6"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/>',
  arrowRight: '<path d="M9 6l6 6-6 6"/>',
  arrowLeft: '<path d="m15 6-6 6 6 6"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  calendar: '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M8 2v4M16 2v4M3 10h18"/>',
  alert: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4M12 17h.01"/>',
  message: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2Z"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/><path d="m9 12 2 2 4-4"/>',
  activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  archive: '<rect x="3" y="4" width="18" height="4" rx="1"/><path d="M5 8v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8"/><path d="M10 12h4"/>',
  chart: '<path d="M3 3v18h18"/><path d="m7 15 3-4 3 2 5-7"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-2.6-6.3"/><path d="M21 3v6h-6"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  phone: '<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 2 .7 2.9a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.2-1.2a2 2 0 0 1 2.1-.5c.9.3 1.9.6 2.9.7a2 2 0 0 1 1.7 2Z"/>'
};
function ic(name, cls) {
  return '<svg class="ic ' + (cls || '') + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (ICON[name] || '') + '</svg>';
}

/* --------------------------------------------------------------------------
   ابزارهای عمومی
   -------------------------------------------------------------------------- */
const $ = (sel, root) => (root || document).querySelector(sel);
const $$ = (sel, root) => Array.prototype.slice.call((root || document).querySelectorAll(sel));
const esc = v => String(v === undefined || v === null ? '' : v)
  .replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
const val = sel => { const el = $(sel); return el ? el.value.trim() : ''; };
const faNum = n => { const x = Number(n); return Number.isFinite(x) ? x.toLocaleString('fa-IR') : '—'; };
const money = n => faNum(n) + ' ریال';

/* --------------------------------------------------------------------------
   تاریخ شمسی (جلالی) — تبدیل، نمایش و تقویم
   -------------------------------------------------------------------------- */
const J_MONTHS = ['فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور',
  'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند'];
const J_WEEK = ['ش', 'ی', 'د', 'س', 'چ', 'پ', 'ج'];
const FA_DIGITS = '۰۱۲۳۴۵۶۷۸۹';
const AR_DIGITS = '٠١٢٣٤٥٦٧٨٩';
const pad2 = n => (Number(n) < 10 ? '0' : '') + Number(n);
const faDigits = v => String(v).replace(/[0-9]/g, d => FA_DIGITS.charAt(+d));
const enDigits = v => String(v)
  .replace(/[۰-۹]/g, d => String(FA_DIGITS.indexOf(d)))
  .replace(/[٠-٩]/g, d => String(AR_DIGITS.indexOf(d)));

function g2j(gy, gm, gd) {
  const gdm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
  const gy2 = gm > 2 ? gy + 1 : gy;
  let days = 355666 + 365 * gy + Math.floor((gy2 + 3) / 4) - Math.floor((gy2 + 99) / 100) +
    Math.floor((gy2 + 399) / 400) + gd + gdm[gm - 1];
  let jy = -1595 + 33 * Math.floor(days / 12053);
  days %= 12053;
  jy += 4 * Math.floor(days / 1461);
  days %= 1461;
  if (days > 365) { jy += Math.floor((days - 1) / 365); days = (days - 1) % 365; }
  let jm, jd;
  if (days < 186) { jm = 1 + Math.floor(days / 31); jd = 1 + (days % 31); }
  else { jm = 7 + Math.floor((days - 186) / 30); jd = 1 + ((days - 186) % 30); }
  return [jy, jm, jd];
}

function j2g(jy, jm, jd) {
  jy += 1595;
  let days = -355668 + 365 * jy + Math.floor(jy / 33) * 8 + Math.floor(((jy % 33) + 3) / 4) + jd +
    (jm < 7 ? (jm - 1) * 31 : (jm - 7) * 30 + 186);
  let gy = 400 * Math.floor(days / 146097);
  days %= 146097;
  if (days > 36524) {
    days -= 1;
    gy += 100 * Math.floor(days / 36524);
    days %= 36524;
    if (days >= 365) days += 1;
  }
  gy += 4 * Math.floor(days / 1461);
  days %= 1461;
  if (days > 365) { gy += Math.floor((days - 1) / 365); days = (days - 1) % 365; }
  let gd = days + 1;
  const leap = (gy % 4 === 0 && gy % 100 !== 0) || gy % 400 === 0;
  const sal = [0, 31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  let gm = 0;
  while (gm < 13 && gd > sal[gm]) { gd -= sal[gm]; gm += 1; }
  return [gy, gm, gd];
}

function jMonthLen(jy, jm) {
  if (jm <= 6) return 31;
  if (jm <= 11) return 30;
  const g = j2g(jy, 12, 30);
  const b = g2j(g[0], g[1], g[2]);
  return (b[0] === jy && b[1] === 12 && b[2] === 30) ? 30 : 29;
}

function isoParts(v) {
  const m = String(v === undefined || v === null ? '' : v).trim()
    .match(/^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T](\d{2}):(\d{2}))?/);
  return m ? { y: +m[1], m: +m[2], d: +m[3], hh: m[4] || '', mm: m[5] || '' } : null;
}
function isoToJText(iso) {
  const p = isoParts(iso);
  if (!p) return '';
  const j = g2j(p.y, p.m, p.d);
  return faDigits(j[0] + '/' + pad2(j[1]) + '/' + pad2(j[2]));
}
function jToISO(jy, jm, jd) {
  const g = j2g(jy, jm, jd);
  return g[0] + '-' + pad2(g[1]) + '-' + pad2(g[2]);
}
function jdParse(text) {
  const t = enDigits(text).trim();
  if (!t) return null;
  const m = t.match(/^(\d{4})[\/\-.](\d{1,2})[\/\-.](\d{1,2})$/);
  if (!m) return null;
  const jy = +m[1], jm = +m[2], jd = +m[3];
  if (jy < 1250 || jy > 1600 || jm < 1 || jm > 12 || jd < 1 || jd > jMonthLen(jy, jm)) return null;
  return [jy, jm, jd];
}
function jdText(jy, jm, jd) { return faDigits(jy + '/' + pad2(jm) + '/' + pad2(jd)); }
function todayJ() {
  const n = new Date();
  return g2j(n.getFullYear(), n.getMonth() + 1, n.getDate());
}

/* مقدار ISO یک ورودی تاریخ شمسی: '' خالی، null نامعتبر، در غیر این صورت YYYY-MM-DD */
function jdISO(sel) {
  const el = typeof sel === 'string' ? $(sel) : sel;
  if (!el) return '';
  const raw = enDigits(el.value).trim();
  if (!raw) return '';
  const j = jdParse(raw);
  return j ? jToISO(j[0], j[1], j[2]) : null;
}

function fmtDate(v) {
  if (!v) return '—';
  const p = isoParts(v);
  if (!p) {
    const d = new Date(v);
    if (isNaN(d.getTime())) return String(v);
    const j = g2j(d.getFullYear(), d.getMonth() + 1, d.getDate());
    return faDigits(j[0] + '/' + pad2(j[1]) + '/' + pad2(j[2]) + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes()));
  }
  const j = g2j(p.y, p.m, p.d);
  return faDigits(j[0] + '/' + pad2(j[1]) + '/' + pad2(j[2]) + (p.hh ? ' ' + p.hh + ':' + p.mm : ''));
}
function fmtDateOnly(v) {
  if (!v) return '—';
  const p = isoParts(v);
  if (!p) return fmtDate(v);
  const j = g2j(p.y, p.m, p.d);
  return faDigits(j[0] + '/' + pad2(j[1]) + '/' + pad2(j[2]));
}

/* ---------- تقویم شمسی (پاپ‌آپ) ---------- */
let jdpEl = null, jdpTarget = null, jdpView = null;

function ensureJdp() {
  if (jdpEl && jdpEl.isConnected) return jdpEl;
  const el = document.createElement('div');
  el.className = 'jdp';
  el.setAttribute('role', 'dialog');
  el.setAttribute('aria-label', 'تقویم شمسی');
  document.body.appendChild(el);
  el.addEventListener('click', ev => {
    const b = ev.target.closest('[data-jdp]');
    if (!b) return;
    const act = b.dataset.jdp;
    if (act === 'prev') jdpShift(-1, 0);
    else if (act === 'next') jdpShift(1, 0);
    else if (act === 'prevy') jdpShift(0, -1);
    else if (act === 'nexty') jdpShift(0, 1);
    else if (act === 'today') jdpPick(todayJ());
    else if (act === 'day') jdpPick([+b.dataset.y, +b.dataset.m, +b.dataset.d]);
  });
  jdpEl = el;
  return el;
}

function jdpShift(dm, dy) {
  if (!jdpView) return;
  let y = jdpView[0] + dy, m = jdpView[1] + dm;
  if (m < 1) { m = 12; y -= 1; }
  if (m > 12) { m = 1; y += 1; }
  jdpView = [y, m];
  renderJdp();
}

function renderJdp() {
  const el = ensureJdp();
  const jy = jdpView[0], jm = jdpView[1];
  const first = j2g(jy, jm, 1);
  const wd = (new Date(first[0], first[1] - 1, first[2]).getDay() + 1) % 7;
  const len = jMonthLen(jy, jm);
  const tj = todayJ();
  const sel = jdpTarget ? jdParse(jdpTarget.value) : null;
  let cells = '';
  for (let i = 0; i < wd; i++) cells += '<span class="jdp-d empty"></span>';
  for (let d = 1; d <= len; d++) {
    const isToday = tj[0] === jy && tj[1] === jm && tj[2] === d;
    const isSel = !!sel && sel[0] === jy && sel[1] === jm && sel[2] === d;
    cells += '<button type="button" class="jdp-d' + (isToday ? ' today' : '') + (isSel ? ' sel' : '') +
      '" data-jdp="day" data-y="' + jy + '" data-m="' + jm + '" data-d="' + d + '">' + faDigits(d) + '</button>';
  }
  el.innerHTML =
    '<div class="jdp-head">' +
    '<button type="button" data-jdp="prevy" title="سال قبل">«</button>' +
    '<button type="button" data-jdp="prev" title="ماه قبل">‹</button>' +
    '<span class="jdp-title">' + J_MONTHS[jm - 1] + ' ' + faDigits(jy) + '</span>' +
    '<button type="button" data-jdp="next" title="ماه بعد">›</button>' +
    '<button type="button" data-jdp="nexty" title="سال بعد">»</button>' +
    '</div>' +
    '<div class="jdp-week">' + J_WEEK.map(w => '<span>' + w + '</span>').join('') + '</div>' +
    '<div class="jdp-grid">' + cells + '</div>' +
    '<div class="jdp-foot"><button type="button" data-jdp="today">امروز: ' + jdText(tj[0], tj[1], tj[2]) + '</button></div>';
}

function positionJdp() {
  if (!jdpEl || !jdpTarget) return;
  const wrap = jdpTarget.closest('.jdate') || jdpTarget;
  const r = wrap.getBoundingClientRect();
  const w = jdpEl.offsetWidth || 296, h = jdpEl.offsetHeight || 330;
  let left = Math.min(r.left, window.innerWidth - w - 8);
  left = Math.max(8, left);
  let top = r.bottom + 6;
  if (top + h > window.innerHeight - 8) top = Math.max(8, r.top - h - 6);
  jdpEl.style.left = left + 'px';
  jdpEl.style.top = top + 'px';
}

function openJdp(input) {
  const el = ensureJdp();
  // داخل دیالوگ باز، عناصر بیرون از dialog غیرفعال (inert) هستند؛
  // بنابراین تقویم را داخل همان دیالوگ قرار می‌دهیم.
  const host = input.closest('dialog') || document.body;
  if (el.parentElement !== host) host.appendChild(el);
  jdpTarget = input;
  const j = jdParse(input.value) || todayJ();
  jdpView = [j[0], j[1]];
  renderJdp();
  el.classList.add('open');
  positionJdp();
  window.addEventListener('scroll', closeJdp, true);
  window.addEventListener('resize', positionJdp);
  document.addEventListener('keydown', jdpKey, true);
  setTimeout(() => { if (jdpEl) document.addEventListener('pointerdown', jdpOutside, true); }, 0);
}

function closeJdp() {
  if (!jdpEl) return;
  jdpEl.classList.remove('open');
  if (jdpEl.parentElement && jdpEl.parentElement.tagName === 'DIALOG') {
    document.body.appendChild(jdpEl);
  }
  window.removeEventListener('scroll', closeJdp, true);
  window.removeEventListener('resize', positionJdp);
  document.removeEventListener('keydown', jdpKey, true);
  document.removeEventListener('pointerdown', jdpOutside, true);
  jdpTarget = null;
}

function jdpKey(e) {
  if (e.key === 'Escape') { closeJdp(); }
}

function jdpOutside(e) {
  if (!jdpEl) return;
  if (jdpEl.contains(e.target)) return;
  if (jdpTarget && (e.target === jdpTarget || (jdpTarget.parentNode && jdpTarget.parentNode.contains(e.target)))) return;
  closeJdp();
}

function jdpPick(j) {
  if (!jdpTarget) return;
  const input = jdpTarget;
  input.value = jdText(j[0], j[1], j[2]);
  input.dataset.iso = jToISO(j[0], j[1], j[2]);
  closeJdp();
  input.dispatchEvent(new Event('input', { bubbles: true }));
  input.dispatchEvent(new Event('change', { bubbles: true }));
  input.focus();
}

document.addEventListener('click', e => {
  const btn = e.target.closest ? e.target.closest('.jdate-btn') : null;
  if (!btn) return;
  e.preventDefault();
  const input = btn.parentNode.querySelector('input[data-jdate]');
  if (input) openJdp(input);
});
document.addEventListener('focusin', e => {
  const el = e.target;
  if (el && el.matches && el.matches('input[data-jdate]') && !el.value.trim()) openJdp(el);
});
document.addEventListener('blur', e => {
  const el = e.target;
  if (!el || !el.matches || !el.matches('input[data-jdate]')) return;
  const j = jdParse(el.value);
  if (j) el.value = jdText(j[0], j[1], j[2]);
}, true);
/* کلیک روی نتیجه/داده خام در هر صفحه */
document.addEventListener('click', e => {
  const b = e.target.closest ? e.target.closest('.rawbtn[data-raw]') : null;
  if (!b) return;
  e.preventDefault();
  openRawData(S.rawMap[b.dataset.raw]);
});
function fileSize(b) {
  b = Number(b) || 0;
  if (b < 1024) return faNum(b) + ' بایت';
  if (b < 1048576) return faNum(Math.round(b / 1024)) + ' کیلوبایت';
  return faNum((b / 1048576).toFixed(1)) + ' مگابایت';
}
const roleName = r => (S.roles && S.roles[r] && S.roles[r].name) || ROLE_SHORT[r] || r || '';
const baseOfRole = r => (S.roles && S.roles[r] && S.roles[r].base) || r || '';
const isCust = () => S.me && CUST_ROLES.indexOf(myBase()) >= 0;
const isStaff = () => S.me && ['sup', 'off', 'an'].indexOf(myBase()) >= 0;
function statusInfo(st) { return STATUS[st] || { t: st || '—', c: 'gray', step: 0 }; }
function statusPill(st) {
  const i = statusInfo(st);
  return '<span class="pill ' + i.c + '">' + esc(i.t) + '</span>';
}
function prioPill(p) {
  return p === 'فوری'
    ? '<span class="pill red">' + ic('alert') + ' فوری</span>'
    : '<span class="pill gray plain">عادی</span>';
}
/* برای درخواست‌های مهندسی فروش، اولویت از «تاریخ تحویل نمونه» خوانده می‌شود */
function prioCell(r) {
  if (r && r.by === 'se' && r.due) {
    return '<span class="pill blue plain" title="اولویت از تاریخ تحویل نمونه">' + ic('calendar') + ' ' + fmtDateOnly(r.due) + '</span>';
  }
  return prioPill(r && r.prio);
}
function uniqList() {
  const out = [];
  Array.prototype.forEach.call(arguments, arr => {
    (arr || []).forEach(v => { v = String(v || '').trim(); if (v && out.indexOf(v) < 0) out.push(v); });
  });
  return out;
}
function suggestValues(key, defaults) {
  return uniqList(defaults || [], (S.suggest && S.suggest[key]) || []);
}
function datalistHTML(id, values) {
  if (!values || !values.length) return '';
  return '<datalist id="' + id + '">' +
    values.map(v => '<option value="' + esc(v) + '"></option>').join('') + '</datalist>';
}
function testParamsOf(r) {
  const cat = S.cat.find(c => c.n === r.test) || {};
  return (Array.isArray(r.testParams) && r.testParams.length) ? r.testParams : (cat.params || []);
}
function testUnitOf(r) {
  const cat = S.cat.find(c => c.n === r.test) || {};
  return r.testUnit || cat.unit || '';
}
function sysNoOf(r) {
  if (!r || !r.sys_no) return '';
  const n = Number(r.sys_count || 1);
  return r.sys_no + (n > 1 ? '-' + String(r.sys_line || 1) : '');
}
function calcFinalJS(formula, params) {
  const list = (params || []).map(p => Number(p.v));
  if (!list.length) return null;
  const vals = {};
  (params || []).forEach(p => { vals[p.n] = Number(p.v); });
  const f = String(formula || '').trim(), low = f.toLowerCase();
  const sum = list.reduce((a, b) => a + b, 0);
  const rnd = v => Math.round(v * 1000) / 1000;
  if (!f || low === 'mean' || low === 'avg' || low === 'average') return rnd(sum / list.length);
  if (low === 'sum') return rnd(sum);
  if (low === 'max') return Math.max.apply(null, list);
  if (low === 'min') return Math.min.apply(null, list);
  let expr = f;
  Object.keys(vals).sort((a, b) => b.length - a.length).forEach(n => {
    expr = expr.split(n).join('(' + Number(vals[n]) + ')');
  });
  if (!/^[0-9eE+\-*/().,\s]+$/.test(expr)) return null;
  try {
    const v = Function('"use strict";return (' + expr + ')')();
    return Number.isFinite(v) ? rnd(v) : null;
  } catch (e) { return null; }
}
function openRawData(r) {
  if (!r) return;
  const res = r.res || {};
  const params = Array.isArray(res.params) ? res.params : [];
  const unit = testUnitOf(r);
  const unc = r.testUnc || '';
  const acc = r.testRange || '';
  const rows = params.length
    ? params.map((p, i) => '<tr><td>' + faNum(i + 1) + '</td><td>' + esc(p.n) + '</td><td>' + faNum(p.v) + '</td><td>' + esc(unit) + '</td><td>' + esc(unc) + '</td></tr>').join('')
    : '<tr><td>۱</td><td>نتیجه نهایی</td><td>' + faNum(res.final) + '</td><td>' + esc(unit) + '</td><td>' + esc(unc) + '</td></tr>';
  const cat = S.cat.find(c => c.n === r.test) || {};
  const body =
    '<div class="note mb12"><b>' + esc(r.test || '') + '</b>' + (r.testStd ? ' · استاندارد ' + esc(r.testStd) : '') +
    (r.testIso ? ' · <b>ISO/IEC 17025</b>' : '') + '</div>' +
    '<div class="meta-grid mb12">' +
    metaItem('مشتری', esc(r.customer || r.byName || '—')) +
    metaItem('بچ نامبر', esc(r.batch || '—')) +
    metaItem('کارشناس', esc(r.analyst || res.by || '—')) +
    metaItem('تاریخ ثبت نتیجه', fmtDate(res.date)) +
    metaItem('شرایط محیطی', esc(res.env || r.testEnv || '—')) +
    metaItem('عدم قطعیت', esc(unc || '—')) +
    metaItem('محدوده پذیرش', esc(acc || '—')) +
    metaItem('فرمول محاسبه', esc(cat.formula || r.testFormula || 'میانگین')) +
    '</div>' +
    '<div class="tw"><table class="tbl"><thead><tr><th>#</th><th>پارامتر اندازه‌گیری</th><th>مقدار</th><th>واحد</th><th>عدم قطعیت</th></tr></thead><tbody>' +
    rows + '</tbody></table></div>' +
    '<div class="result-final mt12">' + faNum(res.final) + ' <small>' + esc(unit) + '</small></div>' +
    (res.anote ? '<div class="note mt12"><b>توضیحات کارشناس:</b><br>' + esc(res.anote) + '</div>' : '') +
    (r.onote ? '<div class="note mt8"><b>توضیحات مسئول آزمون:</b><br>' + esc(r.onote) + '</div>' : '') +
    '<div class="btn-row mt12"><a class="btn ghost" href="/request/' + r.id + '/print" target="_blank" rel="noopener">' + ic('printer') + ' گزارش چاپی</a></div>';
  openDialog('داده خام آزمون #' + faNum(r.id), body);
}
function needsMe(r) {
  const role = myBase();
  if (role === 'sup' || role === 'adm') return r.st === 'sup' || r.st === 'supR';
  if (role === 'off') return r.st === 'off' || r.st === 'offR';
  if (role === 'an') return r.st === 'an';
  if (role === 'cust' || CUST_ROLES.indexOf(role) >= 0) return r.st === 'cust' || r.st === 'draft';
  return false;
}
function initials(name) {
  const n = String(name || '?').trim();
  return n ? n.charAt(0) : '?';
}
function qs(obj) {
  const p = new URLSearchParams();
  Object.keys(obj).forEach(k => { if (obj[k] !== '' && obj[k] !== undefined && obj[k] !== null) p.set(k, obj[k]); });
  const s = p.toString();
  return s ? '?' + s : '';
}

function toast(msg, type) {
  const el = document.createElement('div');
  el.className = 'toast ' + (type || '');
  el.innerHTML = ic(type === 'ok' ? 'check' : type === 'err' ? 'alert' : 'activity') + '<span>' + esc(msg) + '</span>';
  toastBox.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity .25s'; setTimeout(() => el.remove(), 260); }, type === 'err' ? 5200 : 3500);
}
function setTitle(title, sub) {
  const t = $('#pageTitle'), s = $('#pageSub');
  if (t) t.textContent = title || '';
  if (s) s.textContent = sub || '';
  document.title = (title ? title + ' · ' : '') + 'سامانه آزمایشگاه کیمیاآران';
}

/* --------------------------------------------------------------------------
   ارتباط با سرور
   -------------------------------------------------------------------------- */
async function api(path, opt) {
  opt = opt || {};
  const method = opt.method || 'GET';
  const headers = {};
  if (method !== 'GET' && S.csrf) headers['X-CSRF-Token'] = S.csrf;
  let body;
  if (opt.form) body = opt.form;
  else if (opt.body !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(opt.body); }
  let res;
  try {
    res = await fetch(path, { method: method, headers: headers, body: body, credentials: 'same-origin' });
  } catch (e) {
    toast('ارتباط با سرور برقرار نشد. اتصال اینترنت/سرور را بررسی کنید.', 'err');
    return { error: 'network' };
  }
  let data = {};
  try { data = await res.json(); } catch (e) { data = {}; }
  if (res.status === 401 && !/\/me$/.test(path)) {
    S.me = null; S.csrf = ''; stopPoll(); renderAuth();
    return data;
  }
  if (!res.ok && !data.error) data.error = 'خطای سرور (' + res.status + ')';
  return data;
}

/* --------------------------------------------------------------------------
   دیالوگ
   -------------------------------------------------------------------------- */
function openDialog(title, body, onMount) {
  const d = document.createElement('dialog');
  d.className = 'dlg';
  d.innerHTML = '<div class="dlg-head"><h3>' + esc(title) + '</h3><button type="button" data-x aria-label="بستن">×</button></div>' +
    '<div class="dlg-body">' + body + '</div>';
  document.body.appendChild(d);
  d.showModal();
  d.querySelector('[data-x]').onclick = () => d.close();
  d.addEventListener('close', () => d.remove());
  d.addEventListener('click', e => { if (e.target === d) d.close(); });
  if (onMount) onMount(d);
  return d;
}

/* --------------------------------------------------------------------------
   مسیریابی
   -------------------------------------------------------------------------- */
function parseHash() {
  const raw = (location.hash || '#/dashboard').replace(/^#/, '');
  const bits = raw.split('?');
  const parts = bits[0].split('/').filter(Boolean);
  return { parts: parts, q: new URLSearchParams(bits[1] || '') };
}
function go(hash) {
  if (location.hash === hash) route();
  else location.hash = hash;
}

/* --------------------------------------------------------------------------
   ورود / ثبت‌نام
   -------------------------------------------------------------------------- */
let authMode = 'login';
let authNotice = '';

function fieldHTML(id, label, opts) {
  opts = opts || {};
  return '<div class="field"><label for="' + id + '">' + esc(label) + (opts.req ? ' <span class="req">*</span>' : '') + '</label>' +
    '<input id="' + id + '" type="' + (opts.type || 'text') + '" ' +
    (opts.value !== undefined ? 'value="' + esc(opts.value) + '" ' : '') +
    (opts.ph ? 'placeholder="' + esc(opts.ph) + '" ' : '') +
    (opts.autocomplete ? 'autocomplete="' + esc(opts.autocomplete) + '" ' : '') +
    (opts.min !== undefined ? 'min="' + esc(opts.min) + '" ' : '') +
    (opts.max !== undefined ? 'max="' + esc(opts.max) + '" ' : '') +
    (opts.step ? 'step="' + esc(opts.step) + '" ' : '') + '></div>';
}
function passHTML(id, label, auto) {
  return '<div class="field"><label for="' + id + '">' + esc(label) + '</label><input id="' + id + '" type="password" autocomplete="' + esc(auto || 'current-password') + '"></div>';
}
function authAlert(text, type) {
  const el = $('#authAlert');
  if (!el) return;
  el.className = 'note ' + (type === 'ok' ? '' : 'err-note');
  el.textContent = text;
  el.hidden = false;
}

function renderAuth() {
  stopPoll();
  authMode = authMode || 'login';
  const login = authMode === 'login';
  const forgot = authMode === 'forgot';
  let form = '';
  if (forgot) {
    form = fieldHTML('a_id', 'نام کاربری یا ایمیل', { req: true, ph: 'admin یا you@company.com' });
  } else if (login) {
    form = fieldHTML('a_u', 'نام کاربری', { req: true, autocomplete: 'username' }) + passHTML('a_p', 'رمز عبور', 'current-password');
  } else {
    form = '<div class="form-grid two">' +
      '<div class="span2">' + fieldHTML('a_name', 'نام و نام خانوادگی / شرکت', { req: true }) + '</div>' +
      fieldHTML('a_email', 'ایمیل', { req: true, type: 'email', autocomplete: 'email' }) +
      '<div class="field"><label for="a_unit">واحد سازمانی</label><select id="a_unit">' +
      (S.units.length ? S.units.map(x => '<option value="' + esc(x.key) + '">' + esc(x.name) + '</option>').join('')
        : CUST_ROLES.map(r => '<option value="' + r + '">' + esc(ROLE_LABEL[r]) + '</option>').join('')) + '</select></div>' +
      fieldHTML('a_u', 'نام کاربری (انگلیسی)', { req: true, autocomplete: 'username', ph: 'مثلاً qc_user' }) +
      passHTML('a_p', 'رمز عبور (حداقل ۸ کاراکتر)', 'new-password') +
      passHTML('a_p2', 'تکرار رمز عبور', 'new-password') +
      '</div>';
  }
  const title = forgot ? 'بازیابی رمز عبور' : login ? 'ورود به سامانه' : 'ثبت‌نام مشتری';
  const sub = forgot ? 'نام کاربری یا ایمیل خود را وارد کنید تا رمز موقت برایتان ارسال شود.'
    : login ? 'برای ادامه، اطلاعات حساب خود را وارد کنید.' : 'حساب‌های کارکنان توسط سرپرست آزمایشگاه ساخته می‌شود.';
  app.innerHTML =
    '<div class="auth-page">' +
    '<div class="auth-visual">' +
    '<div class="auth-brand"><img src="/logo.svg" alt=""><div><b>آزمایشگاه کیمیاآران</b><span>سامانه یکپارچه مدیریت آزمون</span></div></div>' +
    '<div class="auth-hero"><h2>از ثبت درخواست تا تایید نهایی، در یک جریان شفاف</h2>' +
    '<p>مشتری درخواست ثبت می‌کند، سرپرست و مسئول آزمون آن را ارزیابی می‌کنند، کارشناس نتیجه را ثبت می‌کند و تاییدهای نهایی در همان سامانه انجام می‌شود.</p></div>' +
    '<div class="auth-feats">' +
    '<div class="auth-feat">' + ic('list') + '<div><b>گردش کار و تایید چندمرحله‌ای</b><span>ثبت، بررسی، ارجاع، نتیجه، تایید مسئول، تایید سرپرست و تایید مشتری</span></div></div>' +
    '<div class="auth-feat">' + ic('search') + '<div><b>جستجوی سراسری و بایگانی یکپارچه</b><span>جستجو در بچ، آزمون، مشتری، نتایج، توضیحات و گفتگوها</span></div></div>' +
    '<div class="auth-feat">' + ic('shield') + '<div><b>دسترسی نقش‌محور</b><span>هر کاربر فقط اطلاعات مجاز خود را می‌بیند</span></div></div>' +
    '</div>' +
    '<div class="auth-legal">© آزمایشگاه کیمیاآران — نسخه سامانه LIMS</div>' +
    '</div>' +
    '<div class="auth-panel"><div class="auth-box">' +
    '<div class="auth-mobile-brand"><img src="/logo.svg" alt=""> کیمیاآران</div>' +
    '<h1>' + title + '</h1><p class="sub">' + sub + '</p>' +
    (forgot ? '' : '<div class="auth-tabs"><button type="button" data-mode="login" class="' + (login ? 'on' : '') + '">ورود</button>' +
      '<button type="button" data-mode="register" class="' + (!login ? 'on' : '') + '">ثبت‌نام مشتری</button></div>') +
    '<form id="authForm" class="auth-form" novalidate>' +
    (forgot ? '' : '<div class="form-grid" style="grid-template-columns:1fr">') + form + (forgot ? '' : '</div>') +
    '<div class="note err-note" id="authAlert" hidden></div>' +
    '<button class="btn block" type="submit" id="authGo">' + (forgot ? 'ارسال رمز موقت' : login ? 'ورود' : 'ایجاد حساب') + '</button>' +
    '</form>' +
    (login ? '<div class="auth-alt"><button type="button" class="linkbtn" id="toForgot">فراموشی رمز عبور</button><span class="muted tiny">ورود امن با نشست رمزنگاری‌شده</span></div>' : '') +
    (forgot ? '<div class="auth-alt"><button type="button" class="linkbtn" id="toLogin">بازگشت به ورود</button></div>' : '') +
    (authNotice ? '<div class="auth-info mt16">' + esc(authNotice) + '</div>' : '') +
    '</div></div></div>';

  const formEl = $('#authForm');
  formEl.onsubmit = async e => {
    e.preventDefault();
    const btn = $('#authGo');
    btn.disabled = true;
    try {
      if (forgot) {
        const r = await api('/api/forgot', { method: 'POST', body: { id: val('#a_id') } });
        if (r.error) return authAlert(r.error, 'err');
        authNotice = 'اگر حسابی با این مشخصات وجود داشته باشد، رمز موقت به ایمیل آن ارسال شد.';
        authMode = 'login';
        renderAuth();
        return;
      }
      if (login) {
        const r = await api('/api/login', { method: 'POST', body: { u: val('#a_u'), p: val('#a_p') } });
        if (r.error) return authAlert(r.error, 'err');
        S.me = r.user; S.csrf = r.csrf || '';
        applyMe(r);
        if (S.me.must_change) { renderForce(); return; }
        await enterApp();
        return;
      }
      if (val('#a_p') !== val('#a_p2')) return authAlert('تکرار رمز با رمز عبور یکسان نیست.', 'err');
      const r = await api('/api/register', {
        method: 'POST', body: {
          u: val('#a_u'), name: val('#a_name'), email: val('#a_email'), unit: val('#a_unit'), p: val('#a_p')
        }
      });
      if (r.error) return authAlert(r.error, 'err');
      authMode = 'login';
      authNotice = 'ثبت‌نام انجام شد. اکنون با نام کاربری و رمز خود وارد شوید.';
      renderAuth();
    } finally {
      const b = $('#authGo'); if (b) b.disabled = false;
    }
  };
  $$('[data-mode]').forEach(b => b.onclick = () => { authMode = b.dataset.mode; authNotice = ''; renderAuth(); });
  const fg = $('#toForgot'); if (fg) fg.onclick = () => { authMode = 'forgot'; authNotice = ''; renderAuth(); };
  const tl = $('#toLogin'); if (tl) tl.onclick = () => { authMode = 'login'; authNotice = ''; renderAuth(); };
}

function renderForce() {
  stopPoll();
  app.innerHTML =
    '<div class="auth-page solo"><div class="auth-panel"><div class="auth-box">' +
    '<div class="auth-mobile-brand"><img src="/logo.svg" alt=""> کیمیاآران</div>' +
    '<h1>تعیین رمز عبور جدید</h1><p class="sub">برای امنیت حساب، پیش از ادامه باید رمز موقت را تغییر دهید.</p>' +
    '<form id="forceForm" class="auth-form">' +
    passHTML('o_p', 'رمز فعلی (موقت)', 'current-password') +
    passHTML('o_n', 'رمز جدید (حداقل ۸ کاراکتر)', 'new-password') +
    passHTML('o_n2', 'تکرار رمز جدید', 'new-password') +
    '<div class="note err-note" id="forceAlert" hidden></div>' +
    '<button class="btn block" type="submit" id="forceGo">ثبت رمز جدید</button>' +
    '</form><div class="auth-alt"><button type="button" class="linkbtn" id="forceOut">خروج از حساب</button></div>' +
    '</div></div></div>';
  $('#forceForm').onsubmit = async e => {
    e.preventDefault();
    const b = $('#forceGo'); b.disabled = true;
    const alertEl = $('#forceAlert');
    if (val('#o_n') !== val('#o_n2')) {
      alertEl.hidden = false; alertEl.textContent = 'تکرار رمز جدید یکسان نیست.'; b.disabled = false; return;
    }
    const r = await api('/api/password', { method: 'POST', body: { old: val('#o_p'), new: val('#o_n') } });
    if (r.error) { alertEl.hidden = false; alertEl.textContent = r.error; b.disabled = false; return; }
    S.me.must_change = false;
    toast('رمز عبور با موفقیت تغییر کرد.', 'ok');
    await enterApp();
  };
  $('#forceOut').onclick = async () => {
    await api('/api/logout', { method: 'POST', body: {} });
    S.me = null; S.csrf = ''; authMode = 'login'; renderAuth();
  };
}

async function enterApp() {
  await loadCommon();
  renderShell();
  if (!location.hash || location.hash === '#') location.hash = '#/dashboard';
  else route();
  startPoll();
}

/* --------------------------------------------------------------------------
   داده‌های مشترک
   -------------------------------------------------------------------------- */
async function loadCommon() {
  const jobs = [api('/api/catalog'), api('/api/notifications'), api('/api/stats'), api('/api/suggestions'), api('/api/units')];
  const idx = { cat: 0, notif: 1, stats: 2, sug: 3, units: 4 };
  if (can('users.manage')) { idx.users = jobs.length; jobs.push(api('/api/users')); }
  if (canAny(['workflow.assign', 'workflow.refer', 'users.manage'])) { idx.analysts = jobs.length; jobs.push(api('/api/analysts')); }
  const r = await Promise.all(jobs);
  if (r[idx.cat] && Array.isArray(r[idx.cat].items)) {
    S.cat = r[idx.cat].items;
    S.opts.salons = r[idx.cat].salons || [];
    S.opts.grades = r[idx.cat].grades || [];
    S.opts.materials = r[idx.cat].materials || [];
  }
  if (r[idx.sug] && r[idx.sug].items) {
    S.suggest = r[idx.sug].items;
    S.opts.salons = uniqList(S.opts.salons, r[idx.sug].salons || []);
    S.opts.grades = uniqList(S.opts.grades, r[idx.sug].grades || []);
    S.opts.materials = uniqList(S.opts.materials, r[idx.sug].materials || []);
  }
  if (r[idx.notif]) { S.notifs = r[idx.notif].items || []; S.unread = r[idx.notif].unread || 0; }
  if (r[idx.stats] && !r[idx.stats].error) S.stats = r[idx.stats];
  if (r[idx.units] && Array.isArray(r[idx.units].items)) S.units = r[idx.units].items;
  if (idx.users !== undefined && r[idx.users] && Array.isArray(r[idx.users].items)) S.users = r[idx.users].items;
  if (idx.analysts !== undefined && r[idx.analysts] && Array.isArray(r[idx.analysts].items)) S.analysts = r[idx.analysts].items;
  updateBell();
}

async function refreshNotifs() {
  if (!S.me) return;
  const r = await api('/api/notifications');
  if (r && !r.error) {
    S.notifs = r.items || [];
    S.unread = r.unread || 0;
    updateBell();
    if (S.active === 'notifications') route();
  }
}
function updateBell() {
  const dot = $('#bellDot');
  if (!dot) return;
  if (S.unread > 0) { dot.textContent = S.unread > 9 ? '۹+' : faNum(S.unread); dot.classList.add('on'); }
  else { dot.textContent = ''; dot.classList.remove('on'); }
}
function startPoll() {
  stopPoll();
  S.poll = setInterval(refreshNotifs, 60000);
  document.addEventListener('visibilitychange', onVisible);
}
function stopPoll() {
  if (S.poll) { clearInterval(S.poll); S.poll = null; }
  document.removeEventListener('visibilitychange', onVisible);
}
function onVisible() { if (!document.hidden && S.me) refreshNotifs(); }

/* --------------------------------------------------------------------------
   پوسته اصلی
   -------------------------------------------------------------------------- */
const NAV_MAIN = [
  { key: 'dashboard', label: 'داشبورد', icon: 'home', href: '#/dashboard' },
  { key: 'new', label: 'درخواست جدید', icon: 'plus', href: '#/requests/new', perm: 'request.create' },
  { key: 'requests', label: 'کارتابل و درخواست‌ها', icon: 'list', href: '#/requests', badge: 'requests',
    permAny: ['request.view_all', 'request.view_own', 'request.view_assigned'] },
  { key: 'search', label: 'جستجوی سراسری', icon: 'search', href: '#/search',
    permAny: ['request.view_all', 'request.view_own', 'request.view_assigned'] },
  { key: 'results', label: 'نتایج و بایگانی', icon: 'flask', href: '#/results',
    permAny: ['request.view_all', 'request.view_own', 'request.view_assigned'] },
  { key: 'invoices', label: 'صورت‌حساب‌ها', icon: 'wallet', href: '#/invoices', perm: 'invoices.view' },
  { key: 'notifications', label: 'اعلان‌ها', icon: 'bell', href: '#/notifications', badge: 'notifs' }
];
const NAV_ADMIN = [
  { key: 'users', label: 'مدیریت کاربران', icon: 'users', href: '#/admin/users', perm: 'users.manage' },
  { key: 'roles', label: 'نقش‌ها و دسترسی‌ها', icon: 'shield', href: '#/admin/roles', perm: 'roles.manage' },
  { key: 'units', label: 'واحدهای سازمانی', icon: 'home', href: '#/admin/units', perm: 'units.manage' },
  { key: 'catalog', label: 'تعریف آزمون‌ها', icon: 'flask', href: '#/admin/catalog', perm: 'catalog.manage' }
];
const NAV_ACCOUNT = [
  { key: 'profile', label: 'حساب کاربری', icon: 'user', href: '#/profile' }
];

function renderShell() {
  const u = S.me;
  app.innerHTML =
    '<div class="shell">' +
    '<div class="scrim" id="scrim"></div>' +
    '<aside class="sidebar" id="sidebar">' +
    '<a class="brand" href="#/dashboard"><img src="/logo.svg" alt=""><div><b>کیمیاآران</b><span>سامانه ثبت و پیگیری آزمون</span></div></a>' +
    '<nav class="nav" id="nav" aria-label="منوی اصلی"></nav>' +
    '<div class="side-foot"><span class="avatar">' + esc(initials(u.name)) + '</span>' +
    '<div class="side-user"><b>' + esc(u.name) + '</b><span>' + esc(roleName(u.role)) + ' · ' + esc(u.u) + '</span></div>' +
    '<button class="icon-btn" id="sideOut" title="خروج از حساب" aria-label="خروج">' + ic('logout') + '</button></div>' +
    '</aside>' +
    '<div class="main">' +
    '<header class="topbar">' +
    '<button class="icon-btn" id="menuBtn" aria-label="منو">' + ic('menu') + '</button>' +
    '<div class="page-head"><h1 id="pageTitle">داشبورد</h1><p id="pageSub"></p></div>' +
    '<form class="quick" id="quickForm" role="search"><span class="ic-wrap">' + ic('search') + '</span>' +
    '<input id="quickInput" type="search" placeholder="جستجوی سریع: بچ، آزمون، مشتری…" aria-label="جستجوی سریع"></form>' +
    '<a class="icon-btn bell" href="#/notifications" aria-label="اعلان‌ها" title="اعلان‌ها">' + ic('bell') + '<span class="dot" id="bellDot"></span></a>' +
    '<a class="user-chip" href="#/profile"><span class="avatar">' + esc(initials(u.name)) + '</span>' +
    '<span><span class="un">' + esc(u.name) + '</span><span class="ur">' + esc(roleName(u.role)) + '</span></span></a>' +
    '</header>' +
    '<main class="view" id="view"></main>' +
    '</div></div>';

  const nav = $('#nav');
  const group = (label, items) => {
    const visible = items.filter(x => (!x.perm || can(x.perm)) && (!x.permAny || canAny(x.permAny)));
    if (!visible.length) return '';
    return '<div class="nav-label">' + label + '</div>' + visible.map(item => {
      let badge = '';
      if (item.badge === 'notifs' && S.unread > 0) badge = '<span class="cnt">' + (S.unread > 99 ? '۹۹+' : faNum(S.unread)) + '</span>';
      if (item.badge === 'requests' && S.stats && S.stats.awaiting > 0) badge = '<span class="cnt">' + faNum(S.stats.awaiting) + '</span>';
      return '<a href="' + item.href + '" data-nav="' + item.key + '">' + ic(item.icon) + '<span>' + item.label + '</span>' + badge + '</a>';
    }).join('');
  };
  nav.innerHTML = group('اصلی', NAV_MAIN) + group('مدیریت', NAV_ADMIN) + group('حساب', NAV_ACCOUNT);

  $('#menuBtn').onclick = () => {
    $('#sidebar').classList.add('open');
    $('#scrim').classList.add('on');
  };
  $('#scrim').onclick = closeSidebar;
  $('#sideOut').onclick = logout;
  $('#quickForm').onsubmit = e => {
    e.preventDefault();
    const q = val('#quickInput');
    $('#quickInput').value = '';
    go('#/search' + (q ? '?q=' + encodeURIComponent(q) : ''));
  };
  $$('#nav a').forEach(a => a.addEventListener('click', () => closeSidebar()));
  updateBell();
  updateNav();
}
function closeSidebar() {
  const sb = $('#sidebar'), sc = $('#scrim');
  if (sb) sb.classList.remove('open');
  if (sc) sc.classList.remove('on');
}
function updateNav() {
  $$('#nav a').forEach(a => a.classList.toggle('active', a.dataset.nav === S.active));
}
function updateChrome(title, sub) {
  setTitle(title, sub);
  updateNav();
  updateBell();
}
async function logout() {
  await api('/api/logout', { method: 'POST', body: {} });
  S.me = null; S.csrf = ''; S.stats = null; S.notifs = []; S.unread = 0;
  authMode = 'login'; authNotice = '';
  renderAuth();
}

/* --------------------------------------------------------------------------
   مسیریاب
   -------------------------------------------------------------------------- */
async function route() {
  if (!S.me) { renderAuth(); return; }
  if (S.me.must_change) { renderForce(); return; }
  if (!$('#view')) renderShell();
  closeSidebar();
  const { parts, q } = parseHash();
  const p0 = parts[0] || 'dashboard';
  const token = ++S.navTok;
  let active = p0;
  try {
    if (p0 === 'dashboard') { active = 'dashboard'; await viewDashboard(token); }
    else if (p0 === 'requests') {
      if (parts[1] === 'new') { active = 'new'; await viewEditor(token, null); }
      else if (parts[1] && parts[2] === 'edit') { active = 'requests'; await viewEditor(token, parts[1]); }
      else if (parts[1]) { active = 'requests'; await viewDetail(token, parts[1]); }
      else { active = 'requests'; await viewList(token, 'requests', q); }
    }
    else if (p0 === 'search') { active = 'search'; await viewList(token, 'search', q); }
    else if (p0 === 'results') { active = 'results'; await viewList(token, 'results', q); }
    else if (p0 === 'notifications') { active = 'notifications'; await viewNotifications(token); }
    else if (p0 === 'invoices') { active = 'invoices'; await viewInvoices(token); }
    else if (p0 === 'admin' && parts[1] === 'users') { active = 'users'; await viewUsers(token); }
    else if (p0 === 'admin' && parts[1] === 'roles') { active = 'roles'; await viewRoles(token); }
    else if (p0 === 'admin' && parts[1] === 'units') { active = 'units'; await viewUnits(token); }
    else if (p0 === 'admin' && parts[1] === 'catalog') { active = 'catalog'; await viewCatalog(token); }
    else if (p0 === 'profile') { active = 'profile'; await viewProfile(token); }
    else { active = 'dashboard'; go('#/dashboard'); return; }
  } catch (e) {
    console.error(e);
    if (token === S.navTok) {
      $('#view').innerHTML = '<div class="card"><div class="empty"><div class="big">' + ic('alert') + '</div><p>خطایی در نمایش صفحه رخ داد.</p><button class="btn" id="routeRetry" type="button">تازه‌سازی</button></div></div>';
      const rb = $('#routeRetry'); if (rb) rb.onclick = () => location.reload();
    }
  }
  if (!S.me || token !== S.navTok) return;
  S.active = active;
  updateNav();
  if (S.jump) {
    const target = document.getElementById(S.jump);
    S.jump = '';
    if (target) target.scrollIntoView({ block: 'center', behavior: 'smooth' });
  } else {
    window.scrollTo({ top: 0, behavior: 'auto' });
  }
}

/* --------------------------------------------------------------------------
   داشبورد
   -------------------------------------------------------------------------- */
function statCard(opts) {
  return '<a class="stat ' + (opts.cls || '') + '" href="' + opts.href + '">' +
    '<div class="ring"></div>' +
    '<div class="lab">' + ic(opts.icon) + esc(opts.label) + '</div>' +
    '<div class="num">' + faNum(opts.num) + '</div>' +
    '<div class="hint">' + esc(opts.hint || '') + '</div></a>';
}
function awaitingHref() {
  const role = myBase();
  if (role === 'sup' || role === 'adm') return '#/requests?status=sup,supR';
  if (role === 'off') return '#/requests?status=off,offR';
  if (role === 'an') return '#/requests?status=an';
  return '#/requests?status=cust,draft';
}
function quickLinks() {
  const role = myBase();
  const resultLink = { href: '#/results', icon: 'archive', t: 'نتایج و بایگانی', s: 'جستجو و خروجی' };
  if (role === 'adm') {
    const out = [];
    if (can('users.manage')) out.push({ href: '#/admin/users', icon: 'users', t: 'مدیریت کاربران', s: 'ایجاد حساب و دسترسی افراد' });
    if (can('roles.manage')) out.push({ href: '#/admin/roles', icon: 'shield', t: 'نقش‌ها و دسترسی‌ها', s: 'تعریف نقش سفارشی' });
    if (can('units.manage')) out.push({ href: '#/admin/units', icon: 'home', t: 'واحدهای سازمانی', s: 'افزودن واحد مشتریان' });
    if (can('catalog.manage')) out.push({ href: '#/admin/catalog', icon: 'flask', t: 'تعریف آزمون‌ها', s: 'افزودن آزمون جدید' });
    out.push({ href: '#/requests?status=sup,supR', icon: 'clock', t: 'کارتابل تایید', s: 'درخواست‌های منتظر بررسی' });
    out.push(resultLink);
    return out;
  }
  if (role === 'sup') {
    const out = [
      { href: '#/requests?status=sup,supR', icon: 'clock', t: 'کارتابل تایید', s: 'درخواست‌های منتظر بررسی' },
      { href: '#/requests?status=off,offR', icon: 'activity', t: 'در جریان', s: 'در دست مسئول آزمون و کارشناس' },
      resultLink
    ];
    if (can('users.manage')) out.push({ href: '#/admin/users', icon: 'users', t: 'مدیریت کاربران', s: 'ایجاد و ویرایش حساب‌ها' });
    if (can('roles.manage')) out.push({ href: '#/admin/roles', icon: 'shield', t: 'نقش‌ها و دسترسی‌ها', s: 'تعریف نقش سفارشی' });
    if (can('units.manage')) out.push({ href: '#/admin/units', icon: 'home', t: 'واحدهای سازمانی', s: 'افزودن واحد مشتریان' });
    if (can('catalog.manage')) out.push({ href: '#/admin/catalog', icon: 'flask', t: 'تعریف آزمون‌ها', s: 'افزودن آزمون جدید' });
    return out;
  }
  if (role === 'off') {
    return [
      { href: '#/requests?status=off', icon: 'clock', t: 'ارجاع به کارشناس', s: 'درخواست‌های تازه' },
      { href: '#/requests?status=offR', icon: 'check', t: 'بررسی نتایج', s: 'نتایج ارسالی کارشناسان' },
      { href: '#/search', icon: 'search', t: 'جستجوی سراسری', s: 'در همه درخواست‌ها' },
      { href: '#/results', icon: 'archive', t: 'بایگانی نتایج', s: 'مشاهده و خروجی' }
    ];
  }
  if (role === 'an') {
    return [
      { href: '#/requests?status=an', icon: 'flask', t: 'کارهای من', s: 'آزمون‌های ارجاع‌شده' },
      { href: '#/search', icon: 'search', t: 'جستجو', s: 'در کارهای من' },
      { href: '#/results', icon: 'archive', t: 'نتایج ثبت‌شده', s: 'بایگانی نتایج' },
      { href: '#/profile', icon: 'user', t: 'حساب کاربری', s: 'تغییر نام و رمز' }
    ];
  }
  const out = [];
  if (can('request.create')) out.push({ href: '#/requests/new', icon: 'plus', t: 'ثبت درخواست جدید', s: 'ثبت نمونه برای آزمون' });
  if (canAny(['request.view_own', 'request.view_all', 'request.view_assigned'])) out.push({ href: '#/requests', icon: 'list', t: 'درخواست‌های من', s: 'پیگیری وضعیت' });
  if (canAny(['request.view_own', 'request.view_all', 'request.view_assigned'])) out.push({ href: '#/results', icon: 'flask', t: 'نتایج آزمون', s: 'مشاهده و چاپ گزارش' });
  if (can('invoices.view')) out.push({ href: '#/invoices', icon: 'wallet', t: 'صورت‌حساب‌ها', s: 'پیش‌فاکتور و پرداخت' });
  return out;
}
async function viewDashboard(token) {
  updateChrome('داشبورد', 'نمای کلی وضعیت درخواست‌ها و اقدامات شما');
  $('#view').innerHTML = '<div class="loading"><span class="spinner"></span> در حال به‌روزرسانی…</div>';
  const r = await Promise.all([api('/api/stats'), api('/api/notifications')]);
  if (!S.me || token !== S.navTok) return;
  if (r[0] && !r[0].error) S.stats = r[0];
  if (r[1] && !r[1].error) { S.notifs = r[1].items || []; S.unread = r[1].unread || 0; updateBell(); }
  const stats = S.stats || { by_status: {}, total: 0, done: 0, urgent: 0, awaiting: 0, recent: [] };
  const by = stats.by_status || {};
  const u = S.me;
  const role = myBase();
  const inProgress = (by.sup || 0) + (by.off || 0) + (by.an || 0) + (by.offR || 0) + (by.supR || 0) + (by.cust || 0);
  const cards = [
    '<a class="stat" href="#/requests"><div class="ring"></div><div class="lab">' + ic('list') + 'کل درخواست‌ها</div><div class="num">' + faNum(stats.total) + '</div><div class="hint">' + faNum(inProgress) + ' مورد در جریان</div></a>',
    '<a class="stat warn" href="' + awaitingHref() + '"><div class="ring"></div><div class="lab">' + ic('clock') + 'در انتظار اقدام شما</div><div class="num">' + faNum(stats.awaiting) + '</div><div class="hint">' + (role === 'an' ? 'آزمون ارجاع‌شده' : role === 'sup' ? 'بررسی و تایید' : role === 'off' ? 'ارجاع و بررسی نتیجه' : 'ثبت/تایید مشتری') + '</div></a>',
    '<a class="stat ok" href="#/results"><div class="ring"></div><div class="lab">' + ic('archive') + 'بایگانی‌شده</div><div class="num">' + faNum(stats.done) + '</div><div class="hint">نتایج تاییدشده نهایی</div></a>',
    '<a class="stat err" href="#/requests?priority=فوری"><div class="ring"></div><div class="lab">' + ic('alert') + 'درخواست فوری</div><div class="num">' + faNum(stats.urgent) + '</div><div class="hint">نیازمند توجه سریع‌تر</div></a>'
  ].join('');

  const recent = (stats.recent || []).map(x =>
    '<tr class="' + (x.prio === 'فوری' && x.st !== 'done' ? 'row-urgent' : '') + '">' +
    '<td><a class="id" href="#/requests/' + x.id + '">#' + faNum(x.id) + '</a></td>' +
    '<td class="who"><b>' + esc(x.customer || x.byName || '—') + '</b><span>' + esc(x.test || '') + '</span></td>' +
    '<td>' + esc(x.batch || '—') + '</td>' +
    '<td>' + statusPill(x.st) + '</td>' +
    '<td class="nowrap mini">' + fmtDate(x.updated_at) + '</td></tr>'
  ).join('') || '<tr><td colspan="5"><div class="empty"><p>هنوز درخواستی ثبت نشده است.</p></div></td></tr>';

  const notifs = (S.notifs || []).slice(0, 5).map(n =>
    '<a class="notif-mini" href="' + (n.request_id ? '#/requests/' + n.request_id : '#/notifications') + '">' +
    '<span class="dot ' + (n.read ? '' : 'un') + '"></span><span style="flex:1">' + esc(n.text) +
    '<span class="tm">' + fmtDate(n.at) + '</span></span></a>'
  ).join('') || '<div class="empty" style="padding:18px"><p class="tiny">اعلان جدیدی ندارید.</p></div>';

  const quick = quickLinks().map(q =>
    '<a class="quick-link" href="' + q.href + '"><span class="qic">' + ic(q.icon) + '</span>' +
    '<span><b>' + q.t + '</b><span>' + q.s + '</span></span></a>'
  ).join('');

  const helloHour = new Date().getHours();
  const greet = helloHour < 12 ? 'صبح بخیر' : helloHour < 18 ? 'وقت بخیر' : 'شب بخیر';
  $('#view').innerHTML =
    '<div class="welcome"><div class="deco"></div><div><h1>' + greet + '، ' + esc(u.name) + '</h1>' +
    '<p>' + esc(roleName(u.role)) + ' — وضعیت امروز سامانه در یک نگاه. ' +
    (stats.awaiting > 0 ? 'شما ' + faNum(stats.awaiting) + ' مورد در انتظار اقدام دارید.' : 'در حال حاضر موردی در انتظار اقدام شما نیست.') + '</p></div>' +
    (can('request.external') ? '<button class="btn" type="button" id="dashExt">' + ic('plus') + ' ثبت مشتری خارجی</button>' : '') +
    '</div>' +
    '<div class="stats">' + cards + '</div>' +
    '<div class="grid2 mt16">' +
    '<div class="card"><div class="card-head"><h2>آخرین درخواست‌ها</h2><span class="spacer"></span><a class="linkish" href="#/requests">مشاهده همه</a></div>' +
    '<div class="tw"><table class="tbl"><thead><tr><th>شماره</th><th>مشتری / آزمون</th><th>بچ</th><th>وضعیت</th><th>آخرین تغییر</th></tr></thead><tbody>' + recent + '</tbody></table></div></div>' +
    '<div class="stack">' +
    '<div class="card"><div class="card-head"><h2>اقدامات سریع</h2></div><div class="card-body"><div class="quick-grid">' + quick + '</div></div></div>' +
    '<div class="card"><div class="card-head"><h2>آخرین اعلان‌ها</h2><span class="spacer"></span><a class="linkish" href="#/notifications">همه</a></div>' +
    '<div class="card-body" id="dashNotifs">' + notifs + '</div></div>' +
    '</div></div>';
  const de = $('#dashExt');
  if (de) de.onclick = openExternalDialog;
}

/* --------------------------------------------------------------------------
   فهرست درخواست‌ها / جستجو / نتایج
   -------------------------------------------------------------------------- */
function optionList(items, selected, emptyLabel) {
  let html = emptyLabel !== undefined ? '<option value="">' + esc(emptyLabel) + '</option>' : '';
  items.forEach(it => {
    const v = typeof it === 'string' ? it : it.v;
    const t = typeof it === 'string' ? it : it.t;
    html += '<option value="' + esc(v) + '"' + (String(v) === String(selected) ? ' selected' : '') + '>' + esc(t) + '</option>';
  });
  return html;
}
function multiSelectHTML(id, items, selected, placeholder, opts) {
  opts = opts || {};
  const vals = (Array.isArray(selected) ? selected : String(selected || '').split(','))
    .map(x => String(x).trim()).filter(Boolean);
  const arr = items.map(it => typeof it === 'string' ? { v: it, t: it } : it);
  const chosen = arr.filter(o => vals.indexOf(String(o.v)) >= 0);
  const label = chosen.length ? chosen.map(o => o.t).join('، ') : (placeholder || 'انتخاب…');
  return '<div class="ms" id="' + esc(id) + '" data-ms data-placeholder="' + esc(placeholder || 'انتخاب…') + '">' +
    '<button type="button" class="ms-btn' + (chosen.length ? '' : ' placeholder') + '" data-ms-btn aria-haspopup="listbox">' +
    '<span class="ms-sum">' + esc(label) + '</span><span class="ms-caret">' + ic('chevron') + '</span></button>' +
    '<div class="ms-panel"><input type="search" class="ms-search" placeholder="جستجو در گزینه‌ها…" autocomplete="off"><div class="ms-list">' +
    (arr.length ? arr.map(o => '<label class="ms-opt"><input type="checkbox" value="' + esc(o.v) + '"' +
      (vals.indexOf(String(o.v)) >= 0 ? ' checked' : '') + '><span>' + esc(o.t) + '</span></label>').join('')
      : '<div class="mini muted">گزینه‌ای تعریف نشده است.</div>') +
    '</div><div class="ms-actions"><button type="button" class="linkish" data-ms-all>انتخاب همه</button>' +
    '<button type="button" class="linkish" data-ms-none>پاک کردن</button></div></div>' +
    (opts.name ? '<input type="hidden" name="' + esc(opts.name) + '" value="' + esc(vals.join(',')) + '">' : '') +
    '</div>';
}
function msValues(id) {
  const ms = typeof id === 'string' ? document.getElementById(id) : id;
  if (!ms) return [];
  return $$('.ms-list input[type=checkbox]:checked', ms).map(i => i.value);
}
function closeAllMs(except) {
  $$('[data-ms].open').forEach(m => { if (m !== except) m.classList.remove('open'); });
}
function bindMultiSelects(root) {
  $$('[data-ms]', root || document).forEach(ms => {
    if (ms.dataset.bound) return;
    ms.dataset.bound = '1';
    const btn = $('[data-ms-btn]', ms);
    const hidden = $('input[type=hidden]', ms);
    const search = $('.ms-search', ms);
    const refresh = () => {
      const boxes = $$('.ms-list input[type=checkbox]', ms);
      const on = boxes.filter(i => i.checked);
      if (hidden) hidden.value = on.map(i => i.value).join(',');
      const sum = $('.ms-sum', ms);
      if (sum) sum.textContent = on.length ? on.map(i => (i.parentElement.querySelector('span') || {}).textContent || i.value).join('، ') : ms.dataset.placeholder;
      if (btn) btn.classList.toggle('placeholder', !on.length);
    };
    if (btn) btn.onclick = e => {
      e.stopPropagation();
      closeAllMs(ms);
      ms.classList.toggle('open');
      if (ms.classList.contains('open') && search) search.focus();
    };
    if (search) search.oninput = () => {
      const q = search.value.trim();
      $$('.ms-opt', ms).forEach(o => { o.style.display = (!q || o.textContent.indexOf(q) >= 0) ? '' : 'none'; });
    };
    $$('.ms-list input[type=checkbox]', ms).forEach(cb => cb.onchange = refresh);
    const all = $('[data-ms-all]', ms);
    if (all) all.onclick = () => { $$('.ms-opt', ms).forEach(o => { if (o.style.display !== 'none') { const c = $('input', o); if (c) c.checked = true; } }); refresh(); };
    const none = $('[data-ms-none]', ms);
    if (none) none.onclick = () => { $$('.ms-list input[type=checkbox]', ms).forEach(c => c.checked = false); refresh(); };
    const panel = $('.ms-panel', ms);
    if (panel) panel.onclick = e => e.stopPropagation();
    refresh();
  });
}
document.addEventListener('click', () => closeAllMs());
function listUrl(base, params) {
  const p = Object.assign({}, params);
  Object.keys(p).forEach(k => { if (p[k] === '' || p[k] === undefined || p[k] === null) delete p[k]; });
  const s = new URLSearchParams(p).toString();
  return '#' + base + (s ? '?' + s : '');
}
async function viewList(token, mode, q) {
  const base = mode === 'search' ? '/search' : mode === 'results' ? '/results' : '/requests';
  const params = {};
  ['q', 'status', 'test', 'priority', 'from', 'to', 'analyst', 'per', 'customer', 'unit'].forEach(k => { if (q.get(k)) params[k] = q.get(k); });
  if (mode === 'results') params.has_result = '1';
  if (q.get('page')) params.page = q.get('page');
  const titles = mode === 'search' ? ['جستجوی سراسری', 'جستجو در شماره، مشتری، بچ، آزمون، توضیحات، نتایج و گفتگوها']
    : mode === 'results' ? ['نتایج و بایگانی', 'درخواست‌های دارای نتیجه ثبت‌شده']
      : [isCust() ? 'درخواست‌های من' : 'کارتابل و درخواست‌ها', isCust() ? 'پیگیری وضعیت درخواست‌های ثبت‌شده' : 'همه درخواست‌ها با امکان فیلتر و خروجی'];
  updateChrome(titles[0], titles[1]);
  $('#view').innerHTML = '<div class="loading"><span class="spinner"></span> در حال جستجو…</div>';

  const apiParams = Object.assign({}, params);
  const res = await api('/api/requests' + qs(apiParams));
  if (!S.me || token !== S.navTok) return;
  if (res.error) {
    $('#view').innerHTML = '<div class="card"><div class="empty"><div class="big">' + ic('alert') + '</div><p>' + esc(res.error) + '</p></div></div>';
    return;
  }
  const items = res.items || [];
  const total = res.total || 0;
  const page = res.page || 1;
  const pages = res.pages || 1;

  const filterStatus = params.status || '';
  const filterTest = params.test || '';
  const filterPrio = params.priority || '';
  const filterAnalyst = params.analyst || '';
  const filterCustomer = params.customer || '';
  const filterUnit = params.unit || '';
  const statusItems = Object.keys(STATUS).map(k => ({ v: k, t: STATUS[k].t }));
  const testItems = S.cat.map(c => c.n);
  const prioItems = PRIORITIES;
  const analystItems = S.analysts.map(a => ({ v: a.u, t: a.name }));
  const unitItems = (S.units || []).map(u => ({ v: u.key, t: u.name }));
  const exportParams = Object.assign({}, apiParams); delete exportParams.page;
  const exportQs = qs(exportParams);

  const staff = can('request.view_all');
  S.rawMap = {};
  const emptyRow = '<tr><td colspan="' + (mode === 'results' ? 11 : (staff ? 11 : 10)) + '"><div class="empty"><div class="big">' + ic('search') + '</div><p>موردی با این مشخصات پیدا نشد.</p></div></td></tr>';
  const costCell = r => staff ? '<td class="nowrap mini">' + (r.testCost ? money(r.testCost) : '<span class="muted">—</span>') + '</td>' : '';
  const rawBtn = (r, txt) => '<button type="button" class="linkish rawbtn" data-raw="' + r.id + '" title="مشاهده داده خام">' + txt + '</button>';

  function resultRows(r) {
    S.rawMap[r.id] = r;
    const res = r.res || {};
    const params = Array.isArray(res.params) ? res.params : [];
    const unit = testUnitOf(r);
    const unc = r.testUnc || '';
    const pe = r.projectEnd ? fmtDateOnly(r.projectEnd) : '—';
    const rdate = fmtDate(r.result_date || r.updated_at);
    const cls = ' class="' + (r.prio === 'فوری' && r.st !== 'done' ? 'row-urgent' : '') + (r.repeat ? ' row-repeat' : '') + '"';
    const head = '<td rowspan="' + (params.length || 1) + '"><a class="id" href="#/requests/' + r.id + '">#' + faNum(r.id) + '</a>' +
      (r.repeat ? '<div><span class="pill red plain tiny">تکرار</span></div>' : '') +
      (sysNoOf(r) ? '<div class="mini muted mono">' + esc(sysNoOf(r)) + '</div>' : '') + '</td>' +
      '<td class="who" rowspan="' + (params.length || 1) + '"><b>' + esc(r.customer || r.byName || '—') + '</b><span>' + esc(r.unit || ROLE_SHORT[r.by] || r.by || '') + '</span></td>' +
      '<td rowspan="' + (params.length || 1) + '" class="wrap">' + esc(r.batch_full || r.batch || '—') + '</td>' +
      '<td class="wrap" rowspan="' + (params.length || 1) + '">' + esc(r.test || '—') + '</td>';
    const tail = '<td rowspan="' + (params.length || 1) + '">' + pe + '</td>' +
      '<td rowspan="' + (params.length || 1) + '" class="nowrap mini">' + rdate + '</td>' +
      '<td rowspan="' + (params.length || 1) + '" class="actions"><a class="btn sm ghost" href="#/requests/' + r.id + '">' + ic('eye') + ' مشاهده</a></td>';
    if (!params.length) {
      return '<tr' + cls + '>' + head +
        '<td>نتیجه نهایی</td><td>' + rawBtn(r, '<span class="num">' + faNum(res.final) + '</span>') + '</td>' +
        '<td>' + esc(unit) + '</td><td class="mini">' + esc(unc || '—') + '</td>' + tail + '</tr>';
    }
    return params.map((p, i) => '<tr' + cls + '>' + (i === 0 ? head : '') +
      '<td>' + esc(p.n) + '</td><td>' + rawBtn(r, '<span class="num">' + faNum(p.v) + '</span>') + '</td>' +
      '<td>' + esc(unit) + '</td><td class="mini">' + esc(unc || '—') + '</td>' +
      (i === 0 ? tail : '') + '</tr>').join('');
  }

  const rows = items.map(r => {
    if (mode === 'results') return resultRows(r);
    return '<tr class="' + (r.prio === 'فوری' && r.st !== 'done' ? 'row-urgent' : '') + (r.repeat ? ' row-repeat' : '') + '">' +
      '<td><a class="id" href="#/requests/' + r.id + '">#' + faNum(r.id) + '</a>' + (r.repeat ? '<div><span class="pill red plain tiny">تکرار</span></div>' : '') + '</td>' +
      '<td class="nowrap mono">' + (sysNoOf(r) ? esc(sysNoOf(r)) : '<span class="muted">—</span>') + '</td>' +
      '<td class="who"><b>' + esc(r.customer || r.byName || '—') + '</b><span>' + esc(r.unit || ROLE_SHORT[r.by] || r.by || '') + '</span></td>' +
      '<td class="wrap">' + esc(r.batch_full || r.batch || '—') + '</td>' +
      '<td class="wrap">' + esc(r.test || '—') + '</td>' +
      '<td>' + statusPill(r.st) + (needsMe(r) ? ' <span class="pill teal plain tiny">اقدام شما</span>' : '') + '</td>' +
      '<td>' + prioCell(r) + '</td>' +
      '<td>' + (esc(r.analyst) || '<span class="muted">—</span>') + '</td>' +
      costCell(r) +
      '<td class="nowrap mini">' + fmtDate(r.updated_at) + '</td>' +
      '<td class="actions"><a class="btn sm ghost" href="#/requests/' + r.id + '">' + ic('eye') + ' مشاهده</a></td></tr>';
  }).join('') || emptyRow;

  const pager = pages > 1 ? (() => {
    let links = '';
    const mk = (n, label, cls) => '<a class="' + (cls || '') + '" href="' + listUrl(base, Object.assign({}, params, { page: n })) + '">' + label + '</a>';
    if (page > 1) links += mk(page - 1, 'قبلی');
    const start = Math.max(1, page - 2), end = Math.min(pages, page + 2);
    for (let i = start; i <= end; i++) links += mk(i, faNum(i), i === page ? 'on' : '');
    if (page < pages) links += mk(page + 1, 'بعدی');
    return '<div class="pager"><span class="mini muted">صفحه ' + faNum(page) + ' از ' + faNum(pages) + ' — ' + faNum(total) + ' مورد</span><div class="pages">' + links + '</div></div>';
  })() : '';

  $('#view').innerHTML =
    '<div class="page-title"><div><h1>' + titles[0] + '</h1><p>' + titles[1] + '</p></div>' +
    '<div class="btn-row">' +
    (mode === 'requests' && can('request.external') ? '<button class="btn ghost" type="button" id="extNew">' + ic('plus') + ' مشتری خارجی</button>' : '') +
    (can('export.data') ? '<a class="btn ghost" href="/api/export.xlsx' + exportQs + '" title="خروجی اکسل">' + ic('download') + ' خروجی اکسل</a>' +
    '<a class="btn ghost" href="/api/export' + exportQs + '" title="خروجی CSV">' + ic('download') + ' CSV</a>' : '') +
    '</div></div>' +
    '<form class="search-hero" id="filterForm">' +
    '<div class="search-line"><div class="quick-input"><span class="ic-wrap">' + ic('search') + '</span>' +
    '<input name="q" value="' + esc(params.q || '') + '" placeholder="بچ، آزمون، نام مشتری، واحد سازمانی، شماره درخواست، متن نتیجه یا گفتگو…" aria-label="عبارت جستجو"></div>' +
    '<button class="btn" type="submit">' + ic('search') + ' جستجو</button></div>' +
    '<div class="filters mt12">' +
    '<div class="field"><label>نام مشتری / شخص</label><input type="text" name="customer" value="' + esc(filterCustomer) + '" placeholder="بخشی از نام مشتری" autocomplete="off"></div>' +
    (isStaff() || can('request.view_all') ? '<div class="field"><label>واحد سازمانی مشتری</label>' + multiSelectHTML('fltUnit', unitItems, filterUnit, 'همه واحدها', { name: 'unit' }) + '</div>' : '') +
    '<div class="field"><label>وضعیت</label>' + multiSelectHTML('fltStatus', statusItems, filterStatus, 'همه وضعیت‌ها', { name: 'status' }) + '</div>' +
    '<div class="field"><label>آزمون</label>' + multiSelectHTML('fltTest', testItems, filterTest, 'همه آزمون‌ها', { name: 'test' }) + '</div>' +
    '<div class="field"><label>اولویت</label>' + multiSelectHTML('fltPrio', prioItems, filterPrio, 'همه اولویت‌ها', { name: 'priority' }) + '</div>' +
    (isStaff() || can('request.view_all') ? '<div class="field"><label>کارشناس</label>' + multiSelectHTML('fltAnalyst', analystItems, filterAnalyst, 'همه کارشناسان', { name: 'analyst' }) + '</div>' : '') +
    '<div class="field"><label>از تاریخ</label><div class="jdate"><input type="text" name="from" inputmode="numeric" autocomplete="off" data-jdate value="' + esc(isoToJText(params.from)) + '" placeholder="۱۴۰۵/۰۹/۱۷"><button type="button" class="jdate-btn" tabindex="-1" aria-label="انتخاب تاریخ از تقویم">' + ic('calendar') + '</button></div></div>' +
    '<div class="field"><label>تا تاریخ</label><div class="jdate"><input type="text" name="to" inputmode="numeric" autocomplete="off" data-jdate value="' + esc(isoToJText(params.to)) + '" placeholder="۱۴۰۵/۰۹/۱۷"><button type="button" class="jdate-btn" tabindex="-1" aria-label="انتخاب تاریخ از تقویم">' + ic('calendar') + '</button></div></div>' +
    '<div class="field"><label>تعداد</label><select name="per">' + optionList([{ v: '25', t: '۲۵' }, { v: '50', t: '۵۰' }, { v: '100', t: '۱۰۰' }], apiParams.per || '25') + '</select></div>' +
    '<div class="field actions"><button class="btn" type="submit">اعمال فیلتر</button><a class="btn ghost" href="#' + base + '">پاک‌کردن</a></div>' +
    '</div></form>' +
    '<div class="card"><div class="card-head"><h2>' + (mode === 'search' ? 'نتایج جستجو' : mode === 'results' ? 'نتایج ثبت‌شده' : 'فهرست درخواست‌ها') + '</h2>' +
    '<span class="cnt">' + faNum(total) + '</span><span class="spacer"></span>' +
    '<span class="sub">مرتب‌سازی: فوری‌ها ابتدا، سپس آخرین تغییر</span></div>' +
    '<div class="tw"><table class="tbl"><thead><tr>' +
    (mode === 'results'
      ? '<th>شماره</th><th>مشتری</th><th>بچ</th><th>آزمون</th><th>پارامتر</th><th>نتیجه</th><th>واحد</th><th>عدم قطعیت</th><th>تاریخ پایان پروژه</th><th>تاریخ نتیجه</th><th></th>'
      : '<th>شماره</th><th>شماره درخواست سامانه</th><th>مشتری</th><th>بچ</th><th>آزمون</th><th>وضعیت</th><th>اولویت</th><th>کارشناس</th>' +
        (staff ? '<th>هزینه آزمون</th>' : '') + '<th>آخرین تغییر</th><th></th>') +
    '</tr></thead><tbody>' + rows + '</tbody></table></div>' +
    pager + '</div>';

  bindMultiSelects($('#filterForm'));
  $('#filterForm').onsubmit = e => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const np = {};
    ['q', 'status', 'test', 'priority', 'analyst', 'per', 'customer', 'unit'].forEach(k => {
      const v = String(fd.get(k) || '').trim();
      if (v) np[k] = v;
    });
    let bad = '';
    [['from', 'تاریخ شروع'], ['to', 'تاریخ پایان']].forEach(pair => {
      const raw = enDigits(String(fd.get(pair[0]) || '')).trim();
      if (!raw) return;
      const j = jdParse(raw);
      if (!j) { bad = bad || pair[1]; return; }
      np[pair[0]] = jToISO(j[0], j[1], j[2]);
    });
    if (bad) { toast('قالب ' + bad + ' معتبر نیست؛ نمونه: ۱۴۰۵/۰۹/۱۷', 'err'); return; }
    go(listUrl(base, np));
  };
  const en = $('#extNew');
  if (en) en.onclick = openExternalDialog;
  if (mode === 'requests' && can('request.external') && q.get('ext') === '1') {
    history.replaceState(null, '', '#/requests');
    openExternalDialog();
  }
}

/* --------------------------------------------------------------------------
   فرم درخواست مشتری
   -------------------------------------------------------------------------- */
function inputField(id, label, value, type, extra, req) {
  return '<div class="field"><label for="' + id + '">' + esc(label) + (req ? ' <span class="req">*</span>' : '') + '</label>' +
    '<input id="' + id + '" type="' + (type || 'text') + '" value="' + esc(value === undefined || value === null ? '' : value) + '" ' + (extra || '') + '></div>';
}
function dateField(id, label, isoValue, extra) {
  return '<div class="field"><label for="' + id + '">' + esc(label) + '</label>' +
    '<div class="jdate"><input id="' + id + '" type="text" inputmode="numeric" autocomplete="off" data-jdate' +
    ' value="' + esc(isoToJText(isoValue)) + '" placeholder="۱۴۰۵/۰۹/۱۷" ' + (extra || '') + '>' +
    '<button type="button" class="jdate-btn" tabindex="-1" aria-label="انتخاب تاریخ از تقویم">' + ic('calendar') + '</button></div></div>';
}
function selectField(id, label, items, value, empty) {
  return '<div class="field"><label for="' + id + '">' + esc(label) + '</label><select id="' + id + '">' +
    optionList(items, value, empty) + '</select></div>';
}
function testInfoHTML(name) {
  const c = S.cat.find(x => x.n === name);
  if (!c) return 'برای دیدن استاندارد و واحد آزمون، یک آزمون انتخاب کنید.';
  return '<b>' + esc(c.n) + '</b>' + (c.abbr ? ' (' + esc(c.abbr) + ')' : '') +
    ' — استاندارد: ' + esc(c.std || '—') + ' · واحد: ' + esc(c.unit || '—') +
    (c.sci ? ' · نام علمی: ' + esc(c.sci) : '') +
    ' · شرایط: ' + esc(c.env || '—') + ' · پارامترها: ' + esc((c.params || []).join('، ') || 'تک‌عددی') +
    (c.unc ? ' · عدم قطعیت: ' + esc(c.unc) : '') +
    (c.range ? ' · محدوده پذیرش: ' + esc(c.range) : '') +
    ' · هزینه: ' + money(c.cost || 0) + (c.iso ? ' · <b>ISO 17025</b>' : '');
}
async function viewEditor(token, id) {
  const supEdit = !isCust() && can('request.edit');
  const custCreate = isCust() && can('request.create');
  if (!custCreate && !supEdit) {
    toast('برای نقش شما اجازه ثبت یا ویرایش درخواست تعریف نشده است.', 'err');
    go('#/requests'); return;
  }
  if (supEdit && !id) {
    toast('از این بخش درخواست جدید ثبت نمی‌شود؛ برای مشتری خارج از سامانه از «ثبت مشتری خارجی» استفاده کنید.', 'err');
    go('#/requests'); return;
  }
  updateChrome(id ? 'ویرایش درخواست' : 'ثبت درخواست جدید', id ? 'درخواست #' + faNum(id) : 'اطلاعات نمونه و آزمون درخواستی را وارد کنید');
  let r = {};
  if (id) {
    $('#view').innerHTML = '<div class="loading"><span class="spinner"></span> در حال بارگذاری…</div>';
    const d = await api('/api/requests/' + id);
    if (!S.me || token !== S.navTok) return;
    if (d.error) { toast(d.error, 'err'); go('#/requests'); return; }
    r = d.request || {};
    if (supEdit) {
      if (r.st !== 'sup') {
        toast('سرپرست فقط تا قبل از ارجاع به مسئول آزمون می‌تواند درخواست را ویرایش کند.', 'err');
        go('#/requests/' + id); return;
      }
    } else if (!r.st || (r.st !== 'draft' && r.st !== 'sup')) {
      toast('این درخواست در وضعیتی نیست که قابل ویرایش باشد.', 'err');
      go('#/requests/' + id); return;
    }
  }
  const c = await api('/api/catalog');
  if (!c.error && Array.isArray(c.items)) S.cat = c.items;

  // نقش ثبت‌کننده (برای ویرایش توسط سرپرست از روی کاربر/درخواست خارجی تشخیص داده می‌شود)
  let authorRole = baseOfRole(S.me.role);
  if (supEdit) {
    const us = (S.users || []).find(x => x.u === r.by);
    authorRole = us ? baseOfRole(us.role) : (r.by === 'ext' ? 'se' : 'qc');
  }
  const isQC = authorRole === 'qc';
  const isRD = authorRole === 'rd';
  const isSE = authorRole === 'se';
  const isExt = r.by === 'ext';
  const kind = r.kind || 'محصولات';
  const prod = kind === 'محصولات';
  const names = S.cat.map(c => c.n);
  if (r.test && names.indexOf(r.test) < 0) names.push(r.test);
  const salons = uniqList(['سالن ۱', 'سالن ۲', 'سالن ۳'], S.opts.salons, S.suggest.salon, r.salon ? [r.salon] : []);
  const grades = uniqList(S.opts.grades, S.suggest.grade, r.grade ? [r.grade] : []);
  const materials = uniqList(S.opts.materials, S.suggest.material, r.material ? [r.material] : []);
  const title = id ? 'ویرایش درخواست #' + faNum(id) : 'ثبت درخواست جدید';
  const backHref = id ? '#/requests/' + id : '#/requests';
  const multiTest = !id;
  const testField = multiTest
    ? '<div class="field span3"><label>آزمون‌های درخواستی <span class="req">*</span></label>' +
      multiSelectHTML('f_tests', names, r.test ? [r.test] : [], 'انتخاب یک یا چند آزمون…') +
      '<div class="test-info mt8" id="testInfo">' + testInfoHTML('') + '</div>' +
      '<div class="hint">هر تعداد آزمون را می‌توانید انتخاب کنید؛ هر انتخاب در کارتابل ارجاع‌شونده یک ردیف جداگانه خواهد داشت.</div></div>'
    : '<div class="field span2"><label for="f_test">نام آزمون <span class="req">*</span></label><select id="f_test">' +
      optionList(names, r.test, 'انتخاب آزمون…') + '</select><div class="test-info mt8" id="testInfo">' + testInfoHTML(r.test) + '</div></div>';
  // نام مشتری، واحد سازمانی و شماره درخواست سامانه برای مشتری خواندنی و خودکار هستند
  const sysPrefix = String(S.me.unit || baseOfRole(S.me.role) || 'REQ')
    .replace(/[^A-Za-z0-9]/g, '').toUpperCase().slice(0, 8) || 'REQ';
  const sysField = id
    ? (sysNoOf(r) || '—')
    : ('خودکار پس از ارسال — الگو: ' + sysPrefix + '-سال-0001');
  const autoFields = isCust()
    ? '<div class="field"><label>نام مشتری / شرکت</label><div class="readonly-box">' +
        esc(r.customer || S.me.name || '—') + '</div></div>' +
      '<div class="field"><label>واحد سازمانی</label><div class="readonly-box">' +
        esc(r.unit || S.me.unitName || roleName(S.me.role) || '—') + '</div></div>' +
      '<div class="field"><label>شماره درخواست سامانه</label><div class="readonly-box mono">' +
        esc(sysField) + '</div></div>'
    : '';

  $('#view').innerHTML =
    '<div class="page-title"><div><a class="backlink" href="' + backHref + '">' + ic('arrowRight') + ' بازگشت</a>' +
    '<h1>' + title + '</h1>' +
    '<p>فیلدهای ستاره‌دار الزامی هستند.' + (supEdit ? ' ویرایش سرپرست تا قبل از ارجاع به مسئول آزمون مجاز است.' : ' پس از ارسال، درخواست در کارتابل سرپرست قرار می‌گیرد.') + '</p></div></div>' +
    '<form class="card" id="reqForm"><div class="card-body">' +
    '<div class="section-title">' + ic('flask') + ' اطلاعات نمونه' + (id ? ' — ' + esc(ROLE_SHORT[authorRole] || '') : '') + '</div>' +
    (isQC ? '<div class="row mb12"><div class="kind-switch" id="kindSwitch">' +
      ['محصولات', 'مواد اولیه'].map(k => '<button type="button" data-kind="' + k + '" class="' + (kind === k ? 'on' : '') + '">' + k + '</button>').join('') +
      '</div><span class="hint">نوع نمونه (جدول و فیلدهای اختصاصی هر انتخاب). مجموعه فیلدهای این باکس در مراحل بعد به‌عنوان «بچ نامبر» خوانده می‌شود.</span><input type="hidden" id="f_kind" value="' + esc(kind) + '"></div>' : '') +
    '<div class="form-grid">' +
    autoFields +
    (isQC ? '<div id="qcProd" class="form-grid" style="grid-column:1/-1;display:' + (prod ? 'grid' : 'none') + '">' +
      selectField('f_salon', 'سالن تولید', salons, r.salon, 'انتخاب سالن…') +
      selectField('f_grade', 'گرید', grades, r.grade, 'انتخاب گرید…') +
      inputField('f_nb', 'تعداد بچ', r.nb, 'number', 'min="0"') + '</div>' : '') +
    (isQC ? '<div id="qcMat" class="form-grid" style="grid-column:1/-1;display:' + (prod ? 'none' : 'grid') + '">' +
      selectField('f_material', 'نام ماده اولیه', materials, r.material, 'انتخاب ماده اولیه…') + '</div>' : '') +
    ((supEdit && isExt) ? inputField('f_customer', 'نام مشتری / شرکت', r.customer, 'text', 'list="dl_customer"', true) : '') +
    (supEdit && isSE ? inputField('f_req_no', 'شماره درخواست داخلی واحد (اختیاری)', r.req_no, 'text', 'list="dl_reqno"') : '') +
    inputField('f_batch', 'بچ نامبر', r.batch, 'text', 'list="dl_batch"', true) +
    (isQC ? inputField('f_ns', 'تعداد نمونه', r.ns, 'number', 'min="1"') : '') +
    testField +
    ((isRD || isSE) ? inputField('f_form', 'فرمول / ترکیب', r.form, 'text', 'list="dl_form"') : '') +
    ((isQC || isRD) ? inputField('f_ctl', 'شاهد / نمونه کنترل', r.ctl, 'text', 'list="dl_ctl"') : '') +
    ((isQC || isRD) ? selectField('f_prio', 'اولویت', PRIORITIES, r.prio || 'عادی') : '') +
    ((isRD || (isSE && supEdit)) ? dateField('f_due', 'تاریخ تحویل نمونه', r.due) : '') +
    (isSE && !supEdit ? '<div class="field"><label>تاریخ تحویل نمونه</label><div class="readonly-box">توسط آزمایشگاه (مسئول آزمون) تکمیل می‌شود</div></div>' : '') +
    (isSE ? dateField('f_need', 'تاریخ مورد نیاز', r.need) : '') +
    selectField('f_fmt', 'فرمت گزارش‌دهی', ['رسمی', 'غیر رسمی'], r.fmt || 'رسمی') +
    '</div>' +
    '<div class="hr"></div><div class="section-title">' + ic('message') + ' شرایط و توضیحات</div>' +
    '<div class="form-grid"><div class="field span3"><label for="f_cond">شرایط انجام آزمون</label><textarea id="f_cond" rows="2">' + esc(r.cond || '') + '</textarea></div>' +
    '<div class="field span3"><label for="f_note">توضیحات</label><textarea id="f_note" rows="3" placeholder="هر نکته‌ای که کارشناس باید بداند…">' + esc(r.note || '') + '</textarea></div>' +
    (supEdit ? '<div class="field span3"><label for="f_snote">یادداشت سرپرست</label><textarea id="f_snote" rows="2">' + esc(r.snote || '') + '</textarea></div>' : '') +
    '</div>' +
    (!id && !supEdit ? '<div class="hr"></div><div class="section-title">' + ic('plus') + ' آزمون‌های با شرایط متفاوت</div>' +
      '<div id="extraRows"></div>' +
      '<button class="btn ghost sm" type="button" id="addExtra">' + ic('plus') + ' افزودن آزمون / شرط دیگر</button>' +
      '<div class="hint mt8">طبق سناریو، اگر برای بیش از یک آزمون توضیح یا شرایط متفاوتی لازم است، به تعداد شرایط، درخواست مجزا ثبت می‌شود.</div>' : '') +
    datalistHTML('dl_batch', suggestValues('batch')) +
    datalistHTML('dl_customer', suggestValues('customer')) +
    datalistHTML('dl_reqno', suggestValues('req_no')) +
    datalistHTML('dl_form', suggestValues('form')) +
    datalistHTML('dl_ctl', suggestValues('ctl')) +
    '</div><div class="card-foot"><div class="form-actions" style="border:0;padding:0;margin:0">' +
    '<a class="btn ghost" href="' + backHref + '">انصراف</a>' +
    (supEdit
      ? '<button class="btn ghost" type="button" data-target="sup">' + ic('check') + ' ذخیره تغییرات</button>' +
        '<button class="btn" type="button" data-target="off">' + ic('send') + ' ذخیره و ارجاع به مسئول آزمون</button>'
      : '<button class="btn ghost" type="button" data-target="draft">' + ic('file') + ' ذخیره پیش‌نویس</button>' +
        '<button class="btn" type="button" data-target="sup">' + ic('send') + ' ارسال به سرپرست</button>') +
    '</div></div></form>';

  const kindSwitch = $('#kindSwitch');
  if (kindSwitch) {
    $$('#kindSwitch [data-kind]').forEach(b => {
      b.onclick = () => {
        $$('#kindSwitch [data-kind]').forEach(x => x.classList.remove('on'));
        b.classList.add('on');
        $('#f_kind').value = b.dataset.kind;
        const p = $('#qcProd'), m = $('#qcMat');
        if (p) p.style.display = b.dataset.kind === 'محصولات' ? 'grid' : 'none';
        if (m) m.style.display = b.dataset.kind === 'مواد اولیه' ? 'grid' : 'none';
      };
    });
  }
  if ($('#f_test')) $('#f_test').onchange = () => { $('#testInfo').innerHTML = testInfoHTML(val('#f_test')); };
  bindMultiSelects($('#reqForm'));
  if ($('#f_tests')) {
    const refreshTestsInfo = () => {
      const vals = msValues('f_tests');
      $('#testInfo').innerHTML = vals.length ? vals.map(testInfoHTML).join('<div class="hr"></div>') : testInfoHTML('');
    };
    $$('#f_tests .ms-list input[type=checkbox]').forEach(cb => cb.addEventListener('change', refreshTestsInfo));
  }

  const extraHTML = () =>
    '<div class="extra-row form-grid" style="grid-column:1/-1;border-top:1px dashed var(--line);padding-top:10px;margin-top:10px">' +
    '<div class="field"><label>نام آزمون</label><select class="x-test">' + optionList(names, '', 'انتخاب آزمون…') + '</select></div>' +
    '<div class="field"><label>تعداد نمونه</label><input class="x-ns" type="number" min="1"></div>' +
    '<div class="field"><label>شاهد / کنترل</label><input class="x-ctl"></div>' +
    '<div class="field"><label>شرایط انجام آزمون</label><textarea class="x-cond" rows="1"></textarea></div>' +
    '<div class="field"><label>توضیحات</label><textarea class="x-note" rows="1"></textarea></div>' +
    '<div class="field"><label>&nbsp;</label><button class="btn danger sm x-del" type="button">' + ic('trash') + ' حذف</button></div></div>';
  const addExtra = $('#addExtra');
  if (addExtra) {
    addExtra.onclick = () => {
      $('#extraRows').insertAdjacentHTML('beforeend', extraHTML());
    };
    $('#extraRows').addEventListener('click', e => {
      const d = e.target.closest('.x-del');
      if (d) d.closest('.extra-row').remove();
    });
  }
  const readExtras = () => $$('#extraRows .extra-row').map(row => ({
    test: row.querySelector('.x-test').value,
    ns: row.querySelector('.x-ns').value,
    ctl: row.querySelector('.x-ctl').value.trim(),
    cond: row.querySelector('.x-cond').value.trim(),
    note: row.querySelector('.x-note').value.trim()
  })).filter(x => x.test);

  $$('[data-target]').forEach(btn => {
    btn.onclick = async () => {
      const dueIso = jdISO('#f_due');
      if (dueIso === null) { toast('تاریخ تحویل نمونه معتبر نیست؛ نمونه: ۱۴۰۵/۰۹/۱۷', 'err'); $('#f_due').focus(); return; }
      const needIso = jdISO('#f_need');
      if (needIso === null) { toast('تاریخ مورد نیاز معتبر نیست؛ نمونه: ۱۴۰۵/۰۹/۱۷', 'err'); $('#f_need').focus(); return; }
      const data = {
        kind: $('#f_kind') ? (val('#f_kind') || 'محصولات') : (r.kind || 'محصولات'),
        salon: val('#f_salon'), grade: val('#f_grade'), material: val('#f_material'),
        batch: val('#f_batch'), nb: val('#f_nb'), ns: val('#f_ns'), test: val('#f_test'),
        form: val('#f_form'), ctl: val('#f_ctl'), prio: val('#f_prio') || 'عادی',
        due: dueIso || '', need: needIso || '', fmt: val('#f_fmt') || 'رسمی',
        cond: val('#f_cond'), note: val('#f_note'), customer: val('#f_customer'),
        req_no: val('#f_req_no'), snote: val('#f_snote')
      };
      // فیلدهایی که در این نقش/مرحله قابل ویرایش نیستند، اصلاً ارسال نشوند تا مقدار قبلی پاک نشود
      if (!$('#f_due')) delete data.due;
      if (!$('#f_need')) delete data.need;
      if (!$('#f_nb')) delete data.nb;
      if (!$('#f_prio')) delete data.prio;
      if (!$('#f_ctl')) delete data.ctl;
      if (!$('#f_form')) delete data.form;
      if (!$('#f_customer')) delete data.customer;
      if (!$('#f_req_no')) delete data.req_no;
      if (!$('#f_snote')) delete data.snote;
      if ($('#f_kind') && data.kind === 'مواد اولیه') { delete data.salon; delete data.grade; delete data.nb; }
      if ($('#f_kind') && data.kind === 'محصولات') delete data.material;
      const testVals = $('#f_tests') ? msValues('f_tests') : [val('#f_test')].filter(Boolean);
      data.test = testVals[0] || '';
      data.tests = testVals;
      if (!data.batch) { toast('بچ نامبر را وارد کنید.', 'err'); $('#f_batch').focus(); return; }
      if (!testVals.length) { toast('حداقل یک آزمون انتخاب کنید.', 'err'); if ($('#f_tests')) $('#f_tests').querySelector('[data-ms-btn]').focus(); else $('#f_test').focus(); return; }
      const target = btn.dataset.target;
      $$('[data-target]').forEach(b => b.disabled = true);
      try {
        let res;
        if (id) {
          const noteTxt = supEdit
            ? (target === 'off' ? 'ارجاع توسط سرپرست' : 'ویرایش توسط سرپرست')
            : (target === 'sup' ? 'ارسال/به‌روزرسانی توسط مشتری' : 'ذخیره پیش‌نویس');
          res = await api('/api/requests/' + id, { method: 'PUT', body: { to: target, fields: data, note: noteTxt } });
        } else {
          res = await api('/api/requests', { method: 'POST', body: Object.assign({}, data, { st: target }) });
          const extras = target === 'sup' ? readExtras() : [];
          if (!res.error && extras.length) {
            let made = (res.ids || [res.id]).length;
            for (const ex of extras) {
              const body2 = Object.assign({}, data, {
                st: 'sup', test: ex.test, ns: ex.ns || data.ns, ctl: ex.ctl, cond: ex.cond, note: ex.note
              });
              delete body2.tests;
              const rr = await api('/api/requests', { method: 'POST', body: body2 });
              if (!rr.error) made++;
            }
            if (made > 1) toast(faNum(made) + ' درخواست مجزا (به تعداد آزمون‌ها/شرایط) ثبت شد.', 'ok');
          }
        }
        if (res.error) { toast(res.error, 'err'); return; }
        if (!(target === 'sup' && !id && readExtras().length)) {
          toast(target === 'sup' ? (supEdit ? 'تغییرات ذخیره و به مسئول آزمون ارجاع شد.' : 'درخواست ثبت و برای سرپرست ارسال شد.') : (target === 'off' ? 'تغییرات ذخیره و ارجاع شد.' : 'پیش‌نویس ذخیره شد.'), 'ok');
        }
        await loadCommon();
        go('#/requests/' + ((res.ids && res.ids[0]) || res.id || id));
      } finally {
        $$('[data-target]').forEach(b => b.disabled = false);
      }
    };
  });
}

/* --------------------------------------------------------------------------
   ثبت درخواست مشتری خارجی (سرپرست)
   -------------------------------------------------------------------------- */
function openExternalDialog() {
  const names = S.cat.map(c => c.n);
  openDialog('ثبت درخواست مشتری خارجی',
    '<form id="extForm" class="form-grid two">' +
    '<div class="field span2"><label for="x_customer">نام مشتری / شرکت <span class="req">*</span></label><input id="x_customer" list="dlx_customer"></div>' +
    '<div class="field"><label for="x_req_no">شماره درخواست مشتری</label><input id="x_req_no" list="dlx_reqno"></div>' +
    '<div class="field"><label for="x_batch">بچ نامبر <span class="req">*</span></label><input id="x_batch" list="dlx_batch"></div>' +
    '<div class="field"><label for="x_test">آزمون <span class="req">*</span></label><select id="x_test">' + optionList(names, '', 'انتخاب…') + '</select></div>' +
    '<div class="field"><label for="x_need">تاریخ مورد نیاز</label><div class="jdate"><input id="x_need" type="text" inputmode="numeric" autocomplete="off" data-jdate placeholder="۱۴۰۵/۰۹/۱۷"><button type="button" class="jdate-btn" tabindex="-1" aria-label="انتخاب تاریخ از تقویم">' + ic('calendar') + '</button></div></div>' +
    '<div class="field"><label for="x_due">تاریخ تحویل نمونه</label><div class="jdate"><input id="x_due" type="text" inputmode="numeric" autocomplete="off" data-jdate placeholder="۱۴۰۵/۰۹/۱۷"><button type="button" class="jdate-btn" tabindex="-1" aria-label="انتخاب تاریخ از تقویم">' + ic('calendar') + '</button></div></div>' +
    '<div class="field"><label for="x_amount">مبلغ پیش‌فاکتور (ریال)</label><input id="x_amount" type="number" min="0" step="1000" placeholder="۰"></div>' +
    '<div class="field span2"><label for="x_note">توضیحات</label><textarea id="x_note" rows="2"></textarea></div>' +
    datalistHTML('dlx_customer', suggestValues('customer')) +
    datalistHTML('dlx_reqno', suggestValues('req_no')) +
    datalistHTML('dlx_batch', suggestValues('batch')) +
    '<div class="span2 note">با ثبت این فرم، درخواست مستقیماً به کارتابل مسئول آزمون می‌رود و در صورت وارد کردن مبلغ، پیش‌فاکتور صادر و بایگانی می‌شود.</div>' +
    '<div class="span2 btn-row" style="justify-content:flex-end"><button class="btn ghost" type="button" data-x>انصراف</button><button class="btn" type="submit">' + ic('check') + ' ثبت درخواست</button></div>' +
    '</form>',
    d => {
      d.querySelector('[data-x]').onclick = () => d.close();
      d.querySelector('#extForm').onsubmit = async e => {
        e.preventDefault();
        const needIso = jdISO('#x_need');
        if (needIso === null) { toast('تاریخ مورد نیاز معتبر نیست؛ نمونه: ۱۴۰۵/۰۹/۱۷', 'err'); return; }
        const dueIso = jdISO('#x_due');
        if (dueIso === null) { toast('تاریخ تحویل نمونه معتبر نیست؛ نمونه: ۱۴۰۵/۰۹/۱۷', 'err'); return; }
        const body = {
          ext: val('#x_customer'), batch: val('#x_batch'), test: val('#x_test'),
          need: needIso || '', due: dueIso || '', req_no: val('#x_req_no'),
          amount: val('#x_amount'), note: val('#x_note')
        };
        if (!body.ext || !body.batch || !body.test) { toast('نام مشتری، بچ و آزمون الزامی است.', 'err'); return; }
        const b = e.target.querySelector('button[type=submit]'); b.disabled = true;
        const r = await api('/api/requests', { method: 'POST', body: body });
        b.disabled = false;
        if (r.error) { toast(r.error, 'err'); return; }
        d.close();
        toast('درخواست مشتری خارجی ثبت شد.', 'ok');
        await loadCommon();
        go('#/requests/' + r.id);
      };
    });
}

/* --------------------------------------------------------------------------
   جزئیات درخواست
   -------------------------------------------------------------------------- */
function metaItem(k, v, muted) {
  return '<div class="meta-item"><div class="k">' + esc(k) + '</div><div class="v ' + (muted ? 'mu' : '') + '">' + (v || '—') + '</div></div>';
}
function stepBar(st) {
  const idx = statusInfo(st).step;
  return '<div class="steps">' + STEPS.map((t, i) =>
    '<span class="step ' + (i < idx ? 'done' : '') + ' ' + (i === idx ? 'on' : '') + '">' + faNum(i + 1) + '. ' + t + '</span>'
  ).join('') + '</div>';
}
function resultBox(r) {
  const res = r.res;
  if (!res) return '';
  S.rawMap[r.id] = r;
  const params = Array.isArray(res.params) ? res.params : [];
  const unit = testUnitOf(r);
  const unc = r.testUnc || '';
  const body = params.length
    ? '<div class="tw"><table class="tbl"><thead><tr><th>پارامتر</th><th>مقدار</th><th>واحد</th><th>عدم قطعیت</th></tr></thead><tbody>' +
      params.map(p => '<tr><td>' + esc(p.n) + '</td><td class="v">' + faNum(p.v) + '</td><td>' + esc(unit) + '</td><td class="mini">' + esc(unc || '—') + '</td></tr>').join('') +
      '</tbody></table></div>'
    : '';
  const hist = Array.isArray(r.resHistory) && r.resHistory.length
    ? '<details class="history"><summary>سابقه ' + faNum(r.resHistory.length) + ' نتیجه قبلی</summary>' +
      r.resHistory.map(h => '<div class="note mt8"><b>' + faNum(h.final) + ' ' + esc(unit) + '</b> — ' + fmtDate(h.date) +
        (h.reason ? ' · ' + esc(h.reason) : '') + '</div>').join('') + '</details>'
    : '';
  return '<div class="card result-box"><div class="result-head"><div><b>نتیجه ثبت‌شده آزمون</b>' +
    '<div class="tiny">' + (res.by ? 'کارشناس: ' + esc(res.by) + ' · ' : '') + fmtDate(res.date) +
    (res.edited_at ? ' · ویرایش: ' + fmtDate(res.edited_at) : '') + '</div></div>' +
    '<button type="button" class="result-final rawbtn" data-raw="' + r.id + '" title="مشاهده صفحه آزمون و داده خام">' +
    faNum(res.final) + ' <small>' + esc(unit) + '</small></button></div>' +
    '<div class="result-body">' + body +
    (unc ? '<div class="tiny muted mt8">عدم قطعیت اندازه‌گیری: ' + esc(unc) + (r.testRange ? ' · محدوده پذیرش: ' + esc(r.testRange) : '') + '</div>' : '') +
    (res.env ? '<div class="tiny muted mt8">شرایط محیطی ثبت‌شده: ' + esc(res.env) + '</div>' : '') +
    (res.anote ? '<div class="note mt8"><b>توضیحات کارشناس:</b> ' + esc(res.anote) + '</div>' : '') +
    hist + '</div></div>';
}
function resultEditorHTML(r, pfx) {
  const params = testParamsOf(r);
  const res = r.res || {};
  const unit = testUnitOf(r);
  const old = Array.isArray(res.params) ? res.params : [];
  let inputs;
  if (params.length) {
    inputs = '<div class="form-grid" id="' + pfx + 'Params">' + params.map(p => {
      const prev = old.find(x => x.n === p);
      return '<div class="field"><label>' + esc(p) + ' <span class="tiny muted">(' + esc(unit) + ')</span></label>' +
        '<input data-rp="' + esc(p) + '" type="number" step="any" inputmode="decimal" value="' + (prev && isFinite(prev.v) ? prev.v : '') + '"></div>';
    }).join('') +
      '<div class="field"><label>نتیجه نهایی محاسبه‌شده</label><div class="result-final" id="' + pfx + 'Live">' +
      (res.final !== undefined && res.final !== null ? faNum(res.final) : '—') + '</div></div></div>' +
      '<div class="hint">نتیجه نهایی بر اساس فرمول تعریف‌شده آزمون (' + esc(r.testFormula || 'میانگین') + ') محاسبه می‌شود.</div>';
  } else {
    inputs = '<div class="form-grid"><div class="field"><label>نتیجه نهایی <span class="tiny muted">(' + esc(unit) + ')</span></label>' +
      '<input id="' + pfx + 'Final" type="number" step="any" inputmode="decimal" value="' +
      (res.final !== undefined && res.final !== null ? res.final : '') + '"></div></div>';
  }
  return inputs +
    '<div class="field mt12"><label for="' + pfx + 'Env">شرایط محیطی ثبت‌شده</label>' +
    '<input id="' + pfx + 'Env" value="' + esc(res.env || r.testEnv || '') + '"></div>' +
    '<div class="field"><label for="' + pfx + 'Anote">توضیحات کارشناس</label>' +
    '<textarea id="' + pfx + 'Anote" rows="2">' + esc(res.anote || '') + '</textarea></div>';
}
function readResultFrom(prefix, r) {
  const env = val('#' + prefix + 'Env'), anote = val('#' + prefix + 'Anote');
  const wrap = document.getElementById(prefix + 'Params');
  if (wrap) {
    const ps = [];
    let bad = false;
    $$('input[data-rp]', wrap).forEach(i => {
      const v = parseFloat(i.value);
      if (!isFinite(v)) { bad = true; return; }
      ps.push({ n: i.dataset.rp, v: v });
    });
    if (bad || !ps.length) return { error: 'همه پارامترها را به‌صورت عدد وارد کنید.' };
    const fin = calcFinalJS(r.testFormula, ps);
    if (fin === null || !isFinite(fin)) return { error: 'نتیجه قابل محاسبه نیست؛ فرمول یا مقادیر را بررسی کنید.' };
    return { res: { final: fin, params: ps, env: env, anote: anote } };
  }
  const fin = parseFloat(val('#' + prefix + 'Final'));
  if (!isFinite(fin)) return { error: 'نتیجه را وارد کنید.' };
  return { res: { final: fin, params: [], env: env, anote: anote } };
}
function bindResultEditor(prefix, r) {
  const wrap = document.getElementById(prefix + 'Params');
  if (!wrap) return;
  const out = document.getElementById(prefix + 'Live');
  const upd = () => {
    const ps = [];
    let bad = false;
    $$('input[data-rp]', wrap).forEach(i => {
      const v = parseFloat(i.value);
      if (!isFinite(v)) bad = true; else ps.push({ n: i.dataset.rp, v: v });
    });
    if (bad || !ps.length) { if (out) out.textContent = '—'; return; }
    const f = calcFinalJS(r.testFormula, ps);
    if (out) out.textContent = f === null ? '—' : faNum(f);
  };
  $$('input[data-rp]', wrap).forEach(i => i.addEventListener('input', upd));
  upd();
}

function actionPanelHTML(r) {
  const st = r.st;
  if (st === 'done') {
    return '<div class="helpbox">' + ic('check') + ' این درخواست نهایی شده و در بایگانی قرار دارد.</div>';
  }
  if (isCust() && r.by === S.me.u) {
    if (st === 'draft') {
      return '<div class="action-box"><h3>' + ic('edit') + ' پیش‌نویس ارسال‌نشده</h3>' +
        '<p class="small">این درخواست هنوز برای سرپرست ارسال نشده است. می‌توانید اطلاعات را ویرایش کرده و سپس ارسال کنید.</p>' +
        '<div class="btn-row">' + (can('request.edit') ? '<a class="btn ghost" href="#/requests/' + r.id + '/edit">' + ic('edit') + ' ویرایش</a>' : '') +
        (can('request.edit') ? '<button class="btn" type="button" data-act="send">' + ic('send') + ' ارسال به سرپرست</button>' : '') + '</div></div>';
    }
    if (st === 'sup') {
      return '<div class="action-box"><h3>' + ic('clock') + ' در انتظار بررسی سرپرست</h3>' +
        '<p class="small">درخواست شما ثبت شده است. تا زمان بررسی می‌توانید اطلاعات را اصلاح کنید.</p>' +
        (can('request.edit') ? '<div class="btn-row"><a class="btn ghost" href="#/requests/' + r.id + '/edit">' + ic('edit') + ' ویرایش اطلاعات</a></div>' : '') + '</div>';
    }
    if (st === 'cust') {
      return '<div class="action-box"><h3>' + ic('check') + ' نتیجه آماده تایید شماست</h3>' +
        '<p class="small">نتیجه آزمون را بررسی کنید. در صورت تایید، درخواست بایگانی نهایی می‌شود؛ در صورت رد، به‌عنوان درخواست تکرار با اولویت فوری به سرپرست برمی‌گردد.</p>' +
        '<div class="field"><label for="actNote">توضیح شما (اختیاری)</label><textarea id="actNote" rows="2" placeholder="مثلاً علت رد نتیجه…"></textarea></div>' +
        '<div class="btn-row">' + (can('request.approve') ? '<button class="btn" type="button" data-act="approve">' + ic('check') + ' تایید و بایگانی</button>' : '') +
        (can('request.reject') ? '<button class="btn danger" type="button" data-act="reject">' + ic('x') + ' رد نتیجه و درخواست تکرار</button>' : '') + '</div></div>';
    }
    return '<div class="helpbox">در این مرحله اقدامی از شما لازم نیست. وضعیت فعلی: ' + statusPill(st) + '</div>';
  }
  if (st === 'sup' && can('workflow.refer')) {
    const prioField = r.by === 'se'
      ? '<div class="field"><label>اولویت (از تاریخ تحویل نمونه)</label><div class="result-final mini">' + ic('calendar') + ' ' + fmtDateOnly(r.due) + '</div></div>'
      : '<div class="field"><label for="actPrio">اولویت</label><select id="actPrio">' + optionList(PRIORITIES, r.prio || 'عادی') + '</select></div>';
    return '<div class="action-box"><h3>' + ic('check') + ' بررسی درخواست جدید</h3>' +
      (r.by === 'se' ? '<div class="note mb12">این درخواست از واحد مهندسی فروش است؛ اولویت از ستون «تاریخ تحویل نمونه» خوانده می‌شود.</div>' : '') +
      '<div class="form-grid two">' + prioField +
      '<div class="field"><label for="actNote">یادداشت / توضیح برای مسئول آزمون</label><input id="actNote" value="' + esc(r.snote || '') + '"></div></div>' +
      '<div class="btn-row mt12"><button class="btn ghost" type="button" data-act="refer">' + ic('send') + ' ارجاع به مسئول آزمون</button>' +
      (can('request.edit') ? '<a class="btn ghost" href="#/requests/' + r.id + '/edit">' + ic('edit') + ' ویرایش کامل</a>' : '') +
      '<button class="btn ghost" type="button" data-act="return">' + ic('arrowLeft') + ' عودت به مشتری</button></div></div>';
  }
  if (st === 'supR' && can('result.review')) {
    return '<div class="action-box"><h3>' + ic('shield') + ' تایید نهایی نتیجه</h3>' +
      '<p class="small">نتیجه توسط کارشناس ثبت و مسئول آزمون بررسی کرده است. می‌توانید مقادیر را ویرایش، سپس تایید یا عودت کنید.</p>' +
      (r.testCost ? '<div class="note mb12"><b>هزینه انجام آزمون:</b> ' + money(r.testCost) + '</div>' : '') +
      resultEditorHTML(r, 'spr') +
      '<div class="field mt12"><label for="actNote">توضیح (اختیاری)</label><textarea id="actNote" rows="2"></textarea></div>' +
      '<div class="btn-row"><button class="btn" type="button" data-act="supApprove">' + ic('check') + ' تایید و ارسال به مشتری</button>' +
      '<button class="btn ghost" type="button" data-act="supReturn">' + ic('arrowLeft') + ' عودت به مسئول آزمون</button></div></div>';
  }
  if (st === 'off' && can('workflow.assign')) {
    const opts = S.analysts.length ? optionList(S.analysts.map(a => ({ v: a.name, t: a.name })), '') : '<option value="">کارشناسی فعال نیست</option>';
    return '<div class="action-box"><h3>' + ic('users') + ' ارجاع درخواست به کارشناس</h3>' +
      (r.by === 'se' ? '<div class="note mb12">اولویت این درخواست از تاریخ تحویل نمونه: <b>' + fmtDateOnly(r.due) + '</b></div>' : '') +
      '<div class="form-grid two">' +
      '<div class="field"><label for="actDelivery">تایید تحویل نمونه</label><select id="actDelivery">' +
      optionList(['تایید', 'رد', 'عدم تحویل نمونه'], 'تایید') + '</select></div>' +
      '<div class="field"><label for="actAnalyst">کارشناس آزمایشگاه</label><select id="actAnalyst">' + opts + '</select></div>' +
      '<div class="field span2"><label for="actNote">توضیح برای کارشناس / سرپرست</label><textarea id="actNote" rows="2">' + esc(r.onote || '') + '</textarea></div></div>' +
      '<div class="btn-row mt12"><button class="btn" type="button" data-act="assign" ' + (S.analysts.length ? '' : 'disabled') + '>' + ic('send') + ' ثبت و ارجاع</button>' +
      '<span class="hint">اگر تحویل نمونه تایید نشود، درخواست جهت تعیین تکلیف به سرپرست عودت داده می‌شود.</span></div></div>';
  }
  if (st === 'offR' && can('result.review')) {
    const opts = S.analysts.length ? optionList(S.analysts.map(a => ({ v: a.name, t: a.name })), r.analyst || '') : '<option value="">—</option>';
    return '<div class="action-box"><h3>' + ic('check') + ' بررسی نتیجه کارشناس</h3>' +
      '<p class="small">می‌توانید مقادیر نتیجه را ویرایش کنید و سپس تایید یا برای اصلاح به کارشناس عودت دهید.</p>' +
      resultEditorHTML(r, 'ofr') +
      '<div class="form-grid two mt12"><div class="field"><label for="actAnalyst">در صورت رد: ارجاع به کارشناس</label><select id="actAnalyst">' + opts + '</select></div>' +
      '<div class="field"><label for="actNote">توضیح</label><textarea id="actNote" rows="1"></textarea></div></div>' +
      '<div class="btn-row mt12"><button class="btn" type="button" data-act="offApprove">' + ic('check') + ' تایید و ارسال به سرپرست</button>' +
      '<button class="btn danger" type="button" data-act="offReject">' + ic('refresh') + ' رد و ارجاع مجدد</button></div></div>';
  }
  if (st === 'an' && can('result.enter')) {
    return '<div class="action-box"><h3>' + ic('flask') + ' ثبت نتیجه آزمون</h3>' +
      '<p class="small">' + esc(r.test || '') + (r.testStd ? ' · استاندارد ' + esc(r.testStd) : '') + (r.analyst ? ' · ارجاع به ' + esc(r.analyst) : '') + '</p>' +
      (r.onote ? '<div class="note mb12">توضیح مسئول آزمون: ' + esc(r.onote) + '</div>' : '') +
      resultEditorHTML(r, 'an') +
      '<div class="btn-row mt12"><button class="btn" type="button" data-act="result">' + ic('check') + ' ثبت و ارسال نتیجه</button>' +
      '<span class="hint">فایل‌های نتیجه را می‌توانید از بخش پیوست‌ها بارگذاری کنید.</span></div></div>';
  }
  return '<div class="helpbox">در این مرحله اقدامی برای نقش شما تعریف نشده است. وضعیت: ' + statusPill(st) + '</div>';
}

async function viewDetail(token, sid) {
  updateChrome('جزئیات درخواست', 'در حال بارگذاری…');
  $('#view').innerHTML = '<div class="loading"><span class="spinner"></span> در حال بارگذاری درخواست…</div>';
  const d = await api('/api/requests/' + sid);
  if (!S.me || token !== S.navTok) return;
  if (d.error) {
    $('#view').innerHTML = '<div class="card"><div class="empty"><div class="big">' + ic('alert') + '</div><p>' + esc(d.error) + '</p>' +
      '<a class="btn" href="#/requests">بازگشت به فهرست</a></div></div>';
    return;
  }
  const r = d.request || {};
  const events = d.events || [];
  const msgs = d.messages || [];
  const files = d.files || [];
  const invoices = d.invoices || [];
  updateChrome('درخواست #' + faNum(r.id), (r.customer || r.byName || '') + ' · ' + (r.test || '') + ' · بچ ' + (r.batch || '—'));

  const editable = can('request.edit') && ((isCust() && r.by === S.me.u && (r.st === 'draft' || r.st === 'sup')) ||
    (!isCust() && r.st === 'sup'));
  const top =
    '<a class="backlink" href="#/requests">' + ic('arrowRight') + ' بازگشت به کارتابل</a>' +
    '<div class="detail-top"><div><h1>درخواست #' + faNum(r.id) + ' ' + statusPill(r.st) + (needsMe(r) ? ' <span class="pill teal plain">اقدام شما</span>' : '') + '</h1>' +
    '<div class="sub">' + esc(r.customer || r.byName || '—') + (r.unit ? ' <span>·</span> ' + esc(r.unit) : '') + ' <span>·</span> ' + esc(r.test || '—') + ' <span>·</span> بچ ' + esc(r.batch || '—') + ' <span>·</span> ' + fmtDate(r.created_at) + '</div></div>' +
    '<div class="btn-row">' + (can('print.report') ? '<a class="btn ghost" href="/request/' + r.id + '/print" target="_blank" rel="noopener">' + ic('printer') + ' گزارش چاپی</a>' : '') +
    (editable ? '<a class="btn" href="#/requests/' + r.id + '/edit">' + ic('edit') + ' ویرایش</a>' : '') + '</div></div>' + stepBar(r.st);

  const meta =
    metaItem('مشتری', esc(r.customer || r.byName || '—')) +
    metaItem('واحد سازمانی', esc(r.unit || '—')) +
    (sysNoOf(r) ? metaItem('شماره درخواست سامانه', '<span class="mono">' + esc(sysNoOf(r)) + '</span>') : '') +
    (r.req_no ? metaItem('شماره درخواست واحد', esc(r.req_no)) : '') +
    metaItem('بچ نامبر', esc(r.batch || '—')) +
    (r.batch_full && r.batch_full !== r.batch ? metaItem('شناسه بچ (مجموعه QC)', esc(r.batch_full)) : '') +
    metaItem('آزمون', esc(r.test || '—')) +
    (r.testAbbr ? metaItem('عنوان اختصاری', esc(r.testAbbr)) : '') +
    (r.testSci ? metaItem('نام علمی', esc(r.testSci)) : '') +
    metaItem('استاندارد', esc(r.testStd || '—')) +
    metaItem('واحد', esc(r.testUnit || '—')) +
    metaItem('شرایط محیطی', esc(r.testEnv || '—')) +
    metaItem('کارشناس', esc(r.analyst || '—')) +
    metaItem('اولویت', prioCell(r)) +
    metaItem('تعداد نمونه', r.ns ? faNum(r.ns) : '—') +
    (r.kind ? metaItem('نوع نمونه', esc(r.kind)) : '') +
    (r.salon ? metaItem('سالن', esc(r.salon)) : '') +
    (r.grade ? metaItem('گرید', esc(r.grade)) : '') +
    (r.nb ? metaItem('تعداد بچ', faNum(r.nb)) : '') +
    (r.form ? metaItem('فرمول', esc(r.form)) : '') +
    (r.ctl ? metaItem('شاهد', esc(r.ctl)) : '') +
    (r.due ? metaItem('تحویل نمونه', fmtDateOnly(r.due)) : '') +
    (r.need ? metaItem('تاریخ مورد نیاز', fmtDateOnly(r.need)) : '') +
    (r.fmt ? metaItem('فرمت گزارش', esc(r.fmt)) : '') +
    (r.delivery ? metaItem('تحویل نمونه', esc(r.delivery)) : '') +
    metaItem('تاریخ ثبت', fmtDate(r.created_at)) +
    metaItem('آخرین تغییر', fmtDate(r.updated_at));

  const notes =
    (r.note ? '<div class="note mt12"><b>توضیحات مشتری:</b><br>' + esc(r.note) + '</div>' : '') +
    (r.cond ? '<div class="note mt8"><b>شرایط انجام آزمون:</b><br>' + esc(r.cond) + '</div>' : '') +
    (r.onote ? '<div class="note mt8"><b>توضیح مسئول آزمون:</b><br>' + esc(r.onote) + '</div>' : '') +
    (r.snote ? '<div class="note mt8"><b>یادداشت سرپرست:</b><br>' + esc(r.snote) + '</div>' : '') +
    (r.lastNote ? '<div class="note warn-note mt8"><b>آخرین یادداشت گردش کار:</b><br>' + esc(r.lastNote) + '</div>' : '');

  const timeline = events.length
    ? '<ul class="timeline">' + events.slice().reverse().map(e =>
      '<li class="tl"><div class="a">' + esc(e.action) + '</div>' +
      '<div class="m"><span>' + esc(roleName(e.role)) + ' — ' + esc(e.actor || '') + '</span><span>' + fmtDate(e.at) + '</span></div>' +
      (e.detail ? '<div class="d">' + esc(e.detail) + '</div>' : '') + '</li>').join('') + '</ul>'
    : '<div class="empty"><p>رویدادی ثبت نشده است.</p></div>';

  const fileRows = files.map(f =>
    '<div class="file-row"><span class="file-ic">' + ic('file') + '</span><div class="fn">' +
    '<a href="/api/files/' + f.id + '" target="_blank" rel="noopener">' + esc(f.orig) + '</a>' +
    '<span>' + fileSize(f.size) + ' · ' + esc(f.by || '') + ' · ' + fmtDate(f.at) + '</span></div>' +
    ((can('files.delete') || f.by === S.me.u) ? '<button class="del" type="button" data-delfile="' + f.id + '" title="حذف فایل">×</button>' : '') + '</div>'
  ).join('') || '<p class="muted small">فایلی پیوست نشده است.</p>';

  const msgRows = msgs.map(m => {
    const mine = m.author === S.me.u;
    return '<div class="msg ' + (mine ? 'mine' : '') + ' ' + (m.internal ? 'internal' : '') + '">' +
      '<div class="mh"><b>' + esc(mine ? 'شما' : (roleName(m.role) + ' — ' + m.author)) + '</b>' +
      (m.internal ? '<span class="pill amber plain">یادداشت داخلی</span>' : '') + '<span>' + fmtDate(m.at) + '</span></div>' +
      '<p>' + esc(m.text) + '</p></div>';
  }).join('') || '<p class="muted small">هنوز پیامی رد و بدل نشده است.</p>';

  const invRows = invoices.length ? invoices.map(v =>
    '<div class="file-row"><span class="file-ic">' + ic('wallet') + '</span><div class="fn"><b class="small">' + money(v.amount) + '</b>' +
    '<span>' + esc(INVOICE_STATUS[v.status] || v.status) + ' · ' + fmtDate(v.created_at) + '</span></div>' +
    '<a class="linkish" href="/invoice/' + v.id + '/print" target="_blank" rel="noopener">چاپ</a></div>'
  ).join('') : '';

  const fileDeleteAllowed = can('files.delete') || files.some(f => f.by === S.me.u);

  $('#view').innerHTML =
    top + '<div class="detail-cols"><div class="stack">' +
    actionPanelHTML(r) +
    resultBox(r) +
    '<div class="card"><div class="card-head"><h2>مشخصات درخواست</h2></div><div class="card-body">' +
    '<div class="meta-grid">' + meta + '</div>' + notes + '</div></div>' +
    '<div class="card"><div class="card-head"><h2>گردش کار و سابقه</h2><span class="cnt">' + faNum(events.length) + '</span></div>' +
    '<div class="card-body">' + timeline + '</div></div>' +
    '<div class="card" id="conversation"><div class="card-head"><h2>گفتگو و پیام‌ها</h2><span class="cnt">' + faNum(msgs.length) + '</span>' +
    '<span class="spacer"></span><span class="sub">' + (can('messages.internal') ? 'می‌توانید یادداشت داخلی ثبت کنید (برای مشتری نمایش داده نمی‌شود).' : 'پیام شما برای تیم آزمایشگاه ارسال می‌شود.') + '</span></div>' +
    '<div class="card-body"><div class="msgs" id="msgList">' + msgRows + '</div>' +
    (can('messages.send') ? '<form class="msg-form" id="msgForm"><div class="field"><textarea id="msgText" rows="2" placeholder="پیام خود را بنویسید…"></textarea></div>' +
    '<div class="row">' + (can('messages.internal') ? '<label class="check"><input type="checkbox" id="msgInternal"> یادداشت داخلی (مخفی از مشتری)</label>' : '') +
    '<span class="spacer"></span><button class="btn" type="submit" id="msgSend">' + ic('send') + ' ارسال پیام</button></div></form>' : '') +
    '</div></div>' +
    '</div><div class="detail-side">' +
    '<div class="card"><div class="card-head"><h2>پیوست‌ها</h2><span class="cnt">' + faNum(files.length) + '</span></div><div class="card-body">' +
    fileRows +
    (can('files.upload') ? '<div class="upload-line"><input type="file" id="fileInput" multiple accept=".pdf,.png,.jpg,.jpeg,.gif,.webp,.xls,.xlsx,.doc,.docx,.csv,.txt,.zip,.rar,.7z">' +
    '<button class="btn sm" type="button" id="uploadBtn">' + ic('upload') + ' آپلود</button></div>' : '') +
    '<div class="hint">حداکثر حجم هر فایل ۱۵ مگابایت. فرمت‌های مجاز: PDF، تصویر، اکسل، ورد، CSV، TXT و ZIP.</div></div></div>' +
    '<div class="card"><div class="card-head"><h2>اطلاعات پرونده</h2></div><div class="card-body">' +
    '<div class="small"><b>ثبت‌کننده:</b> ' + esc(r.byName || r.by || '—') + ' <span class="muted">(' + esc(roleName(r.by) || r.by || '') + ')</span></div>' +
    '<div class="small mt8"><b>تاریخ ثبت:</b> ' + fmtDate(r.created_at) + '</div>' +
    '<div class="small mt8"><b>آخرین تغییر:</b> ' + fmtDate(r.updated_at) + '</div>' +
    (r.refDate ? '<div class="small mt8"><b>تاریخ ارجاع:</b> ' + fmtDate(r.refDate) + '</div>' : '') +
    '<div class="small mt8"><b>وضعیت:</b> ' + statusPill(r.st) + '</div>' +
    (r.testCost ? '<div class="small mt8"><b>هزینه آزمون:</b> ' + money(r.testCost) + '</div>' : '') +
    '</div></div>' +
    (invRows ? '<div class="card"><div class="card-head"><h2>صورت‌حساب</h2></div><div class="card-body">' + invRows + '</div></div>' : '') +
    '</div></div>';

  /* اکشن‌ها */
  const transition = async (to, fields, note) => {
    const res = await api('/api/requests/' + r.id, { method: 'PUT', body: { to: to, fields: fields || {}, note: note || '' } });
    if (res.error) { toast(res.error, 'err'); return; }
    toast('وضعیت درخواست به‌روزرسانی شد.', 'ok');
    await loadCommon();
    await route();
  };
  /* ویرایشگر نتیجه در مراحل ۳ تا ۶ (کارشناس، مسئول آزمون، سرپرست) */
  bindResultEditor('an', r);
  bindResultEditor('ofr', r);
  bindResultEditor('spr', r);

  const withResult = (prefix, to, extra, note) => {
    const got = readResultFrom(prefix, r);
    if (got.error) { toast(got.error, 'err'); return; }
    return transition(to, Object.assign({ res: got.res }, extra || {}), note);
  };

  $$('[data-act]').forEach(btn => {
    btn.onclick = async () => {
      const act = btn.dataset.act;
      if (act === 'send') return transition('sup', {}, 'ارسال به سرپرست توسط مشتری');
      if (act === 'approve') return transition('done', {}, val('#actNote') || 'تایید نتیجه توسط مشتری');
      if (act === 'reject') {
        if (!confirm('نتیجه رد شود و درخواست تکرار با اولویت فوری به سرپرست برگردد؟')) return;
        return transition('sup', {}, val('#actNote') || 'رد نتیجه توسط مشتری');
      }
      if (act === 'refer') {
        const f = { snote: val('#actNote') };
        if (r.by !== 'se' && val('#actPrio')) f.prio = val('#actPrio');
        return transition('off', f, val('#actNote'));
      }
      if (act === 'return') return transition('draft', { snote: val('#actNote') }, val('#actNote') || 'عودت به مشتری');
      if (act === 'supApprove') return withResult('spr', 'cust', {}, val('#actNote') || 'تایید نهایی سرپرست');
      if (act === 'supReturn') return withResult('spr', 'offR', {}, val('#actNote') || 'عودت به مسئول آزمون');
      if (act === 'assign') {
        const delivery = val('#actDelivery') || 'تایید';
        const analyst = val('#actAnalyst');
        if (delivery === 'تایید' && !analyst) { toast('کارشناس را انتخاب کنید.', 'err'); return; }
        return transition('an', { delivery: delivery, analyst: analyst, onote: val('#actNote') }, val('#actNote') || 'تحویل نمونه: ' + delivery);
      }
      if (act === 'offApprove') return withResult('ofr', 'supR', {}, val('#actNote') || 'تایید نتیجه توسط مسئول آزمون');
      if (act === 'offReject') {
        if (!confirm('نتیجه رد و به کارشناس ارجاع مجدد شود؟')) return;
        return transition('an', { analyst: val('#actAnalyst') }, val('#actNote') || 'رد نتیجه و ارجاع مجدد');
      }
      if (act === 'result') {
        const got = readResultFrom('an', r);
        if (got.error) { toast(got.error, 'err'); return; }
        if (!confirm('نتیجه ' + faNum(got.res.final) + ' ' + (testUnitOf(r) || '') + ' ثبت و برای بررسی ارسال شود؟')) return;
        return transition('offR', { res: got.res }, val('#actNote'));
      }
    };
  });

  const up = $('#uploadBtn');
  if (up) up.onclick = async () => {
    const inp = $('#fileInput');
    const fs = inp && inp.files ? Array.prototype.slice.call(inp.files) : [];
    if (!fs.length) { toast('ابتدا فایل را انتخاب کنید.', 'err'); return; }
    up.disabled = true;
    for (const f of fs) {
      const fd = new FormData();
      fd.append('file', f);
      const res = await api('/api/requests/' + r.id + '/files', { method: 'POST', form: fd });
      if (res.error) { toast(res.error, 'err'); break; }
    }
    up.disabled = false;
    await loadCommon();
    await route();
  };
  $$('[data-delfile]').forEach(b => {
    b.onclick = async () => {
      if (!confirm('این فایل حذف شود؟')) return;
      const res = await api('/api/files/' + b.dataset.delfile, { method: 'DELETE' });
      if (res.error) { toast(res.error, 'err'); return; }
      toast('فایل حذف شد.', 'ok');
      await route();
    };
  });

  const msgForm = $('#msgForm');
  if (msgForm) msgForm.onsubmit = async e => {
    e.preventDefault();
    const text = val('#msgText');
    if (!text) { toast('متن پیام خالی است.', 'err'); return; }
    const internal = $('#msgInternal') ? $('#msgInternal').checked : false;
    const b = $('#msgSend'); b.disabled = true;
    const res = await api('/api/requests/' + r.id + '/messages', { method: 'POST', body: { text: text, internal: internal } });
    b.disabled = false;
    if (res.error) { toast(res.error, 'err'); return; }
    toast(internal ? 'یادداشت داخلی ثبت شد.' : 'پیام ارسال شد.', 'ok');
    S.jump = 'conversation';
    await route();
  };
}

/* --------------------------------------------------------------------------
   اعلان‌ها
   -------------------------------------------------------------------------- */
async function viewNotifications(token) {
  updateChrome('اعلان‌ها', 'رویدادها و اقدامات مرتبط با شما');
  $('#view').innerHTML = '<div class="loading"><span class="spinner"></span> در حال بارگذاری…</div>';
  const r = await api('/api/notifications');
  if (!S.me || token !== S.navTok) return;
  if (r.error) { $('#view').innerHTML = '<div class="card"><div class="empty"><p>' + esc(r.error) + '</p></div></div>'; return; }
  S.notifs = r.items || []; S.unread = r.unread || 0; updateBell();
  const items = S.notifs;
  const rows = items.map(n =>
    '<div class="notif ' + (n.read ? '' : 'un') + '"><span class="icbox">' + ic(n.request_id ? 'flask' : 'bell') + '</span>' +
    '<div class="txt"><a href="' + (n.request_id ? '#/requests/' + n.request_id : '#/notifications') + '" data-nid="' + n.id + '">' + esc(n.text) + '</a>' +
    '<span>' + fmtDate(n.at) + '</span></div>' +
    (n.request_id ? '<a class="go" href="#/requests/' + n.request_id + '" data-nid="' + n.id + '">مشاهده ' + ic('arrowLeft') + '</a>' : '') + '</div>'
  ).join('') || '<div class="empty"><div class="big">' + ic('bell') + '</div><p>اعلان جدیدی ندارید.</p></div>';

  $('#view').innerHTML =
    '<div class="page-title"><div><h1>اعلان‌ها</h1><p>اعلان‌های درون‌سامانه‌ای درباره درخواست‌ها و اقدامات شما</p></div>' +
    (S.unread > 0 ? '<button class="btn ghost" type="button" id="readAll">' + ic('check') + ' علامت‌گذاری همه به‌عنوان خوانده‌شده</button>' : '') + '</div>' +
    '<div class="card"><div class="notif-list">' + rows + '</div></div>';
  const ra = $('#readAll');
  if (ra) ra.onclick = async () => {
    const x = await api('/api/notifications/read', { method: 'POST', body: {} });
    if (x.error) { toast(x.error, 'err'); return; }
    S.unread = 0; S.notifs.forEach(n => n.read = true); updateBell();
    toast('همه اعلان‌ها خوانده شد.', 'ok');
    route();
  };
  $$('[data-nid]').forEach(a => a.addEventListener('click', async () => {
    const id = a.dataset.nid;
    const n = S.notifs.find(x => String(x.id) === String(id));
    if (n && !n.read) {
      n.read = true; S.unread = Math.max(0, S.unread - 1); updateBell();
      api('/api/notifications/read', { method: 'POST', body: { id: Number(id) } });
    }
  }));
}

/* --------------------------------------------------------------------------
   صورت‌حساب‌ها
   -------------------------------------------------------------------------- */
async function viewInvoices(token) {
  if (!can('invoices.view')) {
    toast('دسترسی به صورتحساب‌ها برای نقش شما مجاز نیست.', 'err');
    go('#/dashboard'); return;
  }
  updateChrome('صورت‌حساب‌ها', 'پیش‌فاکتورها، مبالغ و وضعیت پرداخت');
  $('#view').innerHTML = '<div class="loading"><span class="spinner"></span> در حال بارگذاری…</div>';
  const jobs = [api('/api/invoices')];
  if (can('invoices.manage')) jobs.push(api('/api/requests?per=100'));
  const rr = await Promise.all(jobs);
  if (!S.me || token !== S.navTok) return;
  const r = rr[0];
  if (r.error) { $('#view').innerHTML = '<div class="card"><div class="empty"><p>' + esc(r.error) + '</p></div></div>'; return; }
  const items = r.items || [];
  const reqs = ((rr[1] && rr[1].items) || []).filter(x => x.by === 'ext');

  const addForm = can('invoices.manage') ?
    '<div class="card mb16"><div class="card-head"><h2>صدور پیش‌فاکتور جدید</h2></div><div class="card-body">' +
    '<form id="invForm" class="form-grid">' +
    '<div class="field"><label for="invReq">درخواست <span class="req">*</span></label><select id="invReq"><option value="">انتخاب درخواست…</option>' +
    reqs.map(x => '<option value="' + x.id + '">#' + faNum(x.id) + ' — ' + esc(x.customer || x.byName || '') + ' — بچ ' + esc(x.batch || '') + '</option>').join('') + '</select></div>' +
    '<div class="field"><label for="invAmount">مبلغ (ریال) <span class="req">*</span></label><input id="invAmount" type="number" min="0" step="1000"></div>' +
    '<div class="field"><label for="invNote">توضیح</label><input id="invNote" placeholder="مثلاً پیش‌فاکتور آزمون رئومتری"></div>' +
    '<div class="field"><label>&nbsp;</label><button class="btn" type="submit" id="invAdd">' + ic('plus') + ' صدور</button></div>' +
    '</form><div class="hint">طبق سناریو، پیش‌فاکتور فقط برای مشتریان خارج از سامانه صادر می‌شود و به‌صورت خودکار در بایگانی ذخیره می‌گردد.' +
    (reqs.length ? '' : ' در حال حاضر درخواست خارجی ثبت‌نشده وجود ندارد؛ ابتدا از کارتابل «ثبت مشتری خارجی» را بزنید.') +
    '</div></div></div>' : '';

  const rows = items.map(v =>
    '<tr><td class="id">#' + faNum(v.id) + '</td>' +
    '<td><a href="#/requests/' + (v.request_id || '') + '">#' + faNum(v.request_id || 0) + '</a><div class="mini">' + esc(v.batch || '') + ' · ' + esc(v.test || '') + '</div></td>' +
    '<td>' + esc(v.customer || '—') + '</td>' +
    '<td class="invoice-amount">' + money(v.amount) + '</td>' +
    '<td><span class="pill ' + (v.status === 'paid' ? 'green' : v.status === 'canceled' ? 'gray' : 'amber') + '">' + esc(INVOICE_STATUS[v.status] || v.status) + '</span></td>' +
    '<td class="nowrap mini">' + fmtDate(v.created_at) + '</td>' +
    '<td class="actions"><a class="btn sm ghost" href="/invoice/' + v.id + '/print" target="_blank" rel="noopener">' + ic('printer') + ' چاپ</a>' +
    (can('invoices.manage') ?
      (v.status !== 'paid' ? '<button class="btn sm ok" type="button" data-paid="' + v.id + '">' + ic('check') + ' پرداخت</button>' : '') +
      (v.status === 'unpaid' ? '<button class="btn sm ghost" type="button" data-cancel="' + v.id + '">لغو</button>' : '') +
      (v.status === 'paid' ? '<button class="btn sm ghost" type="button" data-unpaid="' + v.id + '">بازگشت</button>' : '') +
      '<button class="btn sm danger" type="button" data-delinv="' + v.id + '">' + ic('trash') + '</button>' : '') + '</td></tr>'
  ).join('') || '<tr><td colspan="7"><div class="empty"><div class="big">' + ic('wallet') + '</div><p>صورت‌حسابی ثبت نشده است.</p></div></td></tr>';

  $('#view').innerHTML =
    '<div class="page-title"><div><h1>صورت‌حساب‌ها</h1><p>' + (isCust() ? 'پیش‌فاکتورها و وضعیت پرداخت درخواست‌های شما' : 'مدیریت پیش‌فاکتورها و وضعیت پرداخت') + '</p></div></div>' +
    addForm +
    '<div class="card"><div class="card-head"><h2>فهرست صورت‌حساب‌ها</h2><span class="cnt">' + faNum(items.length) + '</span></div>' +
    '<div class="tw"><table class="tbl"><thead><tr><th>شماره</th><th>درخواست</th><th>مشتری</th><th>مبلغ</th><th>وضعیت</th><th>تاریخ</th><th></th></tr></thead>' +
    '<tbody>' + rows + '</tbody></table></div></div>';

  const invForm = $('#invForm');
  if (invForm) invForm.onsubmit = async e => {
    e.preventDefault();
    if (!val('#invReq') || !val('#invAmount')) { toast('درخواست و مبلغ را وارد کنید.', 'err'); return; }
    const x = await api('/api/invoices', { method: 'POST', body: { request_id: Number(val('#invReq')), amount: val('#invAmount'), note: val('#invNote') } });
    if (x.error) { toast(x.error, 'err'); return; }
    toast('پیش‌فاکتور صادر شد.', 'ok');
    route();
  };
  const setStatus = async (id, status) => {
    const x = await api('/api/invoices/' + id, { method: 'PUT', body: { status: status } });
    if (x.error) { toast(x.error, 'err'); return; }
    toast('وضعیت صورت‌حساب به‌روزرسانی شد.', 'ok');
    route();
  };
  $$('[data-paid]').forEach(b => b.onclick = () => setStatus(b.dataset.paid, 'paid'));
  $$('[data-cancel]').forEach(b => b.onclick = () => setStatus(b.dataset.cancel, 'canceled'));
  $$('[data-unpaid]').forEach(b => b.onclick = () => setStatus(b.dataset.unpaid, 'unpaid'));
  $$('[data-delinv]').forEach(b => b.onclick = async () => {
    if (!confirm('این صورت‌حساب حذف شود؟')) return;
    const x = await api('/api/invoices/' + b.dataset.delinv, { method: 'DELETE' });
    if (x.error) { toast(x.error, 'err'); return; }
    toast('صورت‌حساب حذف شد.', 'ok');
    route();
  });
}

/* --------------------------------------------------------------------------
   مدیریت کاربران
   -------------------------------------------------------------------------- */
async function ensurePermMeta() {
  if (S.permMeta && S.permMeta.groups) return S.permMeta;
  const r = await api('/api/permissions');
  if (!r.error && r.groups) S.permMeta = r;
  return S.permMeta;
}
async function ensureRoleList() {
  if (S.roleList && S.roleList.length) return S.roleList;
  const r = await api('/api/roles');
  if (!r.error) {
    S.roleList = r.items || [];
    const map = {};
    S.roleList.forEach(x => { map[x.key] = { name: x.name, base: x.base }; });
    if (Object.keys(map).length) S.roles = Object.assign({}, S.roles, map);
  }
  return S.roleList || [];
}
function roleOptionsHTML(selected) {
  const items = (S.roleList && S.roleList.length)
    ? S.roleList.map(x => ({ v: x.key, t: x.name + (x.system ? '' : ' (سفارشی)') }))
    : Object.keys(S.roles || {}).map(k => ({ v: k, t: S.roles[k].name }));
  return optionList(items, selected);
}
function permGroupsHTML(selected) {
  const meta = S.permMeta;
  const sel = selected || {};
  return meta.groups.map(g =>
    '<div class="perm-group" data-group="' + esc(g.key) + '"><div class="perm-head"><b>' + esc(g.label) + '</b>' +
    '<button class="linkish" type="button" data-toggle-group="' + esc(g.key) + '">همه / هیچ</button></div>' +
    g.items.map(it => '<label class="check perm-item"><input type="checkbox" data-perm="' + esc(it.key) + '" ' + (sel[it.key] ? 'checked' : '') + '>' +
      '<span><b>' + esc(it.label) + '</b>' + (it.hint ? '<small class="muted">' + esc(it.hint) + '</small>' : '') + '</span></label>').join('') +
    '</div>').join('');
}
function bindPermGroups(root) {
  $$('[data-toggle-group]', root).forEach(btn => {
    btn.onclick = () => {
      const g = $('[data-group="' + btn.dataset.toggleGroup + '"]', root);
      if (!g) return;
      const items = $$('[data-perm]', g);
      const on = items.some(i => !i.checked);
      items.forEach(i => { i.checked = on; });
    };
  });
}
function readPerms(root) {
  const out = {};
  $$('[data-perm]', root).forEach(i => { out[i.dataset.perm] = !!i.checked; });
  return out;
}
async function openUserPerms(u) {
  const meta = await ensurePermMeta();
  if (!meta) { toast('دریافت فهرست دسترسی‌ها ممکن نشد.', 'err'); return; }
  const body = '<p class="small muted">دسترسی‌های نقش «' + esc(roleName(u.role)) + '» به‌صورت خودکار اعمال می‌شود. برای این کاربر می‌توانید هر مورد را جداگانه فعال یا غیرفعال کنید.</p>' +
    permGroupsHTML(u.perms || {}) +
    '<div class="btn-row mt12" style="justify-content:flex-end"><button class="btn" type="button" id="permSave">' + ic('check') + ' ذخیره دسترسی‌ها</button></div>';
  const d = openDialog('دسترسی‌های ' + u.name, body, dlg => {
    bindPermGroups(dlg);
    $('#permSave', dlg).onclick = async () => {
      const perms = readPerms(dlg);
      const btn = $('#permSave', dlg); btn.disabled = true;
      const x = await api('/api/users/' + encodeURIComponent(u.u), { method: 'PUT', body: { perms: perms } });
      btn.disabled = false;
      if (x.error) { toast(x.error, 'err'); return; }
      toast('دسترسی‌های کاربر ذخیره شد.', 'ok');
      dlg.close();
      await loadCommon();
      route();
    };
  });
}

async function viewUsers(token) {
  if (!can('users.manage')) { toast('برای نقش شما دسترسی «مدیریت کاربران» تعریف نشده است.', 'err'); go('#/dashboard'); return; }
  updateChrome('مدیریت کاربران', 'ایجاد حساب، تغییر نقش، نام کاربری و دسترسی اختصاصی افراد');
  $('#view').innerHTML = '<div class="loading"><span class="spinner"></span> در حال بارگذاری…</div>';
  const [r] = await Promise.all([api('/api/users'), ensurePermMeta(), ensureRoleList()]);
  if (!S.me || token !== S.navTok) return;
  if (r.error) { $('#view').innerHTML = '<div class="card"><div class="empty"><p>' + esc(r.error) + '</p></div></div>'; return; }
  const users = r.items || [];
  S.users = users;
  const unitOptionsHTML = sel => '<option value="">— بدون واحد —</option>' +
    S.units.map(x => '<option value="' + esc(x.key) + '"' + (x.key === sel ? ' selected' : '') + '>' + esc(x.name) + '</option>').join('');
  const rows = users.map(u =>
    '<tr data-u="' + esc(u.u) + '"><td class="who"><b>' + esc(u.name) + (u.u === S.me.u ? ' <span class="pill teal plain">شما</span>' : '') + '</b>' +
    '<span class="mono">' + esc(u.u) + '</span>' + (u.must_change ? '<div class="mini muted">رمز باید تغییر کند</div>' : '') + '</td>' +
    '<td><input class="table-input" data-f="name" value="' + esc(u.name) + '"></td>' +
    '<td><input class="table-input mono" data-f="new_u" value="' + esc(u.u) + '" ' + (u.u === S.me.u ? '' : '') + '></td>' +
    '<td><input class="table-input" data-f="email" type="email" value="' + esc(u.email || '') + '"></td>' +
    '<td><select class="table-input" data-f="role" ' + (u.u === S.me.u ? 'disabled' : '') + '>' + roleOptionsHTML(u.role) + '</select></td>' +
    '<td><select class="table-input" data-f="unit">' + unitOptionsHTML(u.unit || '') + '</select></td>' +
    '<td><label class="check"><input type="checkbox" data-f="active" ' + (u.active ? 'checked' : '') + ' ' + (u.u === S.me.u ? 'disabled' : '') + '> فعال</label></td>' +
    '<td><input class="table-input" type="password" data-f="p" placeholder="رمز موقت جدید" autocomplete="new-password"></td>' +
    '<td class="actions"><button class="btn sm" type="button" data-saveuser>' + ic('check') + ' ذخیره</button>' +
    (u.u !== S.me.u ? '<button class="btn sm ghost" type="button" data-perms>' + ic('shield') + ' دسترسی‌ها</button>' : '') +
    (u.u !== S.me.u ? '<button class="btn sm danger" type="button" data-deluser>' + ic('trash') + '</button>' : '') + '</td></tr>'
  ).join('');

  $('#view').innerHTML =
    '<div class="page-title"><div><h1>مدیریت کاربران</h1><p>حساب‌ها را ایجاد و نقش آن‌ها را انتخاب کنید. با دکمه «دسترسی‌ها» می‌توانید دسترسی هر فرد را جداگانه کم یا زیاد کنید.</p></div></div>' +
    '<div class="card mb16"><div class="card-head"><h2>ایجاد حساب جدید</h2></div><div class="card-body">' +
    '<form id="userForm" class="form-grid">' +
    '<div class="field"><label for="u_name">نام و نام خانوادگی <span class="req">*</span></label><input id="u_name"></div>' +
    '<div class="field"><label for="u_user">نام کاربری (انگلیسی) <span class="req">*</span></label><input id="u_user" autocomplete="off" placeholder="مثلاً analyst1"></div>' +
    '<div class="field"><label for="u_email">ایمیل</label><input id="u_email" type="email"></div>' +
    '<div class="field"><label for="u_role">نقش</label><select id="u_role">' + roleOptionsHTML('an') + '</select></div>' +
    '<div class="field"><label for="u_unit">واحد سازمانی (برای مشتریان)</label><select id="u_unit">' + unitOptionsHTML('') + '</select></div>' +
    '<div class="field"><label for="u_pass">رمز اولیه <span class="req">*</span></label><input id="u_pass" type="password" autocomplete="new-password"></div>' +
    '<div class="field"><label>&nbsp;</label><button class="btn" type="submit" id="uAdd">' + ic('plus') + ' ایجاد کاربر</button></div>' +
    '</form><div class="hint">نام کاربری فقط شامل حروف انگلیسی، عدد، نقطه، خط تیره و زیرخط و بین ۳ تا ۳۲ کاراکتر باشد. برای دسترسی‌های سفارشی هر فرد، پس از ایجاد از دکمه «دسترسی‌ها» در جدول استفاده کنید.</div></div></div>' +
    '<div class="card"><div class="card-head"><h2>کاربران</h2><span class="cnt">' + faNum(users.length) + '</span></div>' +
    '<div class="tw"><table class="tbl"><thead><tr><th>کاربر</th><th>نام</th><th>نام کاربری</th><th>ایمیل</th><th>نقش</th><th>واحد سازمانی</th><th>وضعیت</th><th>رمز جدید</th><th></th></tr></thead><tbody>' + rows + '</tbody></table></div></div>';

  $('#userForm').onsubmit = async e => {
    e.preventDefault();
    const body = { name: val('#u_name'), u: val('#u_user'), email: val('#u_email'), role: val('#u_role'), unit: val('#u_unit'), p: val('#u_pass') };
    if (!body.name || !body.u || !body.p) { toast('نام، نام کاربری و رمز اولیه الزامی است.', 'err'); return; }
    const x = await api('/api/users', { method: 'POST', body: body });
    if (x.error) { toast(x.error, 'err'); return; }
    toast('حساب کاربری ساخته شد.', 'ok');
    await loadCommon();
    route();
  };
  $$('[data-saveuser]').forEach(b => b.onclick = async () => {
    const tr = b.closest('tr');
    const u = tr.dataset.u;
    const per = f => tr.querySelector('[data-f="' + f + '"]');
    const body = {
      name: per('name').value.trim(), email: per('email').value.trim(),
      role: per('role').value, unit: per('unit').value, active: per('active').checked
    };
    const newU = per('new_u').value.trim();
    if (newU && newU !== u) body.new_u = newU;
    const p = per('p').value;
    if (p) body.p = p;
    b.disabled = true;
    const x = await api('/api/users/' + encodeURIComponent(u), { method: 'PUT', body: body });
    b.disabled = false;
    if (x.error) { toast(x.error, 'err'); return; }
    toast('تغییرات کاربر ذخیره شد.', 'ok');
    await loadCommon();
    route();
  });
  $$('[data-perms]').forEach(b => b.onclick = () => {
    const tr = b.closest('tr');
    const u = users.find(x => x.u === tr.dataset.u);
    if (u) openUserPerms(u);
  });
  $$('[data-deluser]').forEach(b => b.onclick = async () => {
    const tr = b.closest('tr'); const u = tr.dataset.u;
    if (!confirm('کاربر «' + u + '» حذف شود؟ این کار قابل بازگشت نیست.')) return;
    const x = await api('/api/users/' + encodeURIComponent(u), { method: 'DELETE' });
    if (x.error) { toast(x.error, 'err'); return; }
    toast('کاربر حذف شد.', 'ok');
    await loadCommon();
    route();
  });
}

/* --------------------------------------------------------------------------
   نقش‌ها و دسترسی‌ها
   -------------------------------------------------------------------------- */
async function openRoleDialog(role) {
  const meta = await ensurePermMeta();
  if (!meta) { toast('دریافت فهرست دسترسی‌ها ممکن نشد.', 'err'); return; }
  const isNew = !role;
  const r = role || { key: '', name: '', base: 'qc', perms: {} };
  const baseOpts = optionList(meta.bases.map(b => ({ v: b.key, t: b.label })), r.base, '');
  const body =
    '<div class="form-grid two">' +
    (isNew ? '<div class="field"><label for="roleKey">کلید نقش (انگلیسی) <span class="req">*</span></label><input id="roleKey" placeholder="مثلاً qc_manager"></div>' : '<div class="field"><label>کلید نقش</label><input value="' + esc(r.key) + '" disabled></div>') +
    '<div class="field"><label for="roleName">نام نمایشی <span class="req">*</span></label><input id="roleName" value="' + esc(r.name) + '"></div>' +
    '<div class="field"><label for="roleBase">نوع پایه</label><select id="roleBase" ' + (!isNew && r.system ? 'disabled' : '') + '>' + baseOpts + '</select></div>' +
    '<div class="field"><label>&nbsp;</label><div class="hint">نوع پایه تعیین می‌کند گردش کار این نقش بر اساس کدام مسیر باشد (مشتری، سرپرست، مسئول آزمون یا کارشناس).</div></div>' +
    '</div>' +
    '<div class="section-title mt12">دسترسی‌ها</div>' +
    '<p class="small muted">با انتخاب نوع پایه، دسترسی‌های پیشنهادی آن اعمال می‌شود؛ سپس می‌توانید هر مورد را کم یا زیاد کنید.</p>' +
    '<div id="rolePerms">' + permGroupsHTML((r.perms && Object.keys(r.perms).length) ? r.perms : ((meta.defaults && meta.defaults[r.base]) || {})) + '</div>' +
    '<div class="btn-row mt12" style="justify-content:flex-end"><button class="btn" type="button" id="roleSave">' + ic('check') + ' ذخیره نقش</button></div>';
  const d = openDialog(isNew ? 'ساخت نقش جدید' : 'ویرایش نقش ' + r.name, body, dlg => {
    const baseSel = $('#roleBase', dlg);
    baseSel.onchange = () => {
      const defs = (meta.defaults && meta.defaults[baseSel.value]) || {};
      $$('[data-perm]', $('#rolePerms', dlg)).forEach(i => { i.checked = !!defs[i.dataset.perm]; });
    };
    bindPermGroups(dlg);
    $('#roleSave', dlg).onclick = async () => {
      const perms = readPerms($('#rolePerms', dlg));
      const body = { name: val('#roleName'), base: baseSel.value, perms: perms };
      if (isNew) {
        body.key = (val('#roleKey') || '').toLowerCase();
        if (!body.key) { toast('کلید نقش را وارد کنید.', 'err'); return; }
      }
      const btn = $('#roleSave', dlg); btn.disabled = true;
      const x = isNew ? await api('/api/roles', { method: 'POST', body: body })
        : await api('/api/roles/' + encodeURIComponent(r.key), { method: 'PUT', body: body });
      btn.disabled = false;
      if (x.error) { toast(x.error, 'err'); return; }
      toast(isNew ? 'نقش جدید ساخته شد.' : 'نقش به‌روزرسانی شد.', 'ok');
      dlg.close();
      await ensureRoleListRefresh();
      route();
    };
  });
}
async function ensureRoleListRefresh() {
  S.roleList = null;
  const r = await api('/api/roles');
  if (!r.error) {
    S.roleList = r.items || [];
    const map = {};
    S.roleList.forEach(x => { map[x.key] = { name: x.name, base: x.base }; });
    S.roles = Object.assign({}, S.roles, map);
    Object.keys(S.roles).forEach(k => { ROLE_LABEL[k] = S.roles[k].name; if (!ROLE_SHORT[k]) ROLE_SHORT[k] = S.roles[k].name; });
  }
}

async function viewRoles(token) {
  if (!can('roles.manage')) { toast('برای نقش شما دسترسی «تعریف نقش و دسترسی» تعریف نشده است.', 'err'); go('#/dashboard'); return; }
  updateChrome('نقش‌ها و دسترسی‌ها', 'ساخت نقش سفارشی و تعیین دقیق دسترسی‌ها');
  $('#view').innerHTML = '<div class="loading"><span class="spinner"></span> در حال بارگذاری…</div>';
  const [r] = await Promise.all([api('/api/roles'), ensurePermMeta()]);
  if (!S.me || token !== S.navTok) return;
  if (r.error) { $('#view').innerHTML = '<div class="card"><div class="empty"><p>' + esc(r.error) + '</p></div></div>'; return; }
  const roles = r.items || [];
  S.roleList = roles;
  const rows = roles.map(x => {
    const cnt = S.permMeta ? S.permMeta.keys.filter(k => x.perms && x.perms[k]).length : '—';
    return '<tr data-role="' + esc(x.key) + '"><td class="mono"><b>' + esc(x.key) + '</b></td>' +
      '<td>' + esc(x.name) + '</td>' +
      '<td>' + esc((S.permMeta && (S.permMeta.bases.find(b => b.key === x.base) || {}).label) || x.base) + '</td>' +
      '<td>' + faNum(x.users || 0) + '</td>' +
      '<td><span class="pill ' + (x.system ? 'teal plain' : 'amber plain') + '">' + (x.system ? 'پیش‌فرض' : 'سفارشی') + '</span></td>' +
      '<td class="mini">' + faNum(cnt) + ' دسترسی فعال</td>' +
      '<td class="actions"><button class="btn sm" type="button" data-editrole>' + ic('edit') + ' ویرایش</button>' +
      (!x.system ? '<button class="btn sm danger" type="button" data-delrole ' + (x.users ? 'disabled title="به کاربر اختصاص دارد"' : '') + '>' + ic('trash') + '</button>' : '') + '</td></tr>';
  }).join('');
  $('#view').innerHTML =
    '<div class="page-title"><div><h1>نقش‌ها و دسترسی‌ها</h1><p>از میان امکانات تعریف‌شده، نقش بسازید و مشخص کنید هر نقش به چه بخش‌هایی دسترسی دارد.</p></div>' +
    '<div class="btn-row"><button class="btn" type="button" id="roleAdd">' + ic('plus') + ' نقش جدید</button></div></div>' +
    '<div class="card"><div class="tw"><table class="tbl"><thead><tr><th>کلید</th><th>نام نقش</th><th>نوع پایه</th><th>کاربران</th><th>نوع</th><th>دسترسی</th><th></th></tr></thead><tbody>' + rows + '</tbody></table></div>' +
    '<div class="card-foot"><div class="hint">نقش‌های پیش‌فرض قابل حذف نیستند اما دسترسی آن‌ها قابل تنظیم است. نقش سفارشی از «نوع پایه» خود گردش کار را به ارث می‌برد.</div></div></div>';
  $('#roleAdd').onclick = () => openRoleDialog(null);
  $$('[data-editrole]').forEach(b => b.onclick = () => {
    const tr = b.closest('tr');
    const role = roles.find(x => x.key === tr.dataset.role);
    if (role) openRoleDialog(role);
  });
  $$('[data-delrole]').forEach(b => b.onclick = async () => {
    const tr = b.closest('tr'); const key = tr.dataset.role;
    if (!confirm('نقش «' + key + '» حذف شود؟')) return;
    const x = await api('/api/roles/' + encodeURIComponent(key), { method: 'DELETE' });
    if (x.error) { toast(x.error, 'err'); return; }
    toast('نقش حذف شد.', 'ok');
    await ensureRoleListRefresh();
    route();
  });
}


/* --------------------------------------------------------------------------
   واحدهای سازمانی
   -------------------------------------------------------------------------- */
function unitRowHTML(u) {
  const builtin = ['qc', 'rd', 'se'].indexOf(u.key) >= 0;
  return '<tr data-ukey="' + esc(u.key || '') + '">' +
    '<td><input class="table-input unit-key mono" value="' + esc(u.key || '') + '" placeholder="مثلاً lab2" ' + (builtin ? 'disabled' : '') + '></td>' +
    '<td><input class="table-input unit-name" value="' + esc(u.name || '') + '" placeholder="نام نمایشی واحد"></td>' +
    '<td><select class="table-input unit-base">' +
    [['qc', 'QC (کنترل کیفیت)'], ['rd', 'R&D (تحقیق و توسعه)'], ['se', 'مهندسی فروش']]
      .map(b => '<option value="' + b[0] + '"' + ((u.base || 'qc') === b[0] ? ' selected' : '') + '>' + esc(b[1]) + '</option>').join('') +
    '</select></td>' +
    '<td><span class="pill ' + (builtin ? 'teal plain' : 'amber plain') + '">' + (builtin ? 'پیش‌فرض' : 'سفارشی') + '</span></td>' +
    '<td><button class="btn sm danger" type="button" data-delunit ' + (builtin ? 'disabled title="واحد پیش‌فرض قابل حذف نیست"' : '') + '>' + ic('trash') + '</button></td></tr>';
}
async function viewUnits(token) {
  if (!can('units.manage')) { toast('برای نقش شما دسترسی «مدیریت واحدهای سازمانی» تعریف نشده است.', 'err'); go('#/dashboard'); return; }
  updateChrome('واحدهای سازمانی', 'افزودن واحد مشتریان؛ واحد انتخاب‌شده در فرم ثبت‌نام و درخواست جدید ظاهر می‌شود');
  $('#view').innerHTML = '<div class="loading"><span class="spinner"></span> در حال بارگذاری…</div>';
  const r = await api('/api/units');
  if (!S.me || token !== S.navTok) return;
  if (r.error) { $('#view').innerHTML = '<div class="card"><div class="empty"><p>' + esc(r.error) + '</p></div></div>'; return; }
  const items = r.items || [];
  S.units = items;
  $('#view').innerHTML =
    '<div class="page-title"><div><h1>واحدهای سازمانی</h1><p>این واحدها در فرم «ثبت‌نام مشتری» و «ایجاد کاربر» قابل انتخاب هستند. واحد هر مشتری به‌صورت خودکار در درخواست جدید او ثبت می‌شود.</p></div>' +
    '<div class="btn-row"><button class="btn ghost" type="button" id="unitAdd">' + ic('plus') + ' واحد جدید</button>' +
    '<button class="btn" type="button" id="unitSave">' + ic('check') + ' ذخیره تغییرات</button></div></div>' +
    '<div class="card"><div class="tw"><table class="tbl"><thead><tr><th>کلید</th><th>نام واحد</th><th>نوع پایه (گردش کار)</th><th>نوع</th><th></th></tr></thead>' +
    '<tbody id="unitRows">' + items.map(unitRowHTML).join('') + '</tbody></table></div>' +
    '<div class="card-foot"><div class="hint">کلید واحد در شماره درخواست خودکار استفاده می‌شود؛ مثلاً واحد <span class="mono">qc</span> شماره‌هایی مثل <span class="mono">QC-۱۴۰۵-۰۰۰۱</span> می‌سازد. سه واحد پیش‌فرض قابل حذف نیستند.</div></div></div>';
  $('#unitAdd').onclick = () => $('#unitRows').insertAdjacentHTML('beforeend', unitRowHTML({ key: '', name: '', base: 'qc' }));
  $('#unitRows').addEventListener('click', e => {
    const b = e.target.closest('[data-delunit]');
    if (b && !b.disabled) b.closest('tr').remove();
  });
  $('#unitSave').onclick = async () => {
    const out = [];
    let bad = '';
    $$('#unitRows tr').forEach(tr => {
      const key = tr.querySelector('.unit-key').value.trim().toLowerCase();
      const name = tr.querySelector('.unit-name').value.trim();
      const base = tr.querySelector('.unit-base').value;
      if (!key || !name) { bad = 'کلید و نام همه واحدها الزامی است.'; return; }
      out.push({ key: key, name: name, base: base });
    });
    if (bad) { toast(bad, 'err'); return; }
    const x = await api('/api/units', { method: 'PUT', body: { items: out } });
    if (x.error) { toast(x.error, 'err'); return; }
    S.units = x.items || out;
    toast('واحدهای سازمانی ذخیره شد.', 'ok');
    await loadCommon();
    route();
  };
}


/* --------------------------------------------------------------------------
   تعریف آزمون‌ها
   -------------------------------------------------------------------------- */
function catalogRow(c) {
  return '<tr>' +
    '<td><input class="table-input cat-name" value="' + esc(c.n || '') + '" placeholder="نام آزمون"></td>' +
    '<td><input class="table-input cat-sci" value="' + esc(c.sci || '') + '" placeholder="نام علمی"></td>' +
    '<td><input class="table-input cat-abbr narrow" value="' + esc(c.abbr || '') + '" placeholder="RHEO"></td>' +
    '<td><input class="table-input cat-std" value="' + esc(c.std || '') + '" placeholder="ASTM…"></td>' +
    '<td><input class="table-input cat-unit narrow" value="' + esc(c.unit || '') + '" placeholder="MPa"></td>' +
    '<td><input class="table-input cat-params" value="' + esc((c.params || []).join('، ')) + '" placeholder="با ویرگول جدا کنید"></td>' +
    '<td><input class="table-input cat-env" value="' + esc(c.env || '') + '" placeholder="23±2°C"></td>' +
    '<td><input class="table-input cat-unc narrow" value="' + esc(c.unc || '') + '" placeholder="±2%"></td>' +
    '<td><input class="table-input cat-range" value="' + esc(c.range || '') + '" placeholder="5–80"></td>' +
    '<td><input class="table-input cat-formula" value="' + esc(c.formula || '') + '" placeholder="mean / sum / max / min"></td>' +
    '<td><input class="table-input cat-cost narrow" type="number" min="0" step="1000" value="' + esc(c.cost || 0) + '"></td>' +
    '<td style="text-align:center"><input type="checkbox" class="cat-iso" ' + (c.iso ? 'checked' : '') + '></td>' +
    '<td><button class="btn sm danger" type="button" data-delrow>' + ic('trash') + '</button></td></tr>';
}
async function viewCatalog(token) {
  if (!can('catalog.manage')) { toast('برای نقش شما دسترسی «تعریف آزمون‌ها» تعریف نشده است.', 'err'); go('#/dashboard'); return; }
  updateChrome('تعریف آزمون‌ها', 'کاتالوگ آزمون‌ها، نام علمی، استاندارد، پارامترها، عدم قطعیت، محدوده پذیرش و هزینه');
  $('#view').innerHTML = '<div class="loading"><span class="spinner"></span> در حال بارگذاری…</div>';
  const r = await api('/api/catalog');
  if (!S.me || token !== S.navTok) return;
  if (r.error) { $('#view').innerHTML = '<div class="card"><div class="empty"><p>' + esc(r.error) + '</p></div></div>'; return; }
  const items = r.items || [];
  $('#view').innerHTML =
    '<div class="page-title"><div><h1>تعریف آزمون‌ها</h1><p>این کاتالوگ در فرم ثبت درخواست و صفحه ثبت نتیجه استفاده می‌شود. تغییرات روی درخواست‌های قبلی اثر ندارد.</p></div>' +
    '<div class="btn-row"><button class="btn ghost" type="button" id="catAdd">' + ic('plus') + ' افزودن آزمون</button>' +
    '<button class="btn" type="button" id="catSave">' + ic('check') + ' ذخیره تغییرات</button></div></div>' +
    '<div class="card"><div class="tw"><table class="tbl nowrap-head"><thead><tr><th>نام آزمون</th><th>نام علمی</th><th>عنوان اختصاری</th><th>استاندارد</th><th>واحد</th><th>پارامترها</th><th>شرایط محیطی</th><th>عدم قطعیت</th><th>محدوده پذیرش</th><th>فرمول نتیجه</th><th>هزینه (ریال)</th><th>ISO 17025</th><th></th></tr></thead>' +
    '<tbody id="catRows">' + (items.map(catalogRow).join('') || '<tr><td colspan="13"><div class="empty"><p>آزمونی تعریف نشده است. «افزودن آزمون» را بزنید.</p></div></td></tr>') + '</tbody></table></div>' +
    '<div class="card-foot"><div class="hint">نام آزمون باید یکتا باشد. پارامترها را با ویرگول فارسی یا انگلیسی جدا کنید؛ اگر خالی باشد، نتیجه تک‌عددی ثبت می‌شود. فرمول می‌تواند mean / sum / max / min یا عبارتی از نام پارامترها باشد (مثلاً (F.T+S.T)/2).</div></div></div>';

  $('#catAdd').onclick = () => {
    const tbody = $('#catRows');
    if (tbody.querySelector('.empty')) tbody.innerHTML = '';
    tbody.insertAdjacentHTML('beforeend', catalogRow({}));
  };
  $('#catRows').addEventListener('click', e => {
    const b = e.target.closest('[data-delrow]');
    if (b) b.closest('tr').remove();
  });
  $('#catSave').onclick = async () => {
    const rows = $$('#catRows tr');
    const out = [];
    let bad = false;
    rows.forEach(tr => {
      const name = tr.querySelector('.cat-name');
      if (!name) return;
      const n = name.value.trim();
      if (!n) { bad = true; return; }
      out.push({
        n: n,
        sci: tr.querySelector('.cat-sci').value.trim(),
        abbr: tr.querySelector('.cat-abbr').value.trim(),
        std: tr.querySelector('.cat-std').value.trim(),
        unit: tr.querySelector('.cat-unit').value.trim(),
        params: tr.querySelector('.cat-params').value.split(/[,،]/).map(x => x.trim()).filter(Boolean),
        env: tr.querySelector('.cat-env').value.trim(),
        unc: tr.querySelector('.cat-unc').value.trim(),
        range: tr.querySelector('.cat-range').value.trim(),
        formula: tr.querySelector('.cat-formula').value.trim(),
        cost: Number(tr.querySelector('.cat-cost').value) || 0,
        iso: tr.querySelector('.cat-iso').checked
      });
    });
    if (bad) { toast('نام آزمون برای همه ردیف‌ها الزامی است.', 'err'); return; }
    const x = await api('/api/catalog', { method: 'PUT', body: { items: out } });
    if (x.error) { toast(x.error, 'err'); return; }
    S.cat = out;
    toast('کاتالوگ آزمون‌ها ذخیره شد.', 'ok');
    await loadCommon();
    route();
  };
}

/* --------------------------------------------------------------------------
   حساب کاربری
   -------------------------------------------------------------------------- */
async function viewProfile(token) {
  updateChrome('حساب کاربری', 'مشخصات، نام کاربری و امنیت حساب شما');
  const u = S.me;
  $('#view').innerHTML =
    '<div class="page-title"><div><h1>حساب کاربری</h1><p>مشخصات خود را ویرایش کنید و در صورت نیاز نام کاربری یا رمز عبور را تغییر دهید.</p></div></div>' +
    '<div class="grid2"><div class="stack">' +
    '<div class="card"><div class="card-head"><h2>مشخصات</h2></div><div class="card-body">' +
    '<form id="profileForm" class="form-grid two">' +
    '<div class="field"><label for="p_u">نام کاربری</label><input id="p_u" class="mono" value="' + esc(u.u) + '" autocomplete="off"></div>' +
    '<div class="field"><label>نقش</label><input value="' + esc(roleName(u.role)) + '" disabled></div>' +
    '<div class="field"><label>واحد سازمانی</label><input value="' + esc(u.unitName || '—') + '" disabled></div>' +
    '<div class="field"><label for="p_name">نام و نام خانوادگی / شرکت <span class="req">*</span></label><input id="p_name" value="' + esc(u.name) + '"></div>' +
    '<div class="field"><label for="p_email">ایمیل</label><input id="p_email" type="email" value="' + esc(u.email || '') + '"></div>' +
    '<div class="field span2"><label for="p_old">رمز فعلی (فقط برای تغییر نام کاربری)</label><input id="p_old" type="password" autocomplete="current-password"></div>' +
    '<div class="span2 hint">اگر نام کاربری را تغییر دهید، همه درخواست‌ها، پیام‌ها و سابقه‌های مرتبط به‌طور خودکار به نام جدید منتقل می‌شوند. برای این کار رمز فعلی لازم است.</div>' +
    '<div class="span2 btn-row" style="justify-content:flex-end"><button class="btn" type="submit">' + ic('check') + ' ذخیره مشخصات</button></div>' +
    '</form></div></div>' +
    '<div class="card"><div class="card-head"><h2>تغییر رمز عبور</h2></div><div class="card-body">' +
    '<form id="passForm" class="form-grid two">' +
    '<div class="field"><label for="c_old">رمز فعلی</label><input id="c_old" type="password" autocomplete="current-password"></div>' +
    '<div class="field"><label for="c_new">رمز جدید (حداقل ۸ کاراکتر)</label><input id="c_new" type="password" autocomplete="new-password"></div>' +
    '<div class="field"><label for="c_new2">تکرار رمز جدید</label><input id="c_new2" type="password" autocomplete="new-password"></div>' +
    '<div class="field"><label>&nbsp;</label><button class="btn" type="submit">' + ic('lock') + ' تغییر رمز</button></div>' +
    '</form></div></div></div>' +
    '<div class="stack"><div class="card"><div class="card-head"><h2>اطلاعات حساب</h2></div><div class="card-body">' +
    '<div class="small"><b>نام کاربری:</b> <span class="mono">' + esc(u.u) + '</span></div>' +
    '<div class="small mt8"><b>نقش:</b> ' + esc(roleName(u.role)) + '</div>' +
    '<div class="small mt8"><b>واحد سازمانی:</b> ' + esc(u.unitName || '—') + '</div>' +
    '<div class="small mt8"><b>تاریخ ایجاد:</b> ' + fmtDate(u.created_at) + '</div>' +
    '<div class="small mt8"><b>وضعیت:</b> ' + (u.active ? '<span class="pill green">فعال</span>' : '<span class="pill gray">غیرفعال</span>') + '</div>' +
    '<hr class="hr"><button class="btn danger" type="button" id="profileOut">' + ic('logout') + ' خروج از حساب</button>' +
    '</div></div>' +
    '<div class="card"><div class="card-head"><h2>راهنما</h2></div><div class="card-body"><p class="small muted mb0">' +
    (isCust() ? 'برای پیگیری درخواست‌ها از کارتابل و برای مشاهده نتایج از بخش «نتایج و بایگانی» استفاده کنید.'
      : 'اعلان‌های اقدامات جدید را از زنگ بالای صفحه و صفحه اعلان‌ها دنبال کنید.') +
    '</p></div></div></div></div>';

  $('#profileForm').onsubmit = async e => {
    e.preventDefault();
    const body = { name: val('#p_name'), email: val('#p_email'), u: val('#p_u') };
    if (!body.u.trim()) { toast('نام کاربری نمی‌تواند خالی باشد.', 'err'); return; }
    if (body.u !== S.me.u) {
      if (!val('#p_old')) { toast('برای تغییر نام کاربری، رمز فعلی را وارد کنید.', 'err'); return; }
      body.old = val('#p_old');
    }
    const x = await api('/api/profile', { method: 'PUT', body: body });
    if (x.error) { toast(x.error, 'err'); return; }
    S.me = Object.assign({}, S.me, x.user);
    toast('مشخصات ذخیره شد.', 'ok');
    renderShell();
    route();
  };
  $('#passForm').onsubmit = async e => {
    e.preventDefault();
    if (val('#c_new') !== val('#c_new2')) { toast('تکرار رمز جدید یکسان نیست.', 'err'); return; }
    const x = await api('/api/password', { method: 'POST', body: { old: val('#c_old'), new: val('#c_new') } });
    if (x.error) { toast(x.error, 'err'); return; }
    toast('رمز عبور تغییر کرد.', 'ok');
    $('#c_old').value = ''; $('#c_new').value = ''; $('#c_new2').value = '';
  };
  $('#profileOut').onclick = logout;
}

/* --------------------------------------------------------------------------
   راه‌اندازی
   -------------------------------------------------------------------------- */
window.addEventListener('hashchange', () => { route(); });

(async function boot() {
  try {
    const [r, un] = await Promise.all([api('/api/me'), api('/api/units')]);
    if (un && Array.isArray(un.items)) S.units = un.items;
    if (r && r.user) {
      S.me = r.user; S.csrf = r.csrf || '';
      applyMe(r);
      if (S.me.must_change) { renderForce(); return; }
      await loadCommon();
      renderShell();
      if (!location.hash || location.hash === '#') location.hash = '#/dashboard';
      else route();
      startPoll();
    } else {
      renderAuth();
    }
  } catch (e) {
    console.error(e);
    app.innerHTML = '<div class="card" style="max-width:520px;margin:8vh auto"><div class="empty"><div class="big">' + ic('alert') + '</div>' +
      '<p>بارگذاری سامانه ممکن نشد. اتصال سرور را بررسی کنید.</p><button class="btn" type="button" id="bootRetry">تلاش مجدد</button></div></div>';
    const b = document.getElementById('bootRetry');
    if (b) b.onclick = () => location.reload();
  }
})();



