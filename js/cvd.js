var currentCvdTf = '10m';
var currentCvdData = null;
var cvdBarsCache = [];

// app.js의 API_URL 상수 재사용 (배포 URL 변경 대응)
function cvdApiUrl() {
    try { return API_URL; } catch (e) { return 'https://0-dte-seven.vercel.app/api/market-data'; }
}

// escHtml(utils.js) 로드 순서 의존 제거: 없으면 자체 구현으로 폴백하고,
// 숫자 등 비문자열도 String 변환 후 이스케이프한다.
function escHtml(s) {
    // 전역 escapeHtml에 의존하지 않는 자체 구현 (이름이 비슷해 재귀 호출로
    // 렌더링 전체가 죽었던 사고 재발 방지 — 2026-12-22 야간 CVD 중단)
    if (s === null || s === undefined) return '';
    return String(s).replace(/[&<>"']/g, function(c) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
}

function safeSet(id, val) {
    var el = document.getElementById(id);
    if (el && val !== undefined && val !== null) {
        el.textContent = val;
    }
}

function fmtVolM(shares) {
    if (shares === null || shares === undefined || isNaN(shares)) return '--';
    var abs = Math.abs(shares);
    if (abs >= 1000000) return (shares / 1000000).toFixed(2) + 'M';
    if (abs >= 1000) { var k = Math.round(shares / 1000); return (k === 0 ? 0 : k) + 'K'; }
    var r = Math.round(shares);
    return (r === 0 ? 0 : r).toString(); // -0 방지
}

function fmtYAxisVol(shares) {
    if (shares === null || shares === undefined || isNaN(shares)) return '--';
    var abs = Math.abs(shares);
    if (abs >= 1000000) return (shares / 1000000).toFixed(1) + 'M';
    if (abs >= 1000) { var k2 = Math.round(shares / 1000); return (k2 === 0 ? 0 : k2) + 'K'; }
    var r2 = Math.round(shares);
    return (r2 === 0 ? 0 : r2).toString();
}

// 부호 포함 볼륨 표기 (CVD 값용: +1.25M / -800K)
function fmtSignedM(shares) {
    if (shares === null || shares === undefined || isNaN(shares)) return '--';
    var s = fmtVolM(shares);
    if (s === '0' || s === '-0') return '0'; // 미세 양수/음수의 '+0'·'-0' 표기 방지
    return (shares > 0 ? '+' : '') + s;
}

function formatEtTime(unixSec) {

    if (!unixSec) return '--';

    // hourCycle 'h23'으로 자정을 00으로 고정한다. hour12:false만으로는
    // 일부 브라우저(Chrome/Safari)에서 자정 구간이 24:00~24:59로 찍힌다.
    var s = new Date(unixSec * 1000)
        .toLocaleTimeString(
            'en-US',
            {
                timeZone: 'America/New_York',
                hourCycle: 'h23',
                hour: '2-digit',
                minute: '2-digit'
            }
        );
    return s.replace(/^24:/, '00:'); // h23 미지원 환경 방어
}

// 봉 자체의 ET 날짜(MM/DD). session_date는 야간에 "12/26 18:00"이나
// "12/26 18:00→12/27 09:30"처럼 시각이 섞인 문자열이라 날짜로 쓸 수 없고,
// 야간 세션은 자정을 넘으므로 봉 시각에서 직접 뽑는 게 정확하다.
function formatEtDate(unixSec) {
    if (!unixSec) return '';
    return new Date(unixSec * 1000)
        .toLocaleDateString(
            'en-US',
            {
                timeZone: 'America/New_York',
                month: '2-digit',
                day: '2-digit'
            }
        );
}

// CVD fetch 공통: AbortController 타임아웃 + seq 가드 (감사 S7).
// 새 요청이 시작되면 이전 요청을 취소하고, 늦게 도착한 오래된 응답은 폐기한다.
var _cvdFetchSeq = 0;
var _cvdFetchCtrl = null;
var _cvdFetchInFlight = false;
var _cvdFetchTf = null;
// TF 전환 직후 fetchRealMarketData(풀 조회)가 새 TF 응답을 가져오는 중이다.
// 그 사이 구 TF 응답이 먼저 도착해 renderCvd가 TF 불일치를 감지해도
// fetchCvdData로 풀 요청을 중복 발송하지 않도록 표시해 둔다.
var _cvdTfSwitchTf = null;
var _cvdTfSwitchUntil = 0;

function fetchCvdData(tf, onData) {
    var mySeq = ++_cvdFetchSeq;
    if (_cvdFetchCtrl) _cvdFetchCtrl.abort();
    var ctrl = new AbortController();
    _cvdFetchCtrl = ctrl;
    _cvdFetchInFlight = true;
    _cvdFetchTf = tf;
    var _fetch = (typeof fetchWithTimeout === 'function')
        ? fetchWithTimeout
        : function(url, opts, ms, c) {
            var t = setTimeout(function() { c.abort(); }, ms || 15000);
            return fetch(url, Object.assign({}, opts || {}, { signal: c.signal }))
                .finally(function() { clearTimeout(t); });
        };
    return _fetch(
        cvdApiUrl() + '?cvd_tf=' + encodeURIComponent(tf) + '&rsi_tf=' + encodeURIComponent(tf) + '&_t=' + Date.now(),
        { headers: (typeof authHeaders === 'function') ? authHeaders() : {} },
        20000, ctrl)
        .then(function(r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
        .then(function(d) {
            if (mySeq !== _cvdFetchSeq || tf !== currentCvdTf) return false; // 오래된 응답 폐기
            onData(d);
            return true;
        })
        .catch(function() { return mySeq === _cvdFetchSeq ? false : null; })
        .finally(function() {
            if (mySeq === _cvdFetchSeq) { _cvdFetchInFlight = false; _cvdFetchCtrl = null; }
        });
}

// Qabduun 1m / 5m / 10m / 15m / 30m / 1H yeroo cuqaasamu kallattiin tf sirrii waama
function changeCvdTimeframe(tf) {
    if (!tf) return;
    currentCvdTf = tf.toLowerCase();
    window.currentCvdTf = currentCvdTf;
    window.cvdTf = currentCvdTf;

    // 버튼 스타일 토글 (반응형 클래스 유지 — className 덮어쓰기 금지)
    var btns = document.querySelectorAll('#cvd-tf-group button');
    btns.forEach(function(btn) {
        var bText = (btn.getAttribute('data-tf') || btn.innerText || '').trim().toLowerCase();
        var active = (bText === currentCvdTf);
        btn.classList.toggle('bg-teal-600', active);
        btn.classList.toggle('text-white', active);
        btn.classList.toggle('font-bold', active);
        btn.classList.toggle('shadow', active);
        btn.classList.toggle('bg-slate-800/80', !active);
        btn.classList.toggle('text-slate-300', !active);
        btn.classList.toggle('hover:bg-slate-700', !active);
    });

    // 풀 엔드포인트는 한 번만 호출한다. fetchRealMarketData가 cvd_tf·rsi_tf를
    // 함께 보내 CVD와 RSI 배지를 같은 응답으로 갱신하므로, 별도 CVD 조회 후
    // 다시 풀 조회를 때리는 이중 호출을 하지 않는다 (Vercel/Schwab 쿼터 절약).
    // 이전 TF로 나가 있던 CVD 전용 조회는 취소하고, 풀 조회가 새 TF를
    // 가져오는 동안 구 TF 응답이 와도 중복 재조회하지 않게 표시한다.
    // (풀 조회 타임아웃 30초 + 여유. 만료 후에는 기존 재조회 경로로 복귀)
    _cvdFetchSeq++;
    if (_cvdFetchCtrl) { _cvdFetchCtrl.abort(); _cvdFetchCtrl = null; }
    _cvdFetchInFlight = false;
    _cvdTfSwitchTf = currentCvdTf;
    _cvdTfSwitchUntil = Date.now() + 35000;
    if (typeof fetchRealMarketData === 'function') {
        fetchRealMarketData(true);
    } else {
        fetchCvdData(currentCvdTf, function(d) { if (d && d.cvd) renderCvd(d.cvd); });
    }
}
window.changeCvdTimeframe = changeCvdTimeframe;
window.setCvdTimeframe = changeCvdTimeframe;

// stale 방지: CVD 데이터 없을 때 이전 세션 차트·수치를 모두 초기화
function clearCvdStale(reason) {
    currentCvdData = null;
    cvdBarsCache = [];
    var rb = document.getElementById('cvd-real-bars');
    if (rb) rb.innerHTML = '';
    var vg = document.getElementById('cvd-vertical-grids');
    if (vg) vg.innerHTML = '';
    var lp = document.getElementById('cvd-line-path');
    if (lp) lp.setAttribute('d', '');
    var pp = document.getElementById('cvd-price-path');
    if (pp) pp.setAttribute('d', '');
    var pb = document.getElementById('cvd-prior-badge');
    if (pb) pb.classList.add('hidden');
    safeSet('cvd-source', 'N/A');
    safeSet('cvd-data-time', 'Data as of --');
    safeSet('cvd-summary-text', reason || 'CVD 데이터를 불러올 수 없습니다.');
    safeSet('cvd-buy-pct', '▲ Buy --');
    safeSet('cvd-sell-pct', '▼ Sell --');
    ['10', '30', '60'].forEach(function(w) {
        safeSet('cvd-buy-pct-' + w, '▲ Buy --');
        safeSet('cvd-sell-pct-' + w, '▼ Sell --');
    });
    var bf = document.getElementById('cvd-bar-fill');
    if (bf) { bf.style.flex = 'none'; bf.style.width = '0%'; }
    var sf = document.getElementById('cvd-sell-fill');
    if (sf) { sf.style.flex = 'none'; sf.style.width = '0%'; }
    var pill0 = document.getElementById('cvd-status-pill');
    if (pill0) {
        pill0.textContent = '• Balanced';
        pill0.className = 'text-xs font-bold px-2.5 py-1 rounded bg-slate-800 text-slate-300 border border-slate-700';
    }
    safeSet('cvd-last-time', '--');
    safeSet('cvd-agg-range', '--');
    safeSet('cvd-data-desc', '--');
    safeSet('cvd-y-max', '--');
    safeSet('cvd-y-mid', '--');
    safeSet('cvd-inspect-cvd', '--');
    safeSet('cvd-recent-vol', '--');
    safeSet('cvd-total-vol', '--');
    var _vgc = document.getElementById('cvd-vol-gauge');
    if (_vgc) _vgc.innerHTML = '';
    var onl = document.getElementById('cvd-overnight-line');
    if (onl) onl.classList.add('hidden');
}

function renderCvd(cvd) {
    // 백엔드가 cvd: null을 내리면 이전 세션 막대·수치를 남기지 않고 비운다
    // (낡은 데이터를 현재처럼 보여주는 것보다 N/A가 낫다).
    if (!cvd) { clearCvdStale(); return; }
    if (cvd.cvd && !cvd.bars) cvd = cvd.cvd;
    if (!cvd) { clearCvdStale(); return; }

    var bars = cvd.bars || cvd.series || cvd.data || cvd.candles || [];
    if (!Array.isArray(bars) || bars.length === 0) { clearCvdStale(); return; }

    // Auto-refresh yeroo dhufu tf filatamee jiru (fakkeenyaaf 5m) chaartii 1mtiin akka hin balleessine eega
    var incomingSource = String(cvd.source || '');
    var symTag = incomingSource.indexOf('ES ') !== -1 ? 'ES ' : (incomingSource.indexOf('SPY ') !== -1 ? 'SPY ' : '');
    var expectedTag = symTag + (currentCvdTf === '1h' ? '1H' : currentCvdTf);
    if (symTag && incomingSource.indexOf(expectedTag) === -1) {
        // 같은 TF 요청이 이미 진행 중이면 그 응답이 올바른 TF를 그리므로 중복 재조회하지 않음
        if (_cvdFetchInFlight && _cvdFetchTf === currentCvdTf) return;
        // TF 전환 직후 풀 조회가 새 TF를 가져오는 중이면 그 응답을 기다린다
        if (_cvdTfSwitchTf === currentCvdTf && Date.now() < _cvdTfSwitchUntil) return;
        fetchCvdData(currentCvdTf, function(d) { if (d && d.cvd) renderCvdDirect(d.cvd); });
        return;
    }

    _cvdTfSwitchTf = null; // 올바른 TF 응답 도착 — 전환 대기 종료
    renderCvdDirect(cvd);
}

function renderCvdDirect(cvd) {
    if (!cvd) { clearCvdStale(); return; }
    var bars = cvd.bars || [];
    if (!bars.length) { clearCvdStale(); return; }
    currentCvdData = cvd;

    var tfLabel = (currentCvdTf === '1h' ? '1H' : currentCvdTf);
    var srcLabel = cvd.source || ('Charles Schwab (ES ' + tfLabel + ')');

    safeSet('cvd-title-sym', (cvd.source || '').indexOf('ES ') !== -1 ? 'ES' : 'SPY');
    safeSet('cvd-title-tf', tfLabel.toUpperCase());
    safeSet('cvd-source', srcLabel);
    safeSet('cvd-data-time', 'Data as of ' + (cvd.data_time || '--'));
    safeSet('cvd-x-caption', 'Time (Eastern Time, ET) · ' + tfLabel + ' Intervals');

    var sessMode = cvd.session_mode || (cvd.is_prior ? 'prior_rth' : 'rth_live');
    var priorBadge = document.getElementById('cvd-prior-badge');
    if (priorBadge) {
        priorBadge.classList.remove('hidden');
        var badgeTxt = {
            'rth_live': '🟢 당일 정규장 실시간',
            'rth_closed': '🟡 당일 정규장 마감',
            'prior_rth': '🟡 전일 정규장 마감',
            'overnight_live': '🌙 야간 세션 LIVE',
            'overnight_done': '🌙 야간 마감'
        }[sessMode] || '🟢 당일 정규장 실시간';
        priorBadge.textContent = badgeTxt;
    }

    // 백엔드가 명시한 단위 배율 사용 (휴리스틱 추측 제거)
    var unitMult = Number(cvd.vol_scale) > 0 ? Number(cvd.vol_scale) : 1000;

    var maxVolShares = 0; // 실제 최대값 기준 (얇은 야간 봉 과소 표시 방지)
    var totalVolShares = 0;
    var cvdVals = [0]; // 0 irraa jalqabuun sararri CVD akka faallaa hin deemne taasisa

    bars.forEach(function(b) {
        var vShares = Number(b.vol !== undefined ? b.vol : (b.volume || 0)) * unitMult;
        if (vShares > maxVolShares) maxVolShares = vShares;
        totalVolShares += vShares;
        cvdVals.push(Number(b.cvd_line !== undefined ? b.cvd_line : (b.cvd || 0)));
    });

    // CVD 라인 정규화용 min/max (우측 축 라벨과 라인 렌더링이 공유)
    var minCvd = Math.min.apply(null, cvdVals);
    var maxCvd = Math.max.apply(null, cvdVals);
    var cvdSpan = (maxCvd - minCvd) || 1;

    var buyPctRound = (cvd.buy_pct !== undefined && cvd.buy_pct !== null) ? Number(cvd.buy_pct) : 50;
    var sellPctRound = (cvd.sell_pct !== undefined && cvd.sell_pct !== null) ? Number(cvd.sell_pct) : (100 - buyPctRound);

    var totalBuyShares = Math.round(totalVolShares * (buyPctRound / 100));
    var totalSellShares = Math.max(0, totalVolShares - totalBuyShares);

    var buyVolText = cvd.buy_vol || fmtVolM(totalBuyShares);
    var sellVolText = cvd.sell_vol || fmtVolM(totalSellShares);

    var firstBar = bars[0];
    var lastBar = bars[bars.length - 1];
    var lastBarShares = Number(lastBar.vol !== undefined ? lastBar.vol : (lastBar.volume || 0)) * unitMult;

    var tStart = formatEtTime(firstBar.t);
    var tEndFull = cvd.last_bar_time || (formatEtTime(lastBar.t) + ':00 ET');
    // session_date는 야간에 시각이 섞인 문자열이라 날짜로 쓰지 않는다.
    // 마지막 봉의 ET 날짜를 쓰고, 봉별 표시는 inspectAt에서 봉마다 뽑는다.
    var sDate = formatEtDate(lastBar.t);

    safeSet('cvd-agg-range', cvd.aggregate_range || (formatEtDate(firstBar.t) + ' (' + tStart + ' ~ ' + tEndFull + ') · ' + bars.length + '개 ' + tfLabel + ' 봉'));
    safeSet('cvd-data-desc', cvd.data_desc || ('ES 정규장 · ' + srcLabel + ' · 체결 압력 CVD (BVC 추정치)'));

    var pill = document.getElementById('cvd-status-pill');
    if (pill) {
        // 백엔드 tone(buy_pct_raw 기준)을 그대로 쓴다 — 반올림값으로 재판정하면
        // 52.6%에서 백엔드 Balanced vs 화면 Buying Pressure로 어긋난다.
        var tone = cvd.tone || ((cvd.buy_pct_raw !== undefined && cvd.buy_pct_raw !== null)
            ? (Number(cvd.buy_pct_raw) >= 53 ? 'bull' : (Number(cvd.buy_pct_raw) <= 47 ? 'bear' : 'flat'))
            : (buyPctRound >= 53 ? 'bull' : (buyPctRound <= 47 ? 'bear' : 'flat')));
        if (tone === 'bull') {
            pill.textContent = '↑ Buying Pressure';
            pill.className = 'text-xs font-bold px-2.5 py-1 rounded bg-emerald-950/90 text-emerald-400 border border-emerald-700/60';
        } else if (tone === 'bear') {
            pill.textContent = '↓ Selling Pressure';
            pill.className = 'text-xs font-bold px-2.5 py-1 rounded bg-rose-950/90 text-rose-400 border border-rose-700/60';
        } else {
            pill.textContent = '• Balanced';
            pill.className = 'text-xs font-bold px-2.5 py-1 rounded bg-slate-800 text-slate-300 border border-slate-700';
        }
    }

    function setYLabel(id, text, color) {
        var el = document.getElementById(id);
        if (!el) return;
        el.textContent = text;
        el.setAttribute('fill', color);
        el.style.fill = color;
        el.style.color = color;
        el.style.fontWeight = 'bold';
        el.style.fontSize = '10px';
        el.style.fontFamily = 'monospace';
    }
    setYLabel('cvd-y-max', fmtYAxisVol(maxVolShares), '#38bdf8');
    setYLabel('cvd-y-mid', fmtYAxisVol(maxVolShares / 2), '#e2e8f0');

    safeSet('cvd-inspect-label', '마지막 봉');
    safeSet('cvd-last-time', cvd.data_time || (sDate + ' ' + tEndFull));
    safeSet('cvd-inspect-sub', '최근 봉');
    safeSet('cvd-recent-vol', cvd.recent_vol || fmtVolM(lastBarShares));
    safeSet('cvd-total-vol', cvd.total_vol || fmtVolM(totalVolShares));
    // 거래량 게이지 알림 pill (2026-11-19): 합계 옆에 평소보다 많음/적음 표시 (야간/본장 세션 자동)
    var vgEl = document.getElementById('cvd-vol-gauge');
    try {
    if (vgEl) {
        var gv = cvd.vol_gauge;
        if (gv) {
            var toneBg = {quiet: '#1e3a5f', avg: '#1e293b', busy: '#064e3b', hot: '#78350f', flat: '#1e293b'}[gv.tone] || '#1e293b';
            var toneFg = {quiet: '#93c5fd', avg: '#94a3b8', busy: '#6ee7b7', hot: '#fcd34d', flat: '#94a3b8'}[gv.tone] || '#94a3b8';
            var sessWord = gv.session === 'rth' ? '일' : '밤';
            var pctTxt = (gv.pct !== undefined && gv.pct !== null) ? (' ' + (gv.pct >= 0 ? '+' : '') + gv.pct + '%') : '';
            var title = (gv.ratio !== undefined && gv.ratio !== null)
                ? ('예상 최종 ' + gv.projected_fmt + ' · 최근 ' + gv.nights + sessWord + ' 평균 ' + gv.avg_fmt + ' · 비율 ' + gv.ratio)
                : (gv.avg != null ? '세션 초반 — 30분 이후에 평소 대비 판정 표시' : ('최근 평균 수집 중 (' + gv.nights + sessWord + ')'));
            vgEl.innerHTML = '<span style="background:' + toneBg + ';color:' + toneFg + ';font-weight:700;padding:1px 6px;border-radius:9999px;white-space:nowrap" title="' + escHtml(title) + '">' + escHtml(gv.label) + escHtml(pctTxt) + '</span>';
            vgEl.title = title;
        } else { vgEl.innerHTML = ''; }
    }
    } catch (e) {
        // 게이지는 부가 표시 — 실패해도 막대·Buy%·요약 렌더링을 막지 않는다
        if (vgEl) vgEl.innerHTML = '';
        if (window.console) console.error('CVD vol gauge 렌더링 에러:', e);
    }
    var lastCvdShares = Number(lastBar.cvd_line !== undefined ? lastBar.cvd_line : (lastBar.cvd || 0)) * unitMult;
    safeSet('cvd-inspect-cvd', fmtSignedM(lastCvdShares));

    safeSet('cvd-buy-pct', '▲ Buy ' + buyPctRound + '% (' + buyVolText + ')');
    safeSet('cvd-sell-pct', '▼ Sell ' + sellPctRound + '% (' + sellVolText + ')');

    // 최근 10분/30분/60분 매수/매도 % (2026-12-10: 세션 전체와 함께 표시)
    if (cvd.buy_pct_10 !== undefined && cvd.buy_pct_10 !== null) {
        var buyPct10 = Number(cvd.buy_pct_10);
        var sellPct10 = (cvd.sell_pct_10 !== undefined && cvd.sell_pct_10 !== null) ? Number(cvd.sell_pct_10) : (100 - buyPct10);
        safeSet('cvd-buy-pct-10', '▲ Buy ' + buyPct10 + '% (' + (cvd.buy_vol_10 || '--') + ')');
        safeSet('cvd-sell-pct-10', '▼ Sell ' + sellPct10 + '% (' + (cvd.sell_vol_10 || '--') + ')');
    } else {
        safeSet('cvd-buy-pct-10', '▲ Buy --');
        safeSet('cvd-sell-pct-10', '▼ Sell --');
    }
    if (cvd.buy_pct_30 !== undefined && cvd.buy_pct_30 !== null) {
        var buyPct30 = Number(cvd.buy_pct_30);
        var sellPct30 = (cvd.sell_pct_30 !== undefined && cvd.sell_pct_30 !== null) ? Number(cvd.sell_pct_30) : (100 - buyPct30);
        safeSet('cvd-buy-pct-30', '▲ Buy ' + buyPct30 + '% (' + (cvd.buy_vol_30 || '--') + ')');
        safeSet('cvd-sell-pct-30', '▼ Sell ' + sellPct30 + '% (' + (cvd.sell_vol_30 || '--') + ')');
    } else {
        safeSet('cvd-buy-pct-30', '▲ Buy --');
        safeSet('cvd-sell-pct-30', '▼ Sell --');
    }
    if (cvd.buy_pct_60 !== undefined && cvd.buy_pct_60 !== null) {
        var buyPct60 = Number(cvd.buy_pct_60);
        var sellPct60 = (cvd.sell_pct_60 !== undefined && cvd.sell_pct_60 !== null) ? Number(cvd.sell_pct_60) : (100 - buyPct60);
        safeSet('cvd-buy-pct-60', '▲ Buy ' + buyPct60 + '% (' + (cvd.buy_vol_60 || '--') + ')');
        safeSet('cvd-sell-pct-60', '▼ Sell ' + sellPct60 + '% (' + (cvd.sell_vol_60 || '--') + ')');
    } else {
        safeSet('cvd-buy-pct-60', '▲ Buy --');
        safeSet('cvd-sell-pct-60', '▼ Sell --');
    }

    var barFill = document.getElementById('cvd-bar-fill');
    if (barFill) { barFill.style.flex = 'none'; barFill.style.width = Math.max(0, Math.min(100, Number(buyPctRound) || 0)) + '%'; }
    var sellFill = document.getElementById('cvd-sell-fill');
    if (sellFill) { sellFill.style.flex = 'none'; sellFill.style.width = Math.max(0, Math.min(100, Number(sellPctRound) || 0)) + '%'; }

    var extraTxt = '';
    if (cvd.fallback_note) {
        extraTxt += ' · ⚠️ ' + cvd.fallback_note;
    }
    if (cvd.divergence && cvd.divergence.text) {
        extraTxt += ' · ' + (cvd.divergence.type === 'bearish' ? '🔻' : '🔺') + cvd.divergence.text;
    }
    if (cvd.momentum && cvd.momentum.text) {
        extraTxt += ' · ' + cvd.momentum.text;
    }
    safeSet('cvd-summary-text', (cvd.summary_text || cvd.summary || ('CVD Flow: Buy ' + buyPctRound + '% / Sell ' + sellPctRound + '% in session.')) + extraTxt);

    var svg = document.getElementById('cvd-bars-svg');
    if (!svg) return;

    var vGridGroup = document.getElementById('cvd-vertical-grids');
    if (vGridGroup) vGridGroup.innerHTML = '';

    var xStart = 40, xEnd = 480, yTop = 20, yZero = 110;
    var staticLines = [];
    // 축 선은 명시 클래스(cvd-axis-line)로만 찾는다 — 범례용 line이 추가돼도
    // 축 좌표가 엉뚱하게 잡히지 않게. 클래스가 없으면 옛 휴리스틱으로 폴백.
    var allLines = svg.querySelectorAll('line.cvd-axis-line');
    if (!allLines.length) allLines = svg.querySelectorAll('line');
    for (var li = 0; li < allLines.length; li++) {
        var ln = allLines[li];
        if (vGridGroup && vGridGroup.contains(ln)) continue;
        var ly1 = parseFloat(ln.getAttribute('y1'));
        var ly2 = parseFloat(ln.getAttribute('y2'));
        if (!isNaN(ly1) && Math.abs(ly1 - ly2) < 1) {
            staticLines.push(ln);
        }
    }

    if (staticLines.length >= 2) {
        staticLines.sort(function(a, b) {
            return parseFloat(a.getAttribute('y1')) - parseFloat(b.getAttribute('y1'));
        });
        var topLn = staticLines[0];
        var botLn = staticLines[staticLines.length - 1];
        xStart = parseFloat(topLn.getAttribute('x1')) || 40;
        xEnd = parseFloat(topLn.getAttribute('x2')) || 480;
        yTop = parseFloat(topLn.getAttribute('y1')) || 20;
        yZero = parseFloat(botLn.getAttribute('y1')) || 110;
    }

    var chartW = xEnd - xStart;
    var chartH = yZero - yTop;
    var stepX = chartW / bars.length;
    var barW = Math.max(0.6, Math.min(18, stepX * 0.72)); // 1m 390봉에서도 겹치지 않게 stepX 비례

    if (vGridGroup) {
        var gridHtml = '';
        // 시간 라벨 후보: 정각/30분 봉 + 첫 봉. 라벨 폭(8.5px monospace "HH:MM"
        // ≈ 26px)보다 간격이 좁으면 건너뛰어 겹침을 막는다 (1H 야간 16봉이면
        // 전 봉이 정각이라 라벨이 뭉개졌음). 그리드 선은 후보 전부 유지.
        var labelCands = [];
        bars.forEach(function(b, i) {
            var tStr = formatEtTime(b.t);
            var mins = tStr.split(':')[1];
            var isHalfHour = (mins === '00' || mins === '30');
            if (isHalfHour || i === 0) {
                var gx = xStart + (i + 0.5) * stepX;
                if (isHalfHour) {
                    gridHtml += '<line x1="' + gx.toFixed(1) + '" y1="' + yTop.toFixed(1) + '" x2="' + gx.toFixed(1) + '" y2="' + yZero.toFixed(1) + '" stroke="rgba(71, 85, 105, 0.35)" stroke-width="1" stroke-dasharray="2,3" />';
                }
                labelCands.push({ x: gx, t: tStr });
            }
        });
        // 우측 끝 라벨은 실제 마지막 봉 종료 시각 (장중이면 현재 봉 끝,
        // 마감 후면 16:00/조기폐장 13:00이 자동으로 찍힌다 — 하드코딩 금지)
        var tfMins = { '1m': 1, '5m': 5, '10m': 10, '15m': 15, '30m': 30, '1h': 60 }[currentCvdTf] || 10;
        var endLabel = formatEtTime(lastBar.t + tfMins * 60);
        var LABEL_W = 26, LABEL_GAP = 34; // 라벨 폭 + 최소 여백 (viewBox 단위)
        var keptLabels = [];
        labelCands.forEach(function(c) {
            if (!keptLabels.length || c.x - keptLabels[keptLabels.length - 1].x >= LABEL_GAP) {
                keptLabels.push(c);
            }
        });
        // 끝 라벨(우측 정렬, [xEnd-LABEL_W, xEnd] 차지)과 겹치는 직전 라벨 생략
        while (keptLabels.length &&
               keptLabels[keptLabels.length - 1].x + LABEL_W / 2 > xEnd - LABEL_W - 2) {
            keptLabels.pop();
        }
        keptLabels.forEach(function(c, idx) {
            // 첫 라벨이 왼쪽 축 밖으로 나가면 start 정렬로 안쪽에 붙인다
            var anchor = (idx === 0 && c.x - LABEL_W / 2 < xStart) ? 'start' : 'middle';
            var tx = anchor === 'start' ? xStart : c.x;
            gridHtml += '<text x="' + tx.toFixed(1) + '" y="' + (yZero + 13).toFixed(1) + '" fill="#94a3b8" font-size="8.5" font-family="monospace" text-anchor="' + anchor + '">' + escHtml(c.t) + '</text>';
        });
        gridHtml += '<line x1="' + xEnd.toFixed(1) + '" y1="' + yTop.toFixed(1) + '" x2="' + xEnd.toFixed(1) + '" y2="' + yZero.toFixed(1) + '" stroke="rgba(71, 85, 105, 0.35)" stroke-width="1" stroke-dasharray="2,3" />';
        gridHtml += '<text x="' + xEnd.toFixed(1) + '" y="' + (yZero + 13).toFixed(1) + '" fill="#94a3b8" font-size="8.5" font-family="monospace" text-anchor="end">' + escHtml(endLabel) + '</text>';
        // CVD 우측 축 라벨 (CVD 라인은 자체 스케일로 정규화 — 좌측 볼륨 축과 무관)
        var yForCvd = function(cv) { return yZero - (((cv - minCvd) / cvdSpan) * (chartH * 0.82) + chartH * 0.08); };
        var midCvd = (maxCvd + minCvd) / 2;
        gridHtml += '<text x="' + (xEnd + 6).toFixed(1) + '" y="' + (yForCvd(maxCvd) + 3).toFixed(1) + '" fill="#fbbf24" font-size="9" font-family="monospace">' + escHtml(fmtSignedM(maxCvd * unitMult)) + '</text>';
        gridHtml += '<text x="' + (xEnd + 6).toFixed(1) + '" y="' + (yForCvd(midCvd) + 3).toFixed(1) + '" fill="#fbbf24" font-size="9" font-family="monospace">' + escHtml(fmtSignedM(midCvd * unitMult)) + '</text>';
        gridHtml += '<text x="' + (xEnd + 6).toFixed(1) + '" y="' + (yForCvd(minCvd) + 3).toFixed(1) + '" fill="#fbbf24" font-size="9" font-family="monospace">' + escHtml(fmtSignedM(minCvd * unitMult)) + '</text>';
        // CVD 0 기준선 — 양수/음수 전환 지점을 축 없이 읽을 수 있게
        if (minCvd < 0 && maxCvd > 0) {
            var y0 = yForCvd(0);
            gridHtml += '<line x1="' + xStart.toFixed(1) + '" y1="' + y0.toFixed(1) + '" x2="' + xEnd.toFixed(1) + '" y2="' + y0.toFixed(1) + '" stroke="rgba(251, 191, 36, 0.45)" stroke-width="1" stroke-dasharray="4,3" />';
        }
        vGridGroup.innerHTML = gridHtml;
    }

    var realBarsGroup = document.getElementById('cvd-real-bars');
    if (realBarsGroup) {
        var barsHtml = '';
        bars.forEach(function(b, i) {
            var vShares = Number(b.vol !== undefined ? b.vol : (b.volume || 0)) * unitMult;
            var bx = xStart + (i + 0.5) * stepX - barW / 2;
            var bh = Math.max(2, (vShares / (maxVolShares || 1)) * chartH);
            var by = yZero - bh;
            var fill = b.is_bull ? 'rgba(16, 185, 129, 0.75)' : 'rgba(244, 63, 94, 0.75)';
            var stroke = b.is_bull ? '#10b981' : '#f43f5e';
            barsHtml += '<rect x="' + bx.toFixed(1) + '" y="' + by.toFixed(1) + '" width="' + barW.toFixed(1) + '" height="' + bh.toFixed(1) + '" fill="' + fill + '" stroke="' + stroke + '" stroke-width="' + (barW < 2 ? '0.3' : '0.8') + '" rx="1" />';
        });
        realBarsGroup.innerHTML = barsHtml;
    }

    // (C) Sarara keelloo CVD (0 기준선 포함하여 1H에서도 방향 왜곡 방지)
    // minCvd/maxCvd/cvdSpan은 상단에서 계산됨 (우측 축 라벨과 공유)
    var linePath = document.getElementById('cvd-line-path');
    if (linePath && cvdVals.length) {
        var pathD = '';
        bars.forEach(function(b, i) {
            var cVal = Number(b.cvd_line !== undefined ? b.cvd_line : (b.cvd || 0));
            var px = xStart + (i + 0.5) * stepX;
            var py = yZero - (((cVal - minCvd) / cvdSpan) * (chartH * 0.82) + chartH * 0.08);
            pathD += (i === 0 ? 'M ' : ' L ') + px.toFixed(1) + ' ' + py.toFixed(1);
        });
        linePath.setAttribute('d', pathD);
        linePath.setAttribute('stroke', '#fbbf24');
        linePath.setAttribute('stroke-width', '2');
        linePath.setAttribute('fill', 'none');
    }

    // (D) 가격 오버레이 — 다이버전스를 눈으로 확인 (백엔드 bars의 h/l/c 활용)
    var pricePath = document.getElementById('cvd-price-path');
    if (!pricePath && svg) {
        pricePath = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        pricePath.setAttribute('id', 'cvd-price-path');
        svg.appendChild(pricePath);
    }
    if (pricePath) {
        var closes = [];
        bars.forEach(function(b) { var v = Number(b.c); if (isFinite(v)) closes.push(v); });
        if (closes.length > 1) {
            var pMin = Math.min.apply(null, closes), pMax = Math.max.apply(null, closes);
            var pSpan = (pMax - pMin) || 1;
            var pD = '';
            bars.forEach(function(b, i) {
                var v = Number(b.c); if (!isFinite(v)) return;
                var px = xStart + (i + 0.5) * stepX;
                var py = yZero - (((v - pMin) / pSpan) * (chartH * 0.62) + chartH * 0.12);
                pD += (pD === '' ? 'M ' : ' L ') + px.toFixed(1) + ' ' + py.toFixed(1);
            });
            pricePath.setAttribute('d', pD);
            pricePath.setAttribute('stroke', 'rgba(226, 232, 240, 0.85)');
            pricePath.setAttribute('stroke-width', '1.4');
            pricePath.setAttribute('fill', 'none');
        } else {
            pricePath.setAttribute('d', '');
        }
    }

    cvdBarsCache = { bars: bars, unitMult: unitMult, xStart: xStart, xEnd: xEnd, sDate: sDate, tEndFull: tEndFull, lastBarShares: lastBarShares };
}

function initCvdInteraction() {
    var svg = document.getElementById('cvd-bars-svg');
    if (!svg) return;

    function barCvdShares(bar, unit) {
        return Number(bar.cvd_line !== undefined ? bar.cvd_line : (bar.cvd || 0)) * unit;
    }

    function inspectAt(clientX) {
        if (!cvdBarsCache || !cvdBarsCache.bars || !cvdBarsCache.bars.length) return;
        var rect = svg.getBoundingClientRect();
        // preserveAspectRatio 기본값(xMidYMid meet): 비율이 다르면 레터박스 여백이
        // 생기므로 실제 그려진 콘텐츠 영역 기준으로 viewBox 좌표로 변환한다.
        var vbW = (svg.viewBox && svg.viewBox.baseVal && svg.viewBox.baseVal.width) || 540;
        var vbH = (svg.viewBox && svg.viewBox.baseVal && svg.viewBox.baseVal.height) || 134;
        var scale = Math.min(rect.width / vbW, rect.height / vbH) || 1;
        var offsetX = (rect.width - vbW * scale) / 2;
        var plotX = (clientX - rect.left - offsetX) / scale;
        var x0 = cvdBarsCache.xStart, x1 = cvdBarsCache.xEnd;
        var relX = (plotX - x0) / ((x1 - x0) || 1);
        var idx = Math.min(cvdBarsCache.bars.length - 1, Math.max(0, Math.floor(relX * cvdBarsCache.bars.length)));
        var bar = cvdBarsCache.bars[idx];
        if (!bar) return;

        var vShares = Number(bar.vol !== undefined ? bar.vol : (bar.volume || 0)) * cvdBarsCache.unitMult;
        safeSet('cvd-inspect-label', '선택 봉');
        // 봉 자체의 날짜 사용 — 야간 세션은 자정을 넘어 날짜가 바뀐다
        var barDate = formatEtDate(bar.t);
        safeSet('cvd-last-time', (barDate ? barDate + ' ' : '') + formatEtTime(bar.t) + ':00 ET');
        safeSet('cvd-inspect-sub', bar.is_bull ? '매수 우세 봉' : '매도 우세 봉');
        safeSet('cvd-recent-vol', fmtVolM(vShares));
        safeSet('cvd-inspect-cvd', fmtSignedM(barCvdShares(bar, cvdBarsCache.unitMult)));
    }

    function resetInspect() {
        if (!cvdBarsCache || !cvdBarsCache.bars || !cvdBarsCache.bars.length) return;
        var lastBar = cvdBarsCache.bars[cvdBarsCache.bars.length - 1];
        safeSet('cvd-inspect-label', '마지막 봉');
        safeSet('cvd-last-time', (currentCvdData && currentCvdData.data_time) || (cvdBarsCache.sDate + ' ' + cvdBarsCache.tEndFull));
        safeSet('cvd-inspect-sub', '최근 봉');
        safeSet('cvd-recent-vol', fmtVolM(cvdBarsCache.lastBarShares));
        safeSet('cvd-inspect-cvd', fmtSignedM(barCvdShares(lastBar, cvdBarsCache.unitMult)));
    }

    svg.addEventListener('mousemove', function(e) { inspectAt(e.clientX); });
    svg.addEventListener('mouseleave', resetInspect);
    // 모바일 터치 지원. 세로 스크롤로 판별되면 선택 봉 표시를 풀고
    // 이후 이동은 무시한다. 스크롤 시 브라우저는 touchend 대신
    // touchcancel을 보내므로 그것도 반드시 받아 상태를 되돌린다.
    var touchStartX = null, touchStartY = null, touchScrolling = false;
    svg.addEventListener('touchstart', function(e) {
        if (e.touches.length > 0) {
            touchStartX = e.touches[0].clientX;
            touchStartY = e.touches[0].clientY;
            touchScrolling = false;
            inspectAt(e.touches[0].clientX);
        }
    }, { passive: true });
    svg.addEventListener('touchmove', function(e) {
        if (e.touches.length === 0 || touchScrolling) return;
        var dx = Math.abs(e.touches[0].clientX - (touchStartX || 0));
        var dy = Math.abs(e.touches[0].clientY - (touchStartY || 0));
        if (dy > 10 && dy > dx) { // 세로 스크롤 의도 — 선택 상태 해제
            touchScrolling = true;
            resetInspect();
            return;
        }
        inspectAt(e.touches[0].clientX);
    }, { passive: true });
    function endTouch() {
        touchStartX = null;
        touchStartY = null;
        touchScrolling = false;
        resetInspect();
    }
    svg.addEventListener('touchend', endTouch);
    svg.addEventListener('touchcancel', endTouch);
}

document.addEventListener('DOMContentLoaded', function() {
    initCvdInteraction();
    // TF 버튼: 인라인 onclick 제거 후 여기서 바인딩 (CSP script-src 'unsafe-inline' 불필요화)
    document.querySelectorAll('#cvd-tf-group button').forEach(function(btn) {
        btn.addEventListener('click', function() { changeCvdTimeframe(btn.getAttribute('data-tf') || btn.innerText); });
    });
});

// 야간 ES CVD 한 줄 표시 (전일 18:00 → 당일 09:30 ET)
// 메인 차트가 야간 LIVE를 표시 중이면 중복이므로 숨김.
// 정규장 실시간 중에도 숨김 — 지난밤 최종 집계라 장중에는 참고 가치가 낮고
// 실시간 데이터로 오인되기 쉬움 (James 2026-10-22 제보). 장전·장후·주말에만 표시.
function renderCvdOvernight(cvdOn, mainMode) {
    var el = document.getElementById('cvd-overnight-line');
    if (!el) return;
    if (!cvdOn || !cvdOn.bars || !cvdOn.bars.length || mainMode === 'overnight_live' || mainMode === 'rth_live') {
        el.classList.add('hidden');
        return;
    }
    el.classList.remove('hidden');
    var toneTxt = cvdOn.tone === 'bull' ? '매수 우세' : (cvdOn.tone === 'bear' ? '매도 우세' : '균형');
    var toneCls = cvdOn.tone === 'bull' ? 'text-emerald-300' : (cvdOn.tone === 'bear' ? 'text-rose-300' : 'text-slate-300');
    var scale = Number(cvdOn.vol_scale) > 0 ? Number(cvdOn.vol_scale) : 1000;
    var lastCvd = Number(cvdOn.bars[cvdOn.bars.length - 1].cvd_line || 0) * scale;
    var unitLbl = cvdOn.vol_unit_label || '계약';
    el.innerHTML = '🌙 야간 CVD <span class="' + toneCls + ' font-bold">' + escHtml(toneTxt) + '</span>'
        + ' <span class="text-slate-500">' + escHtml(cvdOn.aggregate_range || '') + '</span>'
        + ' · Buy ' + escHtml(cvdOn.buy_pct) + '% / Sell ' + escHtml(cvdOn.sell_pct) + '%'
        + ' · CVD <span class="text-amber-200 font-bold">' + escHtml(fmtSignedM(lastCvd)) + '</span> ' + escHtml(unitLbl);
}
