const API_URL = 'https://0-dte-seven.vercel.app/api/market-data';
const POLL_MS = 10000;
const FULL_POLL_MS = 30000; // 분석(무거운 조회) 폴링 주기 — 시세 폴링과 분리
const _fullState = { inFlight: false, seq: 0, ctrl: null };
const _qState = { inFlight: false, seq: 0, ctrl: null };
// quotes(10초)/full(30초) 공통 렌더 순서 (감사 S7): 요청 시작 순번이 더 오래된 응답은
// 늦게 도착해도 이미 그려진 신선한 시세를 덮지 않는다.
let _reqStartSeq = 0;
let _lastQuoteRenderSeq = 0;
let _lastFullRenderSeq = 0;

function toggleDetailEvidence() {
    const panel = $('detail-evidence-panel'), arrow = $('evidence-arrow'), txt = $('evidence-toggle-text');
    if (!panel) return;
    if (panel.classList.contains('hidden')) {
        panel.classList.remove('hidden');
        if (arrow) arrow.style.transform = 'rotate(180deg)';
        if (txt) txt.innerText = '클릭하여 접기';
    } else {
        panel.classList.add('hidden');
        if (arrow) arrow.style.transform = 'rotate(0deg)';
        if (txt) txt.innerText = '클릭하여 펼치기';
    }
}

function renderDirection(d) {
    // 적응형 노이즈 구간 종료 시각 (2026-11-24) — 방향 카드 요약 바로 아래 표시
    const nz = d && d.noise_zone;
    if (nz && nz.has_history && typeof nz.end_min === 'number') {
        const hh = String(Math.floor(nz.end_min / 60)).padStart(2, '0');
        const mm = String(nz.end_min % 60).padStart(2, '0');
        setText('dir-noise-end', `⏱️ 노이즈 구간 종료 ${hh}:${mm} (최근 ${nz.days}일 중앙값)`);
    } else {
        setText('dir-noise-end', '노이즈 구간: 09:30~10:30 (기본값, 기록 없음)');
    }
    const tfKeys = ['5m', '1m', '15m', '1h'], list = $('evidence-list');
    if (!d || !d.available) {
        setText('dir-main-status', NA); setText('dir-top-score', '종합 점수 N/A');
        setText('dir-summary', (d && d.reason) ? d.reason : '실시간 봉 데이터를 가져오지 못해 방향을 판단할 수 없습니다.');
        setText('dir-source', 'Source N/A'); setText('tf-match-pct', NA); setTone('dir-top-score', 'text-slate-500');
        $('dir-head').className = 'flex items-center space-x-1.5 text-xs sm:text-sm lg:text-base font-bold text-slate-300';
        $('dir-gauge-pin').style.left = '50%'; $('dir-gauge-pin').className = 'absolute top-0 bottom-0 w-2 md:w-2.5 bg-slate-400 rounded shadow';
        tfKeys.forEach(k => { setText(`tf-${k}-status`, NA); setText(`tf-${k}-score`, NA); setTone(`tf-${k}-status`, 'text-slate-500'); setTone(`tf-${k}-label`, 'text-slate-300'); });
        list.innerHTML = '';
        return;
    }
    const tc = toneByName(d.tone);
    setText('dir-main-status', d.status); setText('dir-top-score', `종합 점수 ${d.score_text}`); setTone('dir-top-score', tc);
    $('dir-head').className = `flex items-center space-x-1.5 text-xs sm:text-sm lg:text-base font-bold ${tc}`;
    setText('dir-summary', d.summary); setText('dir-source', `Source ${d.source}`); $('dir-source').title = d.source;
    setText('tf-match-pct', d.match_pct);
    $('dir-gauge-pin').style.left = isNum(d.score)
        ? `${Math.max(2, Math.min(98, ((d.score + 6) / 12) * 100))}%` : '50%';
    $('dir-gauge-pin').className = `absolute top-0 bottom-0 w-2 md:w-2.5 rounded shadow ${d.tone === 'bull' ? 'bg-emerald-400' : (d.tone === 'bear' ? 'bg-rose-400' : 'bg-slate-400')}`;

    tfKeys.forEach(k => {
        const t = d.tfs ? d.tfs[k] : null;
        if (!t) { setText(`tf-${k}-status`, '데이터 부족'); setText(`tf-${k}-score`, NA); setTone(`tf-${k}-status`, 'text-slate-500'); setTone(`tf-${k}-label`, 'text-slate-300'); return; }
        setText(`tf-${k}-status`, t.status); setText(`tf-${k}-score`, sgn(t.score, 1));
        setTone(`tf-${k}-status`, toneByName(t.tone)); setTone(`tf-${k}-label`, toneByName(t.tone));
    });

    const dot = { bull: 'bg-emerald-400', bear: 'bg-rose-400', flat: 'bg-slate-400', na: 'bg-slate-600' };
    const txt = { bull: 'text-emerald-400', bear: 'text-rose-400', flat: 'text-slate-300', na: 'text-slate-500' };
    list.innerHTML = (d.evidence || []).map(e => `<div class="bg-slate-950 p-2 sm:p-2.5 rounded border border-slate-800 space-y-0.5"><div class="flex items-center space-x-1 font-bold ${txt[e.signal] || txt.na}"><span class="w-1.5 h-1.5 rounded-full ${dot[e.signal] || dot.na} inline-block"></span><span>${escapeHtml(e.title)}</span></div><div class="text-slate-300 pl-3">${escapeHtml(e.text)}</div></div>`).join('');
}

