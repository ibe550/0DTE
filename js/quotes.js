
// ─────────────────────────────────────────────────────────────
// Schwab 우선 · CNBC 폴백 (히스테리시스로 소스 깜빡임 방지)
//  - schwab 모드: 백엔드가 2회 연속 실패(≈10초)해야 CNBC로 전환
//  - cnbc 모드: 백엔드가 3회 연속 성공(≈15초)해야 Schwab으로 복귀
//  - 전환 시 상단(#schwab-status-line)에 안내 문구 표시
// ─────────────────────────────────────────────────────────────
const DUAL_SRC = ['es', 'wti', 'brent'];
const DUAL_LABEL = { es: 'ES', wti: 'WTI', brent: 'BRENT' };
const symMode = { es: 'schwab', wti: 'schwab', brent: 'schwab' };
const symMiss = { es: 0, wti: 0, brent: 0 };
const symHit = { es: 0, wti: 0, brent: 0 };
const MISS_TO_FALLBACK = 2;
const HIT_TO_RECOVER = 3;

// 전역 의존성 가드 — utils.js 로드 순서가 어긋나도 차트/알림이 통째로 죽지 않게
const _esc = (s) => (typeof escapeHtml === 'function')
    ? escapeHtml(s)
    : String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const _fetchT = (url, opts, ms) => {
    if (typeof fetchWithTimeout === 'function') return fetchWithTimeout(url, opts, ms);
    // utils.js가 없어도 타임아웃은 지킨다 — 안 그러면 응답이 멈출 때
    // _cnbcInFlight가 영구 true로 고착돼 CNBC 폴링이 죽는다.
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), ms || 15000);
    return fetch(url, Object.assign({}, opts || {}, { signal: ctrl.signal }))
        .finally(() => clearTimeout(timer));
};

// CNBC 폴백 실제 상태 — 안내 문구가 거짓이 되지 않게 추적
// _cnbcOk: null=아직 결과 없음(대기), true=최근 성공, false=최근 실패
let _cnbcOk = null;
const _cnbcMissing = { es: false, wti: false, brent: false }; // 최근 응답에서 빠진 이중 소스 종목

function refreshSourceNotice() {
    const line = $('schwab-status-line');
    if (!line) return;
    const fb = DUAL_SRC.filter(s => symMode[s] === 'cnbc');
    const showing = fb.filter(s => _cnbcOk === true && !_cnbcMissing[s]);
    const failed = fb.filter(s => _cnbcOk === false || (_cnbcOk === true && _cnbcMissing[s]));
    const pending = fb.filter(s => _cnbcOk === null);
    const parts = [];
    if (showing.length) {
        // CNBC는 연속 선물(@SP.1 등)이라 롤오버 주간에는 Schwab 근월물과 기준 월물이 다를 수 있음
        parts.push(`CNBC 데이터로 표시 중: ${showing.map(s => DUAL_LABEL[s]).join(' · ')} (연속 선물 기준 — 롤오버 주간에는 월물 차이로 가격이 튈 수 있음)`);
    }
    if (pending.length) parts.push(`CNBC 폴백 대기 중: ${pending.map(s => DUAL_LABEL[s]).join(' · ')}`);
    if (failed.length) parts.push(`CNBC 폴백 실패(값 없음): ${failed.map(s => DUAL_LABEL[s]).join(' · ')}`);
    const fbTxt = parts.join(' / ');
    if (window.__schwabOk === false) {
        line.classList.remove('hidden');
        line.innerText = fbTxt ? `⚠ ${window.__schwabMsg} → ${fbTxt}` : `⚠ ${window.__schwabMsg}`;
    } else if (fbTxt) {
        line.classList.remove('hidden');
        line.innerText = `⚠ Schwab 데이터를 받지 못해 ${fbTxt}`;
    } else {
        line.classList.add('hidden');
        line.innerText = '';
    }
}

// ─────────────────────────────────────────────────────────────
// IV Rank 표시 (6) — 크레딧 매도 타이밍 잣대 (높을수록 프리미엄 비쌈)
function renderIvRank(iv) {
    const el = document.getElementById('iv-rank-val');
    if (!el) return;
    if (!iv || !isNum(iv.rank)) {
        el.innerText = iv && iv.note ? iv.note : 'IVR --';
        el.className = 'text-slate-500 text-[9px] sm:text-[10px]';
        el.title = 'IV Rank (1년) — 데이터 적립 중';
        return;
    }
    const r = iv.rank;
    el.innerText = `IVR ${r}%`;
    // 툴팁은 숫자값이 확인된 항목만 넣는다 (undefined 노출 방지)
    const tip = [`IV Rank (1년) ${r}%`];
    if (isNum(iv.vix)) tip.push(`VIX ${iv.vix}`);
    if (isNum(iv.lo) && isNum(iv.hi)) tip.push(`범위 ${iv.lo}~${iv.hi}`);
    if (isNum(iv.days)) tip.push(`${iv.days}일`);
    el.title = tip.join(' · ');
    el.className = 'text-[9px] sm:text-[10px] font-bold ' + (r >= 50 ? 'text-amber-300' : (r >= 25 ? 'text-slate-300' : 'text-slate-500'));
}


