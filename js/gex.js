let currentGexData = null;
let currentSpotPrice = null;
let currentLevels = null;
let chartBars = [];
let chartStepX = 0;
let _gLastDrawSize = null;  // resize 시 크기 변화 없으면 다시 그리지 않기 위한 기록

// 전역 의존성 가드 — utils.js 로드 순서가 어긋나도 차트가 죽지 않게 로컬 폴백 사용
const _g$ = (typeof $ === 'function') ? $ : (id) => document.getElementById(id);
const _gNA = (typeof NA !== 'undefined') ? NA : 'N/A';
const _gIsNum = (typeof isNum === 'function') ? isNum : (v) => typeof v === 'number' && isFinite(v);
const _gFmt = (typeof fmt === 'function') ? fmt
    : (v, d = 2) => (_gIsNum(v) ? v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }) : _gNA);
const _gSrcShort = (typeof srcShort === 'function') ? srcShort
    : (s) => (!s ? _gNA : String(s).replace('Charles Schwab', 'Schwab').replace('Yahoo Finance', 'Yahoo'));
function _gSetText(id, v) {
    if (typeof setText === 'function') { setText(id, v); return; }
    const el = _g$(id);
    if (el) el.innerText = (v === null || v === undefined || v === '') ? _gNA : v;
}

// ctx.roundRect 미지원(구형 iOS WebView) 폴백
function _gRoundRect(ctx, x, y, w, h, r) {
    const radii = Array.isArray(r) ? r : [r, r, r, r];
    if (typeof ctx.roundRect === 'function') { ctx.roundRect(x, y, w, h, radii); return; }
    const [tl, tr, br, bl] = radii.map(v => Math.max(0, Math.min(v || 0, w / 2, h / 2)));
    ctx.moveTo(x + tl, y);
    ctx.lineTo(x + w - tr, y); ctx.arcTo(x + w, y, x + w, y + tr, tr);
    ctx.lineTo(x + w, y + h - br); ctx.arcTo(x + w, y + h, x + w - br, y + h, br);
    ctx.lineTo(x + bl, y + h); ctx.arcTo(x, y + h, x, y + h - bl, bl);
    ctx.lineTo(x, y + tl); ctx.arcTo(x, y, x + tl, y, tl);
    ctx.closePath();
}

// 행사가별 콜/풋 GEX — maxVal 계산과 막대 그리기가 같은 식을 쓰도록 통일
function _gStrikeGex(s) {
    let c = s.call_gex_m, p = s.put_gex_m;
    if (!_gIsNum(c)) {
        if (_gIsNum(s.abs_gex_m) && _gIsNum(s.net_gex_m)) c = Math.max(0, (s.abs_gex_m + s.net_gex_m) / 2);
        else if (_gIsNum(s.net_gex_m)) c = Math.max(0, s.net_gex_m);
        else c = 0;
    }
    if (!_gIsNum(p)) {
        if (_gIsNum(s.abs_gex_m) && _gIsNum(s.net_gex_m)) p = Math.max(0, (s.abs_gex_m - s.net_gex_m) / 2);
        else if (_gIsNum(s.net_gex_m)) p = Math.max(0, -s.net_gex_m);
        else p = 0;
    }
    return { c, p };
}

// Y축 상한 nice number (1/2/2.5/5/10 × 10^n) — 100단위 올림으로 막대가 납작해지는 것 방지
function _gNiceMax(raw) {
    if (!_gIsNum(raw) || raw <= 0) return 10;
    const exp = Math.floor(Math.log10(raw));
    const base = Math.pow(10, exp);
    const f = raw / base;
    const nice = f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10;
    return nice * base;
}
function _gFmtAxis(v) {
    return Math.abs(v) >= 100 ? String(Math.round(v)) : String(Math.round(v * 10) / 10);
}

// 가격 → x 좌표: 막대 중심 배치와 같은 좌표계, 비균일 행사가 간격은 구간별 보간
function _gPriceToX(strikes, padX, stepX, px) {
    const n = strikes.length;
    if (!n || !_gIsNum(px)) return null;
    const center = (i) => padX + (i + 0.5) * stepX;
    if (n === 1) return center(0);
    if (px <= strikes[0].strike) {
        const k0 = strikes[0].strike, k1 = strikes[1].strike;
        if (k1 === k0) return center(0);
        return center(0) + (px - k0) / (k1 - k0) * stepX;
    }
    if (px >= strikes[n - 1].strike) {
        const k0 = strikes[n - 2].strike, k1 = strikes[n - 1].strike;
        if (k1 === k0) return center(n - 1);
        return center(n - 1) + (px - k1) / (k1 - k0) * stepX;
    }
    for (let i = 0; i < n - 1; i++) {
        const k0 = strikes[i].strike, k1 = strikes[i + 1].strike;
        if (px >= k0 && px <= k1) {
            if (k1 === k0) return center(i);
            return center(i) + (px - k0) / (k1 - k0) * stepX;
        }
    }
    return null;
}