let _revPrevConfAt = undefined;
function fmtAgo(sec) {
    if (sec == null) return '기록 없음';
    if (sec < 90) return '방금 전';
    if (sec < 3600) return Math.round(sec / 60) + '분 전';
    if (sec < 86400) return Math.round(sec / 3600) + '시간 전';
    return Math.round(sec / 86400) + '일 전';
}

let _presWired = false;
function renderPresence(p) {
    const chip = $('presence-chip');
    const pop = $('presence-pop');
    if (!chip) return;
    if (!p || !p.admin || !Array.isArray(p.users)) {
        chip.classList.add('hidden');
        if (pop) pop.classList.add('hidden');
        return;
    }
    const on = p.users.filter(u => u.online).map(u => u.name);
    // 칩은 공간 절약: 최대 2명까지 이름, 나머지는 +N
    chip.textContent = '👥 ' + (on.length
        ? on.slice(0, 2).join(' · ') + (on.length > 2 ? ` +${on.length - 2}` : '')
        : '접속자 없음');
    chip.title = p.users.map(u => u.online ? `${u.name} · 접속 중` : `${u.name} · ${fmtAgo(u.ago_sec)}`).join('\n');
    chip.classList.remove('hidden');
    if (pop) {
        pop.innerHTML = p.users.map(u =>
            `<div class="flex items-center justify-between gap-3 py-0.5">
                <span class="${u.online ? 'text-emerald-300 font-semibold' : 'text-slate-400'}">${u.online ? '🟢' : '⚪'} ${escapeHtml(u.name)}</span>
                <span class="text-slate-500">${u.online ? '접속 중' : escapeHtml(fmtAgo(u.ago_sec))}</span>
            </div>`).join('');
    }
    if (!_presWired) {
        _presWired = true;
        chip.addEventListener('click', (e) => {
            e.stopPropagation();
            if (pop) pop.classList.toggle('hidden');
        });
        document.addEventListener('click', (e) => {
            if (pop && !pop.classList.contains('hidden') && e.target !== chip && !pop.contains(e.target)) {
                pop.classList.add('hidden');
            }
        });
    }
}

