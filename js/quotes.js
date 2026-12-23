
// ─────────────────────────────────────────────────────────────
// Schwab 우선 · CNBC 폴백 (히스테리시스로 소스 깜빡임 방지)
//  - schwab 모드: 백엔드가 2회 연속 실패(≈10초)해야 CNBC로 전환
//  - cnbc 모드: 백엔드가 3회 연속 성공(≈15초)해야 Schwab으로 복귀
//  - 전환 시 상단(#schwab-status-line)에 안내 문구 표시
// ─────────────────────────────────────────────────────────────
const DUAL_SRC = ['es', 'wti', 'brent'];
const DUAL_LABEL = { es: 'ES', wti: 'WTI', brent: 'BRENT' };
const symMode = { es: 'schwab', wti: 'schwab', brent: 'schwab' };
const backendSeen = { es: false, wti: false, brent: false };
const symMiss = { es: 0, wti: 0, brent: 0 };
const symHit = { es: 0, wti: 0, brent: 0 };
const MISS_TO_FALLBACK = 2;
const HIT_TO_RECOVER = 3;

function refreshSourceNotice() {
    const line = $('schwab-status-line');
    if (!line) return;
    const fb = DUAL_SRC.filter(s => symMode[s] === 'cnbc');
    const fbTxt = fb.length ? `CNBC 데이터로 표시 중: ${fb.map(s => DUAL_LABEL[s]).join(' · ')}` : '';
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
    if (!iv || iv.rank == null) {
        el.innerText = iv && iv.note ? iv.note : 'IVR --';
        el.className = 'text-slate-500 text-[9px] sm:text-[10px]';
        el.title = 'IV Rank (1년) — 데이터 적립 중';
        return;
    }
    const r = iv.rank;
    el.innerText = `IVR ${r}%`;
    el.title = `IV Rank (1년) ${r}% · VIX ${iv.vix} (범위 ${iv.lo}~${iv.hi}, ${iv.days}일)`;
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
                    if (typeof fetchCnbcMacroQuotes === 'function') fetchCnbcMacroQuotes();
                }
                return; // 1회성 실패는 기존 표시 유지
            }
            symMiss[pfx] = 0;
            backendSeen[pfx] = true;
        } else {
            // cnbc 모드: 백엔드가 연속 3회 유효해야 Schwab으로 복귀
            if (ok) {
                symHit[pfx]++;
                if (symHit[pfx] < HIT_TO_RECOVER) return;
                symMode[pfx] = 'schwab';
                symHit[pfx] = 0; symMiss[pfx] = 0;
                backendSeen[pfx] = true;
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
    const dir = opts.invert ? -q.change : q.change;
    const chg = isNum(q.change) ? `${sgn(q.change)}${opts.pct && isNum(q.change_pct) ? ` (${sgn(q.change_pct)}%)` : ''}` : NA;
    setText(pfx + '-change', chg);
    setTone(pfx + '-price', toneOf(dir));
    setTone(pfx + '-change', toneOf(dir));
    const s = $(pfx + '-source');
    if (s) { s.innerText = srcShort(q.source); s.title = q.source || ''; }

}

function renderYields(y) {
    return;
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
    // 시간봉 표시 (2026-11-30 James 요청: CVD 시간 선택에 따라 RSI도 바뀜 — 어느 봉인지 보이게).
    const tf = (typeof window !== 'undefined' && window.currentCvdTf) ? window.currentCvdTf : '1h';
    const tfLabel = tf === '1h' ? '1H' : tf;
    badge.innerText = `RSI ${val} (${statusText}) · ${tfLabel}`;
}

// RSI 차트 (2026-11-27, James 요청 — 전화기 TradingView RSI 패널 수준).
// SPY 5분봉 RSI-14 선 + 14일 이동평균(노란선) + 30/70 기준선 + 과매도/과매수 음영.
// CVD 차트와 같은 SVG 방식이라 리소스 추가 없음. 데이터 없으면 숨김.
function renderRsiChart(rc) {
    const wrap = $('rsi-chart-wrap');
    const path = $('rsi-chart-path');
    const maPath = $('rsi-chart-ma-path');
    const valEl = $('rsi-chart-val');
    const xEl = $('rsi-chart-x');
    if (!wrap || !path) return;
    const s = (rc && Array.isArray(rc.series)) ? rc.series : [];
    if (s.length < 2) { wrap.style.display = 'none'; return; }
    wrap.style.display = '';
    // 좌표: x 35~495, y = 110 - RSI (0→110, 100→10). 70→40, 50→60, 30→80.
    const x0 = 35, x1 = 495, yOf = (v) => 110 - Math.max(0, Math.min(100, v));
    const step = (x1 - x0) / (s.length - 1);
    let d = '';
    for (let i = 0; i < s.length; i++) {
        const x = (x0 + step * i).toFixed(1), y = yOf(s[i]).toFixed(1);
        d += (i === 0 ? `M ${x} ${y}` : ` L ${x} ${y}`);
    }
    path.setAttribute('d', d);
    // 이동평균선 (14봉 SMA, TradingView 노란선과 같은 기준).
    // 백엔드가 전체 RSI 시리즈로 계산해서 보내주면 차트 처음부터 그릴 수 있다.
    // (표시 구간만으로 계산하면 앞 14봉이 비어서 늦게 시작한다 — 2026-11-28 수정)
    if (maPath) {
        const ma = (rc && Array.isArray(rc.ma)) ? rc.ma : null;
        let md = '';
        if (ma) {
            for (let i = 0; i < ma.length && i < s.length; i++) {
                if (ma[i] == null) continue;
                const x = (x0 + step * i).toFixed(1), y = yOf(ma[i]).toFixed(1);
                md += (md === '' ? `M ${x} ${y}` : ` L ${x} ${y}`);
            }
        } else {
            // 구버전 백엔드 fallback: 표시 구간만으로 계산 (앞 14봉 빔).
            for (let i = 13; i < s.length; i++) {
                let sum = 0;
                for (let j = i - 13; j <= i; j++) sum += s[j];
                const x = (x0 + step * i).toFixed(1), y = yOf(sum / 14).toFixed(1);
                md += (md === '' ? `M ${x} ${y}` : ` L ${x} ${y}`);
            }
        }
        maPath.setAttribute('d', md);
    }
    // SPY 가격선 제거 (2026-12-01 James: 이 흰색선은 필요없음 — 가격선 자체가 RSI 차트에 안 맞음).
    // 백엔드가 보내는 rc.prices는 무시한다.
    // RSI 다이버전스 라벨 (Bull/Bear, 2026-11-29). 차트 표시만, 거래·알림 영향 없음.
    const divG = $('rsi-chart-div');
    if (divG) {
        // SVG 네임스페이스로 만든다 (innerHTML은 SVG에서 동작이 불안정).
        const NS = 'http://www.w3.org/2000/svg';
        while (divG.firstChild) divG.removeChild(divG.firstChild);
        const divs = (rc && Array.isArray(rc.divergences)) ? rc.divergences : [];
        for (const dv of divs) {
            if (typeof dv.idx !== 'number' || dv.idx < 0 || dv.idx >= s.length) continue;
            const x = x0 + step * dv.idx;
            const y = yOf(dv.rsi != null ? dv.rsi : s[dv.idx]);
            const isBull = dv.type === 'bull';
            const color = isBull ? '#22c55e' : '#f43f5e';
            // 피벗 점 표시.
            const dot = document.createElementNS(NS, 'circle');
            dot.setAttribute('cx', x.toFixed(1));
            dot.setAttribute('cy', y.toFixed(1));
            dot.setAttribute('r', '2.5');
            dot.setAttribute('fill', color);
            divG.appendChild(dot);
            // 라벨 (Bull은 저점 아래, Bear는 고점 위). 화면 밖으로 안 나가게 고정.
            const ly = Math.max(12, Math.min(115, isBull ? y + 14 : y - 8));
            const lx = Math.max(45, Math.min(455, x));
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
    if (valEl) {
        valEl.textContent = `RSI ${cur.toFixed(1)}` + (cur >= 70 ? ' (과매수)' : cur <= 30 ? ' (과매도)' : '');
        valEl.className = 'text-[10px] sm:text-xs font-mono font-bold ' +
            (cur >= 70 ? 'text-rose-300' : cur <= 30 ? 'text-emerald-300' : 'text-violet-300');
    }
    // x축 시간 라벨 — 1시간 간격 (2026-11-30 James 요청: 30분은 PC에서 늘어나 보이고 너무 촘촘함).
    // 한 줄로 표시 (1시간 간격이면 전화기 폭에서도 겹치지 않음).
    if (xEl) {
        const times = (rc && Array.isArray(rc.times)) ? rc.times : [];
        const sel = [];
        for (let i = 0; i < s.length; i++) {
            const t = times[i] || '';
            if (t.endsWith(':00')) sel.push(i);
        }
        // 처음/마지막은 가장 가까운 시간 라벨과 40분(8봉) 이상 떨어졌을 때만 포함 (겹침 방지).
        if (sel.length === 0 || sel[0] - 0 >= 8) sel.unshift(0);
        const last = s.length - 1;
        if (sel.length === 0 || last - sel[sel.length - 1] >= 8) sel.push(last);
        // 세로 흰색 점선 그리드 (2026-12-01 James 요청 — 거래량 차트처럼, 시간대를 알기 쉽게).
        // 거래량 차트와 같은 스타일: stroke rgba(71,85,105,0.35), dasharray 2,3.
        // 시간 라벨과 같은 위치(sel)에 그려서 선을 따라 내려가면 시간이 바로 보임.
        const vGrid = $('rsi-chart-vgrid');
        if (vGrid) {
            vGrid.innerHTML = sel.map(i => {
                const x = (x0 + step * i).toFixed(1);
                return `<line x1="${x}" y1="10" x2="${x}" y2="110" stroke="rgba(71, 85, 105, 0.35)" stroke-width="1" stroke-dasharray="2,3" />`;
            }).join('');
        }
        xEl.innerHTML = sel.map(i => {
            const pct = ((x0 + step * i) / 500 * 100).toFixed(2);
            return `<span style="position:absolute;left:${pct}%;top:0;transform:translateX(-50%);white-space:nowrap;">${escapeHtml(times[i] || '')}</span>`;
        }).join('');
    }
}

// ─────────────────────────────────────────────────────────────
// 장중 쇼크 소리 알림 (Web Audio API, 외부 파일 불필요)
// 브라우저 정책상 사용자 제스처 후에만 동작 → 헤더 🔊 토글로 활성화
// ─────────────────────────────────────────────────────────────
let soundOn = false;
let lastShockId = null;
function _beep(freq, dur, delay) {
    try {
        const Ctx = window.AudioContext || window.webkitAudioContext;
        if (!Ctx) return;
        const ctx = new Ctx();
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.connect(g); g.connect(ctx.destination);
        o.frequency.value = freq; o.type = 'sine';
        const t = ctx.currentTime + (delay || 0);
        g.gain.setValueAtTime(0.001, t);
        g.gain.exponentialRampToValueAtTime(0.4, t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.001, t + dur);
        o.start(t); o.stop(t + dur + 0.05);
    } catch (e) {}
}
function shockBeep() { _beep(880, 0.22, 0); _beep(880, 0.22, 0.28); _beep(1318, 0.4, 0.56); }
function initSoundToggle() {
    const btn = document.getElementById('sound-toggle');
    if (!btn || btn.dataset.bound) return;
    btn.dataset.bound = '1';
    btn.addEventListener('click', () => {
        soundOn = !soundOn;
        btn.innerText = soundOn ? '🔊' : '🔇';
        btn.title = soundOn ? '쇼크 소리 알림 끄기' : '쇼크 소리 알림 켜기';
        if (soundOn) _beep(880, 0.15, 0); // 활성화 확인음
    });
}
document.addEventListener('DOMContentLoaded', initSoundToggle);

function renderShockAlert(alert) {
    const banner = $('shock-alert-banner');
    if (!banner || !alert || !alert.active) {
        if (banner) banner.classList.add('hidden');
        return;
    }
    // 새 쇼크 발생 시 소리 알림 (같은 쇼크 반복 재생 방지)
    const alertId = alert.timestamp || alert.title || '';
    if (soundOn && alertId && alertId !== lastShockId) {
        lastShockId = alertId;
        shockBeep();
    }
    banner.classList.remove('hidden');
    setText('shock-alert-title', alert.title || '⚡ [변동성 쇼크]');
    setText('shock-alert-time', alert.timestamp || '');
    const isSurge = alert.type === 'SURGE', isDrop = alert.type === 'DROP';
    banner.className = `card mb-2 lg:mb-3 p-2.5 lg:p-3.5 border-2 shadow-lg transition-all duration-300 ${isSurge ? 'border-emerald-500 bg-emerald-950/90' : (isDrop ? 'border-rose-500 bg-rose-950/90' : 'border-purple-500 bg-purple-950/90')}`;
    $('shock-alert-dot').className = `w-2.5 h-2.5 lg:w-3 lg:h-3 rounded-full animate-ping inline-block mr-1 ${isSurge ? 'bg-emerald-400' : (isDrop ? 'bg-rose-500' : 'bg-purple-400')}`;
    if (alert.elapsed_text) {
        $('shock-alert-elapsed').className = `text-[9px] sm:text-xs lg:text-sm font-mono font-bold px-1.5 lg:px-2 py-0.5 rounded ${isSurge ? 'bg-emerald-900/80 text-emerald-200' : (isDrop ? 'bg-rose-900/80 text-rose-200' : 'bg-purple-900/80 text-purple-200')}`;
        setText('shock-alert-elapsed', alert.elapsed_text);
    }
    $('shock-alert-reasons').innerHTML = (alert.details || []).map(d => `<div class="flex items-center space-x-1.5"><span class="w-1.5 h-1.5 lg:w-2 lg:h-2 rounded-full ${isSurge ? 'bg-emerald-400' : (isDrop ? 'bg-rose-400' : 'bg-purple-400')} inline-block"></span><span class="font-bold">${escapeHtml(d)}</span></div>`).join('');
}

function renderStatus(data) {
    $('global-source-badge').innerText = `Source: ${data.source_summary}`;
    window.__schwabOk = (data.schwab_status || '').startsWith('연결됨');
    window.__schwabMsg = data.schwab_status || '';
    refreshSourceNotice();
}

// ─────────────────────────────────────────────────────────────
// ES · WTI · BRENT · MAG7 · USO · 미 국채 3종(3M·10Y·30Y) CNBC 통합 연동
// ─────────────────────────────────────────────────────────────
function applyMacroCardStyle(prefix, price, change, changePct, sourceLabel, extraSubText, useComma) {
    // 이중 소스 종목은 Schwab 모드에서 CNBC가 아예 그리지 않음 (기존 가드는 Schwab 표시 후 덮어쓰기만 막아
    // 새로고침 시 CNBC 선행 페인트 → Schwab 덮어쓰기 깜빡임이 남았음. Schwab 실패 시에는 모드 전환 후 CNBC가 그림)
    if (DUAL_SRC.includes(prefix) && symMode[prefix] === 'schwab') return;
    var priceEl = document.getElementById(prefix + '-price');
    var changeEl = document.getElementById(prefix + '-change');
    var srcEl = document.getElementById(prefix + '-source');
    if (!priceEl || !changeEl || price === null || price === undefined || isNaN(price)) return;

    var pNum = Number(price);
    if (!isFinite(pNum) || pNum <= 0) return;
    var cNum = isFinite(Number(change)) ? Number(change) : 0;
    var pctNum = isFinite(Number(changePct)) ? Number(changePct) : 0;
    var sign = cNum > 0 ? '+' : '';

    priceEl.textContent = useComma
        ? pNum.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
        : pNum.toFixed(2);

    var chgStr = sign + cNum.toFixed(2) + ' (' + sign + pctNum.toFixed(2) + '%)';
    changeEl.textContent = extraSubText ? (chgStr + ' · ' + extraSubText) : chgStr;

    var tone = cNum > 0 ? 'text-emerald-400' : (cNum < 0 ? 'text-rose-400' : 'text-slate-200');
    setTone(prefix + '-price', tone);
    setTone(prefix + '-change', tone);

    if (srcEl && sourceLabel) srcEl.textContent = sourceLabel;
}

function applyYieldCardStyle(idPrefix, yieldVal, changeVal, sourceLabel) {
    if (yieldVal === null || yieldVal === undefined || isNaN(yieldVal)) return;
    var bp = Math.round((changeVal || 0) * 100);
    var bpSign = bp > 0 ? '+' : '';

    setText(idPrefix, yieldVal.toFixed(3) + '%');
    setTone(idPrefix, 'text-slate-200');
    setText(idPrefix + '-src', sourceLabel);
    setText(idPrefix + '-chg', bpSign + bp + ' bp');
    setTone(idPrefix + '-chg', bp > 0 ? 'text-rose-400' : (bp < 0 ? 'text-emerald-400' : 'text-slate-400'));
}

function handleEtfWithExtended(prefix, baseLabel, q, regPrice, regChg, regPct) {
    var ext = q.ExtendedMktQuote;
    if (q.curmktstatus && q.curmktstatus !== 'REG_MKT' && ext && ext.last) {
        var extPrice = parseFloat(String(ext.last).replace(/[^0-9.-]/g, ''));
        var extChg = parseFloat(String(ext.change || '0').replace(/[^0-9.-]/g, ''));
        var extPct = parseFloat(String(ext.change_pct || '0').replace(/[^0-9.-]/g, ''));
        // 시간외 값이 종가의 절반~2배를 벗어나면 조작/오염 값으로 보고 종가 표시로 폴백 (감사 사소 12)
        if (isFinite(extPrice) && extPrice > 0 && isFinite(regPrice) && regPrice > 0
            && extPrice >= regPrice * 0.5 && extPrice <= regPrice * 2
            && (!isFinite(extPct) || Math.abs(extPct) <= 60)) {
            var tag = ext.type === 'PRE' ? 'PRE' : 'AH';
            applyMacroCardStyle(prefix, extPrice, extChg, extPct, 'CNBC (' + tag + ')', '종가 ' + regPrice.toFixed(2), false);
            return;
        }
    }
    applyMacroCardStyle(prefix, regPrice, regChg, regPct, 'CNBC (' + baseLabel + ')', null, false);
}

// CNBC 폴링 in-flight/seq 가드 + 타임아웃 (감사 S7). USO도 여기서 직접 받으므로
// 공개 프록시(allorigins/codetabs) 경유 Yahoo 조회는 제거됨 (감사 사소 12).
var _cnbcInFlight = false;
var _cnbcSeq = 0;
// 종목별 상식 범위 — 범위 밖 값은 조작/오염으로 보고 표시하지 않음
var CNBC_PRICE_RANGE = {
    '@SP.1': [500, 30000], 'MAGS': [1, 2000], '@CL.1': [1, 500], '@LCO.1': [1, 500],
    'USO': [1, 1000], 'US3M': [0, 25], 'US10Y': [0, 25], 'US30Y': [0, 25]
};

function fetchCnbcMacroQuotes() {
    if (_cnbcInFlight) return; // 이전 폴링이 끝나기 전 중복 호출 방지 (응답은 도착 시점 모드로 렌더됨)
    _cnbcInFlight = true;
    var mySeq = ++_cnbcSeq;
    // ES(@SP.1), WTI(@CL.1), BRENT(@LCO.1) 포함 8종목 모두 한 번에 호출하여 N/A 원천 방지
    var url = 'https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols=@SP.1%7CMAGS%7C@CL.1%7C@LCO.1%7CUSO%7CUS3M%7CUS10Y%7CUS30Y&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json';

    fetchWithTimeout(url, {}, 12000)
        .then(function(r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
        .then(function(d) {
            if (mySeq !== _cnbcSeq) return; // 오래된 응답 폐기
            var list = d && d.FormattedQuoteResult && d.FormattedQuoteResult.FormattedQuote;
            if (!Array.isArray(list)) return;

            var y3mVal = null;
            var y10Val = null;
            var magPrefix = document.getElementById('mag7-price') ? 'mag7' : 'mags';

            list.forEach(function(q) {
                if (!q || !q.symbol || !q.last) return;
                var sym = q.symbol.toUpperCase();
                var regPrice = parseFloat(String(q.last).replace(/[^0-9.-]/g, ''));
                var regChg = parseFloat(String(q.change || '0').replace(/[^0-9.-]/g, ''));
                var regPct = parseFloat(String(q.change_pct || '0').replace(/[^0-9.-]/g, ''));
                var range = CNBC_PRICE_RANGE[sym];
                if (!isFinite(regPrice) || (range && (regPrice < range[0] || regPrice > range[1]))) return;
                if (isFinite(regPct) && Math.abs(regPct) > 60) return; // 하루 ±60% 초과는 오염 값으로 간주
                if (!isFinite(regChg)) regChg = 0;
                if (!isFinite(regPct)) regPct = 0;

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

            if (y10Val !== null && y3mVal !== null && !isNaN(y10Val) && !isNaN(y3mVal)) {
                var spreadBp = Math.round((y10Val - y3mVal) * 100);
                var spSign = spreadBp > 0 ? '+' : '';
                setText('yield-spread', spSign + spreadBp + ' bp');
                setTone('yield-spread', spreadBp < 0 ? 'text-rose-400' : 'text-emerald-400');
            }
        })
        .catch(function() {})
        .finally(function() { if (mySeq === _cnbcSeq) _cnbcInFlight = false; });
}

document.addEventListener('DOMContentLoaded', function() {
    fetchCnbcMacroQuotes();
    setInterval(fetchCnbcMacroQuotes, 15000);
});
