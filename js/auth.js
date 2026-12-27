// ─────────────────────────────────────────────────────────────
// 0DTE 대시보드 서버 인증 모듈 (v2)
//  - 비밀번호는 서버(Vercel 환경변수 DASHBOARD_USERS)에만 존재, JS에 평문 없음
//  - 1인 1비밀번호 + 1비밀번호 1기기 바인딩 (서버가 강제)
//  - 로그인 성공 시 토큰은 모듈 클로저 변수 + sessionStorage에만 보관 (감사 S4:
//    localStorage/window 전역 보관 제거 — 브라우저 종료 시 토큰 소멸, 전역 노출 없음.
//    httpOnly 쿠키 전환은 백엔드 인증 구조 변경이 필요해 프론트만으로는 불가)
//  - 모든 인증 fetch에 AbortController 타임아웃 + in-flight 가드 (감사 S7)
// ─────────────────────────────────────────────────────────────
const AUTH_TOKEN_KEY = "0dte_auth_token_v2";
const AUTH_USER_KEY = "0dte_auth_user_v2";
const DEVICE_ID_KEY = "0dte_device_id";
// AUTH_DISABLED: true면 잠금화면 없이 바로 진입 (임시 테스트용)
const AUTH_DISABLED = false;
let _authToken = null;        // 클로저 보관 (window 전역에 올리지 않음)
let _loginInFlight = false;
let _logoutInFlight = false;
let _cachedDeviceId = null;   // localStorage 차단 환경에서도 탭 세션 동안 동일 ID 유지

// app.js의 API_URL 재사용. app.js가 auth.js보다 뒤에 로드되므로 호출 시점에 읽고,
// 로드 실패 등으로 미정의면 기본 Vercel URL로 폴백 (빈 문자열이면 GitHub Pages
// 정적 경로 /api/login으로 요청이 나가 로그인 자체가 불가능해진다 — cvd.js와 동일 방식)
function _authApiBase() {
    const url = (typeof API_URL !== "undefined" && API_URL)
        ? API_URL
        : "https://0-dte-seven.vercel.app/api/market-data";
    return url.replace(/\/api\/market-data.*$/, "");
}

function getDeviceId() {
    if (_cachedDeviceId) return _cachedDeviceId;
    let id = null;
    try { id = localStorage.getItem(DEVICE_ID_KEY); } catch (e) {}
    if (!id) {
        if (crypto.randomUUID) {
            id = crypto.randomUUID();
        } else if (crypto.getRandomValues) {
            const buf = new Uint8Array(16);
            crypto.getRandomValues(buf);
            id = "dev-" + Array.from(buf, (b) => b.toString(16).padStart(2, "0")).join("");
        } else {
            id = "dev-" + Date.now() + "-" + Math.random().toString(36).slice(2);
        }
        try { localStorage.setItem(DEVICE_ID_KEY, id); } catch (e) {}
    }
    _cachedDeviceId = id;
    return id;
}

function authHeaders() {
    return _authToken ? { "Authorization": "Bearer " + _authToken } : {};
}

function _clearStoredToken() {
    _authToken = null;
    try { sessionStorage.removeItem(AUTH_TOKEN_KEY); } catch (e) {}
    try { sessionStorage.removeItem(AUTH_USER_KEY); } catch (e) {}
    // 구버전 localStorage 토큰도 함께 제거 (마이그레이션 잔재 정리)
    try { localStorage.removeItem(AUTH_TOKEN_KEY); } catch (e) {}
    try { localStorage.removeItem(AUTH_USER_KEY); } catch (e) {}
}

function _storeToken(token, user) {
    _authToken = token;
    try {
        sessionStorage.setItem(AUTH_TOKEN_KEY, token);
        if (user) sessionStorage.setItem(AUTH_USER_KEY, user);
    } catch (e) {}
    try { localStorage.removeItem(AUTH_TOKEN_KEY); } catch (e) {}
    try { localStorage.removeItem(AUTH_USER_KEY); } catch (e) {}
}

function _isPlausibleToken(t) {
    return typeof t === "string" && t.length >= 8 && t.length <= 512 && !/\s/.test(t);
}

function showAuthOverlay(msg) {
    const overlay = document.getElementById("auth-overlay");
    const err = document.getElementById("auth-error");
    if (err) {
        if (msg) { err.innerText = msg; err.classList.remove("hidden"); }
        else { err.innerText = ""; err.classList.add("hidden"); } // 이전 에러 문구 잔류 방지
    }
    if (overlay) overlay.classList.remove("hidden");
    window.__AUTH_VERIFIED__ = false;
    _clearStoredToken();
    const pwEl = document.getElementById("auth-input");
    if (pwEl) pwEl.value = "";
}

function hideAuthOverlay() {
    const overlay = document.getElementById("auth-overlay");
    if (overlay) overlay.classList.add("hidden");
    window.__AUTH_VERIFIED__ = true;
}