// 시장 breadth 칩 (2026-11-09) — RSP vs SPY, 헤더에 작게 표시
function renderBreadth(b) {
    const chip = $('breadth-chip');
    if (!chip) return;
    if (!b || !b.available) {
        chip.classList.add('hidden');
        return;
    }
    chip.textContent = `📊 ${b.label} ${b.rel >= 0 ? '+' : ''}${b.rel.toFixed(2)}pt`;
    chip.title = `RSP ${b.rsp_pct >= 0 ? '+' : ''}${b.rsp_pct.toFixed(2)}% vs SPY ${b.spy_pct >= 0 ? '+' : ''}${b.spy_pct.toFixed(2)}%`;
    chip.style.color = b.label.indexOf('넓은') === 0 ? '#6ee7b7' : (b.label.indexOf('좁은') === 0 ? '#fcd34d' : '');
    chip.classList.remove('hidden');
}

function renderOvernight(o) {
    const el = $('overnight-strip');
    if (!el) return;
    const hasData = o && ((o.asia && o.asia.length) || (o.europe && o.europe.length)
        || o.es_gap_pct != null || (o.events && o.events.length) || (o.leaders && o.leaders.length) || !!o.cause);
    if (!hasData) { el.classList.add('hidden'); return; }
    const span = (items) => (items || []).filter(x => x && isNum(x.pct)).map(x => {
        const s = x.pct >= 0 ? '+' : '';
        const c = x.pct >= 0 ? 'text-emerald-400' : 'text-rose-400';
        return `<span class="${c}">${escapeHtml(x.name)} ${s}${x.pct.toFixed(2)}%</span>`;
    }).join(' · ');
    $('overnight-asia').innerHTML = span(o.asia) ? ('아시아 ' + span(o.asia) + ' <span class="text-slate-600">|</span>') : '';
    $('overnight-europe').innerHTML = span(o.europe) ? ('유럽 ' + span(o.europe) + ' <span class="text-slate-600">|</span>') : '';
    const g = $('overnight-gap');
    if (o.es_gap_pct != null) {
        g.textContent = `ES 갭 ${o.es_gap_pct >= 0 ? '+' : ''}${o.es_gap_pct.toFixed(2)}%`;
        g.className = 'font-semibold ' + (o.es_gap_pct >= 0 ? 'text-emerald-400' : 'text-rose-400');
    } else { g.textContent = ''; }
    const ev = $('overnight-events');
    ev.textContent = (o.events || []).map(e => `${e.time} ${e.title}`).join(' · ');
    const ld = $('overnight-leaders');
    if (ld) {
        ld.textContent = (o.leaders || []).map(l =>
            `📰 ${l.sym} 장전 ${l.pct >= 0 ? '+' : ''}${l.pct.toFixed(1)}% · ${String(l.title).slice(0, 60)}`).join(' · ');
    }
    const cs = $('overnight-cause');
    if (cs) {
        if (o.cause && o.cause.kind === 'leaders') {
            const arrow = (o.es_gap_pct != null && o.es_gap_pct < 0) ? '📉' : '📈';
            cs.textContent = `${arrow} 원인: ` + o.cause.drivers.map(d =>
                `${d.sym} ${d.pct >= 0 ? '+' : ''}${d.pct.toFixed(1)}% · ${String(d.title).slice(0, 60)}`).join(' vs ');
        } else if (o.cause && o.cause.kind === 'overseas') {
            cs.textContent = `🌏 같은 방향: ${o.cause.name} ${o.cause.pct >= 0 ? '+' : ''}${o.cause.pct.toFixed(2)}%`;
        } else {
            cs.textContent = '';
        }
    }
    el.classList.remove('hidden');
}

