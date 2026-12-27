function fmtEventCountdown(ts) {
    if (!isNum(ts) || ts <= 0) return null;
    const diffMs = ts * 1000 - Date.now();
    if (diffMs <= 0) return null;
    const mins = Math.floor(diffMs / 60000);
    if (mins < 1) return '곧 발표';
    if (mins < 60) return mins + '분 후';
    return Math.floor(mins / 60) + '시간 ' + (mins % 60) + '분 후';
}

function renderEconEvents(e) {
    const card = $('econ-card');
    if (card) card.classList.remove('hidden');
    setText('econ-source', (e && e.source) ? e.source : '공식 경제 캘린더 (ET 전용)');

    // 실시간 속보 박스 숨김 처리
    const flashBox = $('flash-news-box');
    if (flashBox) flashBox.classList.add('hidden');

    const items = (e && Array.isArray(e.items)) ? e.items : [];
    // 캘린더 조회 실패는 "일정 없음(무발표일)"과 다르다 — 실패를 우선 표시한다.
    // (실패 시에도 OpEx 항목은 items에 올 수 있어 목록 자체는 계속 그린다)
    const errMsg = (e && typeof e.error === 'string' && e.error) ? e.error : null;

    // 패널 제목 동적 표시 (2026-11-10) — 보여주는 날짜에 맞게 제목 변경
    // target_date가 없거나 형식이 깨지면 이전 제목을 남기지 않고 일반 제목으로 되돌린다.
    const titleEl = $('econ-panel-title');
    if (titleEl) {
        let label = null;
        const m = (e && typeof e.target_date === 'string')
            ? e.target_date.match(/^(\d{4})-(\d{2})-(\d{2})$/) : null;
        if (m) {
            const y = Number(m[1]), mo = Number(m[2]), d = Number(m[3]);
            const dt = new Date(Date.UTC(y, mo - 1, d));
            // 2026-13-40 같은 존재하지 않는 날짜는 Date가 굴려버리므로 왕복 검증
            if (dt.getUTCFullYear() === y && dt.getUTCMonth() === mo - 1 && dt.getUTCDate() === d) {
                const wd = ['일', '월', '화', '수', '목', '금', '토'][dt.getUTCDay()];
                label = `${mo}/${d}(${wd})`;
            }
        }
        if (errMsg) {
            titleEl.textContent = label ? `📅 ${label} 경제 캘린더 조회 실패` : '📅 경제 캘린더 조회 실패';
        } else if (!label) {
            titleEl.textContent = '📅 중요 발표 & 연준 위원 발언 (ET)';
        } else if (!items.length) {
            titleEl.textContent = `📅 ${label} 일정 없음`;
        } else if (e.is_tomorrow) {
            titleEl.textContent = `📅 내일(${label}) 중요 발표 & 연준 위원 발언 (ET)`;
        } else {
            titleEl.textContent = `📅 오늘(${label}) 중요 발표 & 연준 위원 발언 (ET)`;
        }
    }

    const listEl = $('econ-list');
    if (!listEl) return;
    const errBanner = errMsg
        ? `<div class="text-[11px] sm:text-xs lg:text-sm text-amber-300 py-0.5">⚠ ${escapeHtml(errMsg)} — 일정을 불러오지 못했습니다. 일정이 없는 날이 아닐 수 있습니다.</div>`
        : '';

    if (!items.length) {
        if (errBanner) {
            listEl.innerHTML = errBanner;
        } else {
            const msg = (e && e.empty_note) ? e.empty_note : '현재 예정되거나 진행 중인 발표가 없습니다.';
            listEl.innerHTML = `<div class="text-[11px] sm:text-xs lg:text-sm text-slate-500 py-0.5">${escapeHtml(msg)}</div>`;
        }
        return;
    }

    listEl.innerHTML = errBanner + items.map((it) => {
        const isPassed = it.passed, hasActual = it.has_actual, tone = it.eval_tone, tag = it.eval_tag;
        let statusBadge = '', dot = 'bg-slate-500', sentenceColor = 'text-slate-400';

        if (tone === 'bull') {
            dot = 'bg-emerald-400';
            statusBadge = `<span class="text-[9px] sm:text-[10px] lg:text-xs bg-emerald-950 text-emerald-300 border border-emerald-600 px-1.5 py-0.5 rounded font-black tracking-tight">${escapeHtml(tag || '호재')}</span>`;
            sentenceColor = 'text-emerald-300 font-bold';
        } else if (tone === 'bear') {
            dot = 'bg-rose-400';
            statusBadge = `<span class="text-[9px] sm:text-[10px] lg:text-xs bg-rose-950 text-rose-300 border border-rose-600 px-1.5 py-0.5 rounded font-black tracking-tight">${escapeHtml(tag || '악재')}</span>`;
            sentenceColor = 'text-rose-300 font-bold';
        } else if (tone === 'flat') {
            dot = 'bg-slate-400';
            statusBadge = `<span class="text-[9px] sm:text-[10px] lg:text-xs bg-slate-800 text-slate-300 border border-slate-600 px-1.5 py-0.5 rounded font-bold">${escapeHtml(tag || '발표 완료')}</span>`;
            sentenceColor = 'text-slate-300 font-medium';
        } else {
            if (isPassed) {
                dot = 'bg-amber-400 animate-pulse';
                statusBadge = `<span class="text-[9px] sm:text-[10px] lg:text-xs bg-amber-950 text-amber-300 border border-amber-600 px-1.5 py-0.5 rounded font-bold">${escapeHtml(tag || '⏳ 속보 수신 중')}</span>`;
                sentenceColor = 'text-amber-300/80 font-mono';
            } else {
                dot = 'bg-slate-500';
                if (it.forecast) statusBadge = `<span class="text-[9px] sm:text-[10px] lg:text-xs bg-slate-800 text-slate-400 border border-slate-700 px-1.5 py-0.5 rounded font-mono">예상 ${escapeHtml(it.forecast)}</span>`;
            }
        }

        const titleCls = (tone === 'bull') ? 'text-emerald-300 font-bold' : ((tone === 'bear') ? 'text-rose-300 font-bold' : (hasActual ? 'text-slate-200 font-bold' : 'text-slate-300'));
        const timeStatus = hasActual ? '발표완료' : (isPassed ? (tone === 'pending' ? '진행/속보' : '완료') : '예정');
        const cd = (!isPassed && !hasActual) ? fmtEventCountdown(it.ts) : null;
        const cdBadge = cd ? `<span class="text-[9px] sm:text-[10px] lg:text-xs bg-amber-950 text-amber-300 border border-amber-700 px-1.5 py-0.5 rounded font-mono font-bold ml-1">⏳ ${escapeHtml(cd)}</span>` : '';

        return `<div class="py-1.5 border-b border-slate-800/60 last:border-0">
            <div class="flex items-center justify-between text-[11px] sm:text-xs lg:text-sm gap-2">
                <span class="flex items-center space-x-1.5 flex-wrap gap-y-1 truncate">
                    <span class="w-1.5 h-1.5 rounded-full ${dot} inline-block shrink-0"></span>
                    <span class="${titleCls} truncate">${escapeHtml(it.title)}</span>
                    ${statusBadge}
                </span>
                <span class="font-mono text-[10px] sm:text-xs text-slate-400 shrink-0">${escapeHtml(it.time)} · ${timeStatus}${cdBadge}</span>
            </div>
            ${it.eval_sentence ? `<div class="text-[10px] sm:text-[11px] lg:text-xs pl-3 mt-0.5 leading-snug break-words ${sentenceColor}">${escapeHtml(it.eval_sentence)}</div>` : ''}
        </div>`;
    }).join('');
}