// 인증 확인: 저장된 토큰이 있으면 폴링 시작 (유효성은 첫 호출에서 검증)
async function checkAuth() {
    if (AUTH_DISABLED) {
        hideAuthOverlay();
        if (typeof window.startAppPolling === "function") window.startAppPolling();
        return;
    }
    let token = null;
    try {
        token = sessionStorage.getItem(AUTH_TOKEN_KEY);
        if (!token) { // 구버전 localStorage 토큰은 1회만 sessionStorage로 옮기고 원본 삭제
            token = localStorage.getItem(AUTH_TOKEN_KEY);
            if (token) {
                sessionStorage.setItem(AUTH_TOKEN_KEY, token);
                localStorage.removeItem(AUTH_TOKEN_KEY);
                localStorage.removeItem(AUTH_USER_KEY);
            }
        }
    } catch (e) {}
    if (token && !_isPlausibleToken(token)) { _clearStoredToken(); token = null; }
    if (token) {
        _authToken = token;
        hideAuthOverlay();
        if (typeof window.startAppPolling === "function") window.startAppPolling();
        return;
    }
    showAuthOverlay();
    const input = document.getElementById("auth-user");
    if (input) input.focus();
}

// 로그아웃: 서버 바인딩 해제 + 로컬 토큰 삭제 → 잠금화면
async function doLogout() {
    if (_logoutInFlight) return;
    _logoutInFlight = true;
    const apiBase = _authApiBase();
    // 헤더를 먼저 복사한 뒤 인증 상태를 즉시 내린다. 요청 완료 후에만 내리면
    // 그 사이 폴링이 서버에서 이미 지워진 토큰으로 401을 받아, 직접 로그아웃했는데도
    // "세션이 만료되었습니다" 문구가 뜬다 (app.js 401 처리는 __AUTH_VERIFIED__로 판정)
    const headers = { "Content-Type": "application/json", ...authHeaders() };
    window.__AUTH_VERIFIED__ = false;
    _clearStoredToken();
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 10000);
    try {
        await fetch(apiBase + "/api/logout", {
            method: "POST",
            headers: headers,
            signal: ctrl.signal,
        });
    } catch (e) {
        // 서버 해제 실패/타임아웃이어도 로컬 토큰은 이미 지워진 상태
    } finally {
        clearTimeout(timer);
        _logoutInFlight = false;
    }
    showAuthOverlay();
}

// 만료/무효 토큰 → 잠금화면으로
function handleAuthExpired(msg) {
    showAuthOverlay(msg || "세션이 만료되었습니다. 다시 로그인하세요.");
}

// 로그인 제출 → 서버 검증
async function handleAuthSubmit(e) {
    e.preventDefault();
    const userEl = document.getElementById("auth-user");
    const input = document.getElementById("auth-input");
    const err = document.getElementById("auth-error");
    const btn = document.querySelector("#auth-form button[type=submit]");
    if (!userEl || !input) return;

    if (_loginInFlight) return; // 중복 제출 방지
    const user = userEl.value.trim();
    const pw = input.value;
    if (!user || !pw) return;
    if (user.length > 64 || pw.length > 512) {
        if (err) { err.innerText = "입력 길이가 너무 깁니다."; err.classList.remove("hidden"); }
        input.value = "";
        return;
    }
    _loginInFlight = true;

    if (err) { err.classList.add("hidden"); }
    if (btn) { btn.disabled = true; btn.innerText = "확인 중..."; }
    try {
        const apiBase = _authApiBase();
        const doLoginFetch = (force) => {
            const ctrl = new AbortController();
            const timer = setTimeout(() => ctrl.abort(), 15000);
            return fetch(apiBase + "/api/login", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ user: user, password: pw, device_id: getDeviceId(), force: !!force }),
                signal: ctrl.signal,
            }).finally(() => clearTimeout(timer));
        };
        let res = await doLoginFetch(false);
        let data = await res.json().catch(() => ({}));
        // 기기 전환 확인
        if (!res.ok && data && data.error === "TAKEOVER_REQUIRED") {
            const msg = data.message || "다른 기기에서 사용 중입니다. 전환하시겠습니까?";
            if (confirm(msg)) {
                res = await doLoginFetch(true);
                data = await res.json().catch(() => ({}));
            } else {
                if (err) { err.innerText = "취소되었습니다."; err.classList.remove("hidden"); }
                input.value = "";
                if (btn) { btn.disabled = false; btn.textContent = "대시보드 잠금 해제"; }
                return;
            }
        }
        if (res.ok && data.ok && _isPlausibleToken(data.token)) {
            _storeToken(data.token, data.user || user);
            input.value = "";
            hideAuthOverlay();
            if (typeof window.startAppPolling === "function") {
                window.startAppPolling();
            } else if (typeof fetchRealMarketData === "function") {
                fetchRealMarketData(true);
            }
        } else {
            const msg = (data && data.error) || "로그인 실패";
            if (err) { err.innerText = msg; err.classList.remove("hidden"); }
            input.value = "";
            input.focus();
        }
    } catch (e) {
        const msg = (e && e.name === "AbortError") ? "서버 응답 시간 초과 — 다시 시도하세요." : "서버 연결 실패";
        if (err) { err.innerText = msg; err.classList.remove("hidden"); }
        input.value = "";
    } finally {
        _loginInFlight = false;
        if (btn) { btn.disabled = false; btn.textContent = "대시보드 잠금 해제"; }
    }
}

// 로그아웃 (수동) — 화면만 잠그지 않고 서버 바인딩 해제까지 수행
function handleLogout() {
    return doLogout();
}

document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("auth-form");
    if (form) form.addEventListener("submit", handleAuthSubmit);
    checkAuth();
    const lb = document.getElementById("logout-btn");
    if (lb) lb.addEventListener("click", () => { if (confirm("로그아웃하시겠습니까? (다른 기기에서 로그인 가능해집니다)")) doLogout(); });
});