// ─────────────────────────────────────────────────────────────
// 0DTE GEX 대칭 막대 그래프 렌더링 엔진
// ─────────────────────────────────────────────────────────────
function drawGexBarChart() {
    const canvas = _g$('gex-chart-canvas');
    if (!canvas || !currentGexData || !currentGexData.by_strike || !currentGexData.by_strike.length) {
        chartBars = [];
        chartStepX = 0;
        return;
    }

    const ctx = canvas.getContext('2d');
    if (!ctx) {
        chartBars = [];
        chartStepX = 0;
        return;
    }
    if (!canvas.style.width) { canvas.style.width = '100%'; canvas.style.height = '100%'; }
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) {
        // 숨김 상태에서는 이전 막대 좌표로 툴팁이 뜨지 않게 비우고,
        // 다시 보일 때 같은 크기여도 resize 핸들러가 건너뛰지 않게 기록을 지운다.
        chartBars = [];
        chartStepX = 0;
        _gLastDrawSize = null;
        const tt = _g$('gex-chart-tooltip');
        if (tt) tt.classList.add('hidden');
        return;
    }

    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    _gLastDrawSize = { w: rect.width, h: rect.height, dpr };
    ctx.scale(dpr, dpr);

    const w = rect.width;
    const h = rect.height;
    const padTop = 38;
    const padBottom = 40;
    const drawH = h - padTop - padBottom;
    const midY = padTop + drawH / 2;

    const strikes = [...currentGexData.by_strike].sort((a, b) => a.strike - b.strike);

    let rawMax = 0;
    strikes.forEach(s => {
        const { c, p } = _gStrikeGex(s);
        if (c > rawMax) rawMax = c;
        if (p > rawMax) rawMax = p;
    });
    const maxVal = _gNiceMax(Math.max(rawMax * 1.15, 1));

    // Y축 라벨 폭에 맞춘 동적 여백 (4~5자리 라벨 잘림 방지)
    ctx.font = 'bold 12px monospace';
    const yLabelW = Math.max(
        ctx.measureText(`+${_gFmtAxis(maxVal)}M`).width,
        ctx.measureText(`-${_gFmtAxis(maxVal)}M`).width
    );
    const padX = Math.ceil(yLabelW) + 24;
    const plotRight = w - 16;

    // 초협소 폭/높이에서는 stepX·drawH가 0 이하가 돼 라벨 간격 계산과
    // 막대 좌표가 깨지므로, 그리지 않고 이전 막대 좌표만 비운다.
    if (plotRight - padX <= 0 || drawH <= 0) {
        chartBars = [];
        chartStepX = 0;
        ctx.clearRect(0, 0, w, h);
        return;
    }

    ctx.clearRect(0, 0, w, h);

    // 1. 가로 그리드 점선 및 선명한 Y축 레이블
    const gridLevels = [
        { val: maxVal, y: padTop },
        { val: maxVal / 2, y: padTop + drawH * 0.25 },
        { val: 0, y: midY },
        { val: -maxVal / 2, y: padTop + drawH * 0.75 },
        { val: -maxVal, y: h - padBottom }
    ];

    gridLevels.forEach(gl => {
        ctx.strokeStyle = gl.val === 0 ? 'rgba(148, 163, 184, 0.9)' : 'rgba(51, 65, 85, 0.45)';
        ctx.lineWidth = gl.val === 0 ? 1.5 : 1;
        ctx.setLineDash(gl.val === 0 ? [] : [4, 4]);
        ctx.beginPath();
        ctx.moveTo(padX - 10, gl.y);
        ctx.lineTo(plotRight, gl.y);
        ctx.stroke();

        ctx.font = 'bold 12px monospace';
        ctx.textAlign = 'right';
        if (gl.val > 0) {
            ctx.fillStyle = '#34d399';
            ctx.fillText(`+${_gFmtAxis(gl.val)}M`, padX - 14, gl.y + 4);
        } else if (gl.val < 0) {
            ctx.fillStyle = '#fb7185';
            ctx.fillText(`-${_gFmtAxis(Math.abs(gl.val))}M`, padX - 14, gl.y + 4);
        } else {
            ctx.fillStyle = '#f8fafc';
            ctx.fillText('0', padX - 14, gl.y + 4);
        }
    });
    ctx.setLineDash([]);

    // 2. 동적 막대 너비 렌더링
    const stepX = (plotRight - padX) / strikes.length;
    chartStepX = stepX;
    const barWidth = Math.max(4, Math.min(48, stepX * 0.65));
    chartBars = [];

    // 모바일 X축 라벨: 폭이 부족하면 간격을 두고 표시 (핀 행사가는 항상 표시)
    const xFontPx = stepX < 26 ? 10 : 12;
    ctx.font = `bold ${xFontPx}px monospace`;
    const strikeLabelW = Math.max(...strikes.map(s => ctx.measureText(String(s.strike)).width), 1);
    const labelEvery = Math.max(1, Math.ceil((strikeLabelW + 4) / stepX));

    // 핀 배지는 labelEvery와 무관하게 항상 그리므로, 배지 박스와 겹치는
    // 인접 행사가 라벨은 건너뛴다 (좁은 화면에서 숫자끼리 겹치는 것 방지).
    const pinBoxes = [];
    strikes.forEach((s, idx) => {
        if (currentGexData.abs_pin_strike && Math.abs(currentGexData.abs_pin_strike - s.strike) < 2) {
            ctx.font = `bold ${xFontPx + 1}px monospace`;
            const pinW = ctx.measureText(String(s.strike)).width + 12;
            const cx = Math.max(pinW / 2, Math.min(w - pinW / 2, padX + (idx + 0.5) * stepX));
            pinBoxes.push({ idx, cx, half: pinW / 2 });
        }
    });

    strikes.forEach((s, idx) => {
        const x = padX + (idx + 0.5) * stepX;
        const { c: cGex, p: pGex } = _gStrikeGex(s);

        const callBarH = (cGex / maxVal) * (drawH / 2);
        const putBarH = (pGex / maxVal) * (drawH / 2);

        if (callBarH > 1) {
            ctx.fillStyle = '#10b981';
            ctx.beginPath();
            _gRoundRect(ctx, x - barWidth / 2, midY - callBarH, barWidth, callBarH, [4, 4, 0, 0]);
            ctx.fill();
        }

        if (putBarH > 1) {
            ctx.fillStyle = '#f43f5e';
            ctx.beginPath();
            _gRoundRect(ctx, x - barWidth / 2, midY, barWidth, putBarH, [0, 0, 4, 4]);
            ctx.fill();
        }

        const pinBox = pinBoxes.find(b => b.idx === idx);
        ctx.textAlign = 'center';
        if (pinBox) {
            ctx.font = `bold ${xFontPx + 1}px monospace`;
            const pinW = pinBox.half * 2;
            ctx.fillStyle = '#312e81';
            ctx.strokeStyle = '#818cf8';
            ctx.lineWidth = 1.5;
            ctx.beginPath();
            _gRoundRect(ctx, pinBox.cx - pinW / 2, h - padBottom + 6, pinW, 20, 5);
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = '#e0e7ff';
            ctx.fillText(String(s.strike), pinBox.cx, h - padBottom + 20);
        } else if (idx % labelEvery === 0) {
            ctx.font = `bold ${xFontPx}px monospace`;
            const labelHalf = ctx.measureText(String(s.strike)).width / 2;
            const overlapsPin = pinBoxes.some(b => Math.abs(x - b.cx) < labelHalf + b.half + 2);
            if (!overlapsPin) {
                ctx.fillStyle = '#f1f5f9';
                ctx.fillText(String(s.strike), x, h - padBottom + 19);
            }
        }

        ctx.strokeStyle = 'rgba(148, 163, 184, 0.6)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x, h - padBottom);
        ctx.lineTo(x, h - padBottom + 5);
        ctx.stroke();

        chartBars.push({ x, barWidth, strikeData: s, cGex, pGex });
    });

    const minK = strikes[0].strike;
    const maxK = strikes[strikes.length - 1].strike;

    // 3. 현재 지수 수직선 및 상단 배지 (막대 중심 좌표계와 동일한 변환)
    // 범위 밖이면 가장자리에 화살표 배지로 방향만 표시 (선이 사라져 현재가 위치를 모르는 것 방지)
    if (_gIsNum(currentSpotPrice) && strikes.length >= 1) {
        const outOfRange = currentSpotPrice < minK || currentSpotPrice > maxK;
        const spotX = outOfRange
            ? (currentSpotPrice < minK ? padX : plotRight)
            : _gPriceToX(strikes, padX, stepX, currentSpotPrice);
        if (spotX !== null) {
            ctx.strokeStyle = '#818cf8';
            ctx.lineWidth = 1.5;
            ctx.setLineDash([4, 3]);
            ctx.beginPath();
            ctx.moveTo(spotX, 6);
            ctx.lineTo(spotX, h - padBottom);
            ctx.stroke();
            ctx.setLineDash([]);

            const badgeTxt = (outOfRange ? (currentSpotPrice < minK ? '◀ ' : '▶ ') : '')
                + currentSpotPrice.toFixed(1);
            ctx.font = 'bold 12px monospace';
            const txtW = ctx.measureText(badgeTxt).width + 12;
            const badgeX = Math.max(txtW / 2 + 2, Math.min(w - txtW / 2 - 2, spotX));
            ctx.fillStyle = '#312e81';
            ctx.strokeStyle = '#a5b4fc';
            ctx.lineWidth = 1.5;
            ctx.beginPath();
            _gRoundRect(ctx, badgeX - txtW / 2, 6, txtW, 20, 4);
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = '#ffffff';
            ctx.textAlign = 'center';
            ctx.fillText(badgeTxt, badgeX, 20);
        }
    }

    // 4. 지지/저항 레벨 수직선 — 야간 ES 고/저 + 전일 고/저/종가
    if (currentLevels && strikes.length >= 1) {
        // 가독성 (2026-12-23 James): 라벨 색을 한 단계 밝게 — 선/라벨 공통
        const levelDefs = [
            { key: 'overnight_high', label: '야간고', color: '#fbbf24', dash: [6, 3] },
            { key: 'overnight_low', label: '야간저', color: '#fbbf24', dash: [6, 3] },
            { key: 'prev_high', label: '전고', color: '#7dd3fc', dash: [2, 3] },
            { key: 'prev_low', label: '전저', color: '#7dd3fc', dash: [2, 3] },
            { key: 'prev_close', label: '전종', color: '#cbd5e1', dash: [] },
        ];
        const labelSpots = [];
        levelDefs.forEach(ld => {
            const px = currentLevels[ld.key];
            if (!_gIsNum(px) || px < minK || px > maxK) return;
            const lx = _gPriceToX(strikes, padX, stepX, px);
            if (lx === null) return;
            ctx.strokeStyle = ld.color;
            ctx.lineWidth = 1.5;
            ctx.setLineDash(ld.dash);
            ctx.beginPath();
            ctx.moveTo(lx, 30);
            ctx.lineTo(lx, h - padBottom);
            ctx.stroke();
            ctx.setLineDash([]);
            labelSpots.push({ x: lx, label: ld.label, color: ld.color });
        });
        // 라벨: x순 정렬, 이전 라벨 폭까지 고려해 겹치지 않는 첫 행에 배치 (행 수 동적 확장)
        // 가독성 (2026-12-23 James): 10px monospace 한글은 작고 흐려서 12px sans + pill 테두리로 키움.
        // 현재가 배지(bold 12px + 테두리 pill) 수준으로 맞춤.
        labelSpots.sort((a, b) => a.x - b.x);
        ctx.font = 'bold 12px -apple-system, "Segoe UI", Roboto, sans-serif';
        const rowRight = [];  // 행별 마지막 라벨의 오른쪽 끝
        const MAX_LABEL_ROWS = 3;  // 행이 늘수록 막대 영역을 덮으므로 상한 (레벨 최대 5개)
        labelSpots.forEach(s => {
            const tw = ctx.measureText(s.label).width;
            const half = tw / 2 + 6;
            const cx = Math.max(padX + half, Math.min(plotRight - half, s.x));
            let row = rowRight.findIndex(r => cx - half >= r + 6);
            if (row === -1 && rowRight.length < MAX_LABEL_ROWS) { row = rowRight.length; rowRight.push(-Infinity); }
            if (row === -1) row = rowRight.indexOf(Math.min(...rowRight));  // 상한 도달 시 가장 여유 있는 행 재사용
            const ly = 45 + row * 21;
            ctx.fillStyle = 'rgba(2, 6, 23, 0.92)';
            ctx.strokeStyle = s.color;
            ctx.lineWidth = 1;
            ctx.beginPath();
            _gRoundRect(ctx, cx - half, ly - 13, tw + 12, 17, 4);
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = s.color;
            ctx.textAlign = 'center';
            ctx.fillText(s.label, cx, ly);
            rowRight[row] = cx + half;
        });
    }
}