function renderQuote(pfx, q, opts = {}) {
    // CNBC에서 직접 받아오는 종목들은 백엔드가 빈 값(null)을 보내도 N/A로 지우지 않도록 보호
    if (pfx === 'mag7' || pfx === 'mags' || pfx === 'uso') return;

    // Schwab/CNBC 이중 소스 종목: 히스테리시스로 표시 소스 고정 (깜빡임 방지)
    if (DUAL_SRC.includes(pfx)) {
        const ok = q && isNum(q.price);
        if (symMode[pfx] === 'schwab') {
            if (!ok) {
                symMiss[pfx]++;
                if (symMiss[pfx] >= MISS_TO_FALLBACK) {
                    symMode[pfx] = 'cnbc';
                    symMiss[pfx] = 0; symHit[pfx] = 0;
                    refreshSourceNotice();
                    // 진행 중인 CNBC 요청이 있어도 전환 직후 강제 재요청을 큐잉 (공백 방지)
                    if (typeof fetchCnbcMacroQuotes === 'function') fetchCnbcMacroQuotes(true);
                }
                return; // 1회성 실패는 기존 표시 유지
            }
            symMiss[pfx] = 0;
        } else {
            // cnbc 모드: 백엔드가 연속 3회 유효해야 Schwab으로 복귀
            if (ok) {
                symHit[pfx]++;
                if (symHit[pfx] < HIT_TO_RECOVER) return;
                symMode[pfx] = 'schwab';
                symHit[pfx] = 0; symMiss[pfx] = 0;
                refreshSourceNotice();
            } else {
                symHit[pfx] = 0;
                return;
            }
        }
    }

    if (!q) {
        setText(pfx + '-price', NA); setText(pfx + '-change', NA); setText(pfx + '-source', NA);
        setTone(pfx + '-price', 'text-slate-500'); setTone(pfx + '-change', 'text-slate-500');
        return;
    }
    setText(pfx + '-price', fmt(q.price, 2));
    const dir = isNum(q.change) ? (opts.invert ? -q.change : q.change) : null; // -null은 -0이라 결측이 보합 색으로 둔갑함
    const chg = isNum(q.change) ? `${sgn(q.change)}${opts.pct && isNum(q.change_pct) ? ` (${sgn(q.change_pct)}%)` : ''}` : NA;
    setText(pfx + '-change', chg);
    setTone(pfx + '-price', toneOf(dir));
    setTone(pfx + '-change', toneOf(dir));
    const s = $(pfx + '-source');
    if (s) { s.innerText = srcShort(q.source); s.title = q.source || ''; }

}

function renderRsi(r) {
    const badge = $('dir-rsi-badge');
    if (!badge || !r || !isNum(r.val)) {
        if (badge) badge.classList.add('hidden');
        return;
    }
    badge.classList.remove('hidden');
    const val = r.val.toFixed(1);
    let statusText = '중립', colorCls = 'bg-slate-800 text-slate-300 border-slate-700';
    if (r.val >= 70) { statusText = '과매수'; colorCls = 'bg-rose-950/90 text-rose-300 border-rose-800/80 animate-pulse'; }
    else if (r.val <= 30) { statusText = '과매도'; colorCls = 'bg-emerald-950/90 text-emerald-300 border-emerald-800/80 animate-pulse'; }
    else if (r.val >= 55) { statusText = '상승'; colorCls = 'bg-amber-950/70 text-amber-300 border-amber-800/60'; }
    else if (r.val <= 45) { statusText = '하락'; colorCls = 'bg-indigo-950/70 text-indigo-300 border-indigo-800/80'; }
    badge.className = `whitespace-nowrap shrink-0 font-mono px-1.5 py-0.5 rounded font-bold border ${colorCls} text-[10px] sm:text-xs lg:text-sm`;
    // 시간봉은 백엔드가 실제 계산한 기준(r.source)을 표시한다.
    // CVD 선택값(window.currentCvdTf)을 읽으면 클릭 직후·초기 로딩 때 실제 기준과 어긋난다.
    const m = typeof r.source === 'string' ? r.source.match(/\b(1H|1m|5m|10m|15m|30m)\b/) : null;
    // 정규장 외에는 SPX RSI가 직전 종가에 멈춰 있다 — 배지에 기준을 밝힌다
    const basis = (typeof r.basis_note === 'string' && r.basis_note)
        ? ` · ${r.basis_note.replace(/ 기준$/, '')}` : ''; // 배지는 짧게, 전체 문구는 title·요약에
    badge.innerText = (m ? `RSI ${val} (${statusText}) · ${m[1]}` : `RSI ${val} (${statusText})`) + basis;
    badge.title = [r.source, r.basis_note].filter(Boolean).join(' · ');
}