function renderReversal(r) {
    const panel = $('rev-panel');
    if (!panel) return;
    if (!r || !r.available) { panel.classList.add('hidden'); _revPrevConfAt = undefined; return; }
    panel.classList.remove('hidden');
    const badge = $('rev-badge');
    const segChgTxt = isNum(r.seg_change) ? `${r.seg_change > 0 ? '+' : ''}${r.seg_change}pt` : NA;
    const segTxt = r.seg_dir === 'up' ? `현재 추세 ▲ 상승 · ${r.seg_from || ''}부터 ${segChgTxt}`
        : (r.seg_dir === 'down' ? `현재 추세 ▼ 하락 · ${r.seg_from || ''}부터 ${segChgTxt}` : '뚜렷한 추세 없음');
    const defTxt = (r.defense != null && r.seg_dir) ? ` · 방어선 ${Number(r.defense).toLocaleString()}` : '';
    const flips = r.flips || [];
    const lf = flips.length ? flips[flips.length - 1] : null;
    const flipTxt = lf ? ` · 최근 전환 ${lf.at} ${lf.from === 'up' ? '상승' : '하락'}→${lf.to === 'up' ? '상승' : '하락'}` : '';
    const base = (r.state === 'flat' || r.state === 'forming') ? (r.note || segTxt)
        : ((r.note || '').includes('무효') ? `${r.note} · ${segTxt}${defTxt}` : `${segTxt}${defTxt}`);
    setText('rev-line1', base + flipTxt);
    const B = {
        flat: ['횡보 · 감지 대기', 'bg-slate-800 text-slate-400'],
        forming: ['추세 형성 중', 'bg-sky-950 text-sky-300 border border-sky-800'],
        hold: ['추세 유지', 'bg-slate-800 text-slate-200'],
        watch: [`⚠️ 전환 조짐 (${r.sig_count}/${r.sig_total})`, 'bg-amber-950 text-amber-300 border border-amber-700'],
        warn: [`🚨 전환 경보 (${r.sig_count}/${r.sig_total})`, 'bg-orange-950 text-orange-300 border border-orange-700'],
        confirmed: [`🔄 ${r.new_dir === 'up' ? '상승' : '하락'} 전환 확정${r.confirmed_at ? ' ' + r.confirmed_at : ''}`,
            r.new_dir === 'up' ? 'bg-emerald-600 text-white' : 'bg-rose-600 text-white'],
    };
    const b = B[r.state] || ['--', 'bg-slate-800 text-slate-300'];
    badge.innerText = b[0]; badge.className = `text-[11px] sm:text-[13px] font-black px-2 py-0.5 rounded ${b[1]}`;
    const chip = (label, v) => {
        if (v === true) return `<span class="text-[10px] sm:text-[11px] font-bold px-2 py-0.5 rounded bg-emerald-950 text-emerald-200 border border-emerald-700">✓ ${escapeHtml(label)}</span>`;
        if (v === false) return `<span class="text-[10px] sm:text-[11px] font-bold px-2 py-0.5 rounded bg-slate-900 text-slate-300 border border-slate-600">✕ ${escapeHtml(label)}</span>`;
        return `<span class="text-[10px] sm:text-[11px] font-bold px-2 py-0.5 rounded bg-slate-900 text-slate-400 border border-dashed border-slate-600">… ${escapeHtml(label)}</span>`;
    };
    const s = r.signals || {};
    $('rev-sigs').innerHTML = chip('VWAP 반대 마감', s.vwap) + chip('구조 방어선 돌파', s.orr) + chip('CVD 반전', s.cvd);
    const ev = $('rev-event'), ne = r.next_event;
    if (ne) {
        ev.classList.remove('hidden');
        ev.innerText = ne.mins > 0 ? `⚠️ ${ne.time} 지표 임박 (${ne.mins}분 전): ${ne.title} — 전환 주의 구간`
                                   : `⚠️ ${ne.time} 지표 발표 직후: ${ne.title}`;
    } else ev.classList.add('hidden');
    // 새 확정 발생 시 1회 소리 (기존 🔊 토글 연동, 첫 렌더에서는 울리지 않음)
    if (_revPrevConfAt !== undefined && r.confirmed_at && r.confirmed_at !== _revPrevConfAt
        && typeof soundOn !== 'undefined' && soundOn && typeof _beep === 'function') {
        if (r.new_dir === 'up') { _beep(660, 0.18, 0); _beep(990, 0.3, 0.22); }
        else { _beep(990, 0.18, 0); _beep(660, 0.3, 0.22); }
    }
    if (r.confirmed_at) _revPrevConfAt = r.confirmed_at;
    else if (_revPrevConfAt === undefined) _revPrevConfAt = null;
}