// ─────────────────────────────────────────────────────────────
// 인터랙티브 툴팁 이벤트
// ─────────────────────────────────────────────────────────────
function initChartInteraction() {
    const canvas = _g$('gex-chart-canvas');
    const tt = _g$('gex-chart-tooltip');
    if (!canvas || !tt) return;

    function handlePointer(clientX, clientY) {
        if (!chartBars.length) return;
        const rect = canvas.getBoundingClientRect();
        const mouseX = clientX - rect.left;
        const mouseY = clientY - rect.top;

        let closest = null;
        let minDiff = Infinity;
        chartBars.forEach(b => {
            const diff = Math.abs(b.x - mouseX);
            if (diff < minDiff) {
                minDiff = diff;
                closest = b;
            }
        });

        const radius = Math.max(24, chartStepX / 2);
        if (closest && minDiff <= radius) {
            const s = closest.strikeData;
            _gSetText('tt-strike', `${s.strike} Strike`);
            const _cG = _gIsNum(closest.cGex) ? closest.cGex : 0;
            const _pG = _gIsNum(closest.pGex) ? closest.pGex : 0;
            const netVal = _gIsNum(s.net_gex_m) ? s.net_gex_m : (_cG - _pG);
            const netEl = _g$('tt-net');
            if (netEl) {
                netEl.innerText = `${netVal > 0 ? '+' : ''}${netVal.toFixed(1)}M`;
                netEl.className = `font-bold ${netVal >= 0 ? 'text-emerald-400' : 'text-rose-400'}`;
            }
            _gSetText('tt-calls', `+${_cG.toFixed(1)}M`);
            _gSetText('tt-puts', `-${_pG.toFixed(1)}M`);
            const absVal = _gIsNum(s.abs_gex_m) ? s.abs_gex_m : (_cG + _pG);
            _gSetText('tt-abs', `${absVal.toFixed(1)}M`);
            _gSetText('tt-call-oi', (s.call_oi ?? 0).toLocaleString());
            _gSetText('tt-put-oi', (s.put_oi ?? 0).toLocaleString());
            _gSetText('tt-call-vol', (s.call_vol ?? 0).toLocaleString());
            _gSetText('tt-put-vol', (s.put_vol ?? 0).toLocaleString());

            tt.classList.remove('hidden');
            const ttW = tt.offsetWidth || 190, ttH = tt.offsetHeight || 190;
            let ttLeft = closest.x + 16;
            if (ttLeft + ttW > rect.width) ttLeft = closest.x - ttW - 10;
            ttLeft = Math.max(4, Math.min(Math.max(4, rect.width - ttW - 4), ttLeft));
            let ttTop = mouseY - 70;
            if (ttTop + ttH > rect.height) ttTop = rect.height - ttH - 4;
            ttTop = Math.max(4, Math.min(Math.max(4, rect.height - ttH - 4), ttTop));

            tt.style.left = `${ttLeft}px`;
            tt.style.top = `${ttTop}px`;
        } else {
            tt.classList.add('hidden');
        }
    }

    canvas.addEventListener('mousemove', (e) => handlePointer(e.clientX, e.clientY));
    canvas.addEventListener('mouseleave', () => tt.classList.add('hidden'));
    let _touchStartY = null, _touchScrolling = false;
    canvas.addEventListener('touchstart', (e) => {
        if (e.touches.length > 0) {
            _touchStartY = e.touches[0].clientY;
            _touchScrolling = false;
            handlePointer(e.touches[0].clientX, e.touches[0].clientY);
        }
    }, { passive: true });
    canvas.addEventListener('touchmove', (e) => {
        if (e.touches.length === 0 || _touchScrolling) return;
        // 세로 이동이 크면 페이지 스크롤 — 툴팁을 숨기고 이번 터치 동안 억제 (깜빡임 방지)
        if (_touchStartY !== null && Math.abs(e.touches[0].clientY - _touchStartY) > 12) {
            _touchScrolling = true;
            tt.classList.add('hidden');
            return;
        }
        handlePointer(e.touches[0].clientX, e.touches[0].clientY);
    }, { passive: true });
    canvas.addEventListener('touchend', () => { _touchStartY = null; _touchScrolling = false; tt.classList.add('hidden'); });
    canvas.addEventListener('touchcancel', () => { _touchStartY = null; _touchScrolling = false; tt.classList.add('hidden'); });
    let _resizeTimer = null;
    window.addEventListener('resize', () => {
        tt.classList.add('hidden');
        // 모바일 주소창 표시 변화로 resize가 연발하므로 디바운스하고,
        // 실제 캔버스 크기가 그대로면 다시 그리지 않는다.
        if (_resizeTimer) clearTimeout(_resizeTimer);
        _resizeTimer = setTimeout(() => {
            _resizeTimer = null;
            const r = canvas.getBoundingClientRect();
            const dpr = window.devicePixelRatio || 1;
            if (_gLastDrawSize && Math.abs(r.width - _gLastDrawSize.w) < 1
                && Math.abs(r.height - _gLastDrawSize.h) < 1 && dpr === _gLastDrawSize.dpr) return;
            drawGexBarChart();
        }, 120);
    });
}