// RSI 차트 (2026-11-27, James 요청 — 전화기 TradingView RSI 패널 수준).
// SPY 5분봉 RSI-14 선 + 14일 이동평균(노란선) + 30/70 기준선 + 과매도/과매수 음영.
// CVD 차트와 같은 SVG 방식이라 리소스 추가 없음. 데이터 없으면 숨김.
let _lastRsiChart = null;
let _rsiResizeTimer = null;
window.addEventListener('resize', () => {
    if (!_lastRsiChart) return;
    clearTimeout(_rsiResizeTimer);
    _rsiResizeTimer = setTimeout(() => renderRsiChart(_lastRsiChart), 150);
});
function renderRsiChart(rc) {
    const wrap = $('rsi-chart-wrap');
    const path = $('rsi-chart-path');
    const maPath = $('rsi-chart-ma-path');
    const valEl = $('rsi-chart-val');
    const xEl = $('rsi-chart-x');
    const vGrid = $('rsi-chart-vgrid');
    const divG = $('rsi-chart-div');
    if (!wrap || !path) return;
    const s = (rc && Array.isArray(rc.series)) ? rc.series : [];
    if (s.length < 2) {
        _lastRsiChart = null; // resize 때 숨긴 과거 차트가 되살아나지 않게
        // 숨길 때 이전 선·라벨·현재값이 남지 않게 전부 비운다
        wrap.classList.add('hidden');
        path.setAttribute('d', '');
        if (maPath) maPath.setAttribute('d', '');
        if (divG) while (divG.firstChild) divG.removeChild(divG.firstChild);
        if (vGrid) vGrid.innerHTML = '';
        if (xEl) xEl.innerHTML = '';
        if (valEl) { valEl.textContent = '--'; valEl.className = 'text-[10px] sm:text-xs font-mono font-bold text-slate-500'; }
        return;
    }
    wrap.classList.remove('hidden');
    // viewBox 폭은 SVG에서 읽는다 (하드코딩 금지). 좌표: x 35~폭-5, y = 110 - RSI.
    const svg = $('rsi-chart-svg');
    const vbW = (svg && svg.viewBox && svg.viewBox.baseVal && svg.viewBox.baseVal.width) || 500;
    const vbH = (svg && svg.viewBox && svg.viewBox.baseVal && svg.viewBox.baseVal.height) || 120;
    const x0 = 35, x1 = vbW - 5, yOf = (v) => 110 - Math.max(0, Math.min(100, v));
    const step = (x1 - x0) / (s.length - 1);
    // null 구간은 선을 끊는다 (직선으로 건너뛰어 잇지 않음)
    const buildPath = (arr) => {
        let d = '', pen = false;
        for (let i = 0; i < arr.length && i < s.length; i++) {
            if (!isNum(arr[i])) { pen = false; continue; }
            const x = (x0 + step * i).toFixed(1), y = yOf(arr[i]).toFixed(1);
            d += (pen ? ` L ${x} ${y}` : `M ${x} ${y}`);
            pen = true;
        }
        return d;
    };
    path.setAttribute('d', buildPath(s));
    // 이동평균선 (14봉 SMA, TradingView 노란선과 같은 기준).
    // 백엔드가 전체 RSI 시리즈로 계산해서 보내주면 차트 처음부터 그릴 수 있다.
    // (표시 구간만으로 계산하면 앞 14봉이 비어서 늦게 시작한다 — 2026-11-28 수정)
    if (maPath) {
        const ma = (rc && Array.isArray(rc.ma)) ? rc.ma : null;
        if (ma) {
            maPath.setAttribute('d', buildPath(ma));
        } else {
            // 구버전 백엔드 fallback: 표시 구간만으로 계산 (앞 14봉 빔).
            const calc = s.map((_, i) => {
                if (i < 13) return null;
                let sum = 0;
                for (let j = i - 13; j <= i; j++) { if (!isNum(s[j])) return null; sum += s[j]; }
                return sum / 14;
            });
            maPath.setAttribute('d', buildPath(calc));
        }
    }
    // SPY 가격선 제거 (2026-12-01 James: 이 흰색선은 필요없음 — 가격선 자체가 RSI 차트에 안 맞음).
    // 백엔드가 보내는 rc.prices는 무시한다.
    // RSI 다이버전스 라벨 (Bull/Bear, 2026-11-29). 차트 표시만, 거래·알림 영향 없음.
    if (divG) {
        // SVG 네임스페이스로 만든다 (innerHTML은 SVG에서 동작이 불안정).
        const NS = 'http://www.w3.org/2000/svg';
        while (divG.firstChild) divG.removeChild(divG.firstChild);
        const divs = (rc && Array.isArray(rc.divergences)) ? rc.divergences : [];
        const placed = []; // 이미 놓인 라벨 위치 (겹침 방지)
        for (const dv of divs) {
            if (typeof dv.idx !== 'number' || dv.idx < 0 || dv.idx >= s.length || !isNum(s[dv.idx])) continue;
            const x = x0 + step * dv.idx;
            // 점은 RSI 선 위에 찍는다 (가격 피벗 기준 dv.rsi가 아니라 차트 시리즈 값)
            const y = yOf(s[dv.idx]);
            const isBull = dv.type === 'bull';
            const color = isBull ? '#22c55e' : '#f43f5e';
            // 피벗 점 표시.
            const dot = document.createElementNS(NS, 'circle');
            dot.setAttribute('cx', x.toFixed(1));
            dot.setAttribute('cy', y.toFixed(1));
            dot.setAttribute('r', '2.5');
            dot.setAttribute('fill', color);
            divG.appendChild(dot);
            // 라벨 (Bull은 저점 아래, Bear는 고점 위). SVG 밖으로 안 나가게 클램프.
            let ly = Math.max(10, Math.min(vbH - 8, isBull ? y + 14 : y - 8));
            const lx = Math.max(45, Math.min(vbW - 45, x));
            // 가까운 라벨끼리 겹치면 위/아래로 한 줄씩 비켜 놓는다
            for (let guard = 0; guard < 4; guard++) {
                const clash = placed.some(p => Math.abs(p.x - lx) < 36 && Math.abs(p.y - ly) < 12);
                if (!clash) break;
                ly = Math.max(10, Math.min(vbH - 8, ly + (isBull ? 12 : -12)));
            }
            placed.push({ x: lx, y: ly });
            const t = document.createElementNS(NS, 'text');
            t.setAttribute('x', lx.toFixed(1));
            t.setAttribute('y', ly.toFixed(1));
            t.setAttribute('fill', color);
            t.setAttribute('font-size', '10');
            t.setAttribute('font-weight', 'bold');
            t.setAttribute('text-anchor', 'middle');
            t.textContent = isBull ? 'Bull' : 'Bear';
            divG.appendChild(t);
        }
    }
    // 현재값 + 상태 색.
    const cur = s[s.length - 1];
    if (valEl && !isNum(cur)) {
        valEl.textContent = '--';
        valEl.className = 'text-[10px] sm:text-xs font-mono font-bold text-slate-500';
    } else if (valEl && isNum(cur)) {
        valEl.textContent = `RSI ${cur.toFixed(1)}` + (cur >= 70 ? ' (과매수)' : cur <= 30 ? ' (과매도)' : '');
        valEl.className = 'text-[10px] sm:text-xs font-mono font-bold ' +
            (cur >= 70 ? 'text-rose-300' : cur <= 30 ? 'text-emerald-300' : 'text-violet-300');
    }
    // x축 시간 라벨 — 1시간 간격 (2026-11-30 James 요청: 30분은 PC에서 늘어나 보이고 너무 촘촘함).
    // 한 줄로 표시 (1시간 간격이면 전화기 폭에서도 겹치지 않음).
    const times = (rc && Array.isArray(rc.times)) ? rc.times : [];
    // 날짜 경계: 시각이 거꾸로 가는 지점(예: 23:55 → 00:00)이 다음 날 시작
    const dayBreak = new Set();
    for (let i = 1; i < s.length; i++) {
        if (times[i] && times[i - 1] && times[i] < times[i - 1]) dayBreak.add(i);
    }
    const sel = [];
    for (let i = 0; i < s.length; i++) {
        const t = times[i] || '';
        if (!(t.endsWith(':00') || dayBreak.has(i))) continue;
        // 날짜 경계(↷09:30)와 다음 정각(10:00)처럼 너무 가까우면 겹친다 — 최소 8봉 간격, 경계 라벨 우선
        const prev = sel[sel.length - 1];
        if (prev !== undefined && i - prev < 8) {
            if (dayBreak.has(i) && !dayBreak.has(prev)) sel[sel.length - 1] = i;
            continue;
        }
        sel.push(i);
    }
    // 처음/마지막은 가장 가까운 시간 라벨과 40분(8봉) 이상 떨어졌을 때만 포함 (겹침 방지).
    if (sel.length === 0 || sel[0] - 0 >= 8) sel.unshift(0);
    const last = s.length - 1;
    if (sel.length === 0 || last - sel[sel.length - 1] >= 8) sel.push(last);
    // 세로 흰색 점선 그리드 (2026-12-01 James 요청 — 거래량 차트처럼, 시간대를 알기 쉽게).
    // 거래량 차트와 같은 스타일: stroke rgba(71,85,105,0.35), dasharray 2,3.
    // 시간 라벨과 같은 위치(sel)에 그려서 선을 따라 내려가면 시간이 바로 보임.
    // (xEl이 없어도 그리드는 갱신한다)
    if (vGrid) {
        vGrid.innerHTML = sel.map(i => {
            const x = (x0 + step * i).toFixed(1);
            const stroke = dayBreak.has(i) ? 'rgba(148, 163, 184, 0.7)' : 'rgba(71, 85, 105, 0.35)';
            return `<line x1="${x}" y1="10" x2="${x}" y2="110" stroke="${stroke}" stroke-width="1" stroke-dasharray="2,3" />`;
        }).join('');
    }
    if (xEl) {
        // preserveAspectRatio meet 레터박스 보정: SVG 실제 콘텐츠 영역 기준 px 위치
        const rect = svg ? svg.getBoundingClientRect() : null;
        const scale = rect && rect.width ? Math.min(rect.width / vbW, rect.height / vbH) : 0;
        const offsetX = scale ? (rect.width - vbW * scale) / 2 : 0;
        xEl.innerHTML = sel.map(i => {
            const vx = x0 + step * i;
            const left = scale ? `${(offsetX + vx * scale).toFixed(1)}px` : `${(vx / vbW * 100).toFixed(2)}%`;
            const label = (dayBreak.has(i) ? '↷' : '') + (times[i] || '');
            return `<span style="position:absolute;left:${left};top:0;transform:translateX(-50%);white-space:nowrap;">${_esc(label)}</span>`;
        }).join('');
    }
    _lastRsiChart = rc;
}