// Volume Profile 접기/펼치기 (2026-11-29 James 요청: 기본 접힘, 버튼으로 펼침).
// 데이터는 계속 로딩됨 (숨겨도 렌더링은 % 너비라 펼치면 바로 보임).
function toggleVp() {
    const body = document.getElementById('vp-body');
    const btn = document.getElementById('vp-toggle');
    if (!body || !btn) return;
    const open = body.classList.contains('hidden');
    body.classList.toggle('hidden', !open);
    btn.textContent = open ? '▼ 접기' : '▶ 펼쳐보기';
}

function renderVpHist(vp) {
    const box = document.getElementById('vp-hist');
    if (!box) return;
    const bins = (vp && Array.isArray(vp.bins) ? vp.bins : []).filter(b => b && isNum(b.p) && isNum(b.v));
    if (!bins.length) { box.innerHTML = ''; return; }
    const maxV = Math.max.apply(null, bins.map(b => b.v));
    const poc = vp.poc, val = vp.val, vah = vp.vah;
    // 최대 15행으로 제한해 한 칸씩 크게 표시 (POC 행은 홀수 인덱스여도 항상 유지)
    let rows = bins.slice().reverse(); // 고가 → 저가
    while (rows.length > 15) rows = rows.filter((b, i) => i % 2 === 0 || b.p === poc);
    box.innerHTML = rows.map(b => {
        const w = maxV > 0 ? Math.max(3, Math.min(100, Math.round(b.v / maxV * 100))) : 0;
        const isPoc = b.p === poc;
        const inVA = b.p >= val && b.p <= vah;
        const barCls = isPoc ? 'bg-emerald-400' : (inVA ? 'bg-sky-500' : 'bg-slate-600');
        const lblCls = isPoc ? 'text-emerald-300 font-black' : 'text-slate-100 font-bold';
        const pocTag = isPoc ? '<span class="ml-1 text-[8px] sm:text-[9px] font-black text-emerald-300 bg-emerald-950 border border-emerald-700 px-1 rounded">POC</span>' : '';
        return `<div class="flex items-center gap-1.5 py-[2px]">
            <span class="w-14 shrink-0 text-right font-mono text-[10px] sm:text-xs ${lblCls}">${b.p.toFixed(0)}</span>
            <div class="flex-1 h-[12px] bg-slate-900 rounded-sm overflow-hidden">
                <div class="${barCls} h-full rounded-sm" style="width:${w}%"></div>
            </div>${pocTag}
        </div>`;
    }).join('');
}