document.addEventListener('DOMContentLoaded', initChartInteraction);

// ─────────────────────────────────────────────────────────────
// NYSE 캘린더 (백엔드 v5 규칙과 동일: 공휴일 규칙 + 조기폐장 규칙)
// 날짜는 {y, m, d} (m 1~12)로 다룬다
// ─────────────────────────────────────────────────────────────
function _gDateKey(y, m, d) { return y * 10000 + m * 100 + d; }
function _gWeekday(y, m, d) { return new Date(Date.UTC(y, m - 1, d)).getUTCDay(); }  // 0=일
function _gAddDays(y, m, d, n) {
    const t = new Date(Date.UTC(y, m - 1, d + n));
    return { y: t.getUTCFullYear(), m: t.getUTCMonth() + 1, d: t.getUTCDate() };
}
function _gNthWeekday(y, m, weekday, n) {
    const offset = (weekday - _gWeekday(y, m, 1) + 7) % 7;
    return { y, m, d: 1 + offset + 7 * (n - 1) };
}
function _gLastWeekday(y, m, weekday) {
    const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
    return { y, m, d: last - ((_gWeekday(y, m, last) - weekday + 7) % 7) };
}
function _gObserved(y, m, d) {
    const wd = _gWeekday(y, m, d);
    if (wd === 6) return _gAddDays(y, m, d, -1);  // 토 → 금
    if (wd === 0) return _gAddDays(y, m, d, 1);   // 일 → 월
    return { y, m, d };
}
function _gGoodFriday(y) {
    const a = y % 19, b = Math.floor(y / 100), c = y % 100;
    const d = Math.floor(b / 4), e = b % 4;
    const f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3);
    const h = (19 * a + b - d - g + 15) % 30;
    const i = Math.floor(c / 4), k = c % 4;
    const l = (32 + 2 * e + 2 * i - h - k) % 7;
    const m = Math.floor((a + 11 * h + 22 * l) / 451);
    const month = Math.floor((h + l - 7 * m + 114) / 31);
    const day = ((h + l - 7 * m + 114) % 31) + 1;
    return _gAddDays(y, month, day, -2);
}
function _gMarketHolidays(y) {
    // 신년: 토요일이면 전년 12/31 대체 휴장이 없다 (백엔드 _market_holidays와 동일).
    // 일요일이면 월요일 관측 휴장만 적용한다.
    const ny = _gWeekday(y, 1, 1) === 0 ? _gAddDays(y, 1, 1, 1) : { y, m: 1, d: 1 };
    const list = [
        ny, _gNthWeekday(y, 1, 1, 3), _gNthWeekday(y, 2, 1, 3),
        _gGoodFriday(y), _gLastWeekday(y, 5, 1), _gObserved(y, 6, 19),
        _gObserved(y, 7, 4), _gNthWeekday(y, 9, 1, 1), _gNthWeekday(y, 11, 4, 4),
        _gObserved(y, 12, 25),
    ];
    return new Set(list.map(t => _gDateKey(t.y, t.m, t.d)));
}
function _gIsHoliday(y, m, d) {
    // 관측 휴장이 해를 넘어가는 경우가 없어(12/25 토→12/24 금, 일→12/26 월,
    // 신년 토요일은 대체 휴장 없음) 당해 연도만 조회하면 된다 (백엔드와 동일).
    return _gMarketHolidays(y).has(_gDateKey(y, m, d));
}
function _gIsTradingDay(y, m, d) {
    const wd = _gWeekday(y, m, d);
    return wd >= 1 && wd <= 5 && !_gIsHoliday(y, m, d);
}
// 정규장 마감 시각(분): 조기폐장 13:00=780, 평소 16:00=960 (백엔드 _market_close_min과 동일)
function _gCloseMin(y, m, d) {
    if (_gIsHoliday(y, m, d)) return 960;
    const thanks = _gNthWeekday(y, 11, 4, 4);
    const afterThanks = _gAddDays(thanks.y, thanks.m, thanks.d, 1);
    const early = new Set([
        _gDateKey(afterThanks.y, afterThanks.m, afterThanks.d),
    ]);
    if (_gWeekday(y, 12, 24) >= 1 && _gWeekday(y, 12, 24) <= 5) early.add(_gDateKey(y, 12, 24));
    if (_gWeekday(y, 7, 3) >= 1 && _gWeekday(y, 7, 3) <= 5) early.add(_gDateKey(y, 7, 3));
    return early.has(_gDateKey(y, m, d)) ? 780 : 960;
}