// ─────────────────────────────────────────────────────────────
// 장중 쇼크 소리 알림 (Web Audio API, 외부 파일 불필요)
// 브라우저 정책상 사용자 제스처 후에만 동작 → 헤더 🔊 토글로 활성화
// ─────────────────────────────────────────────────────────────
let soundOn = false;
let lastShockSig = null;   // 마지막으로 울린 쇼크 서명 (같은 쇼크 반복 재생 방지)
let lastShockBeepAt = 0;   // 서명이 흔들려도 최소 간격 보장
let _audioCtx = null;      // 싱글턴 — 호출마다 새로 만들면 브라우저 한도에 걸려 소리가 멈춤
let _pendingBeep = false;  // suspended라 못 울린 쇼크 (제스처로 unlock되면 재생)

function _ensureAudioCtx() {
    try {
        const Ctx = window.AudioContext || window.webkitAudioContext;
        if (!Ctx) return null;
        if (!_audioCtx) _audioCtx = new Ctx();
        if (_audioCtx.state === 'suspended') {
            const pr = _audioCtx.resume(); // 비동기 — 직후에도 state는 suspended일 수 있다
            if (pr && pr.catch) pr.catch(() => {});
        }
        return _audioCtx;
    } catch (e) { return null; }
}

// 밀린 쇼크 경보 재생 — pending을 먼저 비워 중복 재생 방지
function _flushPendingBeep() {
    if (!_pendingBeep || !soundOn) return;
    if (!_audioCtx || _audioCtx.state !== 'running') return;
    _pendingBeep = false;
    shockBeep();
}

