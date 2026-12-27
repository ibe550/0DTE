const NA = 'N/A';
const $ = (id) => document.getElementById(id);
// setTone으로 붙이는 모든 색상 클래스는 여기 있어야 다음 호출에서 제거된다.
// (quotes.js 금리 보합 text-slate-400 누락 시 색상 충돌이 남았던 버그)
const TONES = ['text-emerald-400', 'text-rose-400', 'text-slate-200', 'text-slate-300', 'text-slate-400', 'text-slate-500', 'text-amber-400'];
const isNum = (v) => typeof v === 'number' && isFinite(v);

function setText(id, v, fallback = NA) {
    const el = $(id);
    if (el) el.innerText = (v === null || v === undefined || v === '') ? fallback : v;
}

function setTone(id, cls) {
    const el = $(id);
    if (!el) return;
    el.classList.remove(...TONES);
    el.classList.add(cls);
}

const toneOf = (v) => (!isNum(v) ? 'text-slate-500' : (v > 0 ? 'text-emerald-400' : (v < 0 ? 'text-rose-400' : 'text-slate-300')));
const toneByName = (t) => (t === 'bull' ? 'text-emerald-400' : (t === 'bear' ? 'text-rose-400' : 'text-slate-300'));
const fmt = (v, d = 2) => (isNum(v) ? v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }) : NA);
// 반올림 결과가 0이면 부호를 붙이지 않는다 (+0.00/-0.00 방지)
const sgn = (v, d = 2) => {
    if (!isNum(v)) return NA;
    const fixed = v.toFixed(d);
    if (parseFloat(fixed) === 0) return (0).toFixed(d);
    return `${v > 0 ? '+' : ''}${fixed}`;
};
const srcShort = (s) => (!s ? NA : String(s).replace('Charles Schwab', 'Schwab').replace('Yahoo Finance', 'Yahoo'));

function escapeHtml(s) {
    if (s === null || s === undefined) return '';
    return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// AbortController 타임아웃 fetch (감사 S7). controller를 넘기면 호출부가 이전 요청을 직접 취소할 수 있다.
function fetchWithTimeout(url, options, timeoutMs, controller) {
    const ctrl = controller || new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs || 15000);
    const opts = Object.assign({}, options || {}, { signal: ctrl.signal });
    return fetch(url, opts).finally(() => clearTimeout(timer));
}

function updateClock() {
    const el = $('current-clock');
    if (!el) return;
    const now = new Date();
    // hourCycle h23 + ^24: 보정: 자정 구간 24:xx 표기 방지 (cvd.js와 동일)
    const t = now.toLocaleTimeString('en-US', { timeZone: 'America/New_York', hour12: false, hourCycle: 'h23' }).replace(/^24:/, '00:');
    el.innerText = t + ' ET';
}
setInterval(updateClock, 1000);
updateClock();