async function fetchRealMarketData(force = false, part = 'full') {
    // 인증 전에는 데이터 요청 차단 (잠금화면이 장식이던 문제 해결)
    if (!window.__AUTH_VERIFIED__) return;
    const isQ = part === 'quotes';
    const st = isQ ? _qState : _fullState;
    if (st.inFlight && !force) return;
    if (st.inFlight && force && st.ctrl) st.ctrl.abort(); // 강제 재요청 시 이전 요청 취소
    st.inFlight = true;
    const mySeq = ++st.seq;
    const startSeq = ++_reqStartSeq;
    const ctrl = new AbortController();
    st.ctrl = ctrl;
    const timer = setTimeout(() => ctrl.abort(), isQ ? 20000 : 30000);

    try {
        const headers = (typeof authHeaders === 'function') ? authHeaders() : {};
        const reqAuth = headers.Authorization || '';
        const url = isQ ? `${API_URL}?part=quotes` : `${API_URL}?cvd_tf=${currentCvdTf}&rsi_tf=${currentCvdTf}`;
        const res = await fetch(url, { signal: ctrl.signal, headers: headers });
        if (res.status === 401) {
            // quotes/full 병렬 폴링이라 "가장 최근 시작 요청"만 인정하면 다른 쪽이
            // 새로 시작했다는 이유만으로 진짜 만료를 놓친다. 대신 토큰 동일성으로 판정:
            // 요청 당시 토큰이 현재 토큰과 같고(= 재로그인으로 바뀌지 않았고),
            // 이 요청보다 늦게 시작해 성공 렌더된 응답이 없을 때만 만료로 처리한다.
            const curAuth = (typeof authHeaders === 'function') ? (authHeaders().Authorization || '') : '';
            const laterSuccess = Math.max(_lastQuoteRenderSeq, _lastFullRenderSeq) > startSeq;
            if (window.__AUTH_VERIFIED__ && reqAuth === curAuth && !laterSuccess
                && typeof handleAuthExpired === 'function') handleAuthExpired();
            return;
        }
        if (!res.ok) throw new Error(`HTTP ${res.status} ${res.statusText}`);
        const data = await res.json();
        if (mySeq !== st.seq || data.status !== 'success') return;

        const quoteRenderers = [
            () => renderStatus(data),
            () => renderPresence(data.presence),
            () => renderBreadth(data.breadth),
            () => renderQuote('spx', data.spx, { pct: true }),
            () => renderQuote('es', data.es, { pct: true }),
            () => { renderQuote('vix1d', data.vix1d, { invert: true }); renderQuote('vix', data.vix, { invert: true }); renderIvRank(data.iv_rank); },
            () => renderQuote('wti', data.wti, { pct: true }),
            () => renderQuote('brent', data.brent, { pct: true }),
        ];
        const fullRenderers = [
            () => renderShockAlert(data.shock_alert),
            () => renderEconEvents(data.econ_events),
            () => renderOvernight(data.overnight),
            () => renderRsi(data.rsi),
            () => renderRsiChart(data.rsi_chart),
            () => {
                const vp = data.volume_profile;
                setText('val-price', vp ? vp.val : null); setText('poc-price', vp ? vp.poc : null); setText('vah-price', vp ? vp.vah : null);
                setText('vp-source', vp ? vp.source : NA); setText('vp-timestamp', data.timestamp);
                renderVpHist(vp);
            },
            () => renderGex(data.gex, data.spx ? data.spx.price : null, data.levels),
            () => renderCvd(data.cvd),
            () => renderCvdOvernight(data.cvd_overnight, data.cvd ? data.cvd.session_mode : null),
            () => renderDirection(data.direction),
            () => renderReversal(data.reversal),
        ];
        const run = (fns) => fns.forEach(fn => { try { fn(); } catch (e) { console.error('렌더링 에러:', e); } });
        // 시세 구간: quotes/full 공통 순번으로 오래된 응답의 덮어쓰기 차단 (감사 S7)
        if (startSeq > _lastQuoteRenderSeq) {
            _lastQuoteRenderSeq = startSeq;
            run(quoteRenderers);
        }
        if (!isQ && startSeq > _lastFullRenderSeq) {
            _lastFullRenderSeq = startSeq;
            run(fullRenderers);
        }
    } catch (err) {
        if (err && err.name === 'AbortError' && mySeq !== st.seq) return; // 강제 재요청으로 취소된 이전 요청
        console.error('API Fetch 오류 상세:', err);
        if (mySeq === st.seq) setText('global-source-badge', 'API 연결 실패 · 재시도 중');
    } finally {
        clearTimeout(timer);
        if (mySeq === st.seq) { st.inFlight = false; st.ctrl = null; }
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const vpBtn = document.getElementById('vp-toggle');
    if (vpBtn) vpBtn.addEventListener('click', toggleVp);
});

// 폴링 시작점 (auth.js의 로그인 성공/토큰 확인 후에 호출됨)
let _pollStarted = false;
window.startAppPolling = function () {
    if (_pollStarted) { fetchRealMarketData(true); return; }
    _pollStarted = true;
    // CNBC 시세는 잠금 해제 후에만 시작 (quotes.js가 인증 전 호출을 차단함)
    if (typeof fetchCnbcMacroQuotes === 'function') fetchCnbcMacroQuotes(true);
    // 초기에는 full 1회만 (full 응답에 quotes 전체 포함 — 동시 이중 요청 방지).
    // quotes는 아래 인터벌 주기(10초)부터 시작한다.
    fetchRealMarketData(true);
    setInterval(() => fetchRealMarketData(false), FULL_POLL_MS);
    setInterval(() => fetchRealMarketData(false, 'quotes'), POLL_MS);
};