// 사용자 제스처에서 컨텍스트를 깨워둔다 (특히 iOS Safari는 제스처 밖 생성이 차단됨)
function _unlockAudio() {
    const ctx = _ensureAudioCtx();
    if (!ctx) return;
    if (ctx.state === 'running') { _flushPendingBeep(); return; }
    const pr = ctx.resume();
    if (pr && pr.then) pr.then(_flushPendingBeep).catch(() => {});
}
document.addEventListener('pointerdown', _unlockAudio);
document.addEventListener('keydown', _unlockAudio);

function _beep(freq, dur, delay, isShock) {
    try {
        const ctx = _ensureAudioCtx();
        if (!ctx) return;
        if (ctx.state !== 'running') {
            // _pendingBeep은 쇼크 경보 전용 — 확인음·전환음이 세팅하면
            // 다음 터치 때 쇼크 없이 3연음이 울린다.
            if (isShock) {
                _pendingBeep = true;
                const pr = ctx.resume();
                if (pr && pr.then) pr.then(_flushPendingBeep).catch(() => {});
            } else {
                // 일반 비프는 resume 완료 후 그 소리만 한 번 재생
                const pr = ctx.resume();
                if (pr && pr.then) pr.then(() => { if (soundOn && ctx.state === 'running') _beep(freq, dur, delay); }).catch(() => {});
            }
            return;
        }
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.connect(g); g.connect(ctx.destination);
        o.frequency.value = freq; o.type = 'sine';
        const t = ctx.currentTime + (delay || 0);
        g.gain.setValueAtTime(0.001, t);
        g.gain.exponentialRampToValueAtTime(0.4, t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.001, t + dur);
        o.start(t); o.stop(t + dur + 0.05);
        o.onended = () => { try { o.disconnect(); g.disconnect(); } catch (e) {} };
    } catch (e) {}
}
function shockBeep() { _beep(880, 0.22, 0, true); _beep(880, 0.22, 0.28, true); _beep(1318, 0.4, 0.56, true); }
function initSoundToggle() {
    const btn = document.getElementById('sound-toggle');
    if (!btn || btn.dataset.bound) return;
    btn.dataset.bound = '1';
    btn.addEventListener('click', () => {
        soundOn = !soundOn;
        btn.innerText = soundOn ? '🔊' : '🔇';
        btn.title = soundOn ? '쇼크 소리 알림 끄기' : '쇼크 소리 알림 켜기';
        _unlockAudio(); // 클릭 제스처 안에서 컨텍스트 생성/resume
        if (soundOn) _beep(880, 0.15, 0); // 활성화 확인음
    });
}
document.addEventListener('DOMContentLoaded', initSoundToggle);

// 쇼크 동일성 서명 — 매 폴링 바뀌는 timestamp·수치는 빼고 종류/레벨/사유 골격만 본다
function _shockSig(alert) {
    const details = (alert.details || []).map(d => String(d).replace(/[0-9][0-9,.]*/g, '#')).join('|');
    return `${alert.type || ''}|${alert.level || ''}|${alert.title || ''}|${details}`;
}

