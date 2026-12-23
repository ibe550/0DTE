var currentCvdTf = '10m';
var currentCvdData = null;
var cvdBarsCache = [];

// app.js의 API_URL 상수 재사용 (배포 URL 변경 대응)
function cvdApiUrl() {
    try { return API_URL; } catch (e) { return 'https://0-dte-seven.vercel.app/api/market-data'; }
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
    if (abs >= 1000) return (shares / 1000).toFixed(0) + 'K';
    return Math.round(shares).toString();
}

function fmtYAxisVol(shares) {
    if (shares === null || shares === undefined || isNaN(shares)) return '--';
    var abs = Math.abs(shares);
    if (abs >= 1000000) return (shares / 1000000).toFixed(1) + 'M';
    if (abs >= 1000) return Math.round(shares / 1000) + 'K';
    return Math.round(shares).toString();
}

// 부호 포함 볼륨 표기 (CVD 값용: +1.25M / -800K)
function fmtSignedM(shares) {
    if (shares === null || shares === undefined || isNaN(shares)) return '--';
    var s = fmtVolM(shares);
    return (shares > 0 ? '+' : '') + s;
}

function formatEtTime(unixSec) {

    if (!unixSec) return '--';

    return new Date(unixSec * 1000)
        .toLocaleTimeString(
            'en-US',
            {
                timeZone: 'America/New_York',
                hour12: false,
                hour: '2-digit',
                minute: '2-digit'
            }
        );
}

// CVD fetch 공통: AbortController 타임아웃 + seq 가드 (감사 S7).
// 새 요청이 시작되면 이전 요청을 취소하고, 늦게 도착한 오래된 응답은 폐기한다.
var _cvdFetchSeq = 0;
var _cvdFetchCtrl = null;
var _cvdFetchInFlight = false;
var _cvdFetchTf = null;