// ET 벽시계 → epoch ms (Intl 기반, toLocaleString 재파싱 DST 오차 방지)
const _gEtFmt = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', hour12: false,
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
});
function _gEtParts(ms) {
    const parts = {};
    _gEtFmt.formatToParts(new Date(ms)).forEach(p => { parts[p.type] = p.value; });
    return {
        y: +parts.year, m: +parts.month, d: +parts.day,
        H: (+parts.hour) % 24, M: +parts.minute, S: +parts.second,
    };
}
function _gEtEpoch(y, m, d, H, M) {
    let guess = Date.UTC(y, m - 1, d, H, M, 0);
    for (let i = 0; i < 3; i++) {
        const p = _gEtParts(guess);
        const asUtc = Date.UTC(p.y, p.m - 1, p.d, p.H, p.M, p.S);
        const diff = Date.UTC(y, m - 1, d, H, M, 0) - asUtc;
        if (diff === 0) break;
        guess += diff;
    }
    return guess;
}

// 만기까지 카운트다운 — 실제 만기일(g.expiration)과 NYSE 마감 시각 기준
function expiryCountdownText(expiration, nowMs) {
    try {
        const now = (typeof nowMs === 'number') ? nowMs : Date.now();
        const et = _gEtParts(now);
        let target = null;
        const mExp = /^(\d{4})-(\d{2})-(\d{2})$/.exec(expiration || '');
        if (mExp) {
            target = { y: +mExp[1], m: +mExp[2], d: +mExp[3] };
        } else {
            // 만기일 정보 없으면 다음 거래일 마감
            let cur = { y: et.y, m: et.m, d: et.d };
            for (let i = 0; i < 14; i++) {
                if (_gIsTradingDay(cur.y, cur.m, cur.d)) {
                    const closeMs = _gEtEpoch(cur.y, cur.m, cur.d,
                        Math.floor(_gCloseMin(cur.y, cur.m, cur.d) / 60),
                        _gCloseMin(cur.y, cur.m, cur.d) % 60);
                    if (closeMs > now) { target = cur; break; }
                }
                cur = _gAddDays(cur.y, cur.m, cur.d, 1);
            }
            if (!target) return '';
        }
        const closeMin = _gCloseMin(target.y, target.m, target.d);
        const targetMs = _gEtEpoch(target.y, target.m, target.d,
            Math.floor(closeMin / 60), closeMin % 60);
        const diffMs = targetMs - now;
        if (diffMs <= 0) return '';
        const h = Math.floor(diffMs / 3600000), m = Math.floor((diffMs % 3600000) / 60000);
        const dayLbl = (target.y !== et.y || target.m !== et.m || target.d !== et.d)
            ? `(${target.m}/${target.d}) ` : '';
        return `⏳ 만기까지 ${dayLbl}${h}시간 ${m}분`;
    } catch (e) { return ''; }
}