function renderShockAlert(alert) {
    const banner = $('shock-alert-banner');
    if (!alert || !alert.active) {
        if (banner) banner.classList.add('hidden');
        // 쇼크 해제 시 서명을 비운다 — alert_id가 날짜:타입:레벨:단계
        // 형식이라, 같은 날 같은 방향·단계 쇼크가 회복 후 재발생하면
        // 비우지 않는 한 두 번째 비프음이 울리지 않는다.
        lastShockSig = null;
        _pendingBeep = false;
        return;
    }
    if (!banner) return; // 배너 DOM이 없어도 서명은 유지 (30초마다 재울림 방지)
    // 새 쇼크 발생 시 소리 알림 (같은 쇼크 반복 재생 방지 + 최소 30초 간격)
    // 백엔드 alert_id(날짜:타입:레벨:단계)가 있으면 그걸 키로 쓴다 —
    // timestamp는 매 폴링 바뀌어 키로 쓰면 비프가 반복된다.
    const sig = alert.alert_id || _shockSig(alert);
    const now = Date.now();
    if (soundOn && sig !== lastShockSig && now - lastShockBeepAt >= 30000) {
        lastShockSig = sig;
        lastShockBeepAt = now;
        shockBeep();
    }
    banner.classList.remove('hidden');
    setText('shock-alert-title', alert.title || '⚡ [변동성 쇼크]');
    setText('shock-alert-time', alert.timestamp || '');
    const isSurge = alert.type === 'SURGE', isDrop = alert.type === 'DROP';
    banner.className = `card mb-2 lg:mb-3 p-2.5 lg:p-3.5 border-2 shadow-lg transition-all duration-300 ${isSurge ? 'border-emerald-500 bg-emerald-950/90' : (isDrop ? 'border-rose-500 bg-rose-950/90' : 'border-purple-500 bg-purple-950/90')}`;
    const dot = $('shock-alert-dot');
    if (dot) dot.className = `w-2.5 h-2.5 lg:w-3 lg:h-3 rounded-full animate-ping inline-block mr-1 ${isSurge ? 'bg-emerald-400' : (isDrop ? 'bg-rose-500' : 'bg-purple-400')}`;
    const elapsed = $('shock-alert-elapsed');
    if (elapsed) {
        if (alert.elapsed_text) {
            elapsed.className = `text-[9px] sm:text-xs lg:text-sm font-mono font-bold px-1.5 lg:px-2 py-0.5 rounded ${isSurge ? 'bg-emerald-900/80 text-emerald-200' : (isDrop ? 'bg-rose-900/80 text-rose-200' : 'bg-purple-900/80 text-purple-200')}`;
            elapsed.innerText = alert.elapsed_text;
        } else {
            // 이전 쇼크의 시각 텍스트가 남지 않게 비운다
            elapsed.innerText = '';
            elapsed.className = 'hidden';
        }
    }
    const reasons = $('shock-alert-reasons');
    if (reasons) {
        reasons.innerHTML = (alert.details || []).map(d => `<div class="flex items-center space-x-1.5"><span class="w-1.5 h-1.5 lg:w-2 lg:h-2 rounded-full ${isSurge ? 'bg-emerald-400' : (isDrop ? 'bg-rose-400' : 'bg-purple-400')} inline-block"></span><span class="font-bold">${_esc(d)}</span></div>`).join('');
    }
}

function renderStatus(data) {
    if (!data) return;
    const badge = $('global-source-badge');
    const summary = data.source_summary || '';
    // part=quotes 경량 응답도 cache_age>30이면 "· 시세 N초 전"을 직접 넣어 보내므로
    // (main.py 확인) full 경고를 따로 보존하면 복구 후에도 최대 2분간 거짓 경고가 남는다.
    if (badge) badge.innerText = `Source: ${summary}`;
    const status = data.schwab_status || '';
    // 헤더 버전 배지는 백엔드가 내려주는 실제 배포 버전을 표시 (하드코딩 방지)
    if (data.dashboard_version) {
        const _vb = document.getElementById('dashboard-version');
        if (_vb && _vb.innerText !== data.dashboard_version) _vb.innerText = data.dashboard_version;
    }
    // "연결됨 (새로 갱신) (KV 저장 실패 — 재인증 필요할 수 있음)"도 경고로 표시한다
    window.__schwabOk = status.startsWith('연결됨') && !status.includes('KV 저장 실패') && !status.includes('실패');
    window.__schwabMsg = status;
    refreshSourceNotice();
}

// ─────────────────────────────────────────────────────────────
// ES · WTI · BRENT · MAG7 · USO · 미 국채 3종(3M·10Y·30Y) CNBC 통합 연동
// ─────────────────────────────────────────────────────────────
function _numOrNull(v) {
    if (v === null || v === undefined || v === '') return null;
    const n = Number(v);
    return isFinite(n) ? n : null;
}
function _signed(v) { return (v > 0 ? '+' : '') + v.toFixed(2); }

function applyMacroCardStyle(prefix, price, change, changePct, sourceLabel, extraSubText, useComma) {
    // 이중 소스 종목은 Schwab 모드에서 CNBC가 아예 그리지 않음 (기존 가드는 Schwab 표시 후 덮어쓰기만 막아
    // 새로고침 시 CNBC 선행 페인트 → Schwab 덮어쓰기 깜빡임이 남았음. Schwab 실패 시에는 모드 전환 후 CNBC가 그림)
    if (DUAL_SRC.includes(prefix) && symMode[prefix] === 'schwab') return;
    var priceEl = document.getElementById(prefix + '-price');
    var changeEl = document.getElementById(prefix + '-change');
    var srcEl = document.getElementById(prefix + '-source');
    if (!priceEl || !changeEl) return;
    var pNum = _numOrNull(price);
    if (pNum === null || pNum <= 0) { clearMacroCard(prefix); return; }
    // 결측·파싱 실패는 0으로 위장하지 않고 -- 로 표시. 부호는 각 값 기준으로 붙인다 (+- 이중 부호 방지)
    var cNum = _numOrNull(change);
    var pctNum = _numOrNull(changePct);

    // ES는 Schwab 표시(fmt)와 같은 콤마 표기로 통일
    priceEl.textContent = (useComma || prefix === 'es')
        ? pNum.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
        : pNum.toFixed(2);

    var chgStr = (cNum === null ? '--' : _signed(cNum)) + ' (' + (pctNum === null ? '--' : _signed(pctNum) + '%') + ')';
    changeEl.textContent = extraSubText ? (chgStr + ' · ' + extraSubText) : chgStr;

    var dir = cNum !== null ? cNum : pctNum;
    var tone = dir === null ? 'text-slate-500' : (dir > 0 ? 'text-emerald-400' : (dir < 0 ? 'text-rose-400' : 'text-slate-200'));
    setTone(prefix + '-price', tone);
    setTone(prefix + '-change', tone);

    if (srcEl && sourceLabel) srcEl.textContent = sourceLabel;
}