function fetchCvdData(tf, onData) {
    var mySeq = ++_cvdFetchSeq;
    if (_cvdFetchCtrl) _cvdFetchCtrl.abort();
    var ctrl = new AbortController();
    _cvdFetchCtrl = ctrl;
    _cvdFetchInFlight = true;
    _cvdFetchTf = tf;
    return fetchWithTimeout(
        cvdApiUrl() + '?cvd_tf=' + encodeURIComponent(tf) + '&_t=' + Date.now(),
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

    // 5m cuqaasamee 1m akka hin agarsiisneef kallattiin API cvd_tf waliin waama
    // (인증 헤더 필수 — 없으면 401이라 다음 정기 폴링까지 반영이 안 됨)
    var reqTf = currentCvdTf;
    fetchCvdData(reqTf, function(d) {
        if (d && d.cvd) {
            renderCvd(d.cvd);
        }
        // RSI 배지도 새 시간봉으로 바로 바꾸기 (2026-11-30: 30초 폴링까지 기다리면 안 바뀌는 줄 앎).
        if (typeof fetchRealMarketData === 'function') {
            fetchRealMarketData(true);
        }
    }).then(function(ok) {
        if (ok === false && reqTf === currentCvdTf && typeof fetchRealMarketData === 'function') {
            fetchRealMarketData();
        }
    });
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
    safeSet('cvd-inspect-cvd', '--');
    safeSet('cvd-recent-vol', '--');
    safeSet('cvd-total-vol', '--');
    var _vgc = document.getElementById('cvd-vol-gauge');
    if (_vgc) _vgc.innerHTML = '';
    var onl = document.getElementById('cvd-overnight-line');
    if (onl) onl.style.display = 'none';
}

function renderCvd(cvd) {
    if (!cvd) return;
    if (cvd.cvd && !cvd.bars) cvd = cvd.cvd;

    var bars = cvd.bars || cvd.series || cvd.data || cvd.candles || [];
    if (!Array.isArray(bars) || bars.length === 0) { clearCvdStale(); return; }

    // Auto-refresh yeroo dhufu tf filatamee jiru (fakkeenyaaf 5m) chaartii 1mtiin akka hin balleessine eega
    var incomingSource = String(cvd.source || '');
    var symTag = incomingSource.indexOf('ES ') !== -1 ? 'ES ' : (incomingSource.indexOf('SPY ') !== -1 ? 'SPY ' : '');
    var expectedTag = symTag + (currentCvdTf === '1h' ? '1H' : currentCvdTf);
    if (symTag && incomingSource.indexOf(expectedTag) === -1) {
        // 같은 TF 요청이 이미 진행 중이면 그 응답이 올바른 TF를 그리므로 중복 재조회하지 않음
        if (_cvdFetchInFlight && _cvdFetchTf === currentCvdTf) return;
        fetchCvdData(currentCvdTf, function(d) { if (d && d.cvd) renderCvdDirect(d.cvd); });
        return;
    }

    renderCvdDirect(cvd);
}

function renderCvdDirect(cvd) {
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
    var isOvernightSess = sessMode.indexOf('overnight') === 0;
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

    var maxVolShares = 1000;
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
    var sDate = cvd.session_date || (cvd.data_time ? cvd.data_time.split(' ')[0] : '');

    safeSet('cvd-agg-range', cvd.aggregate_range || (sDate + ' 정규장 (' + tStart + ' ~ ' + tEndFull + ') · ' + bars.length + '개 ' + tfLabel + ' 봉'));
    safeSet('cvd-data-desc', cvd.data_desc || ('ES 정규장 · ' + srcLabel + ' · 체결 압력 CVD (BVC 추정치)'));

    var pill = document.getElementById('cvd-status-pill');
    if (pill) {
        if (buyPctRound >= 53) {
            pill.textContent = '↑ Buying Pressure';
            pill.className = 'text-xs font-bold px-2.5 py-1 rounded bg-emerald-950/90 text-emerald-400 border border-emerald-700/60';
        } else if (buyPctRound <= 47) {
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
            vgEl.innerHTML = '<span style="background:' + toneBg + ';color:' + toneFg + ';font-weight:700;padding:1px 6px;border-radius:9999px;white-space:nowrap" title="' + escapeHtml(title) + '">' + escapeHtml(gv.label) + escapeHtml(pctTxt) + '</span>';
            vgEl.title = title;
        } else { vgEl.innerHTML = ''; }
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
    }
    if (cvd.buy_pct_30 !== undefined && cvd.buy_pct_30 !== null) {
        var buyPct30 = Number(cvd.buy_pct_30);
        var sellPct30 = (cvd.sell_pct_30 !== undefined && cvd.sell_pct_30 !== null) ? Number(cvd.sell_pct_30) : (100 - buyPct30);
        safeSet('cvd-buy-pct-30', '▲ Buy ' + buyPct30 + '% (' + (cvd.buy_vol_30 || '--') + ')');
        safeSet('cvd-sell-pct-30', '▼ Sell ' + sellPct30 + '% (' + (cvd.sell_vol_30 || '--') + ')');
    }
    if (cvd.buy_pct_60 !== undefined && cvd.buy_pct_60 !== null) {
        var buyPct60 = Number(cvd.buy_pct_60);
        var sellPct60 = (cvd.sell_pct_60 !== undefined && cvd.sell_pct_60 !== null) ? Number(cvd.sell_pct_60) : (100 - buyPct60);
        safeSet('cvd-buy-pct-60', '▲ Buy ' + buyPct60 + '% (' + (cvd.buy_vol_60 || '--') + ')');
        safeSet('cvd-sell-pct-60', '▼ Sell ' + sellPct60 + '% (' + (cvd.sell_vol_60 || '--') + ')');
    }

    var barFill = document.getElementById('cvd-bar-fill');
    if (barFill) barFill.style.width = Math.max(0, Math.min(100, Number(buyPctRound) || 0)) + '%';
    var sellFill = document.getElementById('cvd-sell-fill');
    if (sellFill) sellFill.style.width = Math.max(0, Math.min(100, Number(sellPctRound) || 0)) + '%';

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

    var xStart = 36, xEnd = 585, yTop = 24, yZero = 130;
    var staticLines = [];
    var allLines = svg.querySelectorAll('line');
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
        xStart = parseFloat(topLn.getAttribute('x1')) || 36;
        xEnd = parseFloat(topLn.getAttribute('x2')) || 585;
        yTop = parseFloat(topLn.getAttribute('y1')) || 24;
        yZero = parseFloat(botLn.getAttribute('y1')) || 130;
    }

    var chartW = xEnd - xStart;
    var chartH = yZero - yTop;
    var stepX = chartW / bars.length;
    var barW = Math.max(2, Math.min(18, stepX * 0.72));

    if (vGridGroup) {
        var gridHtml = '';
        bars.forEach(function(b, i) {
            var tStr = formatEtTime(b.t);
            var mins = tStr.split(':')[1];
            var isHalfHour = (mins === '00' || mins === '30');
            if (isHalfHour) {
                var gx = xStart + (i + 0.5) * stepX;
                gridHtml += '<line x1="' + gx.toFixed(1) + '" y1="' + yTop.toFixed(1) + '" x2="' + gx.toFixed(1) + '" y2="' + yZero.toFixed(1) + '" stroke="rgba(71, 85, 105, 0.35)" stroke-width="1" stroke-dasharray="2,3" />';
                gridHtml += '<text x="' + gx.toFixed(1) + '" y="' + (yZero + 13).toFixed(1) + '" fill="#94a3b8" font-size="9" font-family="monospace" text-anchor="middle">' + escapeHtml(tStr) + '</text>';
            }
        });
        var lastTimeStr = formatEtTime(lastBar.t);
        if (!isOvernightSess && lastTimeStr !== '16:00') {
            gridHtml += '<line x1="' + xEnd.toFixed(1) + '" y1="' + yTop.toFixed(1) + '" x2="' + xEnd.toFixed(1) + '" y2="' + yZero.toFixed(1) + '" stroke="rgba(71, 85, 105, 0.35)" stroke-width="1" stroke-dasharray="2,3" />';
            gridHtml += '<text x="' + xEnd.toFixed(1) + '" y="' + (yZero + 13).toFixed(1) + '" fill="#94a3b8" font-size="9" font-family="monospace" text-anchor="middle">16:00</text>';
        }
        // CVD 우측 축 라벨 (CVD 라인은 자체 스케일로 정규화 — 좌측 볼륨 축과 무관)
        var yForCvd = function(cv) { return yZero - (((cv - minCvd) / cvdSpan) * (chartH * 0.82) + chartH * 0.08); };
        var midCvd = (maxCvd + minCvd) / 2;
        gridHtml += '<text x="' + (xEnd + 6).toFixed(1) + '" y="' + (yForCvd(maxCvd) + 3).toFixed(1) + '" fill="#fbbf24" font-size="9" font-family="monospace">' + escapeHtml(fmtSignedM(maxCvd * unitMult)) + '</text>';
        gridHtml += '<text x="' + (xEnd + 6).toFixed(1) + '" y="' + (yForCvd(midCvd) + 3).toFixed(1) + '" fill="#fbbf24" font-size="9" font-family="monospace">' + escapeHtml(fmtSignedM(midCvd * unitMult)) + '</text>';
        gridHtml += '<text x="' + (xEnd + 6).toFixed(1) + '" y="' + (yForCvd(minCvd) + 3).toFixed(1) + '" fill="#fbbf24" font-size="9" font-family="monospace">' + escapeHtml(fmtSignedM(minCvd * unitMult)) + '</text>';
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
            barsHtml += '<rect x="' + bx.toFixed(1) + '" y="' + by.toFixed(1) + '" width="' + barW.toFixed(1) + '" height="' + bh.toFixed(1) + '" fill="' + fill + '" stroke="' + stroke + '" stroke-width="0.8" rx="1" />';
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
        var relX = (clientX - rect.left) / rect.width;
        var idx = Math.min(cvdBarsCache.bars.length - 1, Math.max(0, Math.floor(relX * cvdBarsCache.bars.length)));
        var bar = cvdBarsCache.bars[idx];
        if (!bar) return;

        var vShares = Number(bar.vol !== undefined ? bar.vol : (bar.volume || 0)) * cvdBarsCache.unitMult;
        safeSet('cvd-inspect-label', '선택 봉');
        safeSet('cvd-last-time', (cvdBarsCache.sDate ? cvdBarsCache.sDate + ' ' : '') + formatEtTime(bar.t) + ':00 ET');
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
    // 모바일 터치 지원
    svg.addEventListener('touchstart', function(e) {
        if (e.touches.length > 0) inspectAt(e.touches[0].clientX);
    }, { passive: true });
    svg.addEventListener('touchmove', function(e) {
        if (e.touches.length > 0) inspectAt(e.touches[0].clientX);
    }, { passive: true });
    svg.addEventListener('touchend', resetInspect);
}

document.addEventListener('DOMContentLoaded', function() {
    initCvdInteraction();
    // TF 버튼: 인라인 onclick 제거 후 여기서 바인딩 (CSP script-src 'unsafe-inline' 불필요화)
    document.querySelectorAll('#cvd-tf-group button').forEach(function(btn) {
        btn.addEventListener('click', function() { changeCvdTimeframe(btn.getAttribute('data-tf')); });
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
        el.style.display = 'none';
        return;
    }
    el.style.display = '';
    var toneTxt = cvdOn.tone === 'bull' ? '매수 우세' : (cvdOn.tone === 'bear' ? '매도 우세' : '균형');
    var toneCls = cvdOn.tone === 'bull' ? 'text-emerald-300' : (cvdOn.tone === 'bear' ? 'text-rose-300' : 'text-slate-300');
    var scale = Number(cvdOn.vol_scale) > 0 ? Number(cvdOn.vol_scale) : 1000;
    var lastCvd = Number(cvdOn.bars[cvdOn.bars.length - 1].cvd_line || 0) * scale;
    var unitLbl = cvdOn.vol_unit_label || '계약';
    el.innerHTML = '🌙 야간 CVD <span class="' + toneCls + ' font-bold">' + escapeHtml(toneTxt) + '</span>'
        + ' <span class="text-slate-500">' + escapeHtml(cvdOn.aggregate_range || '') + '</span>'
        + ' · Buy ' + escapeHtml(cvdOn.buy_pct) + '% / Sell ' + escapeHtml(cvdOn.sell_pct) + '%'
        + ' · CVD <span class="text-amber-200 font-bold">' + escapeHtml(fmtSignedM(lastCvd)) + '</span> ' + escapeHtml(unitLbl);
}