// EM 바 마커 표시/숨김을 상태에 맞게 명시 (잔류·영구 숨김 방지)
function _gSetMarker(id, show, leftPct) {
    const el = _g$(id);
    if (!el) return;
    el.classList.toggle('hidden', !show);
    if (show && typeof leftPct === 'number') el.style.left = `${leftPct}%`;
}
function _gClearEmBar() {
    const emBar = _g$('em-range-bar');
    if (emBar) emBar.style.width = '0%';
    ['marker-current', 'marker-put-line', 'marker-call-line', 'marker-flip-line']
        .forEach(id => _gSetMarker(id, false));
    _gSetText('scale-min', '--'); _gSetText('scale-max', '--');
    _gSetText('em-low-val', '--'); _gSetText('em-high-val', '--');
    _gSetText('marker-current-val', '--');
}
function _gClearChart() {
    chartBars = [];
    chartStepX = 0;
    const cv = _g$('gex-chart-canvas');
    if (cv) { const cx = cv.getContext('2d'); if (cx) cx.clearRect(0, 0, cv.width, cv.height); }
    const tt = _g$('gex-chart-tooltip');
    if (tt) tt.classList.add('hidden');
}

// 만기 카운트다운은 폴링 사이에도 1분마다 갱신 (renderGex 시점 값 고정 방지)
let _gMetaState = null;
function _gRenderMeta() {
    if (!_gMetaState) return;
    const s = _gMetaState;
    // 만기 경과 시 카운트다운이 빈 문자열이라, 있는 조각만 구분자로 잇는다
    // (빈 구분자 "·  ·"나 끝의 "· " 노출 방지).
    const parts = [`${s.expiration} (${s.dteLabel})`, `행사가 ${s.strikeCount}개`];
    const countdown = expiryCountdownText(s.expiration);
    if (countdown) parts.push(countdown);
    if (s.note) parts.push(s.note);
    _gSetText('gex-meta', parts.join(' · '));
}
setInterval(() => { if (_gMetaState && currentGexData) _gRenderMeta(); }, 60000);