// CNBC가 소유한 카드 초기화 — 실패/누락 시 이전 수치가 남지 않게
function clearMacroCard(prefix) {
    if (DUAL_SRC.includes(prefix) && symMode[prefix] === 'schwab') return; // Schwab 표시 보호
    setText(prefix + '-price', '--'); setText(prefix + '-change', '--'); setText(prefix + '-source', '--');
    setTone(prefix + '-price', 'text-slate-500'); setTone(prefix + '-change', 'text-slate-500');
}

function applyYieldCardStyle(idPrefix, yieldVal, changeVal, sourceLabel) {
    var yNum = _numOrNull(yieldVal);
    if (yNum === null) { clearYieldCard(idPrefix); return; }
    setText(idPrefix, yNum.toFixed(3) + '%');
    setTone(idPrefix, 'text-slate-200');
    setText(idPrefix + '-src', sourceLabel);
    var cNum = _numOrNull(changeVal);
    if (cNum === null) {
        setText(idPrefix + '-chg', '--');
        setTone(idPrefix + '-chg', 'text-slate-500');
        return;
    }
    var bp = Math.round(cNum * 100);
    setText(idPrefix + '-chg', (bp > 0 ? '+' : '') + bp + ' bp');
    setTone(idPrefix + '-chg', bp > 0 ? 'text-rose-400' : (bp < 0 ? 'text-emerald-400' : 'text-slate-400'));
}

function clearYieldCard(idPrefix) {
    setText(idPrefix, '--'); setText(idPrefix + '-chg', '--'); setText(idPrefix + '-src', '--');
    setTone(idPrefix, 'text-slate-500'); setTone(idPrefix + '-chg', 'text-slate-500');
}

function clearYieldSpread() {
    setText('yield-spread', '--');
    setTone('yield-spread', 'text-slate-500');
}

function handleEtfWithExtended(prefix, baseLabel, q, regPrice, regChg, regPct) {
    var ext = q.ExtendedMktQuote;
    if (q.curmktstatus && q.curmktstatus !== 'REG_MKT' && ext && ext.last) {
        var extPrice = parseFloat(String(ext.last).replace(/[^0-9.-]/g, ''));
        var extChg = parseFloat(String(ext.change == null ? '' : ext.change).replace(/[^0-9.-]/g, ''));
        var extPct = parseFloat(String(ext.change_pct == null ? '' : ext.change_pct).replace(/[^0-9.-]/g, ''));
        // 시간외 값이 종가의 절반~2배를 벗어나면 조작/오염 값으로 보고 종가 표시로 폴백 (감사 사소 12)
        if (isFinite(extPrice) && extPrice > 0 && isFinite(regPrice) && regPrice > 0
            && extPrice >= regPrice * 0.5 && extPrice <= regPrice * 2
            && (!isFinite(extPct) || Math.abs(extPct) <= 60)) {
            // 실제 타입 기준으로 표기 (PRE가 아니면 무조건 AH로 단정하지 않음)
            var rawTag = ext.type ? String(ext.type).toUpperCase().replace(/[^A-Z0-9_-]/g, '') : '';
            var tag = rawTag || 'EXT';
            applyMacroCardStyle(prefix, extPrice, isFinite(extChg) ? extChg : null,
                isFinite(extPct) ? extPct : null, 'CNBC (' + tag + ')', '종가 ' + regPrice.toFixed(2), false);
            return;
        }
    }
    applyMacroCardStyle(prefix, regPrice, regChg, regPct, 'CNBC (' + baseLabel + ')', null, false);
}

// CNBC 폴링 in-flight/seq 가드 + 타임아웃 (감사 S7). USO도 여기서 직접 받으므로
// 공개 프록시(allorigins/codetabs) 경유 Yahoo 조회는 제거됨 (감사 사소 12).
var _cnbcInFlight = false;
var _cnbcQueued = false; // 진행 중 전환/복귀 요청이 무시되지 않게 큐잉
var _cnbcSeq = 0;
// 종목별 상식 범위 — 범위 밖 값은 조작/오염으로 보고 표시하지 않음
var CNBC_PRICE_RANGE = {
    '@SP.1': [500, 30000], 'MAGS': [1, 2000], '@CL.1': [1, 500], '@LCO.1': [1, 500],
    'USO': [1, 1000], 'US3M': [0, 25], 'US10Y': [0, 25], 'US30Y': [0, 25]
};

// CNBC 실패/누락 시 CNBC 소유 카드 전부 초기화 + 안내 문구 실제 상태로
function _cnbcFailClear(magPrefix) {
    _cnbcOk = false;
    DUAL_SRC.forEach(s => { _cnbcMissing[s] = true; clearMacroCard(s); });
    clearMacroCard(magPrefix);
    clearMacroCard('uso');
    clearYieldCard('yield-3m'); clearYieldCard('yield-10y'); clearYieldCard('yield-30y');
    clearYieldSpread();
    refreshSourceNotice();
}

function fetchCnbcMacroQuotes(force) {
    // 잠금 해제 전에는 CNBC 시세도 받아오지 않는다 (DOM에 시세가 미리 채워지는 것 방지).
    // 로그인 후 첫 호출은 app.js startAppPolling이 트리거한다.
    if (!window.__AUTH_VERIFIED__) return;
    if (_cnbcInFlight) {
        if (force) _cnbcQueued = true; // 전환 시점 요청은 끝나자마자 다시 실행
        return;
    }
    _cnbcInFlight = true;
    var mySeq = ++_cnbcSeq;
    // ES(@SP.1), WTI(@CL.1), BRENT(@LCO.1) 포함 8종목 모두 한 번에 호출하여 N/A 원천 방지
    var url = 'https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols=@SP.1%7CMAGS%7C@CL.1%7C@LCO.1%7CUSO%7CUS3M%7CUS10Y%7CUS30Y&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json';
    var magPrefix = document.getElementById('mag7-price') ? 'mag7' : 'mags';

    _fetchT(url, {}, 12000)
        .then(function(r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
        .then(function(d) {
            if (mySeq !== _cnbcSeq) return; // 오래된 응답 폐기
            var list = d && d.FormattedQuoteResult && d.FormattedQuoteResult.FormattedQuote;
            if (!Array.isArray(list)) { _cnbcFailClear(magPrefix); return; }

            var y3mVal = null;
            var y10Val = null;
            var seen = {}; // 이번 응답에서 유효하게 그려진 심볼

            list.forEach(function(q) {
                if (!q || !q.symbol || !q.last) return;
                var sym = q.symbol.toUpperCase();
                var regPrice = parseFloat(String(q.last).replace(/[^0-9.-]/g, ''));
                var regChg = parseFloat(String(q.change == null ? '' : q.change).replace(/[^0-9.-]/g, ''));
                var regPct = parseFloat(String(q.change_pct == null ? '' : q.change_pct).replace(/[^0-9.-]/g, ''));
                var range = CNBC_PRICE_RANGE[sym];
                if (!isFinite(regPrice) || (range && (regPrice < range[0] || regPrice > range[1]))) return;
                if (isFinite(regPct) && Math.abs(regPct) > 60) return; // 하루 ±60% 초과는 오염 값으로 간주
                // 결측은 null로 넘겨 -- 표시 (0 위장 금지)
                if (!isFinite(regChg)) regChg = null;
                if (!isFinite(regPct)) regPct = null;
                seen[sym] = true;

                if (sym === '@SP.1') {
                    applyMacroCardStyle('es', regPrice, regChg, regPct, 'CNBC (ES)', null, true);
                } else if (sym === 'MAGS') {
                    handleEtfWithExtended(magPrefix, 'MAGS', q, regPrice, regChg, regPct);
                } else if (sym === '@CL.1') {
                    applyMacroCardStyle('wti', regPrice, regChg, regPct, 'CNBC (CL)', null, false);
                } else if (sym === '@LCO.1') {
                    applyMacroCardStyle('brent', regPrice, regChg, regPct, 'CNBC (BZ)', null, false);
                } else if (sym === 'USO') {
                    handleEtfWithExtended('uso', 'USO', q, regPrice, regChg, regPct);
                } else if (sym === 'US3M') {
                    y3mVal = regPrice;
                    applyYieldCardStyle('yield-3m', regPrice, regChg, 'CNBC (US3M)');
                } else if (sym === 'US10Y') {
                    y10Val = regPrice;
                    applyYieldCardStyle('yield-10y', regPrice, regChg, 'CNBC (US10Y)');
                } else if (sym === 'US30Y') {
                    applyYieldCardStyle('yield-30y', regPrice, regChg, 'CNBC (US30Y)');
                }
            });

            // 응답에서 빠진 종목은 이전 수치를 지운다 (stale 잔류 방지)
            _cnbcOk = true;
            _cnbcMissing.es = !seen['@SP.1'];
            _cnbcMissing.wti = !seen['@CL.1'];
            _cnbcMissing.brent = !seen['@LCO.1'];
            DUAL_SRC.forEach(s => { if (_cnbcMissing[s]) clearMacroCard(s); });
            if (!seen['MAGS']) clearMacroCard(magPrefix);
            if (!seen['USO']) clearMacroCard('uso');
            if (!seen['US3M']) clearYieldCard('yield-3m');
            if (!seen['US10Y']) clearYieldCard('yield-10y');
            if (!seen['US30Y']) clearYieldCard('yield-30y');

            if (y10Val !== null && y3mVal !== null && !isNaN(y10Val) && !isNaN(y3mVal)) {
                var spreadBp = Math.round((y10Val - y3mVal) * 100);
                var spSign = spreadBp > 0 ? '+' : '';
                setText('yield-spread', spSign + spreadBp + ' bp');
                setTone('yield-spread', spreadBp < 0 ? 'text-rose-400' : 'text-emerald-400');
            } else {
                clearYieldSpread(); // 한쪽만 누락돼도 이전 spread를 남기지 않는다
            }
            refreshSourceNotice();
        })
        .catch(function() { if (mySeq === _cnbcSeq) _cnbcFailClear(magPrefix); })
        .finally(function() {
            if (mySeq === _cnbcSeq) {
                _cnbcInFlight = false;
                if (_cnbcQueued) { _cnbcQueued = false; fetchCnbcMacroQuotes(); }
            }
        });
}

document.addEventListener('DOMContentLoaded', function() {
    if (!document.hidden) fetchCnbcMacroQuotes();
    setInterval(function() {
        if (document.hidden) return; // 탭 비활성 시 비공식 CNBC 엔드포인트 호출 중단
        fetchCnbcMacroQuotes();
    }, 15000);
    document.addEventListener('visibilitychange', function() {
        if (!document.hidden) fetchCnbcMacroQuotes(true); // 복귀 시 즉시 1회
    });
});