function renderGex(g, _spot, levels) {
    const note = _g$('gex-note');
    if (!g || !g.available) {
        _gSetText('gex-source', _gNA); _gSetText('gex-meta', _gNA); _gSetText('gex-em', _gNA);
        _gSetText('gex-put-wall', _gNA); _gSetText('gex-flip', _gNA); _gSetText('gex-call-wall', _gNA);
        _gSetText('gex-abs-pin', _gNA); _gSetText('gex-max-pain', _gNA);
        ['gex-oi-skew', 'gex-put-call', 'gex-levels', 'gex-regime'].forEach(id => {
            const el = _g$(id); if (el) el.classList.add('hidden');
        });
        const _pcVol = _g$('gex-pc-vol');
        if (_pcVol) _pcVol.style.color = '';
        if (note) { note.classList.remove('hidden'); note.innerText = (g && g.reason) || 'GEX 데이터를 불러올 수 없습니다.'; }
        // stale 방지: 이전 세션의 차트·마커·배너를 모두 초기화 (어제의 월을 오늘로 오판 방지)
        currentGexData = null;
        currentSpotPrice = null;
        currentLevels = null;
        _gMetaState = null;
        _gClearChart();
        _gClearEmBar();
        return;
    }
    if (note) note.classList.add('hidden');
    currentGexData = g;
    // 실시간 spot 우선 (GEX 응답은 60초 캐시). gamma_flip을 현재가로 오용하지 않는다.
    currentSpotPrice = _gIsNum(_spot) ? _spot : (_gIsNum(g.spot) ? g.spot : null);
    currentLevels = (levels && typeof levels === 'object') ? levels : null;

    _gSetText('gex-source', _gSrcShort(g.source));
    const dte = (typeof g.dte_days === 'number') ? g.dte_days : (g.is_0dte ? 0 : 1);
    const dteLabel = dte <= 0 ? '0DTE 당일 만기' : (dte + 'DTE');
    _gMetaState = { expiration: g.expiration || '', dteLabel, strikeCount: g.strike_count || 0, note: g.gamma_source_note || '' };
    _gRenderMeta();
    _gSetText('gex-em', g.expected_move || _gNA);
    // 월까지 거리 (현재가 대비 ±Npt) — 트레이더 암산 제거
    const wallDist = (w) => {
        if (!_gIsNum(w) || !_gIsNum(currentSpotPrice)) return '';
        const d = w - currentSpotPrice;
        return ` (${d >= 0 ? '+' : ''}${d.toFixed(1)}pt)`;
    };
    _gSetText('gex-put-wall', _gIsNum(g.put_wall) ? _gFmt(g.put_wall, 1) + wallDist(g.put_wall) : _gNA);
    _gSetText('gex-flip', _gIsNum(g.gamma_flip)
        ? _gFmt(g.gamma_flip, 1) + wallDist(g.gamma_flip)
        : (_gNA + (g.gamma_flip_note ? ` (${g.gamma_flip_note})` : '')));
    _gSetText('gex-call-wall', _gIsNum(g.call_wall) ? _gFmt(g.call_wall, 1) + wallDist(g.call_wall) : _gNA);

    const pinText = _gIsNum(g.abs_pin_strike)
        ? `${_gFmt(g.abs_pin_strike, 0)}${_gIsNum(g.abs_pin_val) ? ` (${g.abs_pin_val}M$)` : ''}`
        : _gNA;
    // 자석 강도 라벨 (백엔드 상대 지표 판정) — 강함은 밝게, 약함은 한 단계
    // 흐리게 하되 가독성은 유지. 허용 값만 표시 (응답 오염 방지).
    const pinEl = _g$('gex-abs-pin');
    const pinStrength = ['강함', '보통', '약함'].includes(g.abs_pin_strength)
        ? g.abs_pin_strength : null;
    if (pinEl && pinStrength && _gIsNum(g.abs_pin_strike)) {
        const sColor = pinStrength === '강함' ? '#fbbf24'
            : (pinStrength === '약함' ? '#94a3b8' : '#c7d2fe');
        pinEl.innerHTML = `${pinText} <span style="color:${sColor}">· ${pinStrength}</span>`;
    } else {
        _gSetText('gex-abs-pin', pinText);
    }
    // Max Pain 표시 (10)
    _gSetText('gex-max-pain', _gIsNum(g.max_pain) ? _gFmt(g.max_pain, 1) + wallDist(g.max_pain) : _gNA);

    // OI Skew 미니바 (9) — 콜/풋 OI 쏠림으로 포지셔닝 편향 표시
    const skew = g.oi_skew;
    const skewBox = _g$('gex-oi-skew');
    if (skewBox) {
        const cOI = skew ? ((skew.call_oi_at_or_above_spot || 0) + (skew.call_oi_below_spot || 0)) : 0;
        const pOI = skew ? ((skew.put_oi_at_or_above_spot || 0) + (skew.put_oi_below_spot || 0)) : 0;
        const tot = cOI + pOI;
        if (skew && tot > 0) {
            skewBox.classList.remove('hidden');
            const cPct = Math.round(cOI / tot * 100), pPct = 100 - cPct;
            const cb = _g$('gex-oi-skew-callbar'); if (cb) cb.style.width = cPct + '%';
            const pb = _g$('gex-oi-skew-putbar'); if (pb) pb.style.width = pPct + '%';
            _gSetText('gex-oi-skew-callpct', cPct + '%');
            _gSetText('gex-oi-skew-putpct', pPct + '%');
            const bias = cPct >= 58 ? 'CALL 쏠림' : (pPct >= 58 ? 'PUT 쏠림' : '균형');
            const biasEl = _g$('gex-oi-skew-label');
            if (biasEl) { biasEl.innerText = bias; biasEl.style.color = cPct >= 58 ? '#6ee7b7' : (pPct >= 58 ? '#fda4af' : '#94a3b8'); }
        } else {
            skewBox.classList.add('hidden');
        }
    }

    // 풋/콜 비율 (2026-11-09) — 현물 ±12% 밴드 내 거래량/OI 기준, 1.0 초과면 풋 우세
    const pc = g.put_call;
    const pcBox = _g$('gex-put-call');
    if (pcBox) {
        const vr = pc ? pc.vol_ratio : null, or = pc ? pc.oi_ratio : null;
        if (pc && (_gIsNum(vr) || _gIsNum(or))) {
            pcBox.classList.remove('hidden');
            _gSetText('gex-pc-vol', _gIsNum(vr) ? vr.toFixed(2) : _gNA);
            _gSetText('gex-pc-oi', _gIsNum(or) ? or.toFixed(2) : _gNA);
            const volEl = _g$('gex-pc-vol');
            // vol_ratio만 결측이면 N/A가 이전 경고 색상으로 남지 않게 초기화
            if (volEl) volEl.style.color = _gIsNum(vr)
                ? (vr >= 1.2 ? '#fda4af' : (vr <= 0.7 ? '#6ee7b7' : '#e2e8f0')) : '';
        } else {
            pcBox.classList.add('hidden');
            const volEl = _g$('gex-pc-vol');
            if (volEl) volEl.style.color = '';
        }
    }

    // 지지/저항 레벨 (2026-11-10) — 야간 ES 고/저 + 전일 고/저/종가 (현재가 대비 거리 표시)
    const lvBox = _g$('gex-levels');
    if (lvBox) {
        const lv = currentLevels;
        const hasLv = lv && lv.available && (_gIsNum(lv.overnight_high) || _gIsNum(lv.overnight_low) ||
            _gIsNum(lv.prev_high) || _gIsNum(lv.prev_low) || _gIsNum(lv.prev_close));
        if (hasLv) {
            lvBox.classList.remove('hidden');
            const lvDist = (v) => {
                if (!_gIsNum(v) || !_gIsNum(currentSpotPrice)) return '';
                const d = v - currentSpotPrice;
                return ` (${d >= 0 ? '+' : ''}${d.toFixed(1)}pt)`;
            };
            // 기준일 라벨: 마감 후~18:00에는 야간(지난 밤)과 전고(오늘)가
            // 하루 차이 나므로 날짜를 붙여 오해를 막는다.
            const lvDate = (s) => {
                const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || '');
                return m ? `(${Number(m[2])}/${Number(m[3])})` : '';
            };
            // 빈 날짜는 N/A가 아니라 빈칸이어야 해서 직접 쓴다
            const _od = _g$('lv-on-date'); if (_od) _od.innerText = lvDate(lv.overnight_date);
            const _pd = _g$('lv-prev-date'); if (_pd) _pd.innerText = lvDate(lv.prev_date);
            _gSetText('lv-on-hi', _gIsNum(lv.overnight_high) ? _gFmt(lv.overnight_high, 1) + lvDist(lv.overnight_high) : _gNA);
            _gSetText('lv-on-lo', _gIsNum(lv.overnight_low) ? _gFmt(lv.overnight_low, 1) + lvDist(lv.overnight_low) : _gNA);
            _gSetText('lv-prev-hi', _gIsNum(lv.prev_high) ? _gFmt(lv.prev_high, 1) + lvDist(lv.prev_high) : _gNA);
            _gSetText('lv-prev-lo', _gIsNum(lv.prev_low) ? _gFmt(lv.prev_low, 1) + lvDist(lv.prev_low) : _gNA);
            _gSetText('lv-prev-cl', _gIsNum(lv.prev_close) ? _gFmt(lv.prev_close, 1) + lvDist(lv.prev_close) : _gNA);
        } else {
            lvBox.classList.add('hidden');
        }
    }

    const regime = _g$('gex-regime');
    if (regime) {
        if (g.regime_text) {
            regime.classList.remove('hidden');
            regime.innerText = `Net GEX: ${g.net_gex || '--'} · ${g.regime_text}`;
        } else {
            regime.classList.add('hidden');
        }
    }

    // EM Bar & Marker — 상태에 맞게 표시/숨김 명시 (null 월·플립 잔류, 현재가 마커 영구 숨김 방지)
    const spot = currentSpotPrice;
    const em = _gIsNum(g.em_pt) ? g.em_pt : null;
    if (_gIsNum(spot) && em !== null && em > 0) {
        const minScale = spot - em * 2.2, maxScale = spot + em * 2.2;
        _gSetText('scale-min', minScale.toFixed(0));
        _gSetText('scale-max', maxScale.toFixed(0));
        _gSetText('em-low-val', (spot - em).toFixed(1));
        _gSetText('em-high-val', (spot + em).toFixed(1));
        const pct = (v) => Math.max(0, Math.min(100, ((v - minScale) / (maxScale - minScale)) * 100));

        const emBar = _g$('em-range-bar');
        if (emBar) {
            const left = pct(spot - em), right = pct(spot + em);
            emBar.style.left = `${left}%`;
            emBar.style.width = `${right - left}%`;
        }
        _gSetMarker('marker-current', true, pct(spot));
        _gSetText('marker-current-val', spot.toFixed(1));
        _gSetMarker('marker-put-line', _gIsNum(g.put_wall), _gIsNum(g.put_wall) ? pct(g.put_wall) : undefined);
        _gSetMarker('marker-call-line', _gIsNum(g.call_wall), _gIsNum(g.call_wall) ? pct(g.call_wall) : undefined);
        _gSetMarker('marker-flip-line', _gIsNum(g.gamma_flip), _gIsNum(g.gamma_flip) ? pct(g.gamma_flip) : undefined);
    } else {
        _gClearEmBar();
    }

    // 차트: 데이터 없으면 이전 막대·툴팁 초기화
    if (g.by_strike && g.by_strike.length) {
        drawGexBarChart();
    } else {
        _gClearChart();
    }
}
