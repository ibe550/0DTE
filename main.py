"""SPX 0DTE DEFENDER - market-data API (FastAPI on Vercel)"""
import hashlib
import html as html_lib
import hmac as hmac_lib
import logging
import json
import math
import os
import re as re_lib
import secrets as secrets_lib
import time
import threading

DASHBOARD_VERSION = "dashboard-v50"  # 헤더 배지 표시용, DEPLOY_MARKER와 같이 올릴 것
# DEPLOY_MARKER: dashboard-v50 2027-01-02 (v50 매크로 속보 제재 오탐 수정 — 1/2 BBC "Prison sanctions for Joey Barton over mobile phones"가 sanctions 단어만으로 매크로·제재 표시됨: sanctions는 국가·정책 문맥(행위 주체 U.S./EU/UN/Trump 등, 대상 국가, oil/energy/banking/shipping 등 분야)이 있을 때만 매크로로 분류하고, 교도소·법원·벌금·선수 징계 맥락은 대상 국가·분야가 없으면 제외, 수집 쿼리도 sanctions에 문맥 AND 추가; export controls/embargo는 정책 용어라 유지; v49 v47~v48 교차 검증 3건 수정 — 표시 선택(_flash_pick) 실행 동사 집합이 텔레그램용보다 좁아 raises/hikes/launches/threatens 등 최신 속보가 오래된 포고 기사에 밀려 3건 상한에서 잘리고 텔레그램 판정에 도달 못 하던 문제: 동사 집합을 하나로 공유하고 신선한(2시간 안) 실행 동사 헤드라인을 최우선 순위로 둠, 곡선 아포스트로피(isn’t 등)로 부정문+의견 필터가 우회되던 문제에 ’ 허용, market-data가 이미 받은 flash_news를 텔레그램 판정에 넘기지 않아 캐시 만료·타임아웃 시 응답 직전 RSS 동기 재조회로 예산을 넘길 수 있던 문제와 예산 부족 시에도 RSS부터 조회하던 진입부 선검사 누락 수정; v48 매크로 텔레그램 오탐 3건 수정 — 12/31 저녁 실제 발송: 부정문+의견 기사("Cuban invasion isn't likely nor necessary, retired Marine colonel says")가 군사 매크로로 발송돼 부정 표현+의견 출처(says/analyst/retired 등) 조합은 텔레그램 제외(표시는 유지), 캐나다 자동차 관세 같은 사건이 autos/cars·Canadian 표기 차이로 사건 키가 갈려 중복 발송돼 개체 정규화(canadian→canada, autos/cars/automobiles→auto, 국가 형용사·동사 변형 통일) 강화; v47 매크로 긴급 속보 텔레그램 발송 추가 — James 승인("밤에도 괜찮으니까 텔레그램으로 오게 해주세요"): 표시(18시간 창)보다 엄격하게 발행 2시간 안+실행 동사 헤드라인만, 시장 반응 해설 기사(prospect of/유가·지수 급등락 문구)는 표시만, 사건 단위(핵심 개체 조합) KV 선점 48시간으로 매체별 재탕 포함 한 번만, 마감 후 차단(_tg_send)의 유일한 예외로 allow_after_hours 도입, 발송 경로는 check-shock(RTH 게이트 앞 밤·주말 경로+장중 뉴스 단계 맨 앞)가 주 경로이고 market-data 폴링이 보조(중복은 선점이 차단); 단 크론 스케줄 자체는 코드로 못 바꿔 cron-job.org에서 밤/주말 시간대 확장이 필요함; v46 v45 교차 검증 2건 수정 — 관세 정규식 소재+refining/imports 패턴에 정책 문맥(protecting/proclamation/Trump/White House/President) 요구해 일반 무역 통계 기사 매크로 오분류 차단(팩트시트 제목은 유지), Flash 4개 쿼리에 공유 데드라인 4.5초 적용해 풀 경합 시 순차 대기로 get_market_data 예산 초과 방지(동기 폴백도 잔여 시간 내), TradingView는 애그리게이터라 신뢰 소스에서 제외(Hindu 유지); v45 Flash 구리 관세 속보 누락 수정 — 12/31 14:03 매크로 속보에 이란 기사만 뜨고 12/30 21:42 구리 관세 포고(Reuters 등 신뢰 소스, 18시간 창 안)가 안 뜸(James 지적): macro_q 하나에 tariff/sanctions/invasion/proclamation 등 넓은 OR를 몰아넣어 Google News 결과 상한·관련도 정렬에서 16시간 전 포고 기사가 최신 잡기사에 묻히는 구조였고, _take가 목록 순서대로 3건만 집어 우선순위가 없었음 — 매크로 쿼리를 관세(Trump/구리/철강/칩 등 문맥 AND)·군사·제재/셧다운 3개로 쪼개 병렬 조회하고, 후보를 사건 우선순위(포고·서명·부과·공격 등 실행 동사 먼저, 그 안에서 최신순)로 정렬해 dedup·카테고리당 최대 2건으로 뽑도록 _flash_pick으로 분리, 신뢰 소스에 TradingView/Hindu 추가, 백악관 팩트시트형 제목(구리 정제 산업 보호)도 관세로 분류; v44 v44 v41~v43 교차 검증 4건 수정 — 신선한 야간 ES 호가를 낡은 10m 캔들 종가로 덮는 역전 제거(교체는 체결 시각 없음/stale일 때만, 캔들이 quote보다 최신일 때만), Flash 매크로가 general 쿼리로 들어오면 kind 불일치로 탈락하던 것 수정(매크로 수집에 general 항목 포함+쿼리 키워드 보강, default 단독 매칭에 문맥 요구, 미래 pubDate 5분 여유, 두 쿼리 병렬화), Yahoo 선물 previousClose 누락 시 차트 봉에서 직전 세션 정산 구간 종가로 기준가 폴백(정규장 ES는 캐시된 10m 캔들 peek, overnight 갭은 카드 기준가 재사용, 조기폐장일 정산 봉은 마감-10분); v43 Flash 속보 표시 복구+매크로 확장 — 백엔드가 flash_news를 보내는데 프론트에 그리는 코드가 없어 박스가 항상 숨겨져 있었고, 조회 쿼리(S&P500/Fed/유가 AND stocks/economy/rates)+when:2h라 전날 저녁 구리 관세 포고·이란 재공습 검토 같은 매크로 뉴스가 안 걸리고 아침이면 만료됨(James 지적): 강한 매크로 키워드(관세 포고·군사 공격/공습 검토·제재·셧다운·연준 긴급)는 신뢰 소스 조건+18시간 창으로 수집해 다음 날 장중까지 표시, 일반 속보는 2시간 창 유지, 발행 시각 라벨·사건 단위 중복 제거·총 4건 상한, events.js에 flash 렌더 추가; 텔레그램 발송은 하지 않음 — 가격 급변은 shock 알람이 잡고 헤드라인만으로 보내면 오탐 재발; v42 v42 ES 등락 기준가 수정 — 12/31 04:35 ES 7,358에 -97(-1.30%)로 기준가가 약 7,455(이틀 전 세션 수준)에 고정돼 야간 하락이 과장됨(James 지적): Yahoo chartPreviousClose는 차트 구간(range=1d) 시작 직전 종가라 야간 조회에서 그저께 정산가가 될 수 있는데 previousClose(직전 세션)보다 우선 쓰고 있었음 — 선물 경로는 previousClose만 사용, ES는 18:00 ET 세션 경계 직전 정산 구간(15:50 봉) 종가를 캔들에서 직접 구해 기준가로 우선 사용, 기준가를 못 구하면 Schwab closePrice/netChange를 남기지 않고 등락 N/A; v41 ES 카드 야간 미갱신 수정 — Schwab 루트(/ES) quote lastPrice가 정규장 마감 체결에 고정돼 카드만 멈추고 명시 월물 캔들은 실시간이던 문제(James 22:40 지적): ES quote를 근월물 명시 심볼로 조회하고, 체결 시각(tradeTime) stale 판정 후 ES는 실시간 10m 캔들 종가로·WTI/BRENT는 Yahoo 실시간값으로 교체(출처 라벨 명시, 캔들도 낡은 주말·휴장은 무교체); v40 ES 카드 소스 라벨에 실제 월물 심볼 표시 — /ES 루트 표기라 3월물 캐리 베이시스(약 53pt, 연환산 약 3.4%)가 시세 멈춤으로 오해됨, 가격·계산 무변경; v39 v38 경계 조건 수정 — 가격 반응 판정에서 조회 실패·데이터 부족(False, 재시도)과 실제 기준 미달(None, 확정)을 구분해, 발행 23분 후 일시적 Yahoo 지연으로 확인 못 한 후보가 _NEWS_WATCH_REACT_DONE에 영구 기록돼 묻히는 문제 제거; 창 종료 후에도 종료 봉이 창 끝을 못 덮으면 데이터 부족으로 재시도, 30분 창 만료로 자연 종료; v38 v37 교차 검증 판정·수정 — 변동성 계산식 -100 오타 지적은 오판(실제 코드 * 100.0 확인, 회귀 테스트로 고정), RSS 대기에 반응+발송 예산 예약분 캡, 등락률 보충 대기를 발송 예약분 안으로 캡, 호재/악재 분류에 목표주가 상향·하향/earnings miss/명사형 가이던스·배당/subpoena 추가, 장전 발행 뉴스는 전일 종가 갭 제외하고 개장 첫 봉부터 측정, 반응 창 종료+유예 후 미확인 후보 재조회 중단+1분봉 45초 캐시; v37 대형주 뉴스 알람 가격 확인 방식 — 헤드라인만으로는 발송 금지, 발행 후 20분 창에서 시장(SPY) 대비 움직임이 종목 평소 변동(발행 전 1분봉 실현변동성×√창, 하한 0.35%p·상한 0.9%p, 실적·가이던스는 k1.8·하한 0.25) 초과 + 헤드라인 성격 방향 일치 시에만 발송, 미확인 후보는 해시·쿨다운 미선점으로 재평가, 거래정지·파산만 가격 확인 생략, 알람 문구에 반응 수치 행 추가; v36 이벤트 카드 발언자 문구 분기 — 연준으로 확인된 발언만 연준 문구, 대통령/트럼프 발언은 "대통령 발언 직후", 그 외 발언자는 중립 "발언 직후", 패널 제목 "중요 발표 & 주요 발언"으로 정정, 지표 발표 문구 무변경; v35 방향 카드 표시 정정 — 요약 문구가 CVD 톤과 반대일 때 모멘텀/체결 압력 분리 표시, 프리장·개장 초반·장외 기준 라벨(전일 배경 포함·프리장 갭 미반영·RSI 전일 종가 기준) 추가, 점수 계산 무변경; v34 사소한 정리 2건 — check_shock spy_1m 동기 재시도 조건을 다른 조회와 통일(제출 실패 시에만 폴백), get_gex 미사용 ratio 파라미터 제거해 GEX를 처음부터 병렬 제출, _dispatch_alert 진입 검사를 수신 측 _tg_budget_ok와 동일 기준으로 일치; v33 다른 AI 비판 3차 3건 판정·수정 — deadline 경계 구간 선점 후 발송 미시도 방지(선점 타임아웃에 발송 창+해제 예약분 확보, shock kv_exists 타임아웃 축소+선점 전 예산 재확인, MA/대형주/속보 루프 이벤트별 재확인), 인증 MGET 주석 정정(클러스터 CROSSSLOT은 MGET도 동일, Upstash REST라 무해), shock 메모리 가드 락 안 읽기·check_shock 조회 병렬화; v32 다른 AI 비판 2차 5건 판정·수정 — _tg_claim_send 메모리 가드 TTL 적용(30분 쿨다운 종일 차단 해소), market-data 동기 발송 남은 예산 deadline 전달(선점만 남는 종료 방지), 장세 5일 재료 $SPX 일봉 직접 조회+일봉 날짜 해석 방어, check_shock 핵심 알람 먼저·뉴스 예산 배분, 인증 Lua 동적 키 제거(GET+MGET)·장세 상태 락; v31 다른 AI 비판 11건 판정·수정 — 데드코드 optimizer/opt_width 제거, 5일 상승폭 일봉 기준 정정, elapsed_text 제거, _tg_send timeout 존중, market-data 알람 동기 발송(서버리스 동결 시 선점만 걸린 채 누락 방지), 스레드 로컬 HTTP 세션 풀링, 인증 Lua 1회 왕복, 토큰 락 안 KV MGET, 전역 가드 락+상한 정리, presence 해시 전환; v30 장세 흐름 알람 제목에 "(최근 5일 기준)" 표기 추가 — James 요청; v29 장세 흐름 알람 문구 간소화 — "판정" 단어 제거·점수 % 표시·5일 평균/5일 상승폭/VIX1D만, 실제 적중률 KV 기록·다음 거래일 대조 누적 추가, 점수 계산 무변경; v28 VIX 기간구조 역전 참고 행, v27 오늘 장세 알람 추가 — 09:25 ET 하루 1회, v26 대형주 속보 오탐 수정, v25 ABS PIN 자석 강도 라벨, v24 속보 쿨다운 KV 정렬, v23 속보 키워드 동사형 포함)
# AUTH_DISABLED: True면 비밀번호/토큰 검사 없이 모두 통과 (임시 테스트용)
# 진단 모드: False로 두면 아래 _dashboard_users()가 상세 진단 정보를 반환
AUTH_DISABLED = False
import xml.etree.ElementTree as ET_xml
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Optional

import pytz
import requests
from fastapi import FastAPI, Request
from requests.adapters import HTTPAdapter
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("dashboard")

# 문서 엔드포인트 비공개 (스키마·경로 노출 방지, 감사 사소 6)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
handler = app
application = app

# CORS: 실제 프론트 오리진만 허용 (감사 S4). 로컬 개발용 localhost 포함.
_CORS_ORIGINS = [o.strip() for o in os.environ.get(
    "CORS_ORIGINS", "https://ibe550.github.io").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

ET = pytz.timezone("US/Eastern")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# 스레드 로컬 HTTP 세션 (연결 풀링/Keep-Alive) — requests.get/post를 직접
# 부르면 매번 TCP+TLS 핸드셰이크를 새로 한다. Session은 스레드 안전하지
# 않으므로 스레드마다 하나씩 둔다 (풀 스레드가 재사용돼 연결이 살아남는다).
_HTTP_LOCAL = threading.local()


def _http():
    sess = getattr(_HTTP_LOCAL, "session", None)
    if sess is None:
        sess = requests.Session()
        _adapter = HTTPAdapter(pool_connections=8, pool_maxsize=8)
        sess.mount("https://", _adapter)
        sess.mount("http://", _adapter)
        _HTTP_LOCAL.session = sess
    return sess


# 인메모리 알림 가드 공통 락+정리. FastAPI 동기 라우트는 스레드풀에서
# 동시 실행되므로 가드 딕셔너리/셋의 확인→기록이 원자적이어야 하고,
# 날짜 키가 쌓이는 가드는 상한을 둬 오래된 항목부터 버린다.
_GUARD_LOCK = threading.RLock()
_GUARD_MAX = 256


def _guard_prune_locked(d, max_items=_GUARD_MAX):
    """_GUARD_LOCK 보유 상태에서 호출. 상한 초과 시 오래된 순으로 절반 정리."""
    if len(d) > max_items:
        for _k in list(d)[:len(d) // 2]:
            d.pop(_k, None)


def _guard_put(d, key, ts=None):
    with _GUARD_LOCK:
        d[key] = time.time() if ts is None else ts
        _guard_prune_locked(d)


def _guard_pop(d, key):
    with _GUARD_LOCK:
        d.pop(key, None)
SCHWAB_BASE_URL = "https://api.schwabapi.com/marketdata/v1"
SRC_SCHWAB = "Charles Schwab"
SRC_YAHOO = "Yahoo Finance"
SECONDS_PER_YEAR = 365.0 * 24 * 3600


def num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _parse_val(s):
    if not s or not isinstance(s, str):
        return None
    cleaned = (
        s.replace("%", "")
        .replace("K", "")
        .replace("k", "")
        .replace("M", "")
        .replace("m", "")
        .replace("B", "")
        .replace(",", "")
        .strip()
    )
    try:
        return float(cleaned)
    except ValueError:
        return None


_CACHE = {}
_REFRESHING = set()
_INFLIGHT = {}  # key -> {"event": Event, "val": 결과} 동기 계산 single-flight용
_CACHE_LOCK = threading.Lock()
# SWR 백그라운드 갱신 전용 풀 — 갱신마다 스레드를 새로 만들지 않는다.
# 대기열이 차면 갱신을 건너뛴다 (다음 폴링에서 다시 시도).
_REFRESH_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="cache-refresh")
_REFRESH_PENDING = 0
_REFRESH_PENDING_MAX = 16
# market-data 섹션 병렬 조회용 공유 풀 — 요청이 겹쳐도 스레드 총량이 고정된다
_MD_POOL = ThreadPoolExecutor(max_workers=32, thread_name_prefix="market-data")
# 외부(Yahoo/RSS) 조회용 공유 풀 — 요청마다 풀을 만들면 with 종료 시
# shutdown(wait=True)가 느린 스레드를 기다려 요청 예산을 넘긴다.
# 공유 풀 + 동시 실행 상한(세마포어)으로 스레드·대기열을 bounded하게 유지.
# 콜드 캐시 overnight 1건(지수4+주도주10+기준가1+이벤트1+헤드라인 최대6=22)에
# get_all_quotes 폴백(최대 ~12)이 겹쳐도 포화 스킵이 나지 않는 크기.
# 정상 폴링에서는 _build_overnight가 캐시 히트를 제출 없이 쓰므로 실사용은 훨씬 적다.
_EXT_POOL = ThreadPoolExecutor(max_workers=16, thread_name_prefix="ext-fetch")
_EXT_SEM = threading.BoundedSemaphore(40)


def _ext_submit(fn, *args, **kwargs):
    """공유 풀에 제출. 동시 실행+대기 상한을 넘으면 None(호출부에서 스킵)."""
    if not _EXT_SEM.acquire(blocking=False):
        logger.warning("ext fetch pool saturated - skipping %s", getattr(fn, "__name__", fn))
        return None
    def _run():
        try:
            return fn(*args, **kwargs)
        finally:
            _EXT_SEM.release()
    try:
        return _EXT_POOL.submit(_run)
    except Exception:
        _EXT_SEM.release()
        logger.exception("ext fetch submit failed")
        return None


_CACHE_MAX = 512  # 타임스탬프 포함 키(cvd:es:...:{봉시각}) 무한 누적 방지


def _cache_put(key, val, ttl=None):
    """_CACHE_LOCK 보유 상태에서 삽입. 상한 초과 시 만료(TTL 경과) 항목을
    먼저, 그다음 최근 사용이 오래된(LRU) 항목부터 퇴출한다 — 단기 키가
    쌓여도 유효한 장기 캐시(econ 1800초 등)가 먼저 밀려나지 않게."""
    now = time.time()
    old = _CACHE.get(key)
    _CACHE[key] = (now, val, ttl if ttl is not None else (old[2] if old else None), now)
    if len(_CACHE) > _CACHE_MAX:
        def _evict_rank(kv):
            _ts, _v, _ttl, _acc = kv[1]
            _age = now - _ts
            # SWR 유예(ttl×3)까지 지난 항목 먼저, 유예 구간은 그다음,
            # 신선한 항목은 마지막 — 유예 중 키가 단기 키에 밀려나지 않게
            if _ttl is not None and _age > _ttl * 3:
                _rank = 0
            elif _ttl is not None and _age > _ttl:
                _rank = 1
            else:
                _rank = 2
            return (_rank, _acc)
        for k, _ in sorted(_CACHE.items(), key=_evict_rank)[:len(_CACHE) - _CACHE_MAX]:
            if k != key:
                _CACHE.pop(k, None)


def _cache_peek(key, max_age=None):
    """동기 계산 없이 캐시 값만 본다 (없거나 max_age 초과면 None).
    응답 예산을 이미 소진한 뒤 외부 조회를 다시 동기 호출하지 않기 위함."""
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
    if not hit:
        return None
    if max_age is not None and (time.time() - hit[0]) > max_age:
        return None
    return hit[1]


def cache_age(key):
    """캐시 항목 나이(초). 없으면 None — stale 표시·판정 게이트용 (감사 N3/A6)."""
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
    return (time.time() - hit[0]) if hit else None


def _spawn_refresh(key, fn, ttl=None):
    """SWR 백그라운드 갱신을 전용 풀에 제출. 호출 전에 _REFRESHING 선점 완료 상태여야 한다."""
    global _REFRESH_PENDING
    with _CACHE_LOCK:
        if _REFRESH_PENDING >= _REFRESH_PENDING_MAX:
            _REFRESHING.discard(key)
            return
        _REFRESH_PENDING += 1

    def _bg():
        global _REFRESH_PENDING
        try:
            v = fn()
            if v is not None:
                with _CACHE_LOCK:
                    # ttl을 명시 전달 — 갱신 중 상한 퇴출로 항목이 지워졌으면
                    # 승계할 old가 없어 ttl=None(만료 퇴출 제외)으로 유실된다
                    _cache_put(key, v, ttl=ttl)
        except Exception:
            logger.exception("cache background refresh failed: %s", key)
        finally:
            with _CACHE_LOCK:
                _REFRESHING.discard(key)
                _REFRESH_PENDING -= 1

    try:
        _REFRESH_POOL.submit(_bg)
    except Exception:
        logger.exception("cache refresh submit failed: %s", key)
        with _CACHE_LOCK:
            _REFRESHING.discard(key)
            _REFRESH_PENDING -= 1


def cached(key, ttl, fn, max_stale=None):
    """인메모리 캐시 + SWR(Stale-While-Revalidate):
    - 신선하면(TTL 내) 캐시 반환
    - 만료했지만 유예 구간(TTL×3) 안이면 옛 값을 즉시 반환하고 백그라운드로 갱신
      → 폴링이 느린 외부 조회(Schwab 등)를 기다리지 않아 응답이 일정해진다
    - 유예 구간도 지났거나 캐시가 없으면 동기 계산. 동시 요청은 single-flight로
      한 번만 계산하고 나머지는 그 결과를 기다린다 (thundering herd 방지).
    - 갱신 실패 시 옛 값 반환은 max_stale(기본 TTL×10, 최소 300초)까지만 —
      그 이상 낡은 값은 실시간처럼 표시/판정하지 않고 None을 반환한다 (감사 N3/A6).
    모든 _CACHE/_REFRESHING/_INFLIGHT 접근은 _CACHE_LOCK 아래에서 한다.
    """
    if max_stale is None:
        max_stale = max(300.0, ttl * 10)
    now = time.time()
    spawn = False
    stale_val = None
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit:
            age = now - hit[0]
            if age < ttl:
                _CACHE[key] = (hit[0], hit[1], ttl, now)  # LRU 접근 갱신
                return hit[1]
            # SWR 유예 구간: max_stale을 넘긴 값은 다른 스레드가 갱신 중이어도
            # 돌려주지 않고 동기 계산으로 넘어간다 (검사 일관성)
            if age < ttl * 3 and age <= max_stale:
                stale_val = hit[1]
                if key not in _REFRESHING:
                    _REFRESHING.add(key)  # 확인+선점을 락 안에서 원자적으로
                    spawn = True
        if stale_val is None:
            entry = _INFLIGHT.get(key)
            if entry is None:
                entry = {"event": threading.Event(), "val": None}
                _INFLIGHT[key] = entry
                leader = True
            else:
                leader = False
    if stale_val is not None:
        if spawn:
            _spawn_refresh(key, fn, ttl=ttl)
        return stale_val
    if not leader:
        # 다른 스레드가 계산 중 — 결과를 기다려 공유한다 (재계산 폭주 방지)
        entry["event"].wait(timeout=8)  # 요청 예산 8.5초 안에 맞춘다 (리더 fn 타임아웃 ~6초)
        val = entry["val"]
        if val is not None:
            return val
        with _CACHE_LOCK:
            hit = _CACHE.get(key)
        if hit and (time.time() - hit[0]) <= max_stale:
            return hit[1]
        return None
    val = None
    try:
        val = fn()
    except Exception:
        logger.exception("cache compute failed: %s", key)
        val = None
    finally:
        # BaseException(SystemExit 등)에서도 대기자 해제 + _INFLIGHT 정리는
        # 반드시 한다 — 안 그러면 이후 같은 키 요청이 전부 15초 대기 후 None
        with _CACHE_LOCK:
            if val is not None:
                _cache_put(key, val, ttl=ttl)
            entry["val"] = val
            _INFLIGHT.pop(key, None)
            hit = _CACHE.get(key)
        entry["event"].set()
    if val is not None:
        return val
    if hit and (time.time() - hit[0]) <= max_stale:
        return hit[1]
    if hit:
        logger.warning("cache stale beyond limit: %s age=%.0fs", key, time.time() - hit[0])
    return None


def fmt_dollars(x):
    sign = "+" if x >= 0 else "-"
    a = abs(x)
    for unit, div in (("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if a >= div:
            return f"{sign}{a / div:.1f}{unit}"
    return f"{sign}{a:.0f}"


def src_kind(s):
    if not s:
        return "na"
    if s.startswith(SRC_SCHWAB):
        return "schwab"
    if s.startswith("Yahoo"):
        return "yahoo"
    return "other"


# ─────────────────────────────────────────────────────────────
# 관리용 엔드포인트 보호 (선택)
#  - Vercel 환경변수 CRON_SECRET 을 설정하면 refresh-token 이 보호됩니다.
#  - 설정하지 않으면 기존처럼 열려 있습니다.
#  - Vercel Cron 은 CRON_SECRET 이 설정되어 있으면 Authorization: Bearer 헤더를 자동으로 보냅니다.
# ─────────────────────────────────────────────────────────────
def _admin_secret():
    return (os.environ.get("CRON_SECRET") or "").strip()


def _ct_eq(a, b):
    """상수시간 문자열 비교. hmac.compare_digest(str, str)는 ASCII만 허용해
    한글 키보드 입력이 섞이면 TypeError(500)가 난다 — UTF-8 바이트로 비교."""
    return hmac_lib.compare_digest(str(a).encode("utf-8", "surrogatepass"),
                                   str(b).encode("utf-8", "surrogatepass"))


def _admin_ok(request: Request):
    """관리 엔드포인트 인증. CRON_SECRET 미설정 시 fail-closed로 전부 거부한다
    (감사 C3). 배포 전 Vercel 환경변수 CRON_SECRET 설정 + cron-job.org
    Authorization: Bearer 헤더 설정이 필요하다. 쿼리 ?key=는 로그 노출이라 제거."""
    secret = _admin_secret()
    if not secret:
        logger.error("CRON_SECRET not configured - admin endpoints fail-closed")
        return False
    auth = request.headers.get("authorization", "")
    return _ct_eq(auth, f"Bearer {secret}")




# ─────────────────────────────────────────────────────────────
# 영속 저장소 (Vercel KV / Redis)
# ─────────────────────────────────────────────────────────────
def _kv_config():
    url = os.environ.get("KV_REST_API_URL") or os.environ.get("UPSTASH_REDIS_REST_URL")
    token = os.environ.get("KV_REST_API_TOKEN") or os.environ.get("UPSTASH_REDIS_REST_TOKEN")
    return (url.rstrip("/"), token) if url and token else (None, None)


class _KVError:
    """KV 오류 센티넬 — '키 없음'(None)과 구분한다 (감사 A1/S1).

    구조적 재발 방지 (2026-12-23): __bool__이 예외를 던진다. 예전에는
    False라서 `if raw:` 같은 truthiness 검사가 일시 오류를 빈 값으로
    조용히 통과시켜 누적 기록 덮어쓰기·오탐 알람 회귀가 경로마다
    반복됐다. 이제 모든 호출부는 `is KV_ERROR`로 명시 검사해야 하며,
    빠뜨리면 조용한 데이터 손실 대신 즉시 예외(로그+해당 요청 실패)로
    드러난다. 의도된 fail-open은 kv_exists()의 None 반환으로 표시한다."""
    _inst = None

    def __new__(cls):
        if cls._inst is None:
            cls._inst = super().__new__(cls)
        return cls._inst

    def __bool__(self):
        raise RuntimeError("KV_ERROR truthiness check - use 'is KV_ERROR'")

    def __repr__(self):
        return "KV_ERROR"


KV_ERROR = _KVError()


def kv_cmd(*args, timeout=4):
    """KV 명령 실행. 성공 시 result(키 없으면 None), KV 미설정/오류 시 KV_ERROR.
    timeout은 응답 예산이 남은 알람 경로에서 축소해 넘길 수 있다."""
    url, token = _kv_config()
    if not url:
        return KV_ERROR
    try:
        r = _http().post(
            url,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json=list(args),
            timeout=max(0.2, float(timeout or 4)),
        )
        if r.status_code == 200:
            return r.json().get("result")
        logger.error("kv_cmd %s HTTP %s", args[0] if args else "?", r.status_code)
    except Exception:
        logger.exception("kv_cmd %s failed", args[0] if args else "?")
    return KV_ERROR


def kv_get(key):
    """값 또는 None(키 없음). KV 오류면 KV_ERROR — 반드시 `is KV_ERROR`로
    검사할 것 (truthiness 검사는 RuntimeError)."""
    return kv_cmd("GET", key)


def kv_exists(key, timeout=4):
    """키 존재 여부. True/False, KV 오류면 None.
    의도된 fail-open(쇼크 쿨다운·wall 래치: KV 장애 시 메모리 가드로
    진행해 중복 알람을 감수하되 누락은 막는다) 전용 헬퍼 — 호출부에서
    `is True`로 검사하면 오류(None)는 '없음'과 같게 진행된다."""
    r = kv_cmd("GET", key, timeout=timeout)
    if r is KV_ERROR:
        return None
    return r is not None


def kv_set(key, value, ex_seconds=None):
    if ex_seconds:
        return kv_cmd("SET", key, value, "EX", str(int(ex_seconds))) is not KV_ERROR
    return kv_cmd("SET", key, value) is not KV_ERROR


def kv_claim(key, ex_seconds, value=None, timeout=4):
    """원자 선점 SET NX EX (감사 C2). 반환: True=선점 성공, False=이미 있음,
    None=KV 오류/미설정(선점 불가 — 호출부가 fail-closed/메모리 폴백 결정)."""
    if value is None:
        value = secrets_lib.token_hex(8)
    r = kv_cmd("SET", key, value, "NX", "EX", str(int(ex_seconds)), timeout=timeout)
    if r is KV_ERROR:
        return None
    return r is not None


def kv_release(key, value=None, timeout=4):
    """선점 해제. value가 주어지면 현재 값이 일치할 때만 원자적으로 지운다
    (Lua CAS — GET 후 DEL 사이의 경합으로 남의 선점을 지우지 않는다)."""
    if value is not None:
        r = kv_cmd("EVAL",
                   "if redis.call('GET', KEYS[1]) == ARGV[1] then "
                   "return redis.call('DEL', KEYS[1]) end return 0",
                   "1", key, value, timeout=timeout)
        return r is not KV_ERROR and bool(r)
    return kv_cmd("DEL", key, timeout=timeout) is not KV_ERROR



KV_AVAILABLE = _kv_config()[0] is not None
_TOKEN = {"value": None, "exp": 0.0, "refreshed_at": 0.0, "dead": []}
SCHWAB_TOKEN_URL = "https://api.schwabapi.com/v1/oauth/token"
KV_KEY_ACCESS = "schwab:access_token"
KV_KEY_ACCESS_EXP = "schwab:access_token_exp"
KV_KEY_REFRESH = "schwab:refresh_token"
REFRESH_TOKEN_TTL = 8 * 24 * 3600


# ─────────────────────────────────────────────────────────────
# 적응형 노이즈 구간 (2026-11-24, 2026-12-14 적응형 v2) — 대시보드 자체 계산, 표시 전용
#  - 매일 방향이 처음 잡힌 시각(세그먼트 확립 + ES CVD 동의 + 세그먼트 유지)을 KV에 기록
#  - 유지 시간은 강도에 따라 가변: 기본 30분에서 세그먼트 EM 50% 이상 -10,
#    CVD 강하게 동의 -5, 방향 점수 동의 -5 (최소 10분). 강한 아침은 빨리, 약한 아침은 오래 확인.
#  - 체제 적응: 최근 5일 중 아침 반전일이 2일 이상이면 기본 +10분, 3일 이상이면 +15분.
#    반전일 = 확정 방향과 반대 세그먼트가 11:30 전에 확립된 날. 기록이 쌓이면 자동 반영.
#  - 최근 5일 중앙값이 노이즈 구간 종료 시각 (09:45~10:30, 기록 없으면 10:30)
#  - 옛 15분 기준 기록(2026-12-11 이전)은 제외 — 09:45에 고정되는 문제 방지
#  - KV 쓰기는 하루 1~2회(첫 기록 + 반전 표시 시). 봇은 같은 설계를 기록 전용으로 검증 중.
# ─────────────────────────────────────────────────────────────
KV_KEY_NOISE_SETTLE = "noise_settle_times"
NOISE_EARLY_MIN = 585   # 09:45
NOISE_LATE_MIN = 630    # 10:30
NOISE_WINDOW_DAYS = 5   # 중앙값·체제 판단 창 (2026-12-14: 10일 → 5일)
NOISE_RETAIN_DAYS = 10  # KV 보관 개수
NOISE_RECORD_CUTOFF = "2026-12-11"  # 이 날짜 이전 기록 제외 (옛 15분 기준)
NOISE_REVERSAL_CUTOFF_MIN = 690     # 11:30 — 이 시각 전 뒤집히면 아침 반전일
# 세그먼트 유지 시간 기본값 (분) — 강도 차감·체제 가산의 기준. 환경변수로 변경 가능.
try:
    NOISE_SETTLE_HOLD_MIN = int(os.environ.get("NOISE_SETTLE_HOLD_MIN", "30") or 30)
except ValueError:
    NOISE_SETTLE_HOLD_MIN = 30
_NOISE_SETTLE_CACHE = {"date": None, "entries": None}


def _noise_seg_age_min(reversal, now_et):
    """현재 세그먼트 경과 시간(분). seg_from이 없거나 파싱 불가면 None.
    세그먼트가 뒤집히면 seg_from이 새로 잡혀 나이가 리셋된다."""
    seg_from = (reversal or {}).get("seg_established_at") or (reversal or {}).get("seg_from")
    if not seg_from:
        return None
    try:
        hh, mm = seg_from.split(":")
        start = int(hh) * 60 + int(mm)
    except Exception:
        return None
    return (now_et.hour * 60 + now_et.minute) - start


def _noise_settle_is_settled(reversal, cvd, now_et, hold_min=NOISE_SETTLE_HOLD_MIN):
    """방향이 잡혔는지 판정 — 세그먼트 확립(hold/confirmed) + CVD 동의 + 세그먼트 유지
    (봇과 동일). seg_dir up + CVD bull, seg_dir down + CVD bear. Balanced(flat)는 미확정.
    세그먼트가 hold_min분 이상 유지돼야 한다 — 한 번 스친 가짜 방향을 제외한다
    (2026-11-24: 하락→반등→하락, 첫 하락은 가짜 시작이라 기록하면 안 됨)."""
    if not reversal or not reversal.get("available"):
        return False
    if reversal.get("state") not in ("hold", "confirmed"):
        return False
    seg_dir = reversal.get("seg_dir")
    if not seg_dir:
        return False
    age = _noise_seg_age_min(reversal, now_et)
    if age is None or age < hold_min:
        return False
    tone = (cvd or {}).get("tone")
    return (seg_dir == "up" and tone == "bull") or (seg_dir == "down" and tone == "bear")


def _noise_recent_entries(entries, today_str):
    """최근 NOISE_WINDOW_DAYS 거래일 이내 기록만 (감사 N12)."""
    try:
        today_d = datetime.strptime(today_str, "%Y-%m-%d").date()
    except Exception:
        return list(entries or [])
    out, d = [], today_d
    trading_days = 0
    wanted = set()
    while trading_days < NOISE_WINDOW_DAYS:
        d -= timedelta(days=1)
        if d.weekday() < 5 and not _is_market_holiday(d):
            wanted.add(d.isoformat())
            trading_days += 1
    return [e for e in (entries or []) if e.get("date") in wanted]


def _noise_regime_bonus(entries, today_str):
    """최근 반전일 수에 따른 기본 유지 시간 가산(분). 반전 체제에선 더 오래 확인한다.
    최근 5거래일 중 반전 2일 이상 +10, 3일 이상 +15. 기록이 없으면 0."""
    prior = _noise_recent_entries(entries, today_str)
    rev = sum(1 for e in prior if e.get("reversed"))
    if rev >= 3:
        return 15
    if rev >= 2:
        return 10
    return 0


def _noise_adaptive_hold(reversal, cvd, em_pt, dir_score, base_hold):
    """강도에 따라 필요 유지 시간을 차감한다. 강한 아침은 빨리 확정, 약한 아침은 오래 확인.
    세그먼트가 EM 50% 이상 움직이면 -10, CVD 최근 60분이 강하게 동의하면 -5,
    방향 점수가 동의하면 -5. 최소 10분."""
    hold = base_hold
    seg_dir = (reversal or {}).get("seg_dir")
    seg_change = (reversal or {}).get("seg_change")
    if seg_change is not None and em_pt and abs(seg_change) >= 0.5 * em_pt:
        hold -= 10
    bp60 = (cvd or {}).get("buy_pct_60")
    if bp60 is not None and seg_dir:
        if (seg_dir == "up" and bp60 >= 58) or (seg_dir == "down" and bp60 <= 42):
            hold -= 5
    if dir_score is not None and seg_dir:
        if (seg_dir == "up" and dir_score >= 1.5) or (seg_dir == "down" and dir_score <= -1.5):
            hold -= 5
    return max(10, hold)


def _noise_median_minutes(entries, today_str):
    """최근 5일 settle 시각들의 중앙값(분). 없으면 630(10:30). 09:45~10:30으로 묶음."""
    prior = _noise_recent_entries(entries, today_str)
    vals = sorted(
        e["settle_min"] for e in prior if isinstance(e.get("settle_min"), (int, float))
    )
    if not vals:
        return NOISE_LATE_MIN
    n = len(vals)
    med = vals[n // 2] if n % 2 == 1 else round((vals[n // 2 - 1] + vals[n // 2]) / 2.0)
    return max(NOISE_EARLY_MIN, min(NOISE_LATE_MIN, int(med)))


def _noise_parse_entries(raw):
    """KV 원문을 [{"date", "settle_min"}] 리스트로 정규화. 손상 시 빈 리스트.
    KV 오류면 None — 빈 기록으로 오인해 기존 기록을 덮어쓰지 않기 위함."""
    if raw is KV_ERROR:
        return None
    if not raw:
        return []
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return []
    if not isinstance(parsed, list):
        return []
    out = [
        e for e in parsed
        if isinstance(e, dict) and e.get("date") and e["date"] >= NOISE_RECORD_CUTOFF
        and isinstance(e.get("settle_min"), (int, float))
    ]
    return sorted(out, key=lambda e: e["date"])[-NOISE_RETAIN_DAYS:]


def _noise_load_entries(today_str):
    """KV에서 기록을 읽는다. 날짜가 바뀌었을 때만 다시 읽는다 (인프로세스 캐시)."""
    with _GUARD_LOCK:
        if _NOISE_SETTLE_CACHE.get("date") == today_str and _NOISE_SETTLE_CACHE.get("entries") is not None:
            return _NOISE_SETTLE_CACHE["entries"]
    entries = _noise_parse_entries(kv_get(KV_KEY_NOISE_SETTLE)) if KV_AVAILABLE else []
    if entries is None:
        # KV 일시 오류: 빈 배열을 하루 종일 캐싱하지 않는다 (다음 폴링 재시도)
        return []
    with _GUARD_LOCK:
        _NOISE_SETTLE_CACHE["date"] = today_str
        _NOISE_SETTLE_CACHE["entries"] = entries
    return entries


def _noise_track_settle(reversal, cvd, now_et, em_pt=None, dir_score=None):
    """방향이 처음 잡힌 시각을 하루 1회 KV에 기록하고 적응형 종료 시각을 반환.
    유지 시간은 강도·체제에 따라 가변. 아침 반전일도 같이 기록한다.
    반환: {"end_min": int, "days": int, "has_history": bool}"""
    today_str = now_et.strftime("%Y-%m-%d")
    entries = _noise_load_entries(today_str)
    today_min = now_et.hour * 60 + now_et.minute
    today_entry = next((e for e in entries if e.get("date") == today_str), None)

    def persist(merged):
        merged = sorted(merged, key=lambda e: e["date"])[-NOISE_RETAIN_DAYS:]
        # 쓰기 성공 시에만 인프로세스 캐시 갱신 — 실패를 먼저 반영하면
        # KV가 복구돼도 그날 기록/반전 표시를 다시 시도하지 않는다.
        if not KV_AVAILABLE or kv_set(KV_KEY_NOISE_SETTLE, json.dumps(merged)):
            with _GUARD_LOCK:
                _NOISE_SETTLE_CACHE["date"] = today_str
                _NOISE_SETTLE_CACHE["entries"] = merged
        else:
            logger.warning("noise settle persist failed - will retry next poll")
        return merged

    if today_entry is None:
        base_hold = NOISE_SETTLE_HOLD_MIN + _noise_regime_bonus(entries, today_str)
        hold = _noise_adaptive_hold(reversal, cvd, em_pt, dir_score, base_hold)
        # 기록 허용 시간대: 정규장 중 11:30까지만. 늦게 처음 열어도 settle
        # 시각은 확립 시각+유지 시간으로 역산해 기록 오염을 막는다 (감사 N12).
        if today_min <= NOISE_REVERSAL_CUTOFF_MIN and _noise_settle_is_settled(reversal, cvd, now_et, hold_min=hold):
            # 당일 첫 기록 — KV를 새로 읽어 중복 기록 방지 (Vercel 멀티 인스턴스)
            fresh = _noise_parse_entries(kv_get(KV_KEY_NOISE_SETTLE)) if KV_AVAILABLE else entries
            if fresh is not None and not any(e.get("date") == today_str for e in fresh):
                merged = [e for e in fresh if e.get("date") != today_str]
                _age = _noise_seg_age_min(reversal, now_et)
                # settled 판정이 _age >= hold를 보장하므로 settle = 확립 시각 + hold
                _settle = today_min - (_age - hold) if _age is not None else today_min
                merged.append({
                    "date": today_str, "settle_min": int(_settle),
                    "dir": (reversal or {}).get("seg_dir"), "reversed": False,
                })
                entries = persist(merged)
    elif not today_entry.get("reversed") and today_min <= NOISE_REVERSAL_CUTOFF_MIN:
        # 아침 반전 감지 — 확정 방향과 반대 세그먼트가 확립되면 반전일로 표시
        seg_dir = (reversal or {}).get("seg_dir")
        settled_dir = today_entry.get("dir")
        if (settled_dir and seg_dir and seg_dir != settled_dir
                and (reversal or {}).get("state") in ("hold", "confirmed")):
            fresh = _noise_parse_entries(kv_get(KV_KEY_NOISE_SETTLE)) if KV_AVAILABLE else entries
            if fresh is not None:  # KV 오류 시 기존 기록을 덮어쓰지 않는다
                merged = [
                    {**e, "reversed": True}
                    if e.get("date") == today_str and not e.get("reversed") else e
                    for e in fresh
                ]
                entries = persist(merged)

    prior = _noise_recent_entries(entries, today_str)
    return {
        "end_min": _noise_median_minutes(entries, today_str),
        "days": len(prior),
        "has_history": len(prior) > 0,
    }


# ─────────────────────────────────────────────────────────────
# 텔레그램 실시간 알림 시스템
#  - 방향별 쿨다운 10분 (DROP/SURGE 각각 — 반전 시그널이 묻히지 않음)
#  - 메모리 + Upstash KV 이중 기록 (Vercel 멀티인스턴스 중복 방지)
#  - 테스트 발송(force_test)은 쿨다운을 오염시키지 않음
#  - 전송 실패 시 1회 재시도
# ─────────────────────────────────────────────────────────────
_LAST_TELEGRAM_SHOCK = {}  # {type: ts}
TELEGRAM_COOLDOWN_SEC = 600

# ── NYSE 휴장일·조기폐장 (규칙 기반 계산 — 연도 만료 없음, 감사 A5/N16) ──
# 휴장일에는 대시보드 텔레그램 알람을 일절 보내지 않는다 (화면 표시는 유지).
# 조기폐장일(13:00 ET 마감)에는 13:00 이후를 정규장으로 취급하지 않는다.
def _nth_weekday(year, month, weekday, n):
    d = datetime(year, month, 1).date()
    offset = (weekday - d.weekday()) % 7
    return d + timedelta(days=offset + 7 * (n - 1))


def _last_weekday(year, month, weekday):
    if month == 12:
        d = datetime(year, 12, 31).date()
    else:
        d = datetime(year, month + 1, 1).date() - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def _observed(d):
    """고정일 공휴일의 관측일: 토요일이면 금요일, 일요일이면 월요일."""
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


def _good_friday(year):
    # 부활절 계산 (Anonymous Gregorian computus) → 성금요일은 이틀 전
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    easter = datetime(year, month, day).date()
    return easter - timedelta(days=2)


_MARKET_HOLIDAYS_CACHE = {}  # year -> frozenset (봉마다 재계산 방지)


def _market_holidays(year):
    """해당 연도 NYSE 휴장일 집합 (관측일 기준). 연도별 메모이즈 —
    aggregate_candles 등이 봉마다 _is_market_holiday를 불러 부활절
    계산·집합 생성이 폴링마다 수만 번 반복되던 것을 막는다.
    반환은 frozenset이라 호출자가 바꿔도 캐시가 오염되지 않는다."""
    _hit = _MARKET_HOLIDAYS_CACHE.get(year)
    if _hit is not None:
        return _hit
    _days = _market_holidays_compute(year)
    if len(_MARKET_HOLIDAYS_CACHE) > 8:
        _MARKET_HOLIDAYS_CACHE.clear()
    _MARKET_HOLIDAYS_CACHE[year] = _days
    return _days


def _market_holidays_compute(year):
    from datetime import date as _date
    # 신년: 토요일이면 전년 12/31 대체 휴장이 없다 (NYSE Rule 7.2 예외 —
    # 회계연도 말일. 2028-01-01 토요일 → 2027-12-31 정상 개장).
    # 일요일이면 월요일 관측 휴장.
    _ny = _date(year, 1, 1)
    _ny_obs = _ny + timedelta(days=1) if _ny.weekday() == 6 else _ny
    days = {
        _ny_obs,                               # 신년
        _nth_weekday(year, 1, 0, 3),           # MLK
        _nth_weekday(year, 2, 0, 3),           # Presidents
        _good_friday(year),                    # 성금요일
        _last_weekday(year, 5, 0),             # Memorial
        _observed(_date(year, 6, 19)),         # Juneteenth
        _observed(_date(year, 7, 4)),          # 독립기념일
        _nth_weekday(year, 9, 0, 1),           # Labor
        _nth_weekday(year, 11, 3, 4),          # 추수감사절
        _observed(_date(year, 12, 25)),        # 크리스마스
    }
    # 다음 해 신년이 일요일이면 관측일이 그 해 1/2라 이 해 집합에
    # 들어갈 일이 없고, 토요일이면 대체 휴장이 없으므로 추가하지 않는다.
    return frozenset(days)


def _is_market_holiday(d=None):
    """오늘(ET) 또는 주어진 날짜가 NYSE 휴장일이면 True."""
    if d is None:
        d = datetime.now(ET).date()
    elif hasattr(d, "hour"):
        d = d.date()
    return d in _market_holidays(d.year)


_MARKET_CLOSE_MIN_CACHE = {}  # date -> 마감 분 (봉마다 재계산 방지)


def _market_close_min(d=None):
    """정규장 마감 시각(분). 조기폐장일 13:00=780, 평소 16:00=960 (감사 A5).
    날짜별 메모이즈 — 봉 단위 호출이 많아 캐시 없이는 조기폐장 집합
    생성이 폴링마다 반복된다."""
    if d is None:
        d = datetime.now(ET).date()
    elif hasattr(d, "hour"):
        d = d.date()
    _hit = _MARKET_CLOSE_MIN_CACHE.get(d)
    if _hit is not None:
        return _hit
    _val = _market_close_min_compute(d)
    if len(_MARKET_CLOSE_MIN_CACHE) > 64:
        _MARKET_CLOSE_MIN_CACHE.clear()
    _MARKET_CLOSE_MIN_CACHE[d] = _val
    return _val


def _market_close_min_compute(d):
    from datetime import date as _date
    early = set()
    # 추수감사절 다음날
    early.add(_nth_weekday(d.year, 11, 3, 4) + timedelta(days=1))
    # 크리스마스 이브 (12/24가 평일이고 휴장일이 아닐 때)
    xmas_eve = _date(d.year, 12, 24)
    if xmas_eve.weekday() < 5:
        early.add(xmas_eve)
    # 독립기념일 전날 (7/3이 평일이고 휴장일이 아닐 때; 7/4가 토요일이면 7/3이 관측 휴장)
    jul3 = _date(d.year, 7, 3)
    if jul3.weekday() < 5:
        early.add(jul3)
    if d in early and not _is_market_holiday(d):
        return 780
    return 960


def _is_rth(now_et=None):
    """정규장 여부 (휴장일·조기폐장 반영)."""
    if now_et is None:
        now_et = datetime.now(ET)
    if now_et.weekday() >= 5 or _is_market_holiday(now_et):
        return False
    mins = now_et.hour * 60 + now_et.minute
    return 570 <= mins < _market_close_min(now_et)


# ── Wall 래치 (2026-11-09): 같은 wall 반복 알람 억제 + 히스테리시스 ──
# wall 근처에서 맴돌면 10분 쿨다운마다 알람이 와서 하루 수십 번 울림.
# 같은 wall+방향 알람은 1회만 울리고, 가격이 wall에서 15pt 이상 벗어났다가
# 다시 깨야 재알람 (히스테리시스). wall 아닌 순수 가격/VIX 쇼크는 기존 쿨다운만 적용.
WALL_LATCH_TTL_SEC = 8 * 3600
WALL_LATCH_HYST_PT = 15.0
_WALL_RE = re_lib.compile(r"(Put Wall|Call Wall)[^\d]*([\d,]+(?:\.\d+)?)")


def _parse_wall_alert(shock_alert):
    """wall 알람이면 (side, level) 반환. side: 'put'|'call'. 아니면 None."""
    for d in shock_alert.get("details", []) or []:
        m = _WALL_RE.search(d or "")
        if m:
            side = "put" if m.group(1) == "Put Wall" else "call"
            try:
                return side, float(m.group(2).replace(",", ""))
            except Exception:
                continue
    return None


def _wall_latch_suppress(wall, spx_price):
    """래치된 wall 알람을 억제할지 판정. 가격이 wall에서 15pt 이상 벗어났으면
    False(재무장 → 알람 허용), 아니면 True(억제). wall이 아니면 False."""
    if not wall:
        return False
    side, level = wall
    if not spx_price:
        return True
    if side == "put" and spx_price >= level + WALL_LATCH_HYST_PT:
        return False
    if side == "call" and spx_price <= level - WALL_LATCH_HYST_PT:
        return False
    return True



# ── 텔레그램 알림 표 스타일 (2026-12-18, 봇 알림과 동일 형식) ──
# 제목 한 줄 + 고정폭 표(<pre>). HTML 발송 실패 시 평문으로 폴백해
# 서식 문제로 알림이 유실되지 않게 한다.
def _tg_width(s):
    """표시 폭: 한글 등 전각 2, 나머지 1."""
    return sum(2 if ord(ch) > 0x1100 else 1 for ch in str(s))


def _tg_table(rows):
    """[(라벨, 값), ...] → 라벨 열이 정렬된 고정폭 표. 빈 라벨은 이어지는 줄."""
    w = max((_tg_width(l) for l, _ in rows), default=0)
    lines = []
    for label, val in rows:
        pad = " " * (w - _tg_width(label) + 2)
        lines.append(f"{label}{pad}{val}")
    return "<pre>" + html_lib.escape("\n".join(lines)) + "</pre>"


def _tg_msg(title, rows):
    return html_lib.escape(title) + "\n" + _tg_table(rows)


def _tg_chat_ids():
    raw = os.environ.get("TELEGRAM_CHAT_ID") or ""
    seen, out = set(), []
    for cid in raw.split(","):
        cid = cid.strip()
        if cid and cid not in seen:  # 중복 ID 제거 (감사 사소 4)
            seen.add(cid)
            out.append(cid)
    return out


def _tg_after_close(now_et):
    """그날 정규장 마감(일반 16:00, 조기폐장 13:00) 이후인지.
    James 지시 원문은 "4시가 넘으면 알람을 보내지 않게"였고, 의도는
    장 마감 후 알람 차단이므로 조기폐장일에는 13:00부터 차단한다."""
    return (now_et.hour * 60 + now_et.minute) >= _market_close_min(now_et)


# deadline 있는 발송의 예산 배분 (비판 3차): 선점(kv_claim)이 남은
# 예산을 다 먹으면 _tg_send가 시도조차 못 하고(remain<=0.5 게이트)
# 선점→해제만 반복돼 알람이 다음 사이클로 밀린다. 선점 타임아웃을
# "발송 시도 창 + 해제 여유"를 남기는 선에서 자르고, 선점 전 조회
# 뒤에도 예산을 재확인해 경계 구간에서 선점 자체를 하지 않는다.
_TG_SEND_RESERVE_SEC = 1.6   # 발송 시도 창 0.6(_tg_send 0.5 게이트 위) + 해제 여유 0.8 + 마진 0.2
_TG_MIN_BUDGET_SEC = 2.2     # 선점 최소 시간 0.6 + 위 예약분


def _tg_budget_ok(deadline):
    """선점을 걸어도 발송 시도+해제까지 예산 안에서 끝낼 수 있는가."""
    return deadline is None or deadline - time.time() >= _TG_MIN_BUDGET_SEC


def _tg_claim_timeout(deadline, cap=4.0):
    """kv_claim 타임아웃 — 끝나도 발송+해제 예약분이 남게 자른다."""
    if deadline is None:
        return cap
    return max(0.2, min(cap, deadline - time.time() - _TG_SEND_RESERVE_SEC))


def _tg_precheck_timeout(deadline, cap=4.0):
    """선점 전 조회(kv_exists 등) 타임아웃 — 뒤의 선점+발송 예산을 남긴다."""
    if deadline is None:
        return cap
    return max(0.2, min(cap, deadline - time.time() - _TG_MIN_BUDGET_SEC))


def _tg_send(token, chat_ids, msg, timeout=4, deadline=None,
             allow_after_hours=False):
    """HTML 발송. 반환: [{chat_id, ok, error?}] — error에는 예외 타입명만
    담아 봇 토큰이 응답에 새지 않게 한다 (감사 S5).
    정규장 마감(16:00, 조기폐장일 13:00) ET 이후에는 알람을 보내지
    않는다 (2026-12-22 James 지시). 예외는 매크로 긴급 속보뿐이다
    (2026-12-31 James: "이런 긴급뉴스는 밤에도 괜찮으니까 텔레그램으로
    오게 해주세요") — allow_after_hours=True인 호출만 마감 후에도 간다.
    평문 재시도는 HTML 파싱 거부(4xx)일 때만 — 타임아웃/연결 오류는 이미
    배달됐을 수 있어 재시도하면 중복 발송이 된다 (감사 사소 4).
    전체 데드라인은 기본 8초, 호출부가 더 긴 timeout을 주면 그만큼
    존중한다 (예전에는 내부 8초 고정이라 timeout=10이 무효였다).
    deadline(절대 시각)을 주면 그 안에서 끝낸다 — market-data 동기
    발송이 응답 예산을 넘겨 함수 강제 종료로 선점만 남는 일 방지."""
    chat_ids = list(dict.fromkeys(chat_ids))
    if not allow_after_hours and _tg_after_close(datetime.now(ET)):
        return [{"chat_id": cid, "ok": False, "error": "after_hours"} for cid in chat_ids]
    plain = html_lib.unescape(re_lib.sub(r"</?pre>", "", msg))
    _deadline = time.time() + max(8.0, float(timeout or 0))
    if deadline is not None:
        _deadline = min(_deadline, float(deadline))
    deadline = _deadline
    results = []
    for cid in chat_ids:
        ok, err = False, None
        for payload in ({"chat_id": cid, "text": msg, "parse_mode": "HTML"},
                        {"chat_id": cid, "text": plain}):
            remain = deadline - time.time()
            if remain <= 0.5:
                err = "deadline"
                break
            try:
                r = _http().post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    json=payload, timeout=min(timeout, remain),
                )
                if r.status_code == 200:
                    ok = True
                    break
                err = f"HTTP {r.status_code}"
                if r.status_code < 400 or r.status_code >= 500:
                    break  # 파싱 거부(4xx)만 평문 재시도
            except Exception as e:
                err = type(e).__name__
                logger.warning("telegram send failed: %s", err)
                break
        results.append({"chat_id": cid, "ok": ok, **({} if ok else {"error": err})})
    return results


def _tg_claim_send(claim_key, claim_ttl, msg, mem_guard, mem_key, deadline=None,
                   allow_after_hours=False):
    """원자 선점 후 발송하는 공통 경로 (감사 C2/A1/A3).
    - 환경변수 확인을 선점보다 먼저 한다 (설정 누락이 래치를 오염시키지 않음).
    - KV 선점(SET NX)으로 인스턴스 간 중복을 막는다. KV 오류 시에는
      메모리 가드로만 판단하되, 같은 인스턴스 중복은 막는다.
    - 메모리 가드도 claim_ttl만큼만 유효하다. 예전에는 키 존재만 봐서
      30분 쿨다운(early/50)이 웜 인스턴스에서 종일 차단으로 굳었다.
    - deadline(절대 시각)이 가까우면 선점 자체를 하지 않는다 — 선점만
      걸린 채 함수가 종료돼 알람이 TTL 동안 누락되는 것보다, 다음
      크론/폴링이 다시 잡는 게 낫다 (누락 방지 우선).
    - 전 chat 발송 실패 시 선점을 해제해 다음 사이클에 재시도할 수 있게 한다.
    반환: {"status": sent|partial|skipped|error, ...}"""
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_ids = _tg_chat_ids()
    if not token or not chat_ids:
        return {"status": "error", "reason": "환경변수 누락"}
    if not _tg_budget_ok(deadline):
        return {"status": "skipped", "reason": "응답 예산 부족 — 선점 없이 다음 사이클 재시도"}
    # 확인→예약을 락 안에서 원자적으로 — KV 장애 시 동시 요청 둘이
    # 둘 다 메모리 가드를 통과해 중복 발송하는 경합 방지.
    # 만료 판정은 claim_ttl 기준 — KV 키가 만료되는 시점에 메모리도 풀린다.
    with _GUARD_LOCK:
        _prev = mem_guard.get(mem_key)
        if _prev and time.time() - _prev < claim_ttl:
            return {"status": "skipped", "reason": "이미 발송됨 (메모리)"}
        mem_guard[mem_key] = time.time()
        _guard_prune_locked(mem_guard)
    claim_val = secrets_lib.token_hex(8)
    # 선점 왕복이 발송 시도 창+해제 여유를 먹지 않게 자른다 — 안 그러면
    # 경계 구간(남은 2.0~2.2초)에서 선점만 성공하고 발송 미시도로 끝난다
    _kv_to = _tg_claim_timeout(deadline)
    claimed = kv_claim(claim_key, claim_ttl, claim_val, timeout=_kv_to) if KV_AVAILABLE else None
    if claimed is False:
        return {"status": "skipped", "reason": "이미 발송됨 (KV)"}
    if claimed is None:
        logger.warning("kv claim unavailable, memory guard only: %s", claim_key)
    # 발송 실패 시 선점 해제에 쓸 여유를 남긴다
    _send_deadline = deadline - 0.8 if deadline is not None else None
    results = _tg_send(token, chat_ids, msg, deadline=_send_deadline,
                       allow_after_hours=allow_after_hours)
    oks = [r["ok"] for r in results]
    if not any(oks):
        # 전부 실패: 선점 해제 후 재시도 가능하게 (after_hours는 재시도 무의미하나
        # 해제해도 마감 게이트가 다시 막으므로 안전)
        _guard_pop(mem_guard, mem_key)
        if claimed:
            _rel_to = 4.0
            if deadline is not None:
                _rel_to = max(0.3, min(4.0, deadline - time.time()))
            kv_release(claim_key, claim_val, timeout=_rel_to)
        return {"status": "error", "reason": "발송 실패", "results": results}
    return {"status": "sent" if all(oks) else "partial", "results": results}



def send_telegram_shock_alert(shock_alert, spx_price, deadline=None):
    if _is_market_holiday():
        return {"status": "skipped", "reason": "휴장일"}
    if not shock_alert or not shock_alert.get("active"):
        return {"status": "skipped", "reason": "알림 비활성"}
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_ids = _tg_chat_ids()
    if not token or not chat_ids:
        return {"status": "error", "reason": "환경변수 누락"}

    if not _tg_budget_ok(deadline):
        return {"status": "skipped", "reason": "응답 예산 부족 — 선점 없이 다음 사이클 재시도"}
    now_ts = time.time()
    s_type = shock_alert.get("type") or "GENERAL"
    level = shock_alert.get("level") or "WARNING"
    # 쿨다운 선점 키에 단계를 포함: WARNING 뒤 CRITICAL 격상은 묻히지 않는다 (감사 A4).
    # 반대로 CRITICAL 직후 WARNING은 억제한다.
    cd_key = f"alert:telegram:cd:{s_type}:{level}"
    mem_key = f"{s_type}:{level}"
    # 메모리 가드 읽기도 락 안에서 — 동시 요청의 예약 기록과 어긋난
    # 스냅샷으로 억제/쿨다운을 잘못 판단하지 않게 한다
    with _GUARD_LOCK:
        crit_mem = _LAST_TELEGRAM_SHOCK.get(f"{s_type}:CRITICAL", 0.0)
        mem_ts = _LAST_TELEGRAM_SHOCK.get(mem_key, 0.0)
    if level != "CRITICAL":
        if now_ts - crit_mem < TELEGRAM_COOLDOWN_SEC:
            return {"status": "skipped", "reason": f"CRITICAL 직후 WARNING 억제 ({s_type})"}
        if KV_AVAILABLE and kv_exists(f"alert:telegram:cd:{s_type}:CRITICAL",
                                      timeout=_tg_precheck_timeout(deadline)) is True:  # fail-open 의도
            return {"status": "skipped", "reason": f"CRITICAL 직후 WARNING 억제 ({s_type})"}
    if now_ts - mem_ts < TELEGRAM_COOLDOWN_SEC:
        return {"status": "skipped", "reason": f"쿨다운 침묵 중 ({s_type})"}

    # wall 래치: 임박(pre)과 붕괴(break)를 분리 — 임박 경보가 붕괴 경보를
    # 막지 않는다 (감사 A4). 같은 단계+wall은 1회만, 15pt 벗어나면 재무장.
    wall = _parse_wall_alert(shock_alert)
    _stage_field = shock_alert.get("wall_stage")
    is_pre = (_stage_field == "pre") if _stage_field else any(
        "임박" in (d or "") for d in shock_alert.get("details", []) or [])
    wall_key = None
    if wall:
        w_side, w_level = wall
        stage = "pre" if is_pre else "break"
        wall_key = f"alert:wall:latch:{stage}:{w_side}:{int(round(w_level))}"
        if KV_AVAILABLE and kv_exists(wall_key, timeout=_tg_precheck_timeout(deadline)) is True \
                and _wall_latch_suppress(wall, spx_price):  # fail-open 의도
            return {"status": "skipped", "reason": f"wall 래치 침묵 중 ({stage} {w_side} {w_level:.0f})"}
        if is_pre:
            break_key = f"alert:wall:latch:break:{w_side}:{int(round(w_level))}"
            if KV_AVAILABLE and kv_exists(break_key, timeout=_tg_precheck_timeout(deadline)) is True:  # fail-open 의도
                return {"status": "skipped", "reason": "이미 붕괴 경보 발송됨"}

    # 선점 전 조회(kv_exists 최대 3회)가 예산을 먹었으면 선점 없이
    # 다음 사이클로 — 진입 시점 확인만으로는 경계 구간을 못 막는다
    if not _tg_budget_ok(deadline):
        return {"status": "skipped", "reason": "응답 예산 부족 — 선점 없이 다음 사이클 재시도"}
    # 발송 전에 원자 선점 (감사 C2). KV 오류 시 메모리 가드로 진행.
    # 메모리 예약도 락 안에서 재확인+기록해 동시 요청 중복을 막는다.
    with _GUARD_LOCK:
        if now_ts - _LAST_TELEGRAM_SHOCK.get(mem_key, 0.0) < TELEGRAM_COOLDOWN_SEC:
            return {"status": "skipped", "reason": f"쿨다운 침묵 중 ({s_type})"}
        _LAST_TELEGRAM_SHOCK[mem_key] = now_ts
        _guard_prune_locked(_LAST_TELEGRAM_SHOCK)
    claim_val = secrets_lib.token_hex(8)
    _kv_to = _tg_claim_timeout(deadline)
    claimed = kv_claim(cd_key, TELEGRAM_COOLDOWN_SEC, claim_val, timeout=_kv_to) if KV_AVAILABLE else None
    if claimed is False:
        return {"status": "skipped", "reason": f"쿨다운 침묵 중 ({s_type})"}

    title = shock_alert.get("title", "⚡ [변동성 쇼크]").replace("[", "").replace("]", "")
    time_info = shock_alert.get("elapsed_text") or shock_alert.get("timestamp") or ""
    price_str = f"{spx_price:,.2f}" if spx_price else "N/A"
    rows = [("SPX", price_str)]
    if time_info:
        rows.append(("시각", time_info))
    for idx, d in enumerate(shock_alert.get("details", [])):
        rows.append(("감지" if idx == 0 else "", d))
    msg = _tg_msg(title, rows)
    results = _tg_send(token, chat_ids, msg,
                       deadline=(deadline - 0.8) if deadline is not None else None)
    oks = [r["ok"] for r in results]
    if not any(oks):
        # 전부 실패(16:00 차단 포함): 쿨다운 선점 해제, wall 래치도 걸지 않는다 (감사 A3)
        _guard_pop(_LAST_TELEGRAM_SHOCK, mem_key)
        if claimed:
            kv_release(cd_key, claim_val,
                       timeout=4.0 if deadline is None else max(0.3, min(4.0, deadline - time.time())))
        return {"status": "error", "reason": "발송 실패", "results": results}
    if wall_key and KV_AVAILABLE:
        kv_set(wall_key, str(now_ts), ex_seconds=WALL_LATCH_TTL_SEC)
    return {"status": "sent" if all(oks) else "partial", "results": results}




_LAST_REVERSAL_TG = {}  # {flip_key: ts} — 인스턴스 내 중복 발송 방지



def send_telegram_reversal_alert(flip, spx_price, deadline=None):
    """추세 전환 확정 텔레그램. 같은 전환은 하루 1회 (원자 선점, 감사 C2/A3)."""
    if _is_market_holiday():
        return {"status": "skipped", "reason": "휴장일"}
    if not flip or not flip.get("at"):
        return {"status": "skipped", "reason": "전환 정보 없음"}
    today = datetime.now(ET).strftime("%Y-%m-%d")
    gkey = f"{today}:{flip.get('at')}:{flip.get('to')}"
    frm = "상승" if flip.get("from") == "up" else "하락"
    to = "상승" if flip.get("to") == "up" else "하락"
    price_str = f"{spx_price:,.2f}" if spx_price else "N/A"
    # 실제 확정 신호를 그대로 표시 (감사 사소 5 — CVD 조합 확정 포함)
    sig_rows = flip.get("signals") or ["VWAP 반대 마감 (5분봉 2연속)", "구조 방어선 종가 돌파"]
    rows = [("방향", f"{frm} → {to}"), ("SPX", price_str)]
    for idx, s in enumerate(sig_rows):
        rows.append(("신호" if idx == 0 else "", s))
    msg = _tg_msg(f"🔄 추세 전환 확정 · {flip.get('at')} ET", rows)
    return _tg_claim_send(f"rev-tg:{gkey}", 36 * 3600, msg, _LAST_REVERSAL_TG, gkey, deadline=deadline)


_LAST_EARLY_TG = {}  # {direction: ts} — 인스턴스 내 중복 발송 방지 (30분 쿨다운)



def send_telegram_early_alert(sig, spx_price):
    """RSI 조기 경보 텔레그램 — RSI 전환 + 이동평균 동의. 확정 전환이 아님.
    같은 방향은 30분에 1회 (선점 TTL 30분, 감사 C2/A3)."""
    if _is_market_holiday():
        return {"status": "skipped", "reason": "휴장일"}
    if not sig or not sig.get("dir"):
        return {"status": "skipped", "reason": "조기 신호 없음"}
    direction = sig["dir"]
    today = datetime.now(ET).strftime("%Y-%m-%d")
    dir_txt = "반등" if direction == "up" else "하락"
    price_str = f"{spx_price:,.2f}" if spx_price else "N/A"
    now_str = datetime.now(ET).strftime("%H:%M")
    msg = _tg_msg(
        f"⚡ 조기 경보 · {dir_txt} 신호 · {now_str} ET",
        [("신호", sig.get("note") or "-"),
         ("RSI", f"{sig['rsi']:.1f} · MA {sig['ma']:.1f}"),
         ("SPX", price_str),
         ("상태", "미확정 — 시작만 알림")],
    )
    return _tg_claim_send(f"early-tg:{today}:{direction}", 1800, msg,
                          _LAST_EARLY_TG, f"{today}:{direction}")


_LAST_50_TG = {}  # {direction: ts} — 인스턴스 내 중복 발송 방지 (30분 쿨다운)



def send_telegram_50_alert(sig, spx_price):
    """RSI 50선 돌파/이탈 텔레그램 — 모멘텀 전환 확인.
    같은 방향은 30분에 1회 (선점 TTL 30분, 감사 C2/A3)."""
    if _is_market_holiday():
        return {"status": "skipped", "reason": "휴장일"}
    if not sig or not sig.get("dir"):
        return {"status": "skipped", "reason": "50선 신호 없음"}
    direction = sig["dir"]
    today = datetime.now(ET).strftime("%Y-%m-%d")
    dir_txt = "상승" if direction == "up" else "하락"
    price_str = f"{spx_price:,.2f}" if spx_price else "N/A"
    now_str = datetime.now(ET).strftime("%H:%M")
    msg = _tg_msg(
        f"🎯 모멘텀 전환 · {dir_txt} · {now_str} ET",
        [("신호", sig.get("note") or "-"),
         ("RSI", f"{sig['rsi']:.1f} · MA {sig['ma']:.1f}"),
         ("SPX", price_str),
         ("상태", "RSI 50선 돌파/이탈 — 모멘텀 전환 확인")],
    )
    return _tg_claim_send(f"fifty-tg:{today}:{direction}", 1800, msg,
                          _LAST_50_TG, f"{today}:{direction}")


_LAST_WARN_TG = {}  # {warn_key: ts} — 인스턴스 내 중복 발송 방지



def send_telegram_warn_alert(warn, spx_price, deadline=None):
    """추세 전환 경보(신호 2개 충족) 텔레그램. 같은 세그먼트 1회 (원자 선점)."""
    if _is_market_holiday():
        return {"status": "skipped", "reason": "휴장일"}
    if not warn or not warn.get("seg_from"):
        return {"status": "skipped", "reason": "경보 정보 없음"}
    today = datetime.now(ET).strftime("%Y-%m-%d")
    gkey = f"{today}:{warn.get('seg_from')}:{warn.get('seg_dir')}"
    cur_dir = "상승" if warn.get("seg_dir") == "up" else "하락"
    new_dir = "하락" if warn.get("seg_dir") == "up" else "상승"
    price_str = f"{spx_price:,.2f}" if spx_price else "N/A"
    msg = _tg_msg(
        f"⚠️ 추세 전환 경보 · {warn.get('at')} ET",
        [("방향", f"{cur_dir} → {new_dir}"),
         ("신호", f"{warn.get('sig_count')}/{warn.get('sig_total')} 충족"),
         ("SPX", price_str),
         ("상태", "미확정 — 다음 봉에서 확정 또는 소멸")],
    )
    return _tg_claim_send(f"rev-warn-tg:{gkey}", 36 * 3600, msg, _LAST_WARN_TG, gkey, deadline=deadline)


_LAST_REV_EARLY_TG = {}  # {early_key: ts} — 인스턴스 내 중복 발송 방지



def send_telegram_rev_early_alert(early, spx_price, deadline=None):
    """방향 조기 경보(미확정) 텔레그램. 5분봉 방어선·VWAP 돌파, 세그먼트당 1회."""
    if _is_market_holiday():
        return {"status": "skipped", "reason": "휴장일"}
    if not early or not early.get("seg_from"):
        return {"status": "skipped", "reason": "조기 경보 정보 없음"}
    today = datetime.now(ET).strftime("%Y-%m-%d")
    gkey = f"{today}:{early.get('seg_from')}:{early.get('seg_dir')}"
    cur_dir = "상승" if early.get("seg_dir") == "up" else "하락"
    new_dir = "하락" if early.get("seg_dir") == "up" else "상승"
    price_str = f"{spx_price:,.2f}" if spx_price else "N/A"
    msg = _tg_msg(
        f"⚡ 방향 조기 경보 · 미확정 · {early.get('at')} ET",
        [("방향", f"{cur_dir} → {new_dir} 조짐"),
         ("근거", "5분봉 방어선·VWAP 돌파"),
         ("SPX", price_str),
         ("상태", "미확정 — 가짜 전환 가능, 확정은 별도 알림")],
    )
    return _tg_claim_send(f"rev-early-tg:{gkey}", 36 * 3600, msg, _LAST_REV_EARLY_TG, gkey, deadline=deadline)


_LAST_INV_TG = {}  # {inv_key: ts} — 인스턴스 내 중복 발송 방지



def send_telegram_invalidation_alert(inv, spx_price, deadline=None):
    """추세 전환 무효(확정가 이탈) 텔레그램. 같은 전환 1회 (원자 선점)."""
    if _is_market_holiday():
        return {"status": "skipped", "reason": "휴장일"}
    if not inv or not inv.get("at"):
        return {"status": "skipped", "reason": "무효 정보 없음"}
    today = datetime.now(ET).strftime("%Y-%m-%d")
    gkey = f"{today}:{inv.get('at')}:{inv.get('to')}"
    to_dir = "상승" if inv.get("to") == "up" else "하락"
    price_str = f"{spx_price:,.2f}" if spx_price else "N/A"
    px_str = f"{inv['px']:,.1f}" if inv.get("px") else "-"
    thresh = inv.get("thresh")
    reason = (f"확정가 반대 방향 {thresh:.1f}pt 이상 이탈" if thresh
              else "확정가 반대 방향 이탈")
    msg = _tg_msg(
        f"❌ 추세 전환 무효 · {inv.get('at')} ET",
        [("방향", f"{to_dir} 전환 → 무효"),
         ("확정가", px_str),
         ("SPX", price_str),
         ("사유", reason)],
    )
    return _tg_claim_send(f"rev-inv-tg:{gkey}", 36 * 3600, msg, _LAST_INV_TG, gkey, deadline=deadline)



# ── 1분봉 MA 50/150/200 단계 (2026-12-20 James 요청) ──
# 봇 v26과 같은 기준: SPY 1분 완성봉 종가, SMA 50/150/200.
# 당일 04:00 ET부터의 봉으로 계산해 장 시작부터 200선이 존재한다.
# 돌파 판정은 버퍼(0.03% ≈ SPX 2pt)를 넘은 확정 위치 변화만 인정해
# 선 근처 흔들림으로 알람이 반복되지 않게 한다 (히스테리시스).
MA_LINES = (50, 150, 200)
MA_BUF = 0.0003
_MA_STATE_MEM = {}  # {date: {line: side}} — KV 없을 때 폴백


def compute_ma_stage(spy_1m_bars, now_et):
    """SPY 1분 완성봉으로 SMA 50/150/200과 현재 위치/단계를 계산.
    봉 연속성·신선도를 검사한다 (감사 사소 16/A6): 결측이 많으면 해당 선은
    N/A, 마지막 봉이 오래됐으면 stale 표시(알람 억제용)."""
    if not spy_1m_bars:
        return None
    day_start = int(ET.localize(datetime(now_et.year, now_et.month, now_et.day, 4, 0, 0)).timestamp())
    now_ts = now_et.timestamp()
    bars = [c for c in spy_1m_bars if day_start <= c["t"] and c["t"] + 60 <= now_ts]
    if len(bars) < MA_LINES[0]:
        return None
    bars.sort(key=lambda c: c["t"])
    closes = [c["c"] for c in bars]
    last = closes[-1]
    last_end = bars[-1]["t"] + 60
    stale = (now_ts - last_end) > 600  # 마지막 완성봉이 10분 넘게 오래됨
    sma, side = {}, {}
    for n in MA_LINES:
        if len(closes) >= n:
            window = bars[-n:]
            span_min = (window[-1]["t"] - window[0]["t"]) / 60.0 + 1
            if span_min > n * 1.25:
                continue  # 결측 과다 — SMA가 실제보다 긴 구간을 보므로 N/A
            v = sum(closes[-n:]) / n
            sma[n] = v
            side[n] = "above" if last > v * (1 + MA_BUF) else ("below" if last < v * (1 - MA_BUF) else "near")
    if not sma:
        return None
    alignment = None
    if len(sma) == 3:
        alignment = ("정배열" if sma[50] > sma[150] > sma[200]
                     else ("역배열" if sma[50] < sma[150] < sma[200] else "혼조"))
    return {
        "close": last, "sma": sma, "side": side,
        "stage_up": sum(1 for s in side.values() if s == "above"),
        # 선이 부족하면(장 초반 200봉 미달 등) 단계 상한이 lines_available이라
        # "2단계"의 의미가 시간대마다 달라진다 — 표시에서 분모를 같이 보여준다
        "stage_max": len(sma),
        "lines_available": len(sma),
        "alignment": alignment, "bars": len(bars), "stale": stale,
        "bar_time": datetime.fromtimestamp(bars[-1]["t"], ET).strftime("%H:%M"),
        "bar_end_min": int((bars[-1]["t"] + 60 - day_start) / 60) + 240,
    }


def check_ma_cross(spy_1m_bars, now_et):
    """MA 단계 + 돌파 이벤트 감지. 반환 (ma_stage, events[(line, dir)]).
    선별 마지막 확정 위치를 KV에 저장해 market-data/check-shock 간 중복
    알람을 막는다. 그날 처음 보는 선은 조용히 초기화만 한다.
    오래된 봉(stale)이거나 봉 종료가 30분 넘게 지난 소급 이벤트는
    상태만 갱신하고 알람 이벤트로 내지 않는다 (감사 A2/A6)."""
    ma = compute_ma_stage(spy_1m_bars, now_et)
    if not ma:
        return None, []
    today = now_et.strftime("%Y-%m-%d")
    kv_key = f"ma-state:{today}"
    state = {}
    kv_unknown = False  # KV 일시 오류로 저장 상태를 모르는 경우
    if KV_AVAILABLE:
        raw = kv_get(kv_key)
        if raw is KV_ERROR:
            # 저장 상태를 모르는데 현재 상태로 덮어쓰면 그 사이 돌파가 영원히
            # 사라진다. 이번 폴링은 KV에 쓰지 않고 메모리 상태로만 판정해,
            # 다음 폴링에서 옛 저장 상태와 비교해 돌파를 잡는다.
            kv_unknown = True
            logger.warning("ma-state kv error - keeping stored state, memory only this poll")
        elif raw:
            try:
                state = {int(k): v for k, v in json.loads(raw).items()}
            except Exception:
                # 손상된 값은 자가 복구(덮어쓰기)가 맞다 — 안 그러면 매 폴링 실패
                logger.exception("ma-state parse failed - reinitializing")
                state = {}
    if not state:
        with _GUARD_LOCK:
            state = dict(_MA_STATE_MEM.get(today) or {})
    now_min = now_et.hour * 60 + now_et.minute
    fresh = (not ma.get("stale")) and (now_min - ma["bar_end_min"] <= 30)
    events, changed = [], False
    for n in MA_LINES:
        s = ma["side"].get(n)
        if s is None:
            continue
        prev = state.get(n)
        if prev is None:
            state[n] = s
            changed = True
        elif s in ("above", "below") and prev != s:
            if fresh:
                events.append((n, "up" if s == "above" else "down"))
            state[n] = s
            changed = True
    if changed:
        with _GUARD_LOCK:
            _MA_STATE_MEM[today] = dict(state)
            # 날짜 키 누적 방지 — 오늘 것만 남긴다
            for _old_day in [d for d in _MA_STATE_MEM if d != today]:
                _MA_STATE_MEM.pop(_old_day, None)
        if KV_AVAILABLE and not kv_unknown:
            kv_set(kv_key, json.dumps(state), ex_seconds=36 * 3600)
    return ma, events


_MA_TG_MEM = {}


def send_telegram_ma_alert(events, ma, spx_price, now_et, ratio=None, deadline=None):
    """1분봉 MA 50/150/200 돌파/이탈 텔레그램.
    이벤트별 원자 선점 + 선별 10분 쿨다운 (감사 C2/사소 4)."""
    if _is_market_holiday() or not events or not ma:
        return {"status": "skipped", "reason": "이벤트 없음/휴장일"}
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_ids = _tg_chat_ids()
    if not token or not chat_ids:
        return {"status": "error", "reason": "환경변수 누락"}
    if not _tg_budget_ok(deadline):
        return {"status": "skipped", "reason": "응답 예산 부족 — 선점 없이 다음 사이클 재시도"}
    today = now_et.strftime("%Y-%m-%d")
    send_events, claims, cd_claims = [], [], []
    for n, d in sorted(events):
        # 이벤트마다 예산 재확인 — 앞 이벤트 선점이 예산을 먹었으면
        # 새 선점 없이 이미 선점한 이벤트만 발송하고 나머지는 다음 사이클
        if not _tg_budget_ok(deadline):
            break
        cd_key = f"ma-cd:{today}:{n}"
        ev_key = f"ma-tg:{today}:{n}:{d}:{ma['bar_time']}"
        with _GUARD_LOCK:
            if ev_key in _MA_TG_MEM:
                continue
            _MA_TG_MEM[ev_key] = time.time()  # 예약 — 동시 요청 중복 방지
            _guard_prune_locked(_MA_TG_MEM)
        ev_val, cd_val = secrets_lib.token_hex(8), secrets_lib.token_hex(8)
        # 선점이 2회(ev+cd)라 각 타임아웃은 예약분을 남기고 자르고,
        # 두 번째 선점 전에도 예산을 다시 본다
        claimed = kv_claim(ev_key, 36 * 3600, ev_val,
                           timeout=_tg_claim_timeout(deadline)) if KV_AVAILABLE else None
        if claimed is False:
            continue
        if not _tg_budget_ok(deadline):
            # ev 선점은 이미 됐고 발송 창은 예약돼 있다 — 해제하면 해제
            # 실패 시 이벤트가 36시간 묻히므로, 쿨다운 선점만 생략하고
            # 이 이벤트는 발송한다 (ev 키 자체가 같은 봉 중복을 막는다)
            send_events.append((n, d))
            claims.append((ev_key, ev_val))
            break
        cd = kv_claim(cd_key, 600, cd_val,
                      timeout=_tg_claim_timeout(deadline)) if KV_AVAILABLE else None
        if cd is False:
            _guard_pop(_MA_TG_MEM, ev_key)
            if claimed:
                kv_release(ev_key, ev_val, timeout=_tg_claim_timeout(deadline))
            continue
        send_events.append((n, d))
        claims.append((ev_key, ev_val))
        if cd:
            cd_claims.append((cd_key, cd_val))
    if not send_events:
        return {"status": "skipped", "reason": "중복/쿨다운"}
    dirs = {d for _, d in send_events}
    if dirs == {"up"}:
        title = f"📈 MA선 돌파 · {ma['bar_time']} ET"
    elif dirs == {"down"}:
        title = f"📉 MA선 이탈 · {ma['bar_time']} ET"
    else:
        title = f"⚡ MA선 돌파/이탈 · {ma['bar_time']} ET"
    # SPX 시세 결측이면 마지막 비율로 환산 표시 (SPY 원값을 SPX 선처럼
    # 보여주면 안 됨). 비율이 아예 없으면 SPY 기준임을 명시한다.
    _ratio = ratio or _LAST_RATIO.get("v")
    rows = []
    for n, d in send_events:
        lvl = ma["sma"].get(n)
        if lvl and _ratio:
            lvl_txt = f"{lvl * _ratio:,.0f}"
        elif lvl:
            lvl_txt = f"SPY {lvl:.2f}"
        else:
            lvl_txt = "-"
        rows.append((f"{n}선", f"{'상향 돌파' if d == 'up' else '하향 이탈'} (선 {lvl_txt})"))
    _stage_txt = (f"{ma['stage_up']}단계" if ma.get("lines_available", 3) >= 3
                  else f"{ma['stage_up']}/{ma.get('lines_available')}단계 (선 부족)")
    rows.append(("단계", _stage_txt + (f" · {ma['alignment']}" if ma.get("alignment") else "")))
    if spx_price:
        rows.append(("SPX", f"{spx_price:,.2f}"))
    elif ma.get("close") and _ratio:
        rows.append(("SPX", f"~{ma['close'] * _ratio:,.2f} (SPY 환산)"))
    else:
        rows.append(("SPX", "N/A"))
    msg = _tg_msg(title, rows)
    results = _tg_send(token, chat_ids, msg,
                       deadline=(deadline - 0.8) if deadline is not None else None)
    oks = [r["ok"] for r in results]
    if not any(oks):
        _rel_to = 4.0 if deadline is None else max(0.3, min(4.0, deadline - time.time()))
        for ev_key, ev_val in claims:  # 자기 선점만 CAS 해제
            _guard_pop(_MA_TG_MEM, ev_key)
            kv_release(ev_key, ev_val, timeout=_rel_to)
        for cd_key, cd_val in cd_claims:  # 전면 실패 시 쿨다운도 해제 (10분 침묵 방지)
            kv_release(cd_key, cd_val, timeout=_rel_to)
        return {"status": "error", "reason": "발송 실패", "results": results}
    for ev_key, _ev_val in claims:
        _guard_put(_MA_TG_MEM, ev_key)
    return {"status": "sent" if all(oks) else "partial", "results": results}




# ─────────────────────────────────────────────────────────────
# Schwab 토큰 인증 관리
# ─────────────────────────────────────────────────────────────
_TOKEN_REFRESH_FAIL_UNTIL = 0.0
_TOKEN_REFRESH_FAIL_COUNT = 0
# 토큰 갱신 single-flight: 회전되는 refresh 토큰을 동시 요청이 중복 사용하면
# 한쪽이 실패해 백오프에 걸린다. 갱신 전체를 락으로 직렬화한다.
_TOKEN_LOCK = threading.RLock()
KV_KEY_ACCESS_DEAD = "schwab:access_token_dead"


def _token_is_dead(tok):
    dead = _TOKEN.get("dead")
    if isinstance(dead, (list, tuple, set)):
        return tok in dead
    return bool(dead) and tok == dead


def _token_mark_dead(tok):
    """폐기 토큰을 bounded 리스트로 기억 (여러 번 폐기돼도 옛 토큰 부활 방지)."""
    if not tok:
        return
    dead = _TOKEN.get("dead")
    if not isinstance(dead, list):
        dead = [dead] if dead else []
    if tok not in dead:
        dead.append(tok)
    _TOKEN["dead"] = dead[-8:]


def _env_refresh_hash():
    env_tok = os.environ.get("SCHWAB_REFRESH_TOKEN") or ""
    return hashlib.sha256(env_tok.encode()).hexdigest()[:16] if env_tok else ""


def _token_fast_path(force_refresh, now):
    """락 없이 유효한 캐시 토큰 반환. dict 읽기는 원자적이라 경합 시
    최악의 경우 옛 값을 보고 락 경로에서 재확인하는 것으로 끝난다."""
    val = _TOKEN["value"]
    if not val:
        return None
    if not force_refresh and now < _TOKEN["exp"]:
        return val, "연결됨 (캐시)"
    # 동시 force_refresh 중복 방지: 방금(10초 내) 갱신한 토큰 재사용.
    # 401로 폐기된 경우(value=None)는 타지 않으므로 강제 갱신은 실행된다.
    if force_refresh and now - _TOKEN.get("refreshed_at", 0.0) < 10.0:
        return val, "연결됨 (캐시)"
    return None


def get_schwab_token(force_refresh=False):
    """유효한 캐시 토큰은 락 없이 반환하고, 갱신만 single-flight로 직렬화한다.
    갱신 리더가 네트워크(KV 조회·POST·KV 저장)로 오래 걸려도 대기 스레드는
    최대 8초만 막힌다 — 그 안에 못 받으면 기존 토큰(exp에 120초 여유 포함)이
    있으면 그걸 쓰고, 없으면 실패로 반환해 요청 전체가 늘어지지 않게 한다.
    회전 refresh 토큰 중복 사용 방지는 리더 직렬화로 그대로 유지된다."""
    hit = _token_fast_path(force_refresh, time.time())
    if hit:
        return hit
    # KV 공유 캐시 조회는 락 밖에서 (콜드 스타트/만료 시에만, 읽기 전용이라
    # 동시 조회가 겹쳐도 무해). 다른 인스턴스가 갱신해 둔 토큰이면 재사용.
    if not force_refresh and KV_AVAILABLE:
        now = time.time()
        _kv_exp_raw = kv_get(KV_KEY_ACCESS_EXP)
        kv_exp = num(_kv_exp_raw) if _kv_exp_raw is not KV_ERROR else None
        if kv_exp and now < kv_exp - 30 and kv_exp - 30 > _TOKEN["exp"]:
            kv_access = kv_get(KV_KEY_ACCESS)
            if kv_access is not KV_ERROR and kv_access and not _token_is_dead(kv_access):
                if _TOKEN_LOCK.acquire(timeout=1):
                    try:
                        # 락 획득 사이 401로 폐기됐으면 되살리지 않는다
                        if kv_exp - 30 > _TOKEN["exp"] and not _token_is_dead(kv_access):
                            _TOKEN["value"] = kv_access
                            _TOKEN["exp"] = kv_exp - 30
                        elif _token_is_dead(kv_access):
                            kv_access = None
                    finally:
                        _TOKEN_LOCK.release()
                # 락 획득 실패(다른 스레드 갱신 중)여도 반환 직전 dead를
                # 재확인한다 — 그 사이 401 폐기가 있었으면 되살리지 않는다.
                # 락을 잡은 사이 다른 스레드가 더 새 토큰으로 _TOKEN을
                # 올렸으면(kv_exp-30 <= _TOKEN["exp"]) 읽어 둔 구 kv_access가
                # 아니라 현행 _TOKEN["value"]를 반환한다.
                # value/exp 쌍은 락 안에서 한 번에 읽는다 — 락 밖에서
                # 따로 읽으면 경합 시 새 value에 옛 exp가 붙은 판정이 된다.
                _cur, _cur_exp = None, 0.0
                if _TOKEN_LOCK.acquire(timeout=1):
                    try:
                        _cur, _cur_exp = _TOKEN["value"], _TOKEN["exp"]
                    finally:
                        _TOKEN_LOCK.release()
                if _cur and _cur_exp >= kv_exp - 30 and not _token_is_dead(_cur):
                    return _cur, "연결됨 (공유 캐시)"
                if kv_access and not _token_is_dead(kv_access):
                    return kv_access, "연결됨 (공유 캐시)"
    if not _TOKEN_LOCK.acquire(timeout=8):
        val = _TOKEN["value"]
        if val and time.time() < _TOKEN["exp"]:
            return val, "연결됨 (캐시·갱신 대기 초과)"
        return None, "Schwab 토큰 갱신 대기 초과"
    pending_saves = []
    try:
        token, msg = _get_schwab_token_locked(force_refresh, pending_saves)
    finally:
        _TOKEN_LOCK.release()
    # 중요하지 않은 KV 저장(액세스 토큰 공유 캐시 등)은 락 밖에서 수행해
    # 대기 스레드를 붙잡지 않는다. 회전 refresh 토큰 저장은 락 안에서 끝난다.
    if pending_saves:
        oks = []
        _pair = {item[0]: item for item in pending_saves if item[0] != "__result__"}
        for item in pending_saves:
            if item[0] == "__result__":
                oks.append(item[1])
            elif item[0] in (KV_KEY_ACCESS, KV_KEY_ACCESS_EXP):
                continue  # 아래에서 쌍으로 원자 저장
            else:
                oks.append(kv_set(item[0], item[1], ex_seconds=item[2]))
        if KV_KEY_ACCESS in _pair and KV_KEY_ACCESS_EXP in _pair:
            # 락 밖 저장 역전 방지: 이미 더 새 토큰(exp가 큰)이 KV에 있으면
            # 죽은 옛 토큰으로 덮어쓰지 않는다 (Lua compare-and-set).
            _acc, _exp_item = _pair[KV_KEY_ACCESS], _pair[KV_KEY_ACCESS_EXP]
            # dead 마커(401 폐기 기록)와 대조한다 — KV가 삭제된 상태(cur=0)라
            # exp 비교만으로는 폐기된 옛 토큰의 늦은 저장이 통과해 부활한다.
            # 반환값 구분: -1=dead 마커 적중(폐기 토큰), 0=더 새 토큰 존재,
            # 1=저장 성공. 구분이 없으면 거절 후 kv_get 왕복으로 사유를
            # 다시 캐물어야 하고 그 조회가 KV_ERROR면 폐기 토큰이 새어 나간다.
            _lua = ("local dead = redis.call('GET', KEYS[3]) "
                    "if dead then local ok, dec = pcall(cjson.decode, dead) "
                    "if ok and type(dec) == 'table' then "
                    "for i, v in ipairs(dec) do if v == ARGV[1] then return -1 end end "
                    "elseif dead == ARGV[1] then return -1 end end "
                    "local cur = tonumber(redis.call('GET', KEYS[2]) or '0') "
                    "if cur <= tonumber(ARGV[2]) then "
                    "redis.call('SET', KEYS[1], ARGV[1], 'EX', ARGV[3]) "
                    "redis.call('SET', KEYS[2], ARGV[2], 'EX', ARGV[3]) return 1 end "
                    "return 0")
            _r = kv_cmd("EVAL", _lua, "3", KV_KEY_ACCESS, KV_KEY_ACCESS_EXP,
                        KV_KEY_ACCESS_DEAD,
                        _acc[1], _exp_item[1], str(int(_acc[2])))
            oks.append(_r is not KV_ERROR)
            if _r == -1:
                # Lua가 dead 마커 적중을 확정했다 — 폐기 토큰을 반환하지 않고
                # 로컬 dead 목록에도 기록해 공유 캐시 부활을 막는다.
                if token:
                    with _TOKEN_LOCK:
                        _token_mark_dead(token)
                        if _TOKEN["value"] == token:
                            _TOKEN["value"] = None
                            _TOKEN["exp"] = 0.0
                logger.warning("schwab token save rejected (dead marker) - not returning it")
                return None, "Schwab 토큰 폐기됨 (재갱신 필요)"
            if _r == 0:
                # 더 새 토큰(exp 큰)이 이미 KV에 있다. 거절된 구토큰을 그대로
                # 반환하면 호출부가 401을 맞으므로 KV 현행 토큰으로 교체한다.
                _kv_cur = kv_get(KV_KEY_ACCESS)
                _kv_exp_raw = kv_get(KV_KEY_ACCESS_EXP)
                _kv_exp = num(_kv_exp_raw) if _kv_exp_raw is not KV_ERROR else None
                if (_kv_cur is not KV_ERROR and _kv_cur
                        and not _token_is_dead(_kv_cur)
                        and _kv_exp and time.time() < _kv_exp - 30):
                    # KV 현행 토큰으로 교체해 반환한다. 우리 토큰과 같은
                    # 경우(다른 인스턴스가 같은 토큰을 더 큰 exp로 먼저
                    # 저장해 CAS만 거절)도 로컬을 비우지 않고 그대로 쓴다.
                    with _TOKEN_LOCK:
                        if not _token_is_dead(_kv_cur):
                            _TOKEN["value"] = _kv_cur
                            _TOKEN["exp"] = _kv_exp - 30
                    return _kv_cur, "연결됨 (공유 캐시)"
                # 교체할 현행 토큰을 못 구했으면 구토큰을 반환하지 않는다 —
                # 더 새 토큰이 존재한다는 건 이 토큰이 이미 밀려났다는 뜻이라
                # 호출부가 401을 맞고, 로컬에 남으면 다음 폴링도 같은 토큰을
                # 재사용한다. 비워서 다음 호출이 KV 현행 토큰을 다시 읽게 한다.
                with _TOKEN_LOCK:
                    if _TOKEN["value"] == token:
                        _TOKEN["value"] = None
                        _TOKEN["exp"] = 0.0
                logger.warning("schwab token save rejected by Lua CAS (newer token exists) - not returning stale token")
                return None, "Schwab 토큰 교체됨 (재조회 필요)"
        if not all(oks):
            msg += " (KV 저장 실패 — 재인증 필요할 수 있음)"
            logger.error("schwab token KV save failed oks=%s", oks)
    return token, msg


def _get_schwab_token_locked(force_refresh=False, pending_saves=None):
    """Schwab 액세스 토큰. 갱신 실패 시 백오프(감사 S3), 회전된 refresh 토큰
    저장 실패를 표면화하고, 환경변수 refresh 토큰이 바뀌면 KV 옛 값보다
    우선한다(해시 비교)."""
    global _TOKEN_REFRESH_FAIL_UNTIL, _TOKEN_REFRESH_FAIL_COUNT
    now = time.time()
    if not force_refresh and _TOKEN["value"] and now < _TOKEN["exp"]:
        return _TOKEN["value"], "연결됨 (캐시)"
    # 동시 force_refresh 중복 방지: 방금(10초 내) 갱신한 토큰이 살아 있으면
    # 회전 토큰을 또 쓰지 않고 재사용한다. 401로 폐기된 경우(value=None)는
    # 이 분기를 타지 않으므로 강제 갱신이 그대로 실행된다.
    if force_refresh and _TOKEN["value"] and now - _TOKEN.get("refreshed_at", 0.0) < 10.0:
        return _TOKEN["value"], "연결됨 (캐시)"

    app_key = os.environ.get("SCHWAB_APP_KEY")
    app_secret = os.environ.get("SCHWAB_SECRET")
    if not app_key:
        return None, "Schwab 환경변수 없음 (SCHWAB_APP_KEY)"

    if now < _TOKEN_REFRESH_FAIL_UNTIL and not force_refresh:
        return None, "Schwab 토큰 갱신 실패 (백오프 중)"

    env_refresh = os.environ.get("SCHWAB_REFRESH_TOKEN") or ""
    # 환경변수 토큰이 KV 기록 시점과 달라졌으면 환경변수가 더 새것으로 본다
    env_hash = _env_refresh_hash()
    # 락 보유 중 네트워크 I/O를 줄인다: refresh 토큰+env 해시를 MGET 1회로.
    # (회전 토큰 중복 사용 방지 때문에 갱신 자체의 직렬화는 유지 — 대기
    # 스레드는 8초 타임아웃 후 기존 토큰 폴백이 이미 있다.)
    kv_refresh = stored_hash = None
    if KV_AVAILABLE:
        _mget = kv_cmd("MGET", KV_KEY_REFRESH, "schwab:refresh_env_hash")
        if isinstance(_mget, (list, tuple)) and len(_mget) == 2:
            kv_refresh, stored_hash = _mget
        elif _mget is not KV_ERROR:
            kv_refresh = kv_get(KV_KEY_REFRESH)
            if kv_refresh is KV_ERROR:
                kv_refresh = None
            stored_hash = kv_get("schwab:refresh_env_hash") if env_refresh else None
    if env_refresh and stored_hash is not KV_ERROR and stored_hash and stored_hash != env_hash:
        refresh_token = env_refresh
    else:
        refresh_token = kv_refresh or env_refresh
    if not refresh_token:
        return None, "refresh_token 없음 - /api/callback 으로 인증 필요"

    try:
        res = _http().post(
            SCHWAB_TOKEN_URL,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={"grant_type": "refresh_token", "refresh_token": refresh_token},
            auth=(app_key, app_secret) if app_secret else None,
            timeout=6,
        )
        if res.status_code == 200:
            body = res.json()
            if not isinstance(body, dict) or not body.get("access_token"):
                logger.error("schwab token refresh: empty access_token in 200 response")
                raise ValueError("empty access_token")
            access_token = body.get("access_token")
            new_refresh = body.get("refresh_token")
            ttl = int(num(body.get("expires_in")) or 1800)
            _TOKEN["value"] = access_token
            _TOKEN["exp"] = now + max(60, ttl - 120)
            _TOKEN["refreshed_at"] = now
            _TOKEN_REFRESH_FAIL_COUNT = 0
            _TOKEN_REFRESH_FAIL_UNTIL = 0.0
            save_warn = ""
            if KV_AVAILABLE:
                # 회전된 refresh 토큰 저장은 락 안에서 먼저 끝낸다 — 다른
                # 갱신이 옛 토큰을 다시 쓰는 일을 막는 핵심 저장이다.
                ok3 = True
                if new_refresh:
                    ok3 = kv_set(KV_KEY_REFRESH, new_refresh, ex_seconds=REFRESH_TOKEN_TTL)
                saves = [(KV_KEY_ACCESS, access_token, ttl),
                         (KV_KEY_ACCESS_EXP, str(now + ttl), ttl)]
                if env_hash:
                    saves.append(("schwab:refresh_env_hash", env_hash, REFRESH_TOKEN_TTL))
                if pending_saves is not None:
                    pending_saves.append(("__result__", ok3))
                    pending_saves.extend(saves)
                else:
                    oks = [ok3] + [kv_set(k, v, ex_seconds=ex) for k, v, ex in saves]
                    if not all(oks):
                        save_warn = " (KV 저장 실패 — 재인증 필요할 수 있음)"
                        logger.error("schwab token KV save failed oks=%s", oks)
            return access_token, "연결됨 (새로 갱신)" + save_warn
        logger.error("schwab token refresh failed: HTTP %s", res.status_code)
    except Exception:
        logger.exception("schwab token refresh error")
    _TOKEN_REFRESH_FAIL_COUNT += 1
    backoff = min(300.0, 15.0 * (2 ** (_TOKEN_REFRESH_FAIL_COUNT - 1)))
    _TOKEN_REFRESH_FAIL_UNTIL = now + backoff
    return None, "Schwab 토큰 갱신 실패"


_SCHWAB_429_UNTIL = 0.0
_SCHWAB_429_COUNT = 0
_SCHWAB_429_LOCK = threading.Lock()


def schwab_get(token, path, params=None, timeout=4, _retried=False):
    """Schwab GET. 401이면 토큰을 폐기하고 1회 강제 갱신 후 재시도한다 (감사 S3)."""
    global _SCHWAB_429_UNTIL, _SCHWAB_429_COUNT
    if not token:
        return None
    now = time.time()
    with _SCHWAB_429_LOCK:
        if now < _SCHWAB_429_UNTIL:
            return None
    try:
        r = _http().get(
            f"{SCHWAB_BASE_URL}{path}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params=params,
            timeout=timeout,
        )
        if r.status_code == 200:
            with _SCHWAB_429_LOCK:
                _SCHWAB_429_COUNT = 0
            return r.json()
        if r.status_code == 401 and not _retried:
            logger.warning("schwab 401 on %s - invalidating token and refreshing once", path)
            with _TOKEN_LOCK:
                # 그 사이 다른 스레드가 이미 새 토큰으로 바꿨으면 지우지 않는다.
                # dead 기록은 로컬 교체 여부와 무관하게 항상 (KV에 옛 토큰이
                # 남았을 수 있음) — 리스트 수정은 락 안에서만 한다.
                if _TOKEN["value"] == token:
                    _TOKEN["value"] = None
                    _TOKEN["exp"] = 0.0
                _token_mark_dead(token)  # KV 공유 캐시에서 되살림 방지
            # KV 공유 캐시는 값이 폐기 토큰과 일치할 때만 원자적으로 지우고,
            # dead 마커를 남겨 늦은 저장이 폐기 토큰을 부활시키지 못하게 한다.
            if KV_AVAILABLE:
                kv_cmd("EVAL",
                       "local dead = redis.call('GET', KEYS[3]) local lst = {} "
                       "if dead then local ok, dec = pcall(cjson.decode, dead) "
                       "if ok and type(dec) == 'table' then lst = dec "
                       "elseif dead ~= ARGV[1] then lst = {dead} end end "
                       "local found = false "
                       "for i, v in ipairs(lst) do if v == ARGV[1] then found = true end end "
                       "if not found then table.insert(lst, ARGV[1]) end "
                       "while #lst > 8 do table.remove(lst, 1) end "
                       "redis.call('SET', KEYS[3], cjson.encode(lst), 'EX', 3600) "
                       "if redis.call('GET', KEYS[1]) == ARGV[1] then "
                       "redis.call('DEL', KEYS[1]) redis.call('DEL', KEYS[2]) "
                       "return 1 end return 0",
                       "3", KV_KEY_ACCESS, KV_KEY_ACCESS_EXP, KV_KEY_ACCESS_DEAD,
                       token)
            new_token, _msg = get_schwab_token(force_refresh=True)
            if new_token:
                return schwab_get(new_token, path, params, timeout, _retried=True)
            return None
        if r.status_code == 429:
            with _SCHWAB_429_LOCK:
                _SCHWAB_429_COUNT += 1
                backoff = min(60.0, 5.0 * (2 ** (_SCHWAB_429_COUNT - 1)))
                _SCHWAB_429_UNTIL = now + backoff
            logger.warning("schwab 429 on %s - backing off %.0fs", path, backoff)
        else:
            logger.warning("schwab GET %s -> HTTP %s", path, r.status_code)
    except Exception:
        logger.exception("schwab GET %s error", path)
    return None




# ─────────────────────────────────────────────────────────────
# 실시간 시세 (Schwab 일괄 조회 + 못 받은 항목만 Yahoo 폴백)
# ─────────────────────────────────────────────────────────────
# 키(왼쪽)는 프론트엔드가 쓰는 이름, 값(오른쪽)은 Schwab 심볼
SCHWAB_QUOTES = OrderedDict([
    ("spx", "$SPX"),
    ("vix1d", "$VIX1D"),
    ("vix", "$VIX"),
    ("spy", "SPY"),
    ("rsp", "RSP"),
    ("es", "/ES"),
    ("wti", "/CL"),
    ("brent", "/BZ"),
])
# MAGS·USO·미 국채 금리는 프론트(quotes.js)가 CNBC에서 직접 받으므로
# 백엔드에서 조회하지 않는다 (중복 조회 제거, source_summary 카운트에서도 제외됨)

# Schwab 에서 못 받았을 때만 사용하는 폴백
YAHOO_FUTURES = OrderedDict([
    ("es", "ES=F"),
    ("wti", "CL=F"),
    ("brent", "BZ=F"),
])

# 선물 월물별 Yahoo 심볼 접미사(거래소). 예: es 3월물 -> ESH27.CME
YAHOO_FUT_EXCHANGE = {"es": "CME", "wti": "NYM", "brent": "NYM"}

FUT_MONTH_CODES = "FGHJKMNQUVXZ"


def make_quote(price, prev, change, source, trade_time=None):
    price = num(price)
    if price is None:
        return None
    prev = num(prev)
    change = num(change)
    if change is None and prev is not None:
        change = price - prev
    if prev is None and change is not None:
        prev = price - change
    pct = (change / prev * 100.0) if (change is not None and prev) else None
    out = {
        "price": price,
        "prev_close": round(prev, 2) if prev is not None else None,
        "change": round(change, 2) if change is not None else None,
        "change_pct": round(pct, 2) if pct is not None else None,
        "source": source,
    }
    # 체결 시각(epoch 초) — 선물 quote가 야간에 마감 체결에 고정되는지
    # 판정용 (2026-12-30 James 지적: ES 카드가 마감 가격에 멈춤, 캔들은 실시간).
    # 프론트는 무시하고 백엔드 stale 판정에만 쓴다.
    tt = num(trade_time)
    if tt:
        out["trade_time"] = int(tt)
    return out


def _compute_breadth(spy_q, rsp_q):
    """시장 breadth 프록시 (2026-11-09) — RSP(동일가중) vs SPY(시가총액 가중) 당일 등락.
    rel = RSP% - SPY%: 양수면 고른 상승(넓은 breadth), 음수면 대형주 주도(좁은 breadth).
    봇의 signals.compute_breadth와 동일 정의. 라벨 경계 ±0.3pt는 표시용 구분일 뿐 판정 기준이 아님."""
    spy_pct = (spy_q or {}).get("change_pct")
    rsp_pct = (rsp_q or {}).get("change_pct")
    if rsp_pct is None or spy_pct is None:
        return {"available": False, "rsp_pct": rsp_pct, "spy_pct": spy_pct,
                "rel": None, "label": "확인 불가"}
    rel = round(rsp_pct - spy_pct, 2)
    if rel >= 0.3:
        label = "넓은 breadth"
    elif rel <= -0.3:
        label = "좁은 breadth"
    else:
        label = "breadth 중립"
    return {"available": True, "rsp_pct": rsp_pct, "spy_pct": spy_pct,
            "rel": rel, "label": label}


def _compute_levels(spx_p, es_p, spy_1h_candles, es_10m_candles, ratio, now_et, spx_prev_close=None):
    """지지/저항 레벨 (2026-11-10, 기록/표시용 — 진입 차단 아님).
    야간 ES 고/저 (전일 18:00~당일 09:30, ES→SPX 환산) + 전일 RTH 고/저/종가
    (SPY 1h 5일치에서 전일 세션 추출, SPX 환산). 봇 signals.compute_levels와 동일 정의.
    spy_1h_candles / es_10m_candles는 캔들 리스트. 하나라도 없으면 해당 항목만 None.
    전종(prev_close)은 Schwab $SPX 호가의 전일 종가(spx_prev_close)를 우선 사용
    (2026-11-24: SPY 종가 × 비율은 비율 근사 오차로 ~3pt 빗나감 — 11/24에 7,240.2 vs 실제 7,237.17).
    spx_prev_close가 없으면 기존 SPY × 비율로 폴백. 전고/전저는 SPY 유래 유지."""
    # overnight_date/prev_date: 각 레벨의 기준일 (표시 라벨용). 마감 후
    # ~18:00 구간에는 prev_*가 방금 닫힌 오늘 세션, overnight_*는 지난 밤
    # 세션이라 기준일이 하루 차이 난다 — 의도된 세션 전환이지만 라벨에
    # 날짜가 없으면 같은 날 레벨로 오해하기 쉬워 기준일을 함께 내린다.
    out = {"available": False, "overnight_high": None, "overnight_low": None,
           "prev_high": None, "prev_low": None, "prev_close": None,
           "overnight_date": None, "prev_date": None}
    # SPY 1h 날짜별 세션 (전일 고/저 + 베이시스 앵커 폴백 공용)
    _spy_by_date = {}
    try:
        if spy_1h_candles:
            for c in spy_1h_candles:
                _dt0 = datetime.fromtimestamp(c["t"], ET)
                if 570 <= _dt0.hour * 60 + _dt0.minute < _market_close_min(_dt0.date()):
                    _spy_by_date.setdefault(_dt0.date(), []).append(c)
    except Exception:
        _spy_by_date = {}
    # 야간 ES 고/저 → SPX 환산 (ES/SPX 베이시스 보정: 현재 SPX/ES 가격 비율)
    try:
        if es_10m_candles:
            # 세션 선택: 18:00 이후는 오늘 밤 진행 중 세션, 그 외는 지난 밤.
            # get_overnight_session 고정(전일 18:00~당일 09:30)을 저녁에 쓰면
            # 어젯밤 고/저가 오늘 밤 레벨로 표시된다.
            _mins_now = now_et.hour * 60 + now_et.minute
            if _mins_now >= 1080:
                _s_day = now_et.date()
                _s_start = int(ET.localize(datetime(_s_day.year, _s_day.month, _s_day.day, 18, 0, 0)).timestamp())
                _e_day = _s_day + timedelta(days=1)
                _s_end = int(ET.localize(datetime(_e_day.year, _e_day.month, _e_day.day, 9, 30, 0)).timestamp())
                on_sess = [c for c in es_10m_candles if _s_start <= c["t"] < _s_end]
            else:
                on_sess, _, _ = get_overnight_session(es_10m_candles, now_et)
            if on_sess:
                out["overnight_date"] = datetime.fromtimestamp(
                    on_sess[0]["t"], ET).date().isoformat()
                es_hi = max(c["h"] for c in on_sess)
                es_lo = min(c["l"] for c in on_sess)
                # 베이시스 고정 (감사 N5): 장전에는 SPX 호가가 전일 종가에 멈춰
                # 있는데 ES만 움직여 spx_p/es_p 비율이 야간 고/저를 왜곡한다.
                # 전일 종가와 야간 세션 시작 직전 ES 가격의 차이(베이시스)를
                # 상수로 더하는 방식이 맞다. 기준을 못 구하면 비율 폴백.
                f = None
                _spc0 = num(spx_prev_close)
                # 베이시스 기준 ES 가격은 전일 15:50~16:00 봉 종가가 정확하다.
                # 야간 개장가(18:00)를 쓰면 16~18시 갭만큼 레벨이 왜곡된다.
                _es_ref = None
                _on_day = datetime.fromtimestamp(on_sess[0]["t"], ET).date()
                # 야간 세션 시작 직전 마지막 거래일의 마감-10분 봉 종가.
                # 조기폐장 다음 날은 12:50 봉, 월요일 밤 세션은 금요일
                # 15:50 봉이 기준이다 (15:50 하드코딩이면 둘 다 어긋남).
                _ref_day = _on_day
                while _ref_day.weekday() >= 5 or _is_market_holiday(_ref_day):
                    _ref_day -= timedelta(days=1)
                _ref_min = _market_close_min(_ref_day) - 10
                for _c in es_10m_candles:
                    _dt = datetime.fromtimestamp(_c["t"], ET)
                    if _dt.date() == _ref_day and _dt.hour * 60 + _dt.minute == _ref_min:
                        _es_ref = _c.get("c")
                if not _es_ref:
                    _es_ref = on_sess[0].get("o") if on_sess else None
                # 베이시스 앵커 날짜 정렬: spx_prev_close(Schwab closePrice)는
                # 당일 마감 전에는 직전 거래일 종가지만, 마감 후에는 당일
                # 종가로 롤링될 수 있다. 앵커 날짜(_ref_day)와 의미가 맞는
                # 구간(마감 전 + _ref_day가 직전 거래일)에서만 쓰고, 그 외
                # (마감 후·저녁)에는 SPY 1h의 _ref_day 종가×비율을 쓴다 —
                # 하루 어긋난 앵커는 당일 등락만큼 레벨 전체를 밀어낸다.
                _prev_td = now_et.date() - timedelta(days=1)
                while _prev_td.weekday() >= 5 or _is_market_holiday(_prev_td):
                    _prev_td -= timedelta(days=1)
                _anchor = None
                if (_spc0 and _ref_day == _prev_td
                        and _mins_now < _market_close_min(now_et.date())):
                    _anchor = _spc0
                elif ratio and _spy_by_date.get(_ref_day):
                    _anchor = _spy_by_date[_ref_day][-1]["c"] * ratio
                elif _spc0 and _ref_day == _prev_td:
                    _anchor = _spc0
                if _anchor and _es_ref:
                    basis = _anchor - _es_ref
                    out["overnight_high"] = round(es_hi + basis, 1)
                    out["overnight_low"] = round(es_lo + basis, 1)
                else:
                    f = (spx_p / es_p) if (spx_p and es_p and es_p > 0) else 1.0
                if f is not None:
                    out["overnight_high"] = round(es_hi * f, 1)
                    out["overnight_low"] = round(es_lo * f, 1)
    except Exception:
        logger.debug("suppressed exception at line 1370", exc_info=True)
    # 전일 RTH 고/저/종가 (SPY 1h, RTH 정렬 슬롯 09:30~16:00)
    # 기준일 정렬: 마감 후·저녁에는 야간 세션이 오늘 밤으로 넘어가고
    # spx_prev_close도 당일 종가로 롤링되므로, prev 고/저도 방금 닫힌
    # 오늘 세션을 가리켜야 한다 (d < today 고정이면 16:00~자정 사이
    # overnight/prev_close는 오늘, prev 고/저만 어제로 하루 어긋난다).
    # 장중·장전에는 직전 거래일이 기준이라 진행 중 오늘 봉은 제외된다.
    _lv_anchor_day = None
    _lv_anchor_close = None   # 기준일 SPY 종가×비율
    _lv_prior_close = None    # 그 직전 세션 SPY 종가×비율
    try:
        if spy_1h_candles and ratio:
            by_date = _spy_by_date
            today = now_et.date()
            _mins_lv = now_et.hour * 60 + now_et.minute
            if (today.weekday() < 5 and not _is_market_holiday(today)
                    and _mins_lv >= _market_close_min(today)):
                _anchor_day = today
            else:
                _anchor_day = today - timedelta(days=1)
                while _anchor_day.weekday() >= 5 or _is_market_holiday(_anchor_day):
                    _anchor_day -= timedelta(days=1)
            priors = sorted(d for d in by_date if d <= _anchor_day)
            if priors:
                pb = by_date[priors[-1]]
                _lv_anchor_day = priors[-1]
                _lv_anchor_close = pb[-1]["c"] * ratio
                if len(priors) >= 2:
                    _lv_prior_close = by_date[priors[-2]][-1]["c"] * ratio
                out["prev_date"] = priors[-1].isoformat()
                out["prev_high"] = round(max(c["h"] for c in pb) * ratio, 1)
                out["prev_low"] = round(min(c["l"] for c in pb) * ratio, 1)
                out["prev_close"] = round(_lv_anchor_close, 1)
    except Exception:
        logger.debug("suppressed exception at line 1388", exc_info=True)
    # 전종은 Schwab $SPX 호가의 전일 종가를 우선 사용 (SPY × 비율은 근사 오차로 폴백만).
    # 단 마감 후 기준일이 오늘로 넘어간 구간에서는 Schwab closePrice가
    # 당일 종가로 롤링됐는지 알 수 없다. 아직 전일 값이면 prev_high/low
    # (오늘)와 prev_close(어제)가 하루 어긋난다. 기준일·직전일 SPY 종가
    # 근사 중 어느 쪽에 가까운지로 롤링 여부를 판정해, 기준일에 맞을
    # 때만 덮어쓴다 (판정 불가면 SPY 근사를 유지해 기준일을 맞춘다).
    _spc = num(spx_prev_close)
    if _spc:
        _mins_lv2 = now_et.hour * 60 + now_et.minute
        _after_close_lv = (now_et.weekday() < 5 and not _is_market_holiday(now_et)
                           and _mins_lv2 >= _market_close_min(now_et))
        if not _after_close_lv or _lv_anchor_day != now_et.date():
            out["prev_close"] = round(_spc, 1)
        elif _lv_anchor_close is not None and _lv_prior_close is not None:
            if abs(_spc - _lv_anchor_close) <= abs(_spc - _lv_prior_close):
                out["prev_close"] = round(_spc, 1)
    out["available"] = any(out[k] is not None for k in
                           ("overnight_high", "overnight_low",
                            "prev_high", "prev_low", "prev_close"))
    return out


def _find_quote(data, sym):
    """응답 키가 요청 심볼과 다를 수 있는 선물 대응 (/ES -> /ESZ26).
    (info, 실제 응답 키) 반환 — 소스 라벨에 실제 월물을 표시하기 위함.
    루트(/ES)만 보이면 근월물 캐리 베이시스(예: 12월 말 3월물 약 +53pt)가
    시세 멈춤으로 오해된다 (2026-12-30 James 지적)."""
    info = data.get(sym)
    if isinstance(info, dict) and isinstance(info.get("quote"), dict):
        return info, sym
    for k, v in data.items():
        if k == "errors" or not isinstance(v, dict):
            continue
        if (v.get("reference") or {}).get("product") == sym and isinstance(v.get("quote"), dict):
            return v, k
    return None, sym


def _futures_candidates(root, now):
    """'/ES' 같은 루트 심볼이 거부될 때 시도할 개별 월물 심볼 목록 (예: /ESZ26)"""
    out = []
    quarterly = (root == "/ES")
    for i in range(0, 10):
        idx = now.month - 1 + i
        mm = idx % 12 + 1
        yy = now.year + idx // 12
        if quarterly and mm % 3 != 0:
            continue
        out.append(f"{root}{FUT_MONTH_CODES[mm - 1]}{str(yy)[-2:]}")
        if len(out) >= 3:
            break
    return out


def _quote_to_item(sym, label_sym, info):
    q = info.get("quote") if info else None
    if not isinstance(q, dict):
        return None
    p = q.get("lastPrice") or q.get("mark")
    if not p:  # None 또는 0 이면 건너뜀 (0.00 표시 방지)
        return None
    prev, chg = q.get("closePrice"), q.get("netChange")
    # Schwab tradeTime/quoteTime은 epoch ms. lastPrice의 체결 시각이
    # tradeTime이라 stale 판정은 그쪽 우선, 없으면 quoteTime으로 본다.
    _tt_ms = num(q.get("tradeTime")) or num(q.get("quoteTime"))
    _tt = _tt_ms / 1000.0 if _tt_ms else None
    return make_quote(p, prev, chg, f"{SRC_SCHWAB} ({label_sym})", trade_time=_tt)


def fetch_schwab_quotes(token, symbols):
    if not token:
        return {}
    out = {}
    # ES는 루트(/ES)가 아니라 근월물 명시 심볼(/ESH27 등)로 조회한다.
    # 캔들(pricehistory)은 명시 월물이라 야간에도 실시간인데 루트 quote의
    # lastPrice는 정규장 마감 체결에 고정돼 카드만 멈추는 사례가 있었다
    # (2026-12-30 22:19~22:40 ET, James 지적). 같은 월물을 명시 조회해
    # 캔들과 같은 계약의 체결가를 받는다.
    req_map = {sym: (es_front_month_local() if sym == "/ES" else sym)
               for sym in symbols}
    data = schwab_get(token, "/quotes",
                      {"symbols": ",".join(req_map.values()), "fields": "quote,reference"})
    if not isinstance(data, dict):
        return out

    bad = (data.get("errors") or {}).get("invalidSymbols")
    if bad:
        print(f"[schwab] invalid symbols: {bad}")

    for sym in symbols:
        rsym = req_map[sym]
        _info, _actual = _find_quote(data, rsym)
        if _info is None and rsym != sym:
            # 명시 월물이 거부/누락이면 루트로 한 번 더 찾는다 (응답에 섞여 온 경우)
            _info, _actual = _find_quote(data, sym)
        # 선물은 실제 월물 심볼을 라벨로 (루트 표기면 베이시스 오해). 그 외는 요청 심볼 유지.
        _label = _actual if sym.startswith("/") else sym
        if sym == "/ES" and _label == "/ES":
            # Schwab이 루트 키로 응답하면 로컬 근월물 계산으로 월물 표기
            _label = es_front_month_local()
        item = _quote_to_item(sym, _label, _info)
        if item:
            out[sym] = item

    # 선물 루트 심볼(/ES 등)이 거부되었으면 개별 월물로 재시도
    missing_futs = [s for s in symbols if s.startswith("/") and s not in out]
    if missing_futs:
        now = datetime.now(ET)
        cand_map = {root: _futures_candidates(root, now) for root in missing_futs}
        all_cands = [c for lst in cand_map.values() for c in lst]
        data2 = schwab_get(token, "/quotes", {"symbols": ",".join(all_cands), "fields": "quote,reference"})
        if isinstance(data2, dict):
            for root, cands in cand_map.items():
                for c in cands:
                    info = data2.get(c)
                    if not isinstance(info, dict):
                        continue
                    if (info.get("reference") or {}).get("futureIsActive") is False:
                        continue
                    item = _quote_to_item(root, c, info)
                    if item:
                        out[root] = item
                        break
    return out


def _yahoo_prev_close(meta):
    """Yahoo 메타의 직전 세션 종가/정산가.

    chartPreviousClose는 쓰지 않는다 — 차트 구간(range=1d) 시작 직전
    종가라 야간·새벽 조회에서는 그저께 세션 정산가가 돼 등락이
    이틀치로 부풀려진다 (2026-12-31 04:35 ET ES 7,358에 -97 표시,
    기준가 약 7,455 — James 지적. _yahoo_leader 주석의 같은 함정).
    previousClose만 직전 세션 기준가다. 없으면 None(등락 N/A)."""
    return num((meta or {}).get("previousClose"))


def _futures_session_start(now_et):
    """현재 CME 선물 세션 시작 epoch (18:00 ET, 일~목 저녁 개장).

    금·토 18:00에는 새 세션이 열리지 않으므로 그 구간에서는 직전
    금요일 세션(목요일 18:00 시작)이 현재 세션이다."""
    for back in range(0, 5):
        d = now_et.date() - timedelta(days=back)
        if d.weekday() in (4, 5):  # 금·토 저녁은 개장 없음
            continue
        start = ET.localize(datetime(d.year, d.month, d.day, 18, 0, 0))
        if start <= now_et:
            return int(start.timestamp())
    return None


def _es_prev_settlement_ref(candles, now_et):
    """ES 등락 기준가: 현재 세션 시작(18:00 ET) 직전 세션의 정산 구간 종가.

    CME 정산은 16:00 ET(15:00 CT) 기준이라 직전 거래일 15:50 시작
    10m 봉 종가가 정산가에 가장 가깝다. 그 봉이 없으면 세션 시작
    직전 마지막 봉 종가로 폴백한다. 직전 세션 봉이 아예 없으면
    None — 기준가를 지어내지 않는다 (등락 N/A)."""
    if not candles:
        return None
    start_ts = _futures_session_start(now_et)
    if not start_ts:
        return None
    prior = [c for c in candles
             if num(c.get("t")) and c["t"] < start_ts and num(c.get("c"))]
    if not prior:
        return None
    last = prior[-1]
    # 직전 세션 봉인지 확인: 세션 시작보다 너무 오래된 봉(연휴 이상
    # 공백이 아닌데 4일 초과)은 직전 세션으로 볼 수 없다.
    if start_ts - last["t"] > 4 * 86400:
        return None
    last_day = datetime.fromtimestamp(last["t"], ET).date()
    # 정산 구간 봉은 마감 10분 전 시작 봉 (평소 15:50, 조기폐장일 12:50).
    # 15:50 하드코딩이면 조기폐장일에 그 봉이 없어 마지막 봉으로 떨어진다.
    _settle_min = _market_close_min(last_day) - 10
    for c in prior:
        dt = datetime.fromtimestamp(c["t"], ET)
        if dt.date() == last_day and dt.hour * 60 + dt.minute == _settle_min:
            return num(c.get("c"))
    return num(last.get("c"))


def _yahoo_settle_min(ysym):
    """선물 정산 시각(분, ET). ES 등 주가지수 16:00, 원유(CL/BZ) 14:30."""
    root = (ysym or "").split("=")[0].split(".")[0].upper()
    # 월물 심볼(ESH27/CLG27/BZH27)은 뒤 3자(월코드+연도)를 뗀다
    if len(root) > 2 and root[-3:-2].isalpha() and root[-2:].isdigit():
        root = root[:-3]
    return 870 if root in ("CL", "BZ") else 960


def _yahoo_prev_from_bars(result, ysym, now_et=None):
    """previousClose가 없을 때 차트 봉에서 직전 세션 정산 구간 종가.

    Yahoo 선물 메타는 previousClose가 자주 비어 온다. chartPreviousClose는
    이틀 전 값이 될 수 있어 못 쓰고(v42), 대신 range=5d 봉에서 현재
    세션 시작(18:00 ET) 직전 세션의 정산 시각 직전 봉 종가를 쓴다.
    직전 세션 봉이 없으면 None — 기준가를 지어내지 않는다."""
    try:
        if not result:
            return None
        if now_et is None:
            now_et = datetime.now(ET)
        start_ts = _futures_session_start(now_et)
        if not start_ts:
            return None
        stamps = result.get("timestamp") or []
        quote = ((result.get("indicators") or {}).get("quote") or [{}])[0] or {}
        closes = quote.get("close") or []
        prior = [(t, num(c)) for t, c in zip(stamps, closes)
                 if num(t) and t < start_ts and num(c)]
        if not prior:
            return None
        last_t, last_c = prior[-1]
        if start_ts - last_t > 4 * 86400:
            return None
        last_day = datetime.fromtimestamp(last_t, ET).date()
        settle_min = _yahoo_settle_min(ysym)
        if settle_min == 960:  # 주가지수 조기폐장일 정산 구간 반영
            settle_min = _market_close_min(last_day)
        best = None
        for t, c in prior:
            dt = datetime.fromtimestamp(t, ET)
            if dt.date() == last_day and dt.hour * 60 + dt.minute < settle_min:
                best = c  # 정산 시각 직전 마지막 봉
        return best if best is not None else last_c
    except Exception:
        return None


def _yahoo_future_chart(ysym):
    """Yahoo 선물 차트 (meta, result). previousClose 누락 폴백용으로
    range=5d·15m 봉까지 받는다 (현재가는 메타 regularMarketPrice)."""
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{ysym}"
           "?interval=15m&range=5d")
    res = _http().get(url, headers=HEADERS, timeout=3.5)
    if res.status_code != 200:
        return None, None
    result = ((res.json().get("chart", {}).get("result") or [{}])[0]) or {}
    return result.get("meta") or {}, result


def _yahoo_future_prev(meta, result, ysym):
    prev = _yahoo_prev_close(meta)
    if prev is None:
        prev = _yahoo_prev_from_bars(result, ysym)
    return prev


def fetch_yahoo_realtime_future(ysym):
    try:
        meta, result = _yahoo_future_chart(ysym)
        if meta is not None:
            prev = _yahoo_future_prev(meta, result, ysym)
            return make_quote(meta.get("regularMarketPrice"), prev, None, f"Yahoo ({ysym})")
    except Exception:
        logger.debug("suppressed exception at line 1491", exc_info=True)
    return None


def _yahoo_prev_ref(ysym):
    """선물 기준가(정산가) 조회.
    Schwab 선물 quote의 closePrice가 부정확해(2026-10-21 야간 ES: 실제 -30인데 +16 표시)
    Yahoo 메타의 전일 정산가를 기준가로 쓴다. CNBC도 같은 기준이라 등락 부호가 일치한다."""

    def load():
        try:
            meta, result = _yahoo_future_chart(ysym)
            if meta is not None:
                return _yahoo_future_prev(meta, result, ysym)
        except Exception:
            logger.debug("suppressed exception at line 1508", exc_info=True)
        return None

    return cached(f"yahoo-prev:{ysym}", 300, load)


def _yahoo_contract_ref(ysym):
    """Yahoo 월물 심볼(예: ESH27.CME)의 (현재가, 전일 정산가).
    Schwab 가격과 같은 월물인지 가격 근접도로 판정할 때 쓴다."""

    def load():
        try:
            meta, result = _yahoo_future_chart(ysym)
            if meta is not None:
                price = num(meta.get("regularMarketPrice"))
                prev = _yahoo_future_prev(meta, result, ysym)
                if price is not None and prev is not None:
                    return (price, prev)
        except Exception:
            logger.debug("suppressed exception at line 1529", exc_info=True)
        return None

    return cached(f"yahoo-contract:{ysym}", 300, load)


def _yahoo_fut_candidates(key, now):
    """대시보드 선물 키의 Yahoo 월물 심볼 후보. 예: es -> ['ESZ26.CME', 'ESH27.CME', ...]"""
    root = SCHWAB_QUOTES.get(key)
    exch = YAHOO_FUT_EXCHANGE.get(key)
    if not root or not exch:
        return []
    return [f"{c[1:]}.{exch}" for c in _futures_candidates(root, now)]


def get_all_quotes(token):
    def load():
        result = {}
        schwab_data = fetch_schwab_quotes(token, list(SCHWAB_QUOTES.values())) or {}
        for key, ssym in SCHWAB_QUOTES.items():
            result[key] = schwab_data.get(ssym)

        # Yahoo 보충 단계 총량 캡: 후보별 timeout=5를 순차로 기다리면 풀
        # 포화 시 대기열까지 겹쳐 요청 예산(8.5초)을 넘긴다. 단계 전체를
        # 4초로 묶고 각 대기는 잔여 시간으로 캡한다 (정상 시 결과 동일).
        _y_deadline = time.time() + 4.0

        def _y_wait(f):
            remain = _y_deadline - time.time()
            if not f or remain <= 0:
                return None
            try:
                return f.result(timeout=remain)
            except Exception:
                return None

        # Schwab 에서 못 받은 선물만 Yahoo 로 채움
        missing = {k: y for k, y in YAHOO_FUTURES.items() if result.get(k) is None}
        if missing:
            futs = {k: _ext_submit(fetch_yahoo_realtime_future, y) for k, y in missing.items()}
            for k, f in futs.items():
                result[k] = _y_wait(f)

        # 선물 quote stale 교정 (2026-12-30 James 지적): 야간에 Schwab
        # quote lastPrice가 정규장 마감 체결에 고정돼 ES 카드만 멈추고
        # 캔들(명시 월물 pricehistory)은 실시간으로 움직였다. 체결 시각이
        # 10분 이상 낡았거나, 정규장 외라 체결 시각을 못 믿으면 실제
        # 움직이는 값으로 교체한다. 가짜값은 만들지 않고 출처를 라벨에
        # 명시한다. 주말·휴장처럼 캔들도 낡으면 교체하지 않는다.
        _now_ts = time.time()
        _now_et = datetime.now(ET)
        _rth = _is_rth(_now_et)

        def _quote_stale(item):
            tt = (item or {}).get("trade_time")
            return bool(tt) and (_now_ts - tt) > 600

        def _quote_untrusted(item):
            # 체결 시각이 없거나 낡은 quote만 캔들 대조 대상이다.
            # 신선한 야간 호가를 30초 캐시 캔들 종가로 덮으면 최신
            # 체결을 옛 가격으로 되돌리는 역전이 된다 (v44 교차 검증).
            tt = (item or {}).get("trade_time")
            return not tt or (_now_ts - tt) > 600

        _es_item = result.get("es")
        _es_ref_candles = None
        _es_ref_symbol = None
        if _es_item and src_kind(_es_item.get("source") or "") == "schwab" \
                and (_quote_untrusted(_es_item) or not _rth):
            # 캔들은 stale 가격 교체뿐 아니라 등락 기준가(직전 세션
            # 정산 구간 종가) 산출에도 쓴다. 정규장 중 신선한 quote면
            # 추가 조회를 하지 않는다 (크론 알람 경로 지연 방지).
            # 정규장 기준가는 아래에서 캐시된 캔들 peek로 보완한다.
            try:
                _es_c0 = get_es_candles(token, "10m") or {}
                _es_ref_candles = _es_c0.get("candles")
                _es_ref_symbol = _es_c0.get("es_symbol")
            except Exception:
                _es_ref_candles = None
        if _es_item and src_kind(_es_item.get("source") or "") == "schwab" \
                and _quote_untrusted(_es_item):
            # 교체는 체결 시각이 없거나 낡았을 때만. 정규장 외라는
            # 이유만으로 신선한 호가를 캔들 종가(30초 캐시)로 덮지
            # 않는다. 캔들도 quote 체결보다 확실히 최신이어야 한다.
            _es_c = ({"candles": _es_ref_candles, "es_symbol": _es_ref_symbol}
                     if _es_ref_candles else None)
            _candles = _es_ref_candles or []
            if _candles:
                _last = _candles[-1]
                _c_close, _c_t = num(_last.get("c")), num(_last.get("t"))
                _tt = num(_es_item.get("trade_time"))
                # 캔들 봉 구간 [_c_t, _c_t+600)이 quote 체결 이후를
                # 덮을 때만 최신으로 본다. 체결 시각이 없으면 현재
                # 진행 중인 봉(시작 11분 이내)일 때만 교체한다.
                _candle_newer = bool(_c_t) and (
                    (_c_t + 600 > _tt) if _tt else (_now_ts - _c_t) <= 660)
                if _c_close and _c_t and (_now_ts - _c_t) <= 1200 \
                        and _candle_newer \
                        and abs(_c_close - _es_item["price"]) > 1.0:
                    _front = (_es_c or {}).get("es_symbol") or es_front_month_local()
                    _fixed = make_quote(
                        _c_close, _es_item.get("prev_close"), None,
                        f"{SRC_SCHWAB} ({_front} · 10m 종가)", trade_time=_c_t)
                    if _fixed:
                        logger.warning(
                            "ES quote stale (price=%s trade_time=%s) -> candle close %s",
                            _es_item["price"], _es_item.get("trade_time"), _c_close)
                        result["es"] = _fixed

        # WTI/BRENT는 캔들 경로가 없어 stale일 때만 Yahoo 실시간값으로
        # 교체한다. 시장이 닫혀 둘 다 같은 값이면 교체하지 않는다.
        for _k in ("wti", "brent"):
            _item = result.get(_k)
            if _item and src_kind(_item.get("source") or "") == "schwab" \
                    and _quote_stale(_item) and time.time() < _y_deadline:
                _yf = _ext_submit(fetch_yahoo_realtime_future, YAHOO_FUTURES[_k])
                _y_item = _y_wait(_yf)
                if _y_item and _item["price"] \
                        and abs(_y_item["price"] - _item["price"]) / _item["price"] > 0.001:
                    logger.warning(
                        "%s quote stale (price=%s trade_time=%s) -> Yahoo %s",
                        _k, _item["price"], _item.get("trade_time"), _y_item["price"])
                    result[_k] = _y_item

        # 선물 3종: 가격은 Schwab 유지, 등락 기준가만 Yahoo 정산가로 교체
        # (Schwab closePrice가 틀려서 야간에 등락 부호가 뒤집히는 문제)
        # 롤오버 주간엔 Schwab 근월물과 Yahoo 근월물(ES=F 등)이 어긋날 수 있어
        # (예: Schwab 3월물 가격 vs Yahoo 12월물 정산가 -> 등락이 베이시스만큼 부풀려짐)
        # 월물별 후보 중 Schwab 가격과 가장 가까운 월물의 정산가를 기준가로 쓴다.
        # Yahoo로 채운 선물은 이미 Yahoo 기준가(prev_close)를 갖고 있어
        # 월물 후보 재조회가 낭비다 — Schwab 가격인 선물만 기준가 교체 대상.
        fut_keys = [k for k in YAHOO_FUTURES
                    if result.get(k) and src_kind(result[k].get("source") or "") == "schwab"]
        if fut_keys:
            now = datetime.now(ET)
            cand_queries = [(k, y) for k in fut_keys for y in _yahoo_fut_candidates(k, now)]
            refs = {}
            if cand_queries:
                # 신선한 캐시(TTL 300초)는 제출 없이 쓴다 — 히트인데도
                # 풀에 올리면 워커·세마포어 슬롯만 잠깐 점유한다.
                futs = {}
                for k, y in cand_queries:
                    _hit = _cache_peek(f"yahoo-contract:{y}", max_age=300)
                    if _hit is not None:
                        refs.setdefault(k, []).append(_hit)
                    elif time.time() < _y_deadline:
                        futs[(k, y)] = _ext_submit(_yahoo_contract_ref, y)
                    # 예산 소진 후 제출은 _y_wait가 즉시 None이라 응답
                    # 지연은 없지만 워커·세마포어 슬롯만 낭비한다
                for (k, _y), f in futs.items():
                    refs.setdefault(k, []).append(_y_wait(f))
            for k in fut_keys:
                price = result[k]["price"]
                best_prev, best_dist = None, None
                for ref in refs.get(k, []):
                    if not ref:
                        continue
                    y_price, y_prev = ref
                    dist = abs(y_price - price)
                    # 만기 지난 월물 등 다른 계약의 정산가를 기준가로
                    # 쓰지 않는다 — 같은 계약이면 가격이 1% 안에 있어야 한다.
                    if price and dist / price > 0.01:
                        continue
                    if best_dist is None or dist < best_dist:
                        best_dist, best_prev = dist, y_prev
                if best_prev is None:
                    # 월물 후보 전부 실패 시 기존 근월물 기준가로 폴백.
                    # 동기 호출이라 잔여 예산 안에서만 기다리고, 모자라면
                    # 캐시에 있는 값만 쓴다 (백그라운드가 채우면 다음 폴링 반영).
                    best_prev = _cache_peek(f"yahoo-prev:{YAHOO_FUTURES[k]}", max_age=300)
                    if best_prev is None and time.time() < _y_deadline:
                        _pf = _ext_submit(_yahoo_prev_ref, YAHOO_FUTURES[k])
                        best_prev = _y_wait(_pf)
                    if best_prev is None:
                        best_prev = _cache_peek(f"yahoo-prev:{YAHOO_FUTURES[k]}", max_age=3000)
                if k == "es":
                    # ES 기준가는 세션 경계(18:00 ET) 기준 캔들 정산
                    # 구간 종가를 우선한다 — Yahoo previousClose의
                    # 세션 롤링 시점이 18:00과 어긋나면 이틀 전
                    # 정산가가 남을 수 있다 (2026-12-31 James 지적).
                    # 정규장 중 신선한 quote라 캔들을 새로 안 받았으면
                    # 이미 캐시된 10m 캔들을 peek해 쓴다 — Yahoo
                    # previousClose 누락 시 등락 N/A 방지 (추가 조회 없음).
                    _ref_candles = _es_ref_candles
                    if not _ref_candles:
                        _peeked = _cache_peek("candles:es:10m", max_age=3600)
                        if isinstance(_peeked, dict):
                            _ref_candles = _peeked.get("candles")
                    _candle_ref = _es_prev_settlement_ref(
                        _ref_candles, _now_et)
                    if _candle_ref:
                        best_prev = _candle_ref
                if best_prev:
                    result[k] = make_quote(price, best_prev, None, result[k]["source"],
                                           trade_time=result[k].get("trade_time")) or result[k]
                else:
                    # 기준가를 못 구하면 Schwab closePrice/netChange를
                    # 남기지 않는다 — 세션 롤링이 안 된 이틀 전 기준
                    # 등락이 표시되는 것보다 N/A가 낫다.
                    result[k] = make_quote(price, None, None, result[k]["source"],
                                           trade_time=result[k].get("trade_time")) or result[k]

        return result if any(result.values()) else None

    return cached("quotes", 4, load) or {}


# ─────────────────────────────────────────────────────────────
# FLASH 실시간 속보 엔진
# ─────────────────────────────────────────────────────────────
# 의도 (2026-12-31 James 요청): 구리 관세 포고(전날 21:42 ET 발표),
# 이란 재공습 검토 회의(전날 저녁)처럼 시장을 움직이는 매크로 뉴스가
# 다음 날 대시보드에 떠야 한다. 기존 구조의 문제는 셋이었다.
#  1) 프론트에 flash_news를 그리는 코드가 없어 박스가 항상 숨겨져 있었다
#     (events.js에서 렌더 추가).
#  2) 조회 쿼리가 (S&P500/Fed/유가) AND (stocks/economy/rates)라
#     관세·군사 헤드라인이 애초에 안 걸렸다.
#  3) when:2h라 전날 저녁 뉴스는 아침이면 만료됐다.
# 그래서 강한 매크로 키워드는 18시간 창 + 신뢰 소스 조건으로 따로
# 수집하고, 일반 시장 속보는 기존 2시간 창을 유지한다. v47부터
# 매크로 속보는 텔레그램으로도 보낸다 (2026-12-31 James: 밤에도
# 괜찮으니 보내달라) — 단 표시보다 엄격하게, 신선한(발행 2시간 안)
# 실행 동사 헤드라인만, 사건 단위 KV 선점으로 한 번만 보낸다.
# 오래된 재탕·시장 반응 해설 기사는 표시만 한다.
_FLASH_MACRO_PATTERNS = [
    # (정규식, 카테고리 라벨, tone) — 강한 키워드만. 약한 단어는
    # 일반 속보 경로로만 들어온다.
    (r"\btariffs?\b|\bimport dut(?:y|ies)\b|\btrade war\b", "관세", "bear"),
    (r"\b(?:military strikes?|air ?strikes?|missile strikes?|"
     r"strikes? on|attack(?:s|ed|ing)? (?:on )?(?:iran|israel|russia|"
     r"ukraine|china|taiwan|north korea|venezuela|cuba)|"
     r"(?:weighs?|considers?|considering) (?:new |fresh |restarting |resuming )?(?:strikes?|military action|attack)|"
     r"invasion|invades?|military operations?|war (?:with|against)|"
     r"strait of hormuz|blockade)\b", "군사·지정학", "bear"),
    # sanctions 단독은 교도소 징계("Prison sanctions for Joey Barton
    # over mobile phones", BBC 2027-01-02 실제 표시) 같은 개인 징계까지
    # 매크로 제재로 오분류한다. 국가·정책 문맥(행위 주체 U.S./EU/UN 등,
    # 대상 국가, oil/energy/banking 등 정책 분야)이 함께 있을 때만
    # 매크로로 잡는다. export controls/embargo는 정책 용어 자체라 유지.
    (r"\b(?:u\.s\.|us|eu|european union|un|united nations|uk|britain|"
     r"british|washington|trump|white house|treasury|g7)\b[^.]{0,60}"
     r"\bsanctions?\b|"
     r"\bsanctions?\b[^.]{0,60}\b(?:iran|iranian|russia|russian|china|"
     r"chinese|north korea|venezuela|venezuelan|cuba|cuban|syria|syrian|"
     r"belarus|myanmar|sudan|yemen|houthi|hezbollah|hamas|taliban|"
     r"oil|energy|banking|banks?|financial|shipping|tankers?|"
     r"semiconductors?|chips?|arms|weapons?|nuclear|missiles?|drones?|"
     r"shadow fleet|oligarchs?)\b|"
     r"\b(?:iran|iranian|russia|russian|china|chinese|north korea|"
     r"venezuela|cuba|syria|belarus|myanmar|oil|energy|banking|"
     r"financial|shipping|semiconductors?|chips?|nuclear)\b[^.]{0,40}"
     r"\bsanctions?\b|"
     r"\bexport controls?\b|\bembargo\b", "제재", "bear"),
    # default 단독은 "by default" 같은 일상 표현까지 잡으므로
    # 채무·국가 문맥이 붙을 때만 부도로 분류한다.
    (r"\bgovernment shutdown\b|\bdebt ceiling\b|"
     r"\b(?:debt|sovereign|treasury|u\.s\.|us|government|federal)\s+default(?:s|ed)?\b|"
     r"\bdefaults? on (?:its |the |u\.s\. )?(?:debt|obligations?)\b",
     "셧다운·부도", "bear"),
    (r"\bemergency (?:rate )?(?:cut|hike|meeting)\b|"
     r"\bfed (?:cuts?|hikes?|raises?) rates?\b|"
     r"\brate (?:cut|hike) (?:announced|decision)\b", "연준 긴급", "pending"),
    (r"\bproclamation\b.*\b(?:tariff|dut|import|copper|steel|chip)",
     "관세", "bear"),
    # 백악관 팩트시트형 제목은 tariff 단어가 없다 ("Protecting the
    # American Copper Refining Industry", "Adjust Imports of Copper").
    # 단, 소재+refining/imports만으로는 "China semiconductor imports
    # surge", "U.S. steel imports fall" 같은 일반 무역 통계까지 매크로
    # 관세로 오분류되므로, 정책 문맥(protecting/proclamation/Trump/
    # White House/President)이 함께 있을 때만 잡는다. tariffs/duty는
    # 첫 패턴이 이미 잡으므로 여기서 반복하지 않는다.
    (r"\badjust imports of\b|"
     r"\b(?:protecting|proclamation|trump|white house|president)\b[^.]{0,80}"
     r"\b(?:copper|steel|aluminum|semiconductor|chip)\b[^.]{0,60}"
     r"\b(?:refining|imports?|industry)\b|"
     r"\b(?:copper|steel|aluminum|semiconductor|chip)\b[^.]{0,60}"
     r"\b(?:refining|imports?)\b[^.]{0,60}"
     r"\b(?:protecting|proclamation|trump|white house)\b",
     "관세", "bear"),
]
_FLASH_MACRO_RES = [(re_lib.compile(p, re_lib.I), label, tone)
                    for p, label, tone in _FLASH_MACRO_PATTERNS]
# 매크로 속보는 신뢰 소스만 — 무명 블로그의 전쟁·관세 헤드라인으로
# 화면이 도배되는 것을 막는다. 일반 속보는 기존대로 소스 제한 없음.
_FLASH_TRUSTED_SOURCES = (
    "reuters", "associated press", "ap news", "bloomberg",
    "wall street journal", "wsj", "cnbc", "axios", "cbs news",
    "nbc news", "abc news", "cnn", "usa today", "white house",
    "financial times", "ft.com", "barron", "marketwatch",
    "the new york times", "washington post", "politico",
    "al jazeera", "bbc", "guardian", "fox news", "fox business",
    "yahoo finance", "investing.com", "seeking alpha",
    # TradingView는 자체 보도보다 외부 피드 재배포 애그리게이터라
    # 신뢰 소스에서 제외한다 (원 저자를 알 수 없어 필터가 느슨해짐).
    # Hindu/BusinessLine은 실제 신문이라 유지.
    "hindu", "businessline",
)
_FLASH_EXCLUDE_WORDS = [
    "shooting", "shooter", "gunman", "police", "murder", "arrested",
    "hurricane", "tornado", "floods",
]


def _flash_classify(title, source):
    """헤드라인 분류. 반환 (kind, label, tone): kind는 macro/general/None.

    macro는 강한 키워드 + 신뢰 소스 둘 다일 때만. 키워드만 있고
    소스가 약하면 버린다 (표시 전용이라도 오탐 도배 방지).
    """
    t = title or ""
    t_lower = t.lower()
    if any(w in t_lower for w in _FLASH_EXCLUDE_WORDS):
        return None, None, None
    # 개인 징계 맥락의 sanctions(교도소·법원·벌금·선수 징계)는 국가·
    # 정책 대상이 함께 있지 않으면 매크로가 아니다 — BBC "Prison
    # sanctions for Joey Barton..." 오탐 방지. 대상 국가·분야가 있으면
    # (예: 법원이 러시아 은행 제재) 아래 매크로 패턴 판정에 맡긴다.
    if "sanction" in t_lower and any(
            w in t_lower for w in ("prison", "court", "judge", "fined",
                                   "footballer", "player", "athlete",
                                   "coach")) and not any(
            w in t_lower for w in ("iran", "russia", "china", "korea",
                                   "venezuela", "cuba", "syria", "belarus",
                                   "myanmar", "oil", "energy", "bank",
                                   "shipping", "nuclear", "semiconductor")):
        return None, None, None
    src_lower = (source or "").lower()
    for rx, label, tone in _FLASH_MACRO_RES:
        if rx.search(t):
            if any(s in src_lower for s in _FLASH_TRUSTED_SOURCES):
                return "macro", label, tone
            return None, None, None
    bull_words = ["surge", "rally", "soar", "gain", "rate cut",
                  "easing", "inflation cools"]
    bear_words = ["plunge", "tumble", "slump", "rate hike", "recession"]
    is_bull = any(w in t_lower for w in bull_words)
    is_bear = any(w in t_lower for w in bear_words)
    if is_bull and not is_bear:
        return "general", "지수 호재 (Bullish)", "bull"
    if is_bear:
        return "general", "지수 악재 (Bearish)", "bear"
    return "general", "실시간 속보 (Catalyst)", "pending"


# 같은 사건인데 매체마다 표기가 갈리는 단어의 정규화 — autos/cars,
# Canadian/Canada, raises/to raise 같은 차이로 사건 키가 갈리면 같은
# 사건이 중복 발송된다 (12/31 캐나다 자동차 관세 2회 발송).
_FLASH_WORD_NORM = {
    "autos": "auto", "cars": "auto", "car": "auto",
    "automobiles": "auto", "automobile": "auto",
    "canadian": "canada", "mexican": "mexico", "chinese": "china",
    "iranian": "iran", "israeli": "israel", "russian": "russia",
    "ukrainian": "ukraine", "cuban": "cuba",
    "venezuelan": "venezuela", "taiwanese": "taiwan",
    "korean": "korea",
    "raises": "raise", "raised": "raise", "raising": "raise",
    "hikes": "hike", "hiked": "hike", "hiking": "hike",
    "imposes": "impose", "imposed": "impose", "imposing": "impose",
    "signs": "sign", "signed": "sign", "signing": "sign",
    "attacks": "attack", "attacked": "attack", "attacking": "attack",
    "strikes": "strike", "struck": "strike", "striking": "strike",
    "invades": "invade", "invaded": "invade", "invading": "invade",
    "announces": "announce", "announced": "announce",
    "orders": "order", "ordered": "order",
    "tariffs": "tariff", "sanctions": "sanction",
    "chips": "semiconductor", "chip": "semiconductor",
}


def _flash_norm_words(title):
    """제목 → 정규화된 단어 목록 (동의어·형용사·동사 변형 통일)."""
    words = re_lib.findall(r"[a-z0-9%]+", (title or "").lower())
    return [_FLASH_WORD_NORM.get(w, w) for w in words]


def _flash_dedup_key(title):
    """같은 사건의 재탕 헤드라인 제거용 키: 내용 단어 상위 집합."""
    words = _flash_norm_words(title)
    stop = {"the", "a", "an", "to", "of", "on", "in", "for", "and",
            "as", "at", "by", "with", "from", "is", "are", "will"}
    keep = [w for w in words if w not in stop]
    return " ".join(sorted(set(keep)))


def _flash_time_label(pub_ts, now_ts):
    if not pub_ts:
        return "속보"
    age_min = max(0, int((now_ts - pub_ts) / 60))
    when = datetime.fromtimestamp(pub_ts, ET).strftime("%m/%d %H:%M ET")
    if age_min < 60:
        return f"{age_min}분 전 · {when}"
    return f"{age_min // 60}시간 {age_min % 60}분 전 · {when}"



# 실행 동사 집합은 표시 선택(_flash_pick)과 텔레그램 판정이 공유한다.
# 예전에는 표시용이 텔레그램용보다 좁아 raises/hikes/launches/threatens
# 같은 최신 속보가 오래된 포고 기사에 밀려 3건 상한에서 잘리고
# 텔레그램 판정에 도달조차 못 했다 (v47~v48 교차 검증). 명사 단독
# (sanctions/tariff)은 넣지 않는다 — 해설·전망 기사 오탐 방지.
_FLASH_ACTION_RE = re_lib.compile(
    r"\b(?:proclamation|signs?|signed|imposes?|imposed|orders?|ordered|"
    r"announces?|announced|attack(?:s|ed|ing)?|strikes?|struck|invasion|"
    r"invades?|invaded|shutdown|emergency|weighs?|considers?|considering|"
    r"launches?|launched|fires?|fired|hits?|targets?|threatens?|"
    r"threatened|warns?|warned|vows?|pledges?|begins?|starts?|"
    r"takes effect|effective|agrees?|ceasefire|blockade|embargo|"
    r"cuts?|hikes?|raises?|lowers?)\b", re_lib.I)


def _flash_pick(macro_items, general_items, now_ts):
    """후보에서 표시할 속보 선택. 반환 [(kind,title,source,label,tone,pub_ts)].

    매크로는 목록 순서가 아니라 사건 우선순위로 뽑는다 — 포고·서명·
    부과·공격처럼 실행이 확정된 헤드라인이, 그보다 최신인 해설·전망
    기사에 밀려 3건 상한 밖으로 떨어지면 안 된다 (구리 관세 포고가
    16시간 전 기사라 최신 잡기사에 묻혔던 문제). 반대로 텔레그램
    대상인 신선한(발행 2시간 안) 실행 동사 헤드라인은 오래된 실행
    기사보다도 먼저 뽑아야 한다 — 여기서 잘리면 텔레그램 판정에
    도달하지 못한다. 같은 우선순위 안에서는 최신순, 카테고리당
    최대 2건으로 한 사건이 화면을 독점하지 않게 한다.
    """
    picked, seen = [], set()

    def _dup(title):
        words = set(_flash_dedup_key(title).split())
        if any(len(words & prev) >= 3
               and len(words & prev) / max(1, len(words | prev)) >= 0.25
               for prev in seen):
            return True
        seen.add(frozenset(words))
        return False

    cands = []
    for title, source, pub_ts in macro_items + general_items:
        if not title or pub_ts is None:
            continue  # 매크로는 18시간 창 검증 필수라 시각 없으면 제외
        if not (-300 <= now_ts - pub_ts <= 18 * 3600):
            continue
        kind, label, tone = _flash_classify(title, source)
        if kind != "macro":
            continue
        # 0: 신선한 실행 동사(텔레그램 후보) 1: 오래된 실행 동사
        # 2: 그 외. 신선도 창은 텔레그램 신선도(2시간)와 맞춘다.
        if _FLASH_ACTION_RE.search(title):
            prio = 0 if now_ts - pub_ts <= 2 * 3600 else 1
        else:
            prio = 2
        cands.append((prio, -pub_ts, title, source, label, tone, pub_ts))
    cands.sort(key=lambda c: (c[0], c[1]))
    # 1차: 카테고리당 최대 2건. 2차: 자리가 남으면 상한 무시하고 채움.
    for cap in (2, 99):
        for _prio, _neg, title, source, label, tone, pub_ts in cands:
            if len(picked) >= 3:
                break
            if sum(1 for p in picked if p[3] == label) >= cap:
                continue
            if any(p[1] == title for p in picked) or _dup(title):
                continue
            picked.append(("macro", title, source, label, tone, pub_ts))
    gen = 0
    for title, source, pub_ts in general_items:
        if gen >= 2:
            break
        if not title:
            continue
        if pub_ts is not None and not (-300 <= now_ts - pub_ts <= 3 * 3600):
            continue
        kind, label, tone = _flash_classify(title, source)
        if kind != "general" or _dup(title):
            continue
        picked.append((kind, title, source, label, tone, pub_ts))
        gen += 1
    return picked


def fetch_flash_market_news():
    def _fetch_query(query, timeout=4.0):
        url = ("https://news.google.com/rss/search?q=" + query +
               "&hl=en-US&gl=US&ceid=US:en")
        r = _http().get(url, headers=HEADERS, timeout=max(0.5, timeout))
        if r.status_code != 200:
            return []
        root = ET_xml.fromstring(r.text)
        out = []
        for it in root.findall(".//item"):
            raw = it.findtext("title", "") or ""
            source = raw.rsplit(" - ", 1)[1] if " - " in raw else "Flash Wire"
            title = raw.rsplit(" - ", 1)[0] if " - " in raw else raw
            pub_ts = None
            pub = it.findtext("pubDate", "")
            if pub:
                try:
                    from email.utils import parsedate_to_datetime
                    pub_ts = parsedate_to_datetime(pub).timestamp()
                except Exception:
                    pub_ts = None
            out.append((title.strip(), source.strip(), pub_ts))
        return out

    def _fetch():
        try:
            now_ts = time.time()
            # 매크로: 전날 저녁 발표가 다음 날 장중까지 남도록 18시간 창.
            # 일반: 기존 2시간 창 유지 (잡뉴스 만료).
            # macro_q 키워드는 _FLASH_MACRO_PATTERNS와 맞춘다 — 패턴에만
            # 있고 쿼리에 없으면 그 사건은 수집 자체가 안 된다.
            # 매크로 쿼리를 하나로 몰면 Google News 결과 상한·관련도
            # 정렬에서 전날 저녁 포고 기사가 최신 잡기사에 묻힌다
            # (구리 관세 누락). 주제별로 쪼개 각각의 결과 창을 확보하고
            # 관세는 문맥어(Trump/구리/철강/칩/수입)를 AND로 붙인다.
            tariff_q = ("((tariff+OR+%22import+duty%22+OR+proclamation)+AND+"
                        "(Trump+OR+copper+OR+steel+OR+aluminum+OR+semiconductor+OR+"
                        "chip+OR+imports+OR+Mexico+OR+Canada+OR+China))+when:18h")
            military_q = ("(%22military+strikes%22+OR+%22air+strikes%22+OR+"
                          "%22attack+on+Iran%22+OR+invasion+OR+"
                          "%22strait+of+hormuz%22+OR+blockade+OR+"
                          "%22trade+war%22)+when:18h")
            # sanctions 단독 검색은 교도소 징계 같은 잡기사까지 끌어와
            # 결과 창을 차지하므로 국가·정책 문맥을 AND로 붙인다
            # (분류 패턴과 같은 기준).
            macro2_q = ("((sanctions+AND+(Iran+OR+Russia+OR+China+OR+"
                        "%22North+Korea%22+OR+Venezuela+OR+Cuba+OR+oil+OR+"
                        "energy+OR+banking+OR+shipping+OR+semiconductor))+OR+"
                        "%22export+controls%22+OR+"
                        "%22government+shutdown%22+OR+%22debt+ceiling%22+OR+"
                        "%22emergency+rate+cut%22+OR+"
                        "%22emergency+rate+hike%22)+when:18h")
            general_q = ("(S%26P500+OR+Stock+market+OR+Federal+Reserve+OR+"
                         "Crude+Oil)+AND+(stocks+OR+economy+OR+rates)+when:2h")
            # 쿼리 병렬 실행 — 직렬이면 Google News가 느릴 때
            # 요청 예산(8.5초)을 다 먹는다. 4개 쿼리 전체에 공유
            # 데드라인을 둔다: 각 Future에 고정 4.5초를 주면 풀 경합·
            # 포화 시 순차 대기로 예산을 넘길 수 있다. 데드라인을 넘긴
            # 쿼리는 버리고(백그라운드 작업은 끝나면 세마포어 반환),
            # 동기 폴백도 잔여 시간이 있을 때만 그 시간 안에서 돈다.
            _queries = (tariff_q, military_q, macro2_q, general_q)
            _q_deadline = time.time() + 4.5
            _qfuts = [_ext_submit(_fetch_query, q) for q in _queries]
            macro_items, general_items = [], []
            for _f, _q, bucket in zip(_qfuts, _queries,
                                      (macro_items, macro_items,
                                       macro_items, general_items)):
                _remain = _q_deadline - time.time()
                if _remain <= 0:
                    logger.warning("flash news query deadline exceeded - skipping")
                    continue
                try:
                    if _f is not None:
                        bucket.extend(_f.result(timeout=_remain) or [])
                    elif _remain > 0.5:
                        # 풀 포화로 제출 실패 시 동기 조회로 폴백 (잔여 내)
                        bucket.extend(_fetch_query(_q, timeout=min(4.0, _remain)))
                except Exception:
                    logger.exception("flash news query failed")

            picked = _flash_pick(macro_items, general_items, now_ts)
            # 매크로 먼저, 그 안에서 최신순. 총 4건 상한.
            picked.sort(key=lambda p: (0 if p[0] == "macro" else 1,
                                       -(p[5] or 0)))
            news_items = []
            for kind, title, source, label, tone, pub_ts in picked[:4]:
                if kind == "macro":
                    tag = f"🚨 매크로 속보 · {label}"
                elif tone == "bull":
                    tag = "🟢 지수 호재 (Bullish)"
                elif tone == "bear":
                    tag = "🔴 지수 악재 (Bearish)"
                else:
                    tag = "⚡ 실시간 속보 (Catalyst)"
                news_items.append({
                    "title": title,
                    "source": source,
                    "tag": tag,
                    "tone": tone,
                    "kind": kind,
                    # 텔레그램 발송 판정용 (프론트는 무시) — 카테고리와
                    # 발행 시각이 없으면 신선도·중복 판정을 할 수 없다.
                    "label": label,
                    "pub_ts": pub_ts,
                    "time": _flash_time_label(pub_ts, now_ts),
                })
            return news_items
        except Exception:
            logger.exception("flash market news fetch failed")
            return []

    return cached("flash_market_news", 180, _fetch) or []


# ── 매크로 긴급 속보 텔레그램 (v47, 2026-12-31 James 승인) ──
# 표시(18시간 창)보다 엄격하다: 발행 2시간 안 + 실행 동사 헤드라인만
# 보낸다. 전날 저녁 포고를 다음 날 아침에 처음 발견해도 텔레그램으로는
# 안 간다 (표시만) — 밤에 깨우는 알람은 신선할 때만 의미가 있다.
# 중복은 사건 단위 KV 선점(48시간)으로 막는다: 같은 사건의 다른
# 매체 헤드라인은 핵심 개체(구리/이란/트럼프 등) 조합이 같아 같은
# 키로 떨어진다. 개체가 안 잡히면 제목 단어 해시로 떨어진다.
_FLASH_TG_MAX_AGE_SEC = 2 * 3600
_FLASH_TG_CLAIM_TTL = 48 * 3600
_FLASH_TG_MAX_PER_CYCLE = 2
_LAST_MACRO_FLASH_TG = {}  # 사건 키 -> 발송 시각 (메모리 가드)
# 실행 동사는 표시 선택과 같은 집합을 쓴다 (_FLASH_ACTION_RE 공유).
# 집합이 갈리면 텔레그램 대상 헤드라인이 표시 선택 단계에서 잘려
# 여기까지 도달하지 못한다. sanctions/tariff 명사 단독은 집합에 없다
# ("US sanctions on Iran" 같은 명사형은 놓칠 수 있으나 오탐 방지 우선).
_FLASH_TG_ACTION_RE = _FLASH_ACTION_RE
# 시장 반응 해설 기사는 사건 자체가 아니다 — 원 사건 헤드라인이 따로
# 오므로 텔레그램에서는 제외한다 ("Oil, Treasury Yields Jump on
# Prospect of Attack on Iran"류). 표시는 그대로 둔다.
_FLASH_TG_EXCLUDE_RE = re_lib.compile(
    r"\bprospect of\b|"
    r"\b(?:stocks?|shares?|oil|crude|treasury yields?|yields?|dollar|"
    r"gold|futures|markets?|s&p|nasdaq|dow)\b[^.]{0,50}"
    r"\b(?:jump|jumps|jumped|fall|falls|fell|slump|slumps|soar|soars|"
    r"surge|surges|surged|drop|drops|dropped|rise|rises|rose|slide|"
    r"slides|tumble|tumbles|rally|rallies|plunge|plunges)\b", re_lib.I)
# 부정문+의견 기사는 사건이 아니다 — "Cuban invasion isn't 'likely nor
# necessary,' retired Marine colonel says"가 군사 매크로로 발송됐다
# (12/31). 부정 표현과 의견 출처(says/analyst/retired 등)가 함께 있을
# 때만 텔레그램에서 제외한다. 부정만 있으면 실제 사건일 수 있고
# ("no ceasefire as strikes continue"), 의견 출처만 있어도 마찬가지다
# ("Trump says US will strike Iran"). 표시는 그대로 둔다.
# 아포스트로피는 ASCII(')와 곡선(’, U+2019) 둘 다 허용한다 —
# Google News 헤드라인에 isn’t/won’t 형태가 섞여 내려와 ASCII만
# 허용하면 부정문 필터가 그대로 우회된다.
_FLASH_TG_NEGATION_RE = re_lib.compile(
    r"\b(?:isn['\u2019]?t|aren['\u2019]?t|wasn['\u2019]?t|"
    r"weren['\u2019]?t|is not|are not|"
    r"not likely|unlikely|not necessary|not needed|"
    r"no plans?|no intention|does not plan|do not plan|"
    r"won['\u2019]?t|will not|would not|denies|denied|"
    r"rules out|ruled out|"
    r"no (?:invasion|attack|strikes?|tariffs?|sanctions?))\b", re_lib.I)
_FLASH_TG_OPINION_RE = re_lib.compile(
    r"\b(?:says|said|analysts?|retired|former|experts?|"
    r"commentators?|opinion|pundits?)\b", re_lib.I)
# 사건을 특정하는 개체만 — trump/tariff/sanctions 같은 일반어는 매체
# 제목마다 있고 없고가 갈려 키를 쪼갠다 ("import duty" vs "tariff").
# chip은 semiconductor로 정규화한다.
_FLASH_EVENT_ENTITIES = (
    "copper", "steel", "aluminum", "semiconductor", "iran", "israel",
    "russia", "ukraine", "china", "taiwan", "north korea", "venezuela",
    "cuba", "hormuz", "mexico", "canada", "shutdown", "debt ceiling",
    "blockade", "invasion", "auto",
)


def _flash_event_key(title, label):
    """사건 단위 중복 키. 핵심 개체 조합이 같으면 같은 사건으로 본다 —
    매체마다 제목이 달라도 구리 관세 포고는 개체가 구리로 겹친다.
    개체가 안 잡히면(연준 긴급 등) 제목 단어 해시로 떨어진다."""
    # Canadian→canada, autos/cars→auto 등 표기 차이를 먼저 통일해야
    # 같은 사건이 같은 개체 조합으로 떨어진다.
    t_lower = " " + " ".join(_flash_norm_words(title)) + " "
    found = sorted({e for e in _FLASH_EVENT_ENTITIES
                    if re_lib.search(r"\b" + re_lib.escape(e) + r"\b", t_lower)})
    if found:
        basis = label + "|" + "+".join(found)
    else:
        basis = label + "|" + _flash_dedup_key(title)
    return hashlib.sha1(basis.encode("utf-8")).hexdigest()[:16]


def _check_macro_flash_telegram(deadline=None, items=None, now_ts=None):
    """신선한 매크로 속보를 텔레그램으로 한 번씩 보낸다. 밤·주말·휴장
    포함 (마감 후 차단의 유일한 예외). 발송 경로는 check-shock 크론이
    주 경로이고, market-data 폴링이 보조로 같은 함수를 부른다 — 중복은
    KV 선점이 막으므로 어느 경로가 먼저 잡아도 한 번만 간다.
    반환: 발송 시도 결과 목록 (없으면 빈 목록)."""
    # 예산 선검사: 남은 예산이 선점+발송 최소치에 못 미치면 RSS 조회
    # 자체를 하지 않는다. 예전에는 fetch(최대 4.5초)를 다 기다린 뒤
    # 루프 안에서야 예산을 검사해, 버릴 조회로 응답 예산을 먹었다.
    if not _tg_budget_ok(deadline):
        return []
    if now_ts is None:
        now_ts = time.time()
    if items is None:
        items = fetch_flash_market_news()
    sent = []
    for it in items or []:
        if len(sent) >= _FLASH_TG_MAX_PER_CYCLE:
            break
        if it.get("kind") != "macro":
            continue
        pub_ts = it.get("pub_ts")
        title = it.get("title") or ""
        if not title or not pub_ts:
            continue
        # 신선도: 미래 방향 5분 여유(시계 오차), 발행 2시간 초과는 표시만
        if not (-300 <= now_ts - pub_ts <= _FLASH_TG_MAX_AGE_SEC):
            continue
        if _FLASH_TG_EXCLUDE_RE.search(title):
            continue
        if (_FLASH_TG_NEGATION_RE.search(title)
                and _FLASH_TG_OPINION_RE.search(title)):
            continue  # 부정문+의견 기사 — 표시만, 텔레그램 제외
        if not _FLASH_TG_ACTION_RE.search(title):
            continue
        if not _tg_budget_ok(deadline):
            break  # 선점 없이 다음 사이클 재시도
        label = it.get("label") or "매크로"
        ekey = _flash_event_key(title, label)
        age_min = max(0, int((now_ts - pub_ts) / 60))
        when = datetime.fromtimestamp(pub_ts, ET).strftime("%H:%M ET")
        msg = _tg_msg(
            f"🚨 긴급 매크로 속보 · {label} · {when}",
            [("뉴스", title),
             ("출처", f"{it.get('source') or 'Flash Wire'} · {age_min}분 전")],
        )
        res = _tg_claim_send(
            f"alert:macro-flash:{ekey}", _FLASH_TG_CLAIM_TTL, msg,
            _LAST_MACRO_FLASH_TG, ekey, deadline=deadline,
            allow_after_hours=True)
        if res.get("status") in ("sent", "partial"):
            sent.append({"label": label, "title": title,
                         "status": res["status"]})
        elif res.get("status") == "error":
            # 발송 실패는 선점이 해제돼 다음 사이클 재시도 가능.
            # 같은 사이클에서 다른 사건까지 막지는 않는다.
            logger.warning("macro flash telegram failed: %s", label)
    return sent


# ─────────────────────────────────────────────────────────────
# 연준 위원 발언 & 경제 캘린더
# ─────────────────────────────────────────────────────────────
FED_SPEAKERS = {
    # 2026-10 기준 현직 (분기별 점검 필요)
    "warsh": {"name": "워시 의장", "stance": "매파(Hawkish)", "note": "2026.5월 취임 · 인플레 억제 우선, 백악관 인하 압박에도 인상 단행"},
    "jefferson": {"name": "제퍼슨 부의장", "stance": "중립(Centrist)", "note": "연준 핵심 지도부 컨센서스 대변"},
    "bowman": {"name": "보우만 이사", "stance": "매파(Hawkish)", "note": "추가 인상 희박/완화 발언 시 강력한 숏스퀴즈 호재"},
    "powell": {"name": "파월 이사(전 의장)", "stance": "중립(Centrist)", "note": "의장직 종료(2026.5) 후 이사 잔류 · 발언 영향력 여전"},
    "waller": {"name": "월러 이사", "stance": "매파/실세(Hawkish)", "note": "금리 경로 선행 지표 위원"},
    "cook": {"name": "쿡 이사", "stance": "비둘기파(Dovish)", "note": "해임 소송 중 · 법적으론 현직 유지"},
    "barr": {"name": "바 이사", "stance": "중립(Centrist)", "note": "전 감독 부의장"},
    "williams": {"name": "윌리엄스 총재", "stance": "중립/부의장(Centrist)", "note": "NY연은 · FOMC 부의장"},
    "goolsbee": {"name": "굴스비 총재", "stance": "비둘기파(Dovish)", "note": "선제적 금리 인하 지지파"},
    "kashkari": {"name": "카시카리 총재", "stance": "매파(Hawkish)", "note": "고금리 장기화 선호 위원"},
    "bostic": {"name": "보스틱 총재", "stance": "중립/신중(Centrist)", "note": "완만한 완화 속도 선호"},
    "daly": {"name": "데일리 총재", "stance": "비둘기파(Dovish)", "note": "고용 냉각 경계 및 완화 지지"},
}


def fetch_speaker_headline(speaker_key, deadline=None):
    # 예산 소진 시 동기 RSS 호출 금지: 캐시에 있는 것만 쓴다
    # (cached single-flight 대기가 최대 8초라 예산을 그대로 넘긴다).
    if deadline is not None and time.time() > deadline - 0.5:
        return _cache_peek(f"fed_news:{speaker_key}", max_age=1800)
    def _get():
        try:
            url = f"https://news.google.com/rss/search?q=Fed+{speaker_key}+interest+rates&hl=en-US&gl=US&ceid=US:en"
            r = _http().get(url, headers=HEADERS, timeout=3.5)
            if r.status_code == 200:
                root = ET_xml.fromstring(r.text)
                for it in root.findall(".//item")[:3]:
                    t = it.findtext("title", "")
                    if speaker_key.lower() in t.lower() or "fed" in t.lower():
                        return t.rsplit(" - ", 1)[0] if " - " in t else t
        except Exception:
            logger.exception("speaker headline fetch failed: %s", speaker_key)
        return None

    if deadline is not None:
        # 신선한 캐시는 제출 없이 반환 (히트 시 풀 점유 방지)
        _hit = _cache_peek(f"fed_news:{speaker_key}", max_age=180)
        if _hit is not None:
            return _hit
        # 잔여가 0.6초뿐이어도 cached() 동기 계산(RSS 3.5초·single-flight
        # 대기 8초)이 그대로 실행돼 예산을 넘긴다. 풀에 올려 잔여 시간만
        # 기다리고, 작업은 백그라운드에서 캐시를 채워 다음 폴링에 반영한다.
        _f = _ext_submit(cached, f"fed_news:{speaker_key}", 180, _get)
        remain = deadline - time.time()
        if _f and remain > 0:
            try:
                return _f.result(timeout=remain)
            except Exception:
                pass
        return _cache_peek(f"fed_news:{speaker_key}", max_age=1800)
    return cached(f"fed_news:{speaker_key}", 180, _get)


ECON_TITLE_KR = {
    "Average Hourly Earnings m/m": "시간당 평균 임금 (MoM)",
    "Average Hourly Earnings y/y": "시간당 평균 임금 (YoY)",
    "Non-Farm Employment Change": "비농업 고용지수 (NFP)",
    "Unemployment Rate": "실업률",
    "Core PCE Price Index m/m": "근원 PCE 물가지수 (MoM)",
    "Core PCE Price Index y/y": "근원 PCE 물가지수 (YoY)",
    "PCE Price Index m/m": "PCE 물가지수 (MoM)",
    "PCE Price Index y/y": "PCE 물가지수 (YoY)",
    "CPI m/m": "소비자물가지수 (CPI MoM)",
    "CPI y/y": "소비자물가지수 (CPI YoY)",
    "Core CPI m/m": "근원 CPI (MoM)",
    "Core CPI y/y": "근원 CPI (YoY)",
    "PPI m/m": "생산자물가지수 (PPI MoM)",
    "Core PPI m/m": "근원 PPI (MoM)",
    "Unemployment Claims": "신규 실업수당 청구건수",
    "Advance GDP q/q": "GDP 성장률 (속보치)",
    "FOMC Statement": "FOMC 성명서 발표",
    "Federal Funds Rate": "연준 기준금리 결정",
    "FOMC Press Conference": "연준 의장 기자회견",
    "ISM Manufacturing PMI": "ISM 제조업 PMI",
    "ISM Services PMI": "ISM 서비스업 PMI",
    "Retail Sales m/m": "소매판매 (MoM)",
}

HIGH_IMPACT_KEYWORDS = [
    "pce", "cpi", "ppi", "employment", "non-farm", "unemployment", "claims",
    "gdp", "fomc", "fed ", "federal funds", "powell", "ism", "services pmi",
    "manufacturing pmi", "retail sales", "hourly earnings", "speaks", "speech"
]


def _speech_speaker_profile(title_en):
    """발언 이벤트의 발언자 분류 (2026-12-30, James 요청).

    의도: 제목에서 연준으로 확인되는 경우에만 연준 문구를 쓴다. 예전에는
    FED_SPEAKERS에 없는 발언자(예: President Trump Speaks)까지 기본값
    "연준 위원"으로 찍혀 대통령 발언에 연준 문구가 붙었다.
    대통령/트럼프는 "대통령", 그 외 발언자는 이름을 추정하지 않는
    중립 문구(name="")로 둔다. 반환: (speaker_key, profile dict)
    """
    t_lower = (title_en or "").lower()
    speaker_key = next((k for k in FED_SPEAKERS if k in t_lower), None)
    if speaker_key:
        return speaker_key, FED_SPEAKERS[speaker_key]
    if "fomc press conference" in t_lower:
        return None, {"name": "연준 의장", "stance": "FOMC 기자회견", "note": "금리 경로·정책 문구 주의"}
    if "fomc" in t_lower or "federal reserve" in t_lower or re_lib.search(r"\bfed\b", t_lower):
        return None, {"name": "연준 위원", "stance": "통화정책 위원", "note": "금리 발언 주의"}
    if "vice president" in t_lower:
        return None, {"name": "부통령", "stance": "백악관 발언", "note": "시장 영향 주의"}
    # ECB President 등 타 기관 총재를 대통령으로 오인하지 않게 기관 표기는 제외
    if "trump" in t_lower or (
        re_lib.search(r"\bpresident\b", t_lower)
        and not any(w in t_lower for w in ["ecb", "boj", "bank of", "european central"])
    ):
        return None, {"name": "대통령", "stance": "백악관 발언", "note": "시장 영향 주의"}
    return None, {"name": "", "stance": "주요 발언 일정", "note": "시장 영향 주의"}


def evaluate_econ_result(title_en, actual_str, forecast_str, previous_str, is_passed, elapsed_sec, market_reaction, deadline=None):
    t_lower = title_en.lower()
    is_speech = any(w in t_lower for w in ["speaks", "speech", "testifies", "press conference", "panel"])

    if is_speech:
        speaker_key, spk = _speech_speaker_profile(title_en)
        # 중립 발언자는 name이 비어 있어 "발언 직후"처럼 이름 없이 찍힌다
        spk_label = f"{spk['name']} " if spk["name"] else ""
        if not is_passed:
            return {"tag": f"🎙️ {spk_label}발언 예정", "tone": "flat", "sentence": f"{spk['stance']} · {spk['note']}"}

        headline = fetch_speaker_headline(speaker_key, deadline=deadline) if speaker_key else None
        if headline:
            h_lower = headline.lower()
            is_dovish = any(w in h_lower for w in ["unlikely", "cut", "cool", "ease", "progress", "slow", "no hike", "less likely"])
            is_hawkish = any(w in h_lower for w in ["hike", "raise", "sticky", "high for longer", "not ready", "too soon"])
            if is_dovish and not is_hawkish:
                return {"tag": "🟢 비둘기 발언 (호재)", "tone": "bull", "sentence": f"↳ 헤드라인: \"{headline}\" (추가 인상 희박/완화)"}
            elif is_hawkish:
                return {"tag": "🔴 매파 발언 (경계)", "tone": "bear", "sentence": f"↳ 헤드라인: \"{headline}\" (긴축 유지 경계)"}
            return {"tag": "🎙️ 발언 헤드라인", "tone": "flat", "sentence": f"↳ 헤드라인: \"{headline}\""}

        if market_reaction and market_reaction.get("detected"):
            mr = market_reaction
            tag = "🟢 시장 호재 반응" if mr["dir"] == "bull" else ("🔴 시장 악재 반응" if mr["dir"] == "bear" else "⚪ 시장 중립")
            return {"tag": f"{tag} ({mr['diff_str']})", "tone": mr["dir"], "sentence": f"{spk_label}발언 직후 SPX {mr['diff_str']} 변동 감지"}

        return {"tag": f"🎙️ {spk_label}발언 진행/종료", "tone": "flat", "sentence": f"{spk['stance']} · {spk['note']}"}

    act_num = _parse_val(actual_str)
    fc_num = _parse_val(forecast_str) if forecast_str else _parse_val(previous_str)
    cmp_label = "예상" if forecast_str else "이전"
    cmp_str = forecast_str or previous_str

    if act_num is not None and fc_num is not None:
        diff = act_num - fc_num
        is_inflation = any(k in t_lower for k in ["cpi", "pce", "ppi", "hourly earnings", "price index"])
        is_unemployment = any(k in t_lower for k in ["unemployment rate", "unemployment claims", "jobless claims"])
        is_nfp = "non-farm" in t_lower or "employment change" in t_lower
        is_pmi = "ism" in t_lower or "pmi" in t_lower

        if abs(diff) < 1e-5:
            tone, tag_label = "flat", "⚪ 부합 (중립)"
        elif is_pmi:
            tone, tag_label = ("bull", "🟢 서비스/제조업 확장 (상승)") if diff > 0 else ("bear", "🔴 서비스/제조업 위축 (하락)")
        elif is_inflation:
            tone, tag_label = ("bear", "🔴 물가 과열 (하락)") if diff > 0 else ("bull", "🟢 물가 안정 (상승)")
        elif is_unemployment:
            tone, tag_label = ("bear", "⚠️ 실업 증가 (하락)") if diff > 0 else ("bull", "🟢 실업 감소 (상승)")
        elif is_nfp:
            tone, tag_label = ("bull", "🟢 고용 서프라이즈 (상승)") if diff > 0 else ("bear", "🔴 고용 쇼크 (하락)")
        else:
            tone, tag_label = ("bull", "🟢 지표 호조 (상승)") if diff > 0 else ("bear", "🔴 지표 부진 (하락)")

        mr_suffix = f" · 시장 {market_reaction['diff_str']}" if (market_reaction and market_reaction.get("detected")) else ""
        return {"tag": tag_label, "tone": tone, "sentence": f"실제 {actual_str} vs {cmp_label} {cmp_str}{mr_suffix}"}

    if is_passed:
        if market_reaction and market_reaction.get("detected"):
            mr = market_reaction
            if mr["dir"] == "bull":
                return {"tag": f"🟢 시장 호재 반응 ({mr['diff_str']})", "tone": "bull", "sentence": f"수치 지연 중이나 발표 직후 SPX {mr['diff_str']} 급반등 (시장 호재 소화)"}
            elif mr["dir"] == "bear":
                return {"tag": f"🔴 시장 악재 반응 ({mr['diff_str']})", "tone": "bear", "sentence": f"수치 지연 중이나 발표 직후 SPX {mr['diff_str']} 급락 발생 (시장 악재 소화)"}
            else:
                return {"tag": "⚪ 시장 중립 소화", "tone": "flat", "sentence": f"발표 직후 지수 변동 미미 ({mr['diff_str']}) · 시장 중립/흡수 소화"}

        if elapsed_sec <= 600:
            return {"tag": "⏳ 속보 수신 중", "tone": "pending", "sentence": f"시장 예상치: {forecast_str or 'N/A'} (초기 체결 분석 중)"}

        return {"tag": "⚪ 발표 완료", "tone": "flat", "sentence": f"예상치 {forecast_str or 'N/A'} · 발표 완료 (시장 기저 반영)"}

    return {"tag": None, "tone": "pending", "sentence": f"시장 예상치: {forecast_str}" + (f" (이전: {previous_str})" if previous_str else "")}


def detect_event_market_reaction(event_ts, spy_5m_candles, ratio):
    if not spy_5m_candles or not ratio:
        return None
    matched_idx = None
    for idx, cd in enumerate(spy_5m_candles):
        if abs(cd["t"] - event_ts) < 240:
            matched_idx = idx
            break
    if matched_idx is None:
        for idx, cd in enumerate(spy_5m_candles):
            if cd["t"] >= event_ts:
                matched_idx = idx
                break
    if matched_idx is None or matched_idx >= len(spy_5m_candles):
        return None

    target_bar = spy_5m_candles[matched_idx]
    prev_bar = spy_5m_candles[matched_idx - 1] if matched_idx > 0 else target_bar
    diff_pt = (target_bar["c"] - prev_bar["c"]) * ratio
    diff_str = f"{diff_pt:+.1f}pt"

    if diff_pt >= 3.5:
        return {"detected": True, "dir": "bull", "diff_pt": diff_pt, "diff_str": diff_str}
    elif diff_pt <= -3.5:
        return {"detected": True, "dir": "bear", "diff_pt": diff_pt, "diff_str": diff_str}
    return {"detected": True, "dir": "flat", "diff_pt": diff_pt, "diff_str": diff_str}


def _dedupe_econ_events(events):
    """경제 캘린더 중복 제거 (2026-11-10).
    ForexFactory 원본에 같은 발표가 1분 차이로 두 번 뜨는 경우가 있음
    (예: ADP Weekly Employment Change 08:15/08:16).
    같은 영문 제목 + 국가 + 5분 이내면 중복으로 보고 정보가 더 많은 쪽
    (전망/이전치/실적 채워진 쪽)을 남기고, 동점이면 이른 시간을 남김.
    5분 창을 쓰는 이유: 같은 사람 연설이 다른 시간에 두 번 있는 경우
    (예: 보우만 15:30/18:30)는 엄연히 별개 일정이라 합치면 안 됨."""
    deduped = []
    for ev in events:
        dup = None
        for kept in deduped:
            if (kept.get("title_en") == ev.get("title_en")
                    and kept.get("country") == ev.get("country")
                    and kept.get("dt") is not None and ev.get("dt") is not None
                    and abs((kept["dt"] - ev["dt"]).total_seconds()) <= 300):
                dup = kept
                break
        if dup is None:
            deduped.append(ev)
            continue
        def _filled(e):
            return sum(1 for k in ("forecast", "previous", "actual") if e.get(k))
        if _filled(ev) > _filled(dup):
            deduped[deduped.index(dup)] = ev
    return deduped


_ECON_NEG_CACHE = {}  # {countries tuple: 실패 시각+60} — 장애 시 요청마다 5초 블로킹 방지


def fetch_global_econ_calendar(countries=("USD",)):
    _neg_key = tuple(countries)
    if time.time() < _ECON_NEG_CACHE.get(_neg_key, 0.0):
        return None
    now_sec = int(time.time())
    url = f"https://nfs.faireconomy.media/ff_calendar_thisweek.json?_={now_sec}"
    req_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "Accept": "application/json",
    }
    try:
        r = _http().get(url, headers=req_headers, timeout=5.0)
        if r.status_code != 200:
            logger.warning("econ calendar HTTP %s", r.status_code)
            _ECON_NEG_CACHE[_neg_key] = time.time() + 60.0
            return None
        data = r.json()
        parsed = []
        for it in data:
            if it.get("country") not in countries:
                continue
            title = (it.get("title") or "").strip()
            impact = it.get("impact", "")
            t_lower = title.lower()
            if not ((impact in ("High", "Medium")) or any(k in t_lower for k in HIGH_IMPACT_KEYWORDS)):
                continue
            raw_date = it.get("date", "")
            if not raw_date:
                continue
            try:
                dt_obj = datetime.fromisoformat(raw_date.replace("Z", "+00:00")).astimezone(ET)
            except Exception:
                logger.warning("econ calendar date parse failed: %r", raw_date)
                continue

            kr_name = ECON_TITLE_KR.get(title)
            if not kr_name:
                for spk_k, spk_v in FED_SPEAKERS.items():
                    if spk_k in t_lower:
                        kr_name = f"연준 {spk_v['name']} 연설/발언"
                        break
            if not kr_name:
                for spk_k, spk_v in {"lagarde": "ECB 라가르드 총재", "ueda": "일본은행 우에다 총재"}.items():
                    if spk_k in t_lower:
                        kr_name = f"{spk_v} 연설/발언"
                        break
            if not kr_name:
                kr_name = title

            parsed.append({
                "title": kr_name, "title_en": title, "dt": dt_obj, "ts": dt_obj.timestamp(),
                "time": dt_obj.strftime("%H:%M ET"), "impact": impact, "country": it.get("country"),
                "forecast": (it.get("forecast") or "").strip(), "previous": (it.get("previous") or "").strip(),
                "actual": (it.get("actual") or "").strip()
            })
        _ECON_NEG_CACHE.pop(_neg_key, None)
        return _dedupe_econ_events(parsed)
    except Exception:
        logger.exception("econ calendar fetch failed: %s", _neg_key)
        _ECON_NEG_CACHE[_neg_key] = time.time() + 60.0
        return None


def _yahoo_index(sym):
    """Yahoo 지수 전일 대비 등락률 (닛케이·항셍·DAX·FTSE용)."""
    try:
        r = _http().get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d&range=1d",
                         headers=HEADERS, timeout=4)
        meta = ((r.json().get("chart", {}).get("result") or [{}])[0] or {}).get("meta") or {}
        px = num(meta.get("regularMarketPrice"))
        prev = num(meta.get("chartPreviousClose") or meta.get("previousClose"))
        if px is None or prev is None or prev == 0:
            return None
        return {"price": px, "pct": round((px - prev) / prev * 100, 2)}
    except Exception:
        logger.warning("yahoo index fetch failed: %s", sym, exc_info=True)
        return None


def _eu_asia_events(now_et, peek_only=False):
    """전날 15:00 ET ~ 당일 11:30 ET 구간의 유럽·아시아 고영향 이벤트
    (밤사이 일본 지표·유럽 오전 일정·11:30 전 ECB/BoJ 일정)."""
    try:
        if peek_only:
            evs = _cache_peek("econ_events_eu_asia", max_age=1800)
        else:
            evs = cached("econ_events_eu_asia", 900, lambda: fetch_global_econ_calendar(("EUR", "JPY", "CNY", "GBP")))
    except Exception:
        return []
    if not evs:
        return []
    start = (now_et - timedelta(days=1)).replace(hour=15, minute=0, second=0, microsecond=0)
    end = now_et.replace(hour=11, minute=30, second=0, microsecond=0)
    out = []
    for it in evs:
        dt = it.get("dt")
        if dt and start <= dt <= end:
            out.append({"time": dt.strftime("%H:%M"),
                        "title": it.get("title") or it.get("title_en") or "",
                        "country": it.get("country"), "_ts": it.get("ts") or dt.timestamp()})
    out = sorted(out, key=lambda x: x["_ts"])[:6]
    for e in out:
        e.pop("_ts", None)
    return out


def _overnight_cause(all_leaders, gap, idx):
    """밤사이 움직임 원인 (2026-10-28 James 요청: 오를 때·떨어질 때 이유 표시).
    주도주 |등락| ≥3% + 헤드라인이 있으면 절대값 순 최대 2건,
    없으면 ES 갭 ±0.5% 이상이고 같은 방향 해외 지수가 ±1% 이상일 때 1건
    (2026-11-02 수정: 항셍 +0.4% 같은 자잘한 동반 움직임은 원인으로 찍지 않음).
    해당 없으면 None — 없는 원인을 지어서 표시하지 않는다."""
    try:
        drivers = [l for l in all_leaders if abs(l["pct"]) >= 3.0]
        drivers.sort(key=lambda l: -abs(l["pct"]))
        if drivers:
            return {"kind": "leaders", "drivers": drivers[:2]}
        if gap is not None and abs(gap) >= 0.5:
            overseas = [i for i in idx.values() if abs(i["pct"]) >= 1.0]
            same = [i for i in overseas if (i["pct"] >= 0) == (gap >= 0)]
            if same:
                same.sort(key=lambda i: -abs(i["pct"]))
                top = same[0]
                return {"kind": "overseas", "name": top["name"], "pct": top["pct"]}
    except Exception:
        logger.debug("suppressed exception at line 1974", exc_info=True)
    return None


def _build_overnight(now_et, es_price, deadline=None, es_prev=None):
    """장전 스트립용 밤사이 요약. 평일 00:00~11:30 ET에만 반환 (이후 None → 프론트 숨김).
    지수는 120초 캐시 + 병렬 조회로 폴링 비용을 묶는다."""
    if now_et.weekday() >= 5 or _is_market_holiday(now_et) \
            or (now_et.hour * 60 + now_et.minute) >= 690:
        return None
    # 공유 데드라인: 개별 timeout(5초) 순차 대기가 요청 예산(8.5초)을
    # 넘기지 않게 남은 시간 안에서만 기다리고, 모자라면 섹션을 비운다.
    if deadline is None:
        deadline = time.time() + 6.0

    def _remain(cap=5.0):
        return max(0.0, min(cap, deadline - time.time()))

    idx = {}
    specs = [("nikkei", "^N225", "닛케이"), ("hangseng", "^HSI", "항셍"),
             ("dax", "^GDAXI", "DAX"), ("ftse", "^FTSE", "FTSE")]
    # 지수·주도주·기준가·이벤트를 한 번에 병렬 제출한다 (2단계 순차 제출이면
    # 앞 단계 대기가 뒷 단계 타임아웃 여유를 잡아먹는다). 동기 호출
    # (_yahoo_prev_ref·_leader_headline·_eu_asia_events)도 풀에 올려
    # 결과 대기를 공유 데드라인으로 캡한다 — 내부 타임아웃(3.5~5초)이
    # 잔여 시간보다 길어도 응답 예산을 넘기지 않는다.
    _pre = (now_et.hour * 60 + now_et.minute) < 570

    def _await(fut):
        try:
            return fut.result(timeout=_remain()) if fut and _remain() > 0 else None
        except Exception:
            return None

    # 제출 절약: 신선한 캐시(TTL 내)는 풀 제출 없이 바로 쓴다 — 폴링마다
    # 16개를 올리면 ext 풀 세마포어를 상시 점유해 다른 조회가 스킵된다.
    # 데드라인이 이미 소진됐으면 제출 자체를 막고 낡은 캐시만 표시한다
    # (결과를 기다릴 수 없는 백그라운드 호출은 낭비 + 풀 점유).
    def _cached_or_submit(key, ttl, fn):
        hit = _cache_peek(key, max_age=ttl)
        if hit is not None:
            return ("val", hit)
        if _remain() <= 0.2:
            return ("val", _cache_peek(key, max_age=max(300.0, ttl * 10)))
        return ("fut", _ext_submit(cached, key, ttl, fn))

    def _resolve(item):
        if not item:
            return None
        kind, payload = item
        return payload if kind == "val" else _await(payload)

    futs = {}
    lfuts = {}
    f_prev = f_events = None
    try:
        futs = {key: _cached_or_submit(f"yahoo_idx:{sym}", 120, lambda s=sym: _yahoo_index(s))
                for key, sym, _n in specs}
        lfuts = {sym: _cached_or_submit(f"yahoo_leader:{'pre' if _pre else 'rth'}:{sym}", 120,
                                        lambda s=sym, p=_pre: _yahoo_leader(s, premarket=p))
                 for sym, _n in LEADER_SYMBOLS}
        # 기준가·이벤트도 내부 캐시 키로 먼저 본다 (제출 없이 히트 가능)
        # es_price가 없으면 갭을 계산할 수 없어 기준가 조회 자체가 낭비다
        if not es_price:
            f_prev = ("val", None)
        elif es_prev:
            # ES 카드 기준가(캔들 정산 구간 우선)를 그대로 쓴다 —
            # Yahoo previousClose 누락 시 갭이 None으로 빠지는 것 방지.
            f_prev = ("val", es_prev)
        else:
            _prev_hit = _cache_peek("yahoo-prev:ES=F", max_age=300)
            f_prev = ("val", _prev_hit) if _prev_hit is not None else (
                ("fut", _ext_submit(_yahoo_prev_ref, "ES=F")) if _remain() > 0.2
                else ("val", _cache_peek("yahoo-prev:ES=F", max_age=3000)))
        _ev_hit = _cache_peek("econ_events_eu_asia", max_age=900)
        if _ev_hit is not None or _remain() <= 0.2:
            # _eu_asia_events는 캐시 원본을 가공하므로 히트 시에도 가공은
            # 필요하지만, peek 직후 캐시가 만료·퇴출되면 cached()가 동기
            # RSS 조회로 떨어진다 — peek_only로 캐시만 보게 강제한다.
            f_events = ("val", _eu_asia_events(now_et, peek_only=True) if _ev_hit is not None else [])
        else:
            f_events = ("fut", _ext_submit(_eu_asia_events, now_et))
    except Exception:
        logger.exception("overnight submit failed")

    try:
        for key, _sym, name in specs:
            q = _resolve(futs.get(key))
            if q:
                idx[key] = {"name": name, "pct": q["pct"]}
    except Exception:
        logger.exception("overnight index fetch failed")
    gap = None
    try:
        prev = _resolve(f_prev)
        if es_price and prev:
            gap = round((es_price - prev) / prev * 100, 2)
            if abs(gap) > 20:  # 기준가 오조회 시(2026-10-28 "ES"=Eversource $67.55) 쓰레기 표시 방지
                gap = None
    except Exception:
        logger.debug("suppressed exception in overnight gap", exc_info=True)
    all_leaders = []
    try:
        # 09:30 이후에는 장전 기준(regularMarketPrice=현재가)이 등락을
        # ~0%로 만들어 주도주 표시가 죽으므로 정규장 기준으로 전환한다.
        _cand = []
        for sym, name in LEADER_SYMBOLS:
            q = _resolve(lfuts.get(sym))
            if q and abs(q["pct"]) >= 1.0:
                _cand.append((sym, name, q))
        # 헤드라인도 병렬 제출 + 데드라인 캡 (종목별 순차 동기 호출 금지).
        # 표시는 2건뿐이라 등락 큰 순 최대 6건만 조회한다 — 10종목 전부
        # ±1%인 날 헤드라인 10개 제출이 ext 풀을 포화시키는 것 방지.
        _cand.sort(key=lambda x: abs(x[2]["pct"]), reverse=True)
        _cand = _cand[:6]
        # 헤드라인은 _HL_CACHE(네거티브 포함)를 직접 선확인한다. 바깥
        # cached("leader_hl:...") 래퍼는 None을 저장하지 못해 뉴스 없는
        # 종목은 _cache_peek가 매번 실패하고 폴링마다 풀에 제출됐다.
        _hfuts = {}
        for sym, name, _q in _cand:
            _hit, _val = _leader_headline_peek(sym, "12h", max_age_h=12)
            if _hit:
                _hfuts[sym] = ("val", _val)
            elif _remain() <= 0.2:
                _hfuts[sym] = ("val", None)
            else:
                _hfuts[sym] = ("fut", _ext_submit(_leader_headline, sym, [name], "12h", 12))
        for sym, name, q in _cand:
            hl = _resolve(_hfuts.get(sym))
            if hl:
                all_leaders.append({"sym": sym, "name": name, "pct": q["pct"],
                                    "title": hl["title"], "source": hl["source"]})
    except Exception:
        all_leaders = []
    leaders = all_leaders[:2]
    cause = _overnight_cause(all_leaders, gap, idx)
    return {"asia": [idx[k] for k in ("nikkei", "hangseng") if k in idx],
            "europe": [idx[k] for k in ("dax", "ftse") if k in idx],
            "es_gap_pct": gap,
            "events": _resolve(f_events) or [],
            "leaders": leaders, "cause": cause}


# ── 야간 ES 거래량 게이지 (2026-11-19 James 요청: RSI처럼 많음/평균/적음 표시) ──
# A-2 문제(밤 방향이 장 열리고 뒤집힘)의 배경: 밤 거래량이 적으면 갭이 얇아서 뒤집히기 쉽다.
# 지표 = 야간 총 거래량(전일 18:00~현재, 계약). 기준 = 최근 완료된 밤들의 평균 (적응형, 고정 숫자 아님).
# 페이스 = 야간 창(18:00→09:30, 930분) 경과 비율로 최종 거래량을 예상해 평균과 비교한다.
_OVN_VOL_WIN_MIN = 930.0  # 야간 세션 길이 (18:00→09:30)
_OVN_VOL_MIN_BARS = 10    # 유효한 밤으로 인정할 최소 봉 수 (주말 공백 제외용)
_OVN_VOL_MIN_VOL = 10000  # 유효한 밤으로 인정할 최소 거래량 (계약, 주말 공백 제외용)


def _yahoo_es_1m_5d():
    """Yahoo ES=F 1분봉 5일치 (야간 거래량 기준용). 5분 캐시. 반환: [{t, v}] 또는 None."""
    def load():
        try:
            r = _http().get("https://query1.finance.yahoo.com/v8/finance/chart/ES=F?interval=1m&range=5d&includePrePost=true",
                             headers=HEADERS, timeout=10)
            res = ((r.json().get("chart", {}).get("result") or [{}])[0] or {})
            ts = res.get("timestamp") or []
            vols = (((res.get("indicators", {}) or {}).get("quote") or [{}])[0] or {}).get("volume") or []
            out = []
            for t, v in zip(ts, vols):
                if t is None or v is None:
                    continue
                try:
                    out.append({"t": int(t), "v": float(v)})
                except Exception:
                    continue
            return out or None
        except Exception:
            logger.warning("yahoo ES 1m fetch failed", exc_info=True)
            return None
    return cached("yahoo_es_1m_5d", 300, load)


def _ovn_night_key(ts):
    """타임스탬프가 속한 야간 세션의 시작 날짜를 반환한다.
    밤 18:00~24:00이면 당일, 00:00~09:30이면 전일. 그 외(정규장 시간)는 None."""
    dt = datetime.fromtimestamp(ts, ET)
    mins = dt.hour * 60 + dt.minute
    if mins >= 1080:  # 18:00~24:00 → 당일 시작
        return dt.date()
    if mins < 570:  # 00:00~09:30 → 전일 시작
        return dt.date() - timedelta(days=1)
    return None


def _vol_fmt(v):
    return f"{v/1e6:.2f}M" if v >= 1e6 else (f"{v/1e3:.1f}K" if v >= 1e3 else f"{v:.0f}")


_VOL_GAUGE_MIN_ELAPSED_MIN = 30.0  # 게이지 판정 최소 경과 시간 (2026-11-20):
# 세션 시작 직후엔 거래량이 하루치로 환산돼 과장됨 (11/20 09:43 RTH +117%).
# 30분 전엔 판정을 보류하고 "집계 중" 표시 (거래량 합계는 그대로 보임).


def _vol_gauge_calc(vol_so_far, avg, frac, session, nights_n, elapsed_min=None):
    """거래량 게이지 공용 계산. ratio = 페이스 예상 최종 거래량 / 최근 평균.
    라벨은 알림 문구 형태 (평소보다 많음/적음).
    elapsed_min < 30이면 페이스 예상이 불안정해서 판정 보류 ("집계 중", ratio None)."""
    projected = vol_so_far / frac if frac < 1.0 else vol_so_far
    ratio = (projected / avg) if avg else None
    if elapsed_min is not None and elapsed_min < _VOL_GAUGE_MIN_ELAPSED_MIN:
        label, tone = "집계 중", "flat"
        ratio = None
    elif ratio is None:
        label, tone = "기준 수집 중", "flat"
    elif ratio < 0.8:
        label, tone = "평소보다 적음", "quiet"
    elif ratio < 1.2:
        label, tone = "평소 수준", "avg"
    elif ratio < 1.6:
        label, tone = "평소보다 많음", "busy"
    else:
        label, tone = "평소보다 매우 많음", "hot"
    return {
        "session": session,
        "vol_so_far": int(round(vol_so_far)),
        "vol_fmt": _vol_fmt(vol_so_far),
        "projected": int(round(projected)),
        "projected_fmt": _vol_fmt(projected),
        "avg": int(round(avg)) if avg else None,
        "avg_fmt": _vol_fmt(avg) if avg else None,
        "ratio": round(ratio, 2) if ratio is not None else None,
        "pct": int(round((ratio - 1.0) * 100)) if ratio is not None else None,
        "label": label, "tone": tone, "nights": nights_n,
        "frac": round(frac, 2),
    }


def _overnight_vol_gauge(es_candles, now_et):
    """야간 ES 총 거래량 게이지. 반환 dict 또는 None.
    - vol_so_far: 진행 중 밤의 현재까지 총 거래량 (Schwab ES 캔들 우선, 실패 시 Yahoo)
    - avg: 최근 완료된 밤들의 평균 총 거래량 (Yahoo 5일, 최소 2밤)
    - projected: 페이스로 환산한 최종 예상 거래량, ratio = projected / avg"""
    try:
        if now_et is None:
            now_et = datetime.now(ET)
        # 진행 중 밤의 시작 (18:00 이후면 당일 18:00, 그 외 전일 18:00)
        if (now_et.hour * 60 + now_et.minute) >= 1080:
            night_start = ET.localize(datetime(now_et.year, now_et.month, now_et.day, 18, 0, 0))
        else:
            prev = now_et.date() - timedelta(days=1)
            night_start = ET.localize(datetime(prev.year, prev.month, prev.day, 18, 0, 0))
        night_start_ts = int(night_start.timestamp())
        now_ts = int(now_et.timestamp())
        elapsed_min = max(0.0, (now_ts - night_start_ts) / 60.0)
        frac = min(elapsed_min / _OVN_VOL_WIN_MIN, 1.0)
        if frac <= 0:
            return None

        # 현재까지 거래량 — Schwab ES 캔들 우선
        vol_so_far = None
        if es_candles:
            # get_overnight_session은 전일 18:00~당일 09:30 고정이라 저녁
            # 시간대(18:30~자정)에는 어젯밤 전체가 섞인다. 진행 중 밤
            # 구간(night_start~now)으로 직접 자른다.
            _bars = [c for c in es_candles if night_start_ts <= c["t"] <= now_ts]
            if _bars:
                vol_so_far = sum(c.get("v") or 0 for c in _bars)
        y5 = _yahoo_es_1m_5d()
        if vol_so_far is None and y5:
            vol_so_far = sum(c["v"] for c in y5 if night_start_ts <= c["t"] <= now_ts)
        if vol_so_far is None or vol_so_far <= 0:
            return None

        # 기준: 최근 완료된 밤들의 평균 (Yahoo 5일)
        avg = None
        nights_n = 0
        if y5:
            nights = {}
            for c in y5:
                k = _ovn_night_key(c["t"])
                if k is None:
                    continue
                nights.setdefault(k, []).append(c)
            totals = []
            cur_key = night_start.date()
            for k in sorted(nights):
                if k == cur_key:
                    continue  # 진행 중 밤은 평균에서 제외
                if k.weekday() == 6:
                    continue  # 일요일 밤 제외 (2026-11-20): 일요일 18:00→월요일 09:30
                    # 세션은 짧고 조용해서(570봉·168K) 평일 밤 기준을 끌어내림.
                    # 평일 밤(~295K)만으로 평균을 내야 "많음" 판정이 정확해짐.
                bars = nights[k]
                tot = sum(c["v"] for c in bars)
                if len(bars) >= _OVN_VOL_MIN_BARS and tot >= _OVN_VOL_MIN_VOL:
                    totals.append(tot)
            if len(totals) >= 2:
                avg = sum(totals) / len(totals)
                nights_n = len(totals)

        return _vol_gauge_calc(vol_so_far, avg, frac, "overnight", nights_n, elapsed_min=elapsed_min)
    except Exception:
        return None


_RTH_VOL_WIN_MIN = 390.0  # 정규장 세션 길이 (09:30→16:00)
_RTH_VOL_MIN_BARS = 30    # 유효한 정규장으로 인정할 최소 봉 수 (휴장일 제외용)
_RTH_VOL_MIN_VOL = 100000  # 유효한 정규장으로 인정할 최소 거래량 (계약, 휴장일 제외용)


def _rth_vol_gauge(es_candles, now_et):
    """본장(정규장) ES 총 거래량 게이지. 반환 dict 또는 None.
    - vol_so_far: 당일 09:30~현재 정규장 총 거래량 (Schwab ES 캔들 우선, 실패 시 Yahoo)
    - avg: 최근 완료된 정규장들의 평균 총 거래량 (Yahoo 5일, 최소 2일)
    - projected: 페이스로 환산한 최종 예상 거래량, ratio = projected / avg"""
    try:
        if now_et is None:
            now_et = datetime.now(ET)
        mins = now_et.hour * 60 + now_et.minute
        if mins < 570:
            return None  # 정규장 전 — 야간 게이지를 쓴다
        if now_et.weekday() >= 5 or _is_market_holiday(now_et):
            # 주말·휴장일 prior_rth: 전일 전체 거래량을 당일 경과 비율로
            # 나누면 수십 배로 부풀려진다. 게이지를 표시하지 않는다.
            return None
        rth_start = ET.localize(datetime(now_et.year, now_et.month, now_et.day, 9, 30, 0))
        rth_start_ts = int(rth_start.timestamp())
        now_ts = int(now_et.timestamp())
        elapsed_min = max(0.0, (now_ts - rth_start_ts) / 60.0)
        # 세션 길이는 그날 마감 기준 (조기폐장일 210분) — 390 고정이면
        # 진행률을 절반으로 오인해 예상 거래량을 과대 환산한다
        _win_min = max(30.0, _market_close_min(now_et) - 570)
        frac = min(elapsed_min / _win_min, 1.0)
        if frac <= 0:
            return None

        # 현재까지 거래량 — Schwab ES 캔들 우선
        vol_so_far = None
        if es_candles:
            bars, _is_prior, _ = get_rth_session(es_candles, now_et)
            if bars and not _is_prior:
                vol_so_far = sum(c.get("v") or 0 for c in bars)
            # 평일 09:30 직후 첫 봉 전(is_prior)이면 전일 거래량을
            # 당일 것으로 잡지 않는다 — 아래 Yahoo 당일 구간으로 폴백
        y5 = _yahoo_es_1m_5d()
        if vol_so_far is None and y5:
            # 마감 후(16:05~17:59 등) 폴백이면 now_ts까지 합산해 시간외
            # 거래량이 정규장 거래량에 섞인다. 그날 마감 시각으로 캡한다.
            _close_ts = rth_start_ts + int(_win_min * 60)
            vol_so_far = sum(c["v"] for c in y5
                             if rth_start_ts <= c["t"] <= now_ts and c["t"] < _close_ts)
        if vol_so_far is None or vol_so_far <= 0:
            return None

        # 기준: 최근 완료된 정규장들의 평균 (Yahoo 5일)
        avg = None
        days_n = 0
        if y5:
            days = {}
            for c in y5:
                dt = datetime.fromtimestamp(c["t"], ET)
                m = dt.hour * 60 + dt.minute
                if not (570 <= m < _market_close_min(dt.date())):
                    continue  # 그날 정규장 봉만 (조기폐장일 시간외 제외)
                days.setdefault(dt.date(), []).append(c)
            totals = []
            today = now_et.date()
            for k in sorted(days):
                if k == today:
                    continue  # 진행 중 당일은 평균에서 제외
                if _market_close_min(k) < 960:
                    continue  # 조기폐장일은 짧아 평균을 끌어내리므로 제외
                bars = days[k]
                tot = sum(c["v"] for c in bars)
                if len(bars) >= _RTH_VOL_MIN_BARS and tot >= _RTH_VOL_MIN_VOL:
                    totals.append(tot)
            if len(totals) >= 2:
                avg = sum(totals) / len(totals)
                days_n = len(totals)
        if avg and _win_min < _RTH_VOL_WIN_MIN:
            # 조기폐장일: avg는 390분 정규장 평균이라 반나절 예상치를
            # 하루치와 비교하면 ratio가 절반으로 나온다. 세션 길이
            # 비례로 정규화해 분당 페이스 기준으로 비교한다.
            avg = avg * (_win_min / _RTH_VOL_WIN_MIN)

        return _vol_gauge_calc(vol_so_far, avg, frac, "rth", days_n, elapsed_min=elapsed_min)
    except Exception:
        return None


def _session_vol_gauge(es_candles, session_mode, now_et):
    """CVD 카드 세션에 맞는 거래량 게이지. session_mode가 야간이면 야간, 정규장이면 본장."""
    if not session_mode:
        return None
    if session_mode.startswith("overnight"):
        return _overnight_vol_gauge(es_candles, now_et)
    if session_mode.startswith("rth") or session_mode == "prior_rth":
        return _rth_vol_gauge(es_candles, now_et)
    return None


# ── 시장 주도주 뉴스 감시 (2026-10-27 James 요청: 방향 필터) ──
# Mag7 + AI·반도체 주도주. 장전 플래그(브리핑/스트립)와 장중 텔레그램 트리거가 공유.
LEADER_SYMBOLS = [("NVDA", "엔비디아"), ("AVGO", "브로드컴"), ("MSFT", "마이크로소프트"),
                  ("META", "메타"), ("GOOGL", "알파벳"), ("AMZN", "아마존"),
                  ("AAPL", "애플"), ("TSLA", "테슬라"), ("TSM", "TSMC"), ("AMD", "AMD")]
# 영문 뉴스 검색용 회사명 (한글명은 영문 피드와 매칭이 안 됨)
LEADER_EN_NAMES = {"NVDA": "NVIDIA", "AVGO": "Broadcom", "MSFT": "Microsoft",
                   "META": "Meta", "GOOGL": "Alphabet", "AMZN": "Amazon",
                   "AAPL": "Apple", "TSLA": "Tesla", "TSM": "TSMC", "AMD": "AMD"}


def _yahoo_leader(sym, premarket=False):
    """개별 종목 등락률. 장전에는 장전 1분봉 마지막 가격 vs 어제 종가,
    장중에는 정규가 vs 전일 종가. 장전가를 못 구하면 None을 반환한다 —
    어제 종가를 현재가로 써서 어제 상승률을 장전 등락으로 띄우는 함정을 피한다
    (2026-10-28 AVGO +4.0% 오표시 교훈: Yahoo 메타 preMarketPrice가 비어 있음)."""
    try:
        if premarket:
            r = _http().get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1m&range=1d&includePrePost=true",
                             headers=HEADERS, timeout=4)
            res = ((r.json().get("chart", {}).get("result") or [{}])[0] or {})
            meta = res.get("meta") or {}
            # 기준가 순서 (2026-12-23 실조회 확인): intraday 메타의
            # previousClose는 직전 세션 종가다 (장 마감 후 조회에서
            # previousClose=전일 종가, regularMarketPrice=당일 종가로
            # 확인). 장전에는 previousClose가 어제 종가라 1순위.
            # regularMarketPrice는 장전 중 어제 종가지만 조회가 개장
            # 직후로 밀리면 현재가가 돼 등락이 ~0%로 죽으므로 2순위.
            # chartPreviousClose는 차트 구간 시작 직전 종가라 range
            # 창이 어제 세션으로 잡히는 새벽 조회에서 그저께 종가가
            # 될 수 있어 쓰지 않는다 (AVGO 오표시와 같은 함정).
            ref = num(meta.get("previousClose")
                      or meta.get("regularMarketPrice"))
            _closes = (((res.get("indicators", {}) or {}).get("quote") or [{}])[0] or {}).get("close") or []
            _stamps = res.get("timestamp") or []
            px = px_ts = None
            for _i in range(len(_closes) - 1, -1, -1):
                if _closes[_i] is not None:
                    px = _closes[_i]
                    px_ts = _stamps[_i] if _i < len(_stamps) else None
                    break
            if px is None or ref is None or ref == 0:
                return None
            # 마지막 봉이 오늘(ET) 봉이 아니면 어제 세션 데이터다 —
            # 어제 등락을 장전 등락으로 띄우지 않게 버린다.
            if px_ts is not None:
                _today = datetime.now(ET).date()
                if datetime.fromtimestamp(px_ts, ET).date() != _today:
                    return None
            return {"price": px, "pct": round((px - ref) / ref * 100, 2)}
        r = _http().get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d&range=1d",
                         headers=HEADERS, timeout=4)
        meta = ((r.json().get("chart", {}).get("result") or [{}])[0] or {}).get("meta") or {}
        prev = num(meta.get("chartPreviousClose") or meta.get("previousClose"))
        px = num(meta.get("regularMarketPrice"))
        if px is None or prev is None or prev == 0:
            return None
        return {"price": px, "pct": round((px - prev) / prev * 100, 2)}
    except Exception:
        logger.warning("yahoo leader fetch failed: %s", sym, exc_info=True)
        return None


_HL_CACHE = {}  # (sym, window, max_age_h) -> (만료시각, 헤드라인 또는 None)
_HL_CACHE_LOCK = threading.Lock()
_HL_CACHE_TTL = 600.0
_HL_ERR_TTL = 90.0   # 조회 오류는 '뉴스 없음'과 분리해 짧게만 캐시
_HL_KEY_LOCKS = {}   # single-flight: 같은 키 동시 미스 시 RSS 1회만


_LEADER_HEADLINE_MAX_AGE_H = 2  # 가격 알람 헤드라인 신선도 기준(시간) — 조회·문구 공유


def _leader_headline(sym, names, window="2h", max_age_h=2):
    """해당 종목 관련 헤드라인 1건 (Google News RSS). 발행 시각(pubDate)을
    파싱해 max_age_h보다 오래된 뉴스는 제외한다 (감사 사소 3 — 어제 뉴스로
    오늘 등락을 설명하는 알람 방지). 반환에 age_h 포함.
    None 결과도 10분 네거티브 캐시한다 — cached()는 None을 저장하지 않아
    뉴스 없는 ±1% 종목에 폴링마다 RSS를 반복 호출하던 문제 방지."""
    _ck = (sym, window, max_age_h)
    with _HL_CACHE_LOCK:
        _hit = _HL_CACHE.get(_ck)
        _klock = _HL_KEY_LOCKS.setdefault(_ck, threading.Lock())
    if _hit and time.time() < _hit[0]:
        return _hit[1]
    # single-flight: 키별 락 안에서 캐시를 재확인해 동시 미스가 같은
    # 종목 RSS를 중복 호출하지 않게 한다 (대기자는 리더 결과를 공유).
    with _klock:
        with _HL_CACHE_LOCK:
            _hit = _HL_CACHE.get(_ck)
        if _hit and time.time() < _hit[0]:
            return _hit[1]
        _res, _is_err = _leader_headline_fetch(sym, names, window, max_age_h)
        with _HL_CACHE_LOCK:
            while len(_HL_CACHE) > 64:
                _HL_CACHE.pop(next(iter(_HL_CACHE)))
            _HL_CACHE[_ck] = (time.time() + (_HL_ERR_TTL if _is_err else _HL_CACHE_TTL), _res)
        return _res


def _leader_headline_peek(sym, window="2h", max_age_h=2):
    """네거티브 캐시 포함 선확인. (히트 여부, 값) — 히트인데 None이면
    '뉴스 없음'이 캐시된 상태라 제출 자체가 낭비다. 바깥 cached()
    래퍼는 None을 저장하지 못해 이 구분을 못 한다."""
    with _HL_CACHE_LOCK:
        _hit = _HL_CACHE.get((sym, window, max_age_h))
    if _hit and time.time() < _hit[0]:
        return True, _hit[1]
    return False, None


def _leader_headline_fetch(sym, names, window="2h", max_age_h=2):
    try:
        en = LEADER_EN_NAMES.get(sym)
        terms = [sym] + ([en] if en else list(names))
        q = "%20OR%20".join(t.replace(" ", "%20") for t in terms)
        url = f"https://news.google.com/rss/search?q=({q})+when:{window}&hl=en-US&gl=US&ceid=US:en"
        r = _http().get(url, headers=HEADERS, timeout=4.0)
        if r.status_code != 200:
            return None, True
        root = ET_xml.fromstring(r.text)
        now_ts = time.time()
        for it in root.findall(".//item"):
            title = it.findtext("title", "")
            source = title.rsplit(" - ", 1)[1] if " - " in title else ""
            title = title.rsplit(" - ", 1)[0] if " - " in title else title
            title = title.strip()
            if not title:
                continue
            if title.startswith("META_") or (title.isupper() and "_" in title):
                continue
            if re_lib.search(r"[A-Z]{2,5}\d{6}[CP]\d{8}", title):
                continue
            age_h = None
            pub = it.findtext("pubDate", "")
            if pub:
                try:
                    from email.utils import parsedate_to_datetime
                    age_h = (now_ts - parsedate_to_datetime(pub).timestamp()) / 3600.0
                except Exception:
                    age_h = None
            if age_h is not None and age_h > max_age_h:
                continue
            return {"title": title, "source": source.strip(),
                    "age_h": round(age_h, 1) if age_h is not None else None}, False
        return None, False
    except Exception:
        logger.exception("leader headline fetch failed: %s", sym)
        return None, True



_LAST_LEADER_TG = {}


def send_telegram_leader_alert(sym, name, pct, hl, spx_p,
                               max_age_h=_LEADER_HEADLINE_MAX_AGE_H, deadline=None):
    """대형주 뉴스 텔레그램. 방향 라벨만 표시하고 매매 권유는 하지 않는다."""
    if _is_market_holiday():
        return {"status": "skipped", "reason": "휴장일"}
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_ids = _tg_chat_ids()
    if not token or not chat_ids:
        return {"status": "error", "reason": "환경변수 누락"}
    arrow = "📈" if pct > 0 else "📉"
    price_str = f"{spx_p:,.2f}" if spx_p else "N/A"
    now_str = datetime.now(ET).strftime("%H:%M")
    if hl:
        direction = "상방 재료" if pct > 0 else "하방 재료"
        src = f" ({hl['source']})" if hl.get("source") else ""
        age = f" · {hl['age_h']:.0f}시간 전" if hl.get("age_h") is not None else ""
        msg = _tg_msg(
            f"{arrow} 대형주 뉴스 · {direction} · {now_str} ET",
            [("종목", f"{sym} ({name}) {pct:+.1f}%"),
             ("뉴스", f"{hl['title']}{src}{age}"),
             ("SPX", price_str)],
        )
    else:
        # 신선한 헤드라인이 없으면 오래된 뉴스를 원인처럼 붙이지 않는다
        # (2026-12-23 NVDA +3.1%에 7시간 전 헤드라인이 붙어 발송됨)
        move = "급등" if pct > 0 else "급락"
        msg = _tg_msg(
            f"{arrow} 대형주 {move} · 원인 미확인 · {now_str} ET",
            [("종목", f"{sym} ({name}) {pct:+.1f}%"),
             ("뉴스", f"최근 {max_age_h:g}시간 내 헤드라인 없음"),
             ("SPX", price_str)],
        )
    results = _tg_send(token, chat_ids, msg, timeout=10, deadline=deadline)
    oks = [r["ok"] for r in results]
    return {"status": "sent" if all(oks) else ("partial" if any(oks) else "error"),
            "results": oks}


def _check_leader_news(spx_p, now_et, budget_sec=7.0):
    """장중 대형주 뉴스 트리거: 종목 ±3% 이상 + 최근 헤드라인 확인 시 발송
    (종목·방향·당일 1회, 원자 선점). 동시 다발 시 최대 3건까지 같은
    사이클에 발송한다 (감사 사소 3). KV 장애 시 메모리 가드로 중복 방지."""
    if budget_sec < 2.5:
        return None  # 선점 없이 다음 사이클 재시도 (핵심 알람 우선)
    sent = []
    # check_shock 전체 예산 보호: 종목별 timeout=5 순차 대기와 헤드라인
    # 동기 호출이 겹치면 크론 응답이 늘어진다. 단계 전체를 예산으로 묶는다.
    _deadline = time.time() + budget_sec

    def _wait(f):
        remain = _deadline - time.time()
        if not f or remain <= 0:
            return None
        try:
            return f.result(timeout=remain)
        except Exception:
            return None

    try:
        # 신선한 캐시는 제출 없이 쓴다 (10종목 매번 풀에 올리는 낭비 제거)
        futs = {}
        quotes = {}
        for sym, _n in LEADER_SYMBOLS:
            _hit = _cache_peek(f"yahoo_leader:rth:{sym}", max_age=120)
            if _hit is not None:
                quotes[sym] = _hit
            else:
                futs[sym] = _ext_submit(cached, f"yahoo_leader:rth:{sym}", 120,
                                        lambda s=sym: _yahoo_leader(s))
        for sym, _n in LEADER_SYMBOLS:
            if sym in futs:
                quotes[sym] = _wait(futs[sym])
        for sym, name in LEADER_SYMBOLS:
            if len(sent) >= 3:
                break
            q = quotes.get(sym)
            if not q or abs(q["pct"]) < 3.0:
                continue
            direction = "up" if q["pct"] > 0 else "down"
            key = f"leader-tg:{now_et.strftime('%Y-%m-%d')}:{sym}:{direction}"
            with _GUARD_LOCK:
                if key in _LAST_LEADER_TG:
                    continue
                _LAST_LEADER_TG[key] = time.time()  # 예약 — 동시 사이클 중복 방지
                _guard_prune_locked(_LAST_LEADER_TG)
            # 헤드라인도 데드라인 안에서만 기다린다 (네거티브/긍정 캐시
            # 히트면 즉시 반환, 미스면 풀에서 백그라운드로 채워짐)
            _hit, hl = _leader_headline_peek(sym, "2h",
                                              max_age_h=_LEADER_HEADLINE_MAX_AGE_H)
            if not _hit:
                hl = _wait(_ext_submit(_leader_headline, sym, [name], "2h",
                                       _LEADER_HEADLINE_MAX_AGE_H))
            if hl and hl.get("age_h") is not None and hl["age_h"] > _LEADER_HEADLINE_MAX_AGE_H:
                hl = None  # 오래된 헤드라인은 원인으로 붙이지 않음
            if not _tg_budget_ok(_deadline):
                _guard_pop(_LAST_LEADER_TG, key)  # 예약 해제 — 다음 사이클 재평가
                break
            claim_val = secrets_lib.token_hex(8)
            claimed = kv_claim(key, 36 * 3600, claim_val,
                               timeout=_tg_claim_timeout(_deadline)) if KV_AVAILABLE else None
            if claimed is False:
                continue
            res = send_telegram_leader_alert(sym, name, q["pct"], hl, spx_p,
                                         max_age_h=_LEADER_HEADLINE_MAX_AGE_H,
                                         deadline=_deadline - 0.8)
            if res.get("status") in ("error", "skipped"):
                # skipped(휴장일 등)도 발송된 게 아니다 — sent로 집계하지
                # 않고 선점을 풀어 다음 기회에 다시 평가한다.
                _guard_pop(_LAST_LEADER_TG, key)
                if claimed:
                    kv_release(key, claim_val,
                               timeout=max(0.3, min(4.0, _deadline - time.time())))
                continue
            if hl:
                # 뉴스 자체 감시 알람과 해시 공유: 같은 헤드라인을 속보로
                # 다시 보내지 않게 선점해 둔다 (실패해도 가격 알람은 유효).
                try:
                    if KV_AVAILABLE:
                        kv_claim(_news_watch_hash_key(sym, hl["title"]), 36 * 3600,
                                 timeout=max(0.3, min(4.0, _deadline - time.time())))
                    _news_watch_hash_mem_add(_news_watch_hash_key(sym, hl["title"]))
                except Exception:
                    logger.warning("leader headline hash claim failed: %s", sym,
                                   exc_info=True)
            sent.append({"symbol": sym, "pct": q["pct"],
                         "headline": hl["title"] if hl else None})
    except Exception:
        logger.exception("leader news check failed")
    return sent or None


# ── 대형주 뉴스 자체 감시 알람 (2026-12-23 James 요청) ──
# 기존 ±3% 가격 알람은 뉴스가 나와도 가격이 안 움직이면 침묵한다.
# James 선호(확실한 알람 한 번 > 자주 오는 알람)에 맞춰 스팸 방지를
# 겹으로 건다:
#   ① 헤드라인 나이 30분 이내만 후보 (발행 시각 확인 불가면 제외)
#   ② 재료성 키워드 필터 통과한 것만 (아래 목록, 보수적으로 유지 —
#      놓치는 것보다 스팸이 더 나쁘다). 헤드라인에 회사명/티커가
#      실제로 등장해야 하고, 넓은 키워드는 회사명 인접 문맥 전용
#      (2026-12-24 무관 기사 오탐 3건 후 추가)
#   ③ 가격 반응 확인 (2026-12-30 James 요청): 헤드라인만으로는
#      보내지 않는다. 발행 후 20분 창 안에서 종목이 시장(SPY) 대비
#      평소 변동(당일 1분봉 실현변동성) 기준을 넘게 움직여야 하고,
#      헤드라인 성격(호재/악재)과 반대 방향 움직임은 제외한다.
#      RSS 지연으로 헤드라인이 15분쯤 늦게 도착하는 경우가 있어
#      1분봉으로 발행 시점부터 소급 측정한다. 미확인 후보는 해시·
#      쿨다운을 선점하지 않고 다음 사이클에 재평가한다 (30분 창
#      만료 시 자연 소멸). 거래정지·파산만 가격 확인 생략 — 정지
#      중에는 가격이 안 움직여 확인 자체가 불가능하고, 파산은
#      확정 사건이라 기다릴 이유가 없다. 실적·가이던스는 확정
#      재료라 기준을 낮춰 확인한다.
#   ④ 같은 헤드라인 해시 KV 원자 선점 (가격 알람과 해시 공유)
#   ⑤ 종목당 2시간 쿨다운, 사이클당 최대 2건
#      (단, 실적·가이던스 변경·거래정지·파산은 쿨다운 우회)
# 장 마감 후 차단은 _tg_send 게이트, 휴장일은 여기서도 차단한다.
# check_shock가 정규장만 도므로 장전 뉴스는 개장 직후 30분 안에 든
# 것만 잡힌다 (새벽 뉴스는 기존 장전 브리핑 몫).
_NEWS_WATCH_MAX_AGE_SEC = 30 * 60
_NEWS_WATCH_COOLDOWN_SEC = 2 * 3600
_NEWS_WATCH_MAX_PER_CYCLE = 2
_NEWS_WATCH_REACT_WINDOW_SEC = 20 * 60  # 발행 후 가격 반응 측정 창
_NEWS_WATCH_REACT_K = 2.5        # 평소 변동(창 길이로 스케일) 배수
_NEWS_WATCH_REACT_K_PRIO = 1.8   # 실적·가이던스 등 확정 재료
_NEWS_WATCH_REACT_FLOOR = 0.35   # 시장 대비 최소 움직임 (%p)
_NEWS_WATCH_REACT_FLOOR_PRIO = 0.25
_NEWS_WATCH_REACT_CAP = 0.9      # 변동성 큰 종목 기준 상한 (%p)
_NEWS_WATCH_CACHE_TTL = 240.0   # 크론 5분 주기보다 짧게 — 매 사이클 신선 조회
_NEWS_WATCH_ERR_TTL = 90.0

# 재료성 키워드 패턴 (영문 헤드라인 기준). 실적·가이던스·대형 계약·
# 규제 승인/조사/소송·등급변경·수출규제·인수합병·리콜·파업·경영진
# 교체·거래정지처럼 주가를 실제로 움직이는 사건만.
# 설계 원칙 두 가지 (2026-12-23 교차 검증 반영):
#  ① 동사형 변형(acquires/upgrades/recalls/probes, "raises its
#     outlook")을 어간 패턴으로 잡는다 — 헤드라인은 3인칭 동사형이
#     대부분이라 원형만으로는 정작 중요한 뉴스가 조용해진다.
#  ② 넓은 단어(contract/earnings/approved/price target/strike)는
#     단독으로 쓰지 않고 문맥을 붙인다 — "contract manufacturer",
#     "earnings preview", "strike price" 같은 일상 기사 오탐 방지.
#     James 원칙: 확실한 알람 한 번 > 자주 오는 알람.
_NEWS_WATCH_PATTERNS = (
    # 실적·가이던스 (bare "earnings"/"guidance"는 preview 기사 오탐)
    r"(?:beats?|misses|tops?|topped|exceeds?|falls? short of)"
    r" (?:\w+ )?(?:estimates|expectations)",
    r"earnings (?:beat|miss|surprise)",
    r"(?:raises?|raised|lowers?|lowered|cuts?|cut|slashes?|slashed|"
    r"withdraws?|withdrew|reaffirms?|issues?|issued)"
    r" (?:its |the |full-year |fy\d* )?(?:outlook|guidance|forecast)",
    r"(?:outlook|guidance) (?:raise|raised|cut|lowered|withdrawn)",
    r"profit warning",
    # 대형 계약·수주 (bare "contract"는 contract manufacturer 오탐)
    r"(?:wins?|won|awarded|lands?|landed|secures?|secured|signs?|signed)"
    r" (?:a |an |the |new |major |multi-year |"
    r"\$[\d.]+ ?(?:billion|million) )*(?:contract|order)",
    r"contract (?:win|award)",
    r"supply agreement",
    # 규제 승인·조사·소송 (bare "approved"/"clearance" 제외)
    r"fda (?:approval|approves?|approved|clearance|clears?)",
    r"(?:approved|approval) by (?:the )?fda",
    r"regulatory (?:approval|clearance)",
    # lawsuits/sues/investigation/probe/antitrust/fraud/sanctions/
    # bans on/layoffs는 단독 패턴에서 뺐다 — 아래 _NEWS_WATCH_BROAD
    # 계열에서 회사명 인접 문맥으로만 인정한다 (2026-12-24 오탐:
    # 애플과 무관한 "corporate fraud scheme", MSFT와 무관한 일반
    # "job cuts" 통계, 부모 개인 소송이 속보로 발송됨).
    r"export (?:controls?|restrictions?|ban)",
    r"(?:imposes?|imposed|announces?|announced|new|higher|raises?|"
    r"raised|hikes?) (?:\w+ )?tariffs?",
    # 등급·목표주가 (bare "price target"은 일상 기사 오탐)
    r"(?:upgrades?|upgraded|downgrades?|downgraded)",
    r"(?:raises?|raised|cuts?|cut|lowers?|lowered|hikes?|boosts?|"
    r"increases?) (?:its |the )?(?:price target|target price)",
    r"(?:price target|target price) (?:raise|raised|cut|increase|hike)",
    # 인수합병·자본
    r"(?:acquires?|acquired|acquiring|acquisition|mergers?|merges?|"
    r"merged|takeover|buyout)",
    r"(?:announces?|announced|authorizes?|authorized|expands?|new|"
    r"\$[\d.]+ ?(?:billion|million)) (?:[\w$.,]+ ){0,3}buyback",
    r"(?:raises?|increases?|cuts?|suspends?|suspended) (?:its )?dividend",
    r"dividend (?:increase|cut|hike|suspension)",
    # 운영 사건 (bare "strike"는 strike price 오탐)
    r"(?:recalls?|recalled|recalling)",
    r"(?:workers?|employees?|union|pilots?|drivers?) (?:on )?strike",
    r"(?:goes?|went|going) on strike",
    r"strike at",
    r"striking (?:workers?|employees?)",
    # layoffs/job cuts/cuts N jobs도 회사명 인접 문맥 전용 (위 주석)
    r"(?:trading halt|halts? trading|(?:shares|stock|trading) halted)",
    r"(?:bankruptcy|chapter 11)",
    r"(?:resigns?|resigned|resignation|steps? down|stepping down|"
    r"ousted)",
)
_NEWS_WATCH_KW_RE = re_lib.compile(
    r"\b(?:" + "|".join(_NEWS_WATCH_PATTERNS) + r")\b",
    re_lib.IGNORECASE)
# 최우선 키워드: 종목 2시간 쿨다운 중이라도 보낸다 (실적·가이던스
# 변경·거래정지·파산은 쿨다운에 묻히면 안 되는 사건). 해시 중복
# 방지는 그대로 적용된다.
_NEWS_WATCH_PRIORITY_RE = re_lib.compile(
    r"\b(?:"
    r"(?:beats?|misses|tops?|topped|exceeds?|falls? short of)"
    r" (?:\w+ )?(?:estimates|expectations)"
    r"|earnings (?:beat|miss|surprise)"
    r"|(?:raises?|raised|lowers?|lowered|cuts?|cut|slashes?|slashed|"
    r"withdraws?|withdrew)"
    r" (?:its |the |full-year |fy\d* )?(?:outlook|guidance|forecast)"
    r"|(?:outlook|guidance) (?:raise|raised|cut|lowered|withdrawn)"
    r"|profit warning"
    r"|trading halt|halts? trading|(?:shares|stock|trading) halted"
    r"|bankruptcy|chapter 11"
    r")\b",
    re_lib.IGNORECASE)
# 의견·추천성 기사 제외 (키워드가 있어도 재료가 아님)
_NEWS_WATCH_EXCLUDE_RE = re_lib.compile(
    r"should you|why .* stock|prediction|motley fool|best stocks? to buy|"
    r"stock to buy|analysts? (?:say|expect)|here'?s why|what to know",
    re_lib.IGNORECASE)

# 회사명 별칭: 속보 후보는 헤드라인에 회사명/티커가 실제로 등장해야
# 한다. Google News 검색은 느슨하게 매칭돼 무관한 기사가 피드에
# 섞인다 (2026-12-24 AAPL 피드의 Miami-Dade fraud 기사, MSFT
# 피드의 일반 job cuts 통계가 그대로 발송된 오탐). 별칭은
# 대소문자 구분 매칭 — "meta"/"apple" 같은 일반 명사 소문자
# 표기를 회사로 오인하지 않게. 티커는 대문자 표기만 인정한다.
_NEWS_WATCH_ALIASES = {
    "NVDA": ("NVIDIA", "Nvidia", "NVDA"),
    "AVGO": ("Broadcom", "AVGO"),
    "MSFT": ("Microsoft", "MSFT"),
    "META": ("Meta Platforms", "Meta", "META"),
    "GOOGL": ("Alphabet", "Google", "GOOGL", "GOOG"),
    "AMZN": ("Amazon", "AMZN"),
    "AAPL": ("Apple", "AAPL"),
    "TSLA": ("Tesla", "TSLA"),
    "TSM": ("TSMC", "Taiwan Semiconductor", "TSM"),
    "AMD": ("AMD", "Advanced Micro Devices"),
}
_NEWS_WATCH_ALIAS_RE = {
    sym: re_lib.compile(
        r"\b(?:" + "|".join(re_lib.escape(a) for a in aliases) + r")\b")
    for sym, aliases in _NEWS_WATCH_ALIASES.items()}

# 넓은 키워드: 회사명이 키워드 근처(사이 단어 3개 이내)에 붙은
# 문맥에서만 인정한다. "Microsoft layoffs"/"layoffs at Microsoft"는
# 통과, 회사명과 떨어진 일반 통계·타사 사건은 제외.
_NEWS_WATCH_BROAD_RE = re_lib.compile(
    r"\b(?:investigat(?:es?|ed|ing|ion)|probes?|probed|probing|"
    r"subpoenas?|subpoenaed|antitrust|sanctions?|bans? on|"
    r"layoffs?|job cuts|cutting jobs|cuts? [\d,]+ jobs|"
    r"charged with)\b",
    re_lib.IGNORECASE)
# fraud는 인접만으로는 부족하다 ("Apple supplier fraud scheme"
# 오탐) — 기소/조사 문맥이 같이 있을 때만 인정한다. "Apple fraud"
# 단독 표기는 제외.
_NEWS_WATCH_FRAUD_RE = re_lib.compile(r"\bfraud\b", re_lib.IGNORECASE)
_NEWS_WATCH_FRAUD_CTX_RE = re_lib.compile(
    r"\b(?:charged|charges?|indicted|indictment|accused|alleges?|"
    r"alleged|probe|investigat\w*|sues?|sued|lawsuits?)\b",
    re_lib.IGNORECASE)
# 소송(sues/lawsuit)은 개인의 사소한 소송이 너무 많다 (2026-12-24
# "Washington parent sues Google" 오탐). 규제기관·정부·집단소송·
# 주주 소송 문맥이거나, 회사가 원고인 경우에만 인정한다.
_NEWS_WATCH_SUE_RE = re_lib.compile(
    r"\b(?:sues?|sued|suing|lawsuits?)\b", re_lib.IGNORECASE)
_NEWS_WATCH_SUE_ACTOR_RE = re_lib.compile(
    r"\b(?:class[- ]action|antitrust|SEC|FTC|DOJ|Department of Justice|"
    r"European Commission|EU|attorneys? general|shareholders?|"
    r"investors?|regulators?|government|states?|federal)\b",
    re_lib.IGNORECASE)
_NEWS_WATCH_BROAD_MAX_GAP_WORDS = 3


def _news_watch_alias_spans(sym, title):
    rx = _NEWS_WATCH_ALIAS_RE.get(sym)
    if not rx:
        return []
    return [(m.start(), m.end()) for m in rx.finditer(title)]


def _news_watch_near_alias(title, alias_spans, kw_spans):
    """키워드 구간이 회사명 구간과 단어 3개 이내로 붙어 있는가."""
    for a_start, a_end in alias_spans:
        for k_start, k_end in kw_spans:
            if k_start >= a_end:
                between = title[a_end:k_start]
            elif a_start >= k_end:
                between = title[k_end:a_start]
            else:
                return True  # 구간 겹침
            if len(between.split()) <= _NEWS_WATCH_BROAD_MAX_GAP_WORDS:
                return True
    return False

_NEWS_WATCH_CACHE = {}        # sym -> (만료시각, [헤드라인...])
_NEWS_WATCH_CACHE_LOCK = threading.Lock()
_NEWS_WATCH_KEY_LOCKS = {}    # single-flight
_NEWS_WATCH_HASH_MEM = {}  # 해시 키 -> 기록 시각 (메모리 가드, 삽입순 유지)
# 쿨다운 기준은 KV 키(leader-news-cd:...)다. 메모리는 같은 인스턴스가
# 방금 보낸 경우의 빠른 선체크일 뿐이며, 만료 시각을 KV 선점 시각에
# 맞춰 저장한다 — 메모리만 KV보다 오래 남아 일반 뉴스를 조용히
# 건너뛰는 일이 없게. 재시작/타 인스턴스 발송 시 메모리는 비어 있거나
# 이르므로 KV 선점 판정이 그대로 기준이 된다.
_NEWS_WATCH_CD_MEM = {}       # sym -> 쿨다운 만료 시각 (KV 만료와 정렬)
_NEWS_WATCH_INTRADAY_CACHE = {}  # sym -> (만료시각, data) 45초
_NEWS_WATCH_REACT_DONE = {}      # 해시 -> 만료시각 (창 종료 후 미확인 확정)
_NEWS_WATCH_TITLE_MATCH_MAX = 512  # 키워드 매칭용 제목 길이 상한(자)


def _news_watch_hash_key(sym, title):
    """헤드라인 중복 방지 키. 제목 정규화 후 해시 — 가격 알람과 공유."""
    norm = re_lib.sub(r"[^a-z0-9 ]", " ", (title or "").lower())
    norm = re_lib.sub(r"\s+", " ", norm).strip()
    return f"leader-hl:{sym}:{hashlib.sha1(norm.encode()).hexdigest()[:16]}"


def _news_watch_match_title(title):
    """키워드 매칭용 제목. 실측(2026-12-23) 일반 헤드라인(~100자)
    3개 정규식 합쳐 20~70us로 사이클 전체에서도 수십 ms 수준이라
    매칭 비용 지적은 과장이다. 다만 비정상적으로 긴 RSS 제목이
    와도 비용이 제목 길이에 비례해 늘지 않게 앞부분만 본다 —
    헤드라인 키워드는 사실상 항상 앞 512자 안에 있다."""
    return (title or "")[:_NEWS_WATCH_TITLE_MATCH_MAX]


def _news_watch_material(title, sym):
    """재료성 필터. 세 단계:
    ① 헤드라인에 회사명/티커가 실제로 등장해야 한다 (피드 오탐 차단).
    ② 강한 키워드(실적·계약·등급변경·인수·리콜 등)는 회사명 등장 +
       키워드 존재로 통과.
    ③ 넓은 키워드(fraud/sues/layoffs/조사/제재 등)는 회사명 인접
       문맥·주체 조건까지 만족해야 통과 (위 별칭 블록 주석 참조)."""
    title = _news_watch_match_title(title)
    if not title or _NEWS_WATCH_EXCLUDE_RE.search(title):
        return False
    alias_spans = _news_watch_alias_spans(sym, title)
    if not alias_spans:
        return False
    if _NEWS_WATCH_KW_RE.search(title):
        return True
    broad_spans = [(m.start(), m.end())
                   for m in _NEWS_WATCH_BROAD_RE.finditer(title)]
    if broad_spans and _news_watch_near_alias(title, alias_spans,
                                               broad_spans):
        return True
    fraud_spans = [(m.start(), m.end())
                   for m in _NEWS_WATCH_FRAUD_RE.finditer(title)]
    if (fraud_spans
            and _NEWS_WATCH_FRAUD_CTX_RE.search(title)
            and _news_watch_near_alias(title, alias_spans, fraud_spans)):
        return True
    if _NEWS_WATCH_SUE_RE.search(title):
        if _NEWS_WATCH_SUE_ACTOR_RE.search(title):
            return True
        # 회사가 원고인 소송 ("Apple sues Samsung")은 재료로 본다.
        # 회사가 피고인 개인 소송 ("parent sues Google")은 제외.
        for _a_start, a_end in alias_spans:
            if re_lib.match(r"\s+(?:sues?|is suing)\b",
                            title[a_end:], re_lib.IGNORECASE):
                return True
    return False


def _news_watch_priority(title):
    """최우선 사건(실적·가이던스 변경·거래정지·파산) 여부.
    종목 쿨다운을 우회한다. 재료성 필터를 통과한 제목에만 쓴다."""
    title = _news_watch_match_title(title)
    return bool(title and _NEWS_WATCH_PRIORITY_RE.search(title))


# 가격 확인 생략 사건: 거래정지는 가격이 안 움직여 확인 불가,
# 파산은 확정 사건이라 기다릴 이유가 없다 (2026-12-30 설계).
_NEWS_WATCH_IMMEDIATE_RE = re_lib.compile(
    r"\b(?:trading halt|halts? trading|(?:shares|stock|trading) halted|"
    r"bankruptcy|chapter 11)\b",
    re_lib.IGNORECASE)

# 헤드라인 성격 분류 — 가격 반응 방향 대조용. 양쪽 다 걸리거나
# 어느 쪽도 아니면 중립(방향 무관, 크기만 확인)으로 본다.
_NEWS_WATCH_BEAR_RE = re_lib.compile(
    r"\b(?:misses|missed|falls? short|profit warning|recalls?|recalled|"
    r"investigat\w*|probes?|probed|lawsuits?|sues?|sued|antitrust|"
    r"sanctions?|bans? on|layoffs?|job cuts|downgrades?|downgraded|"
    r"resigns?|resigned|steps? down|ousted|fraud|charged with|"
    r"export (?:controls?|restrictions?|ban)|tariffs?|strike|"
    r"(?:lowers?|lowered|cuts?|cut|slashes?|withdraws?|withdrew)"
    r" (?:its |the |full-year )?(?:outlook|guidance|forecast)|"
    r"(?:outlook|guidance|forecast) (?:cut|lowered|withdrawn)|"
    r"earnings miss|subpoenas?|subpoenaed|"
    r"(?:cuts?|cut|lowers?|lowered) (?:its |the )?"
    r"(?:price target|target price)|"
    r"(?:price target|target price) (?:cut|lowered)|"
    r"(?:cuts?|cut|suspends?|suspended) (?:its )?dividend|"
    r"dividend (?:cut|suspension))\b",
    re_lib.IGNORECASE)
_NEWS_WATCH_BULL_RE = re_lib.compile(
    r"\b(?:beats?|tops?|topped|exceeds?|"
    r"(?:raises?|raised|reaffirms?) (?:its |the |full-year )?"
    r"(?:outlook|guidance|forecast)|"
    r"(?:wins?|won|awarded|lands?|landed|secures?|secured|signs?|signed)"
    r" (?:a |an |the |new |major |multi-year |"
    r"\$[\d.]+ ?(?:billion|million) )*(?:contract|order)|"
    r"fda (?:approval|approves?|approved|clearance|clears?)|"
    r"regulatory (?:approval|clearance)|"
    r"upgrades?|upgraded|buyback|"
    r"(?:outlook|guidance|forecast) (?:raise|raised)|"
    r"(?:raises?|raised|hikes?|boosts?|increases?) (?:its |the )?"
    r"(?:price target|target price)|"
    r"(?:price target|target price) (?:raise|raised|increase|hike)|"
    r"(?:raises?|increases?) (?:its )?dividend|"
    r"dividend (?:increase|hike))\b",
    re_lib.IGNORECASE)


def _news_watch_sentiment(title):
    """헤드라인 성격: +1 호재 / -1 악재 / 0 중립·혼합."""
    title = _news_watch_match_title(title)
    bear = bool(_NEWS_WATCH_BEAR_RE.search(title))
    bull = bool(_NEWS_WATCH_BULL_RE.search(title))
    if bear and not bull:
        return -1
    if bull and not bear:
        return 1
    return 0


def _news_watch_intraday(sym):
    """당일 1분봉 종가 목록 [(ts, close)]와 전일 종가. 실패 시 None.
    가격 반응 소급 측정용 — 후보 종목과 SPY만 조회한다.
    45초 캐시: 같은 사이클/인접 사이클 중복 조회 방지 (크론 1분
    주기라 다음 사이클엔 대체로 새로 조회된다)."""
    with _NEWS_WATCH_CACHE_LOCK:
        _hit = _NEWS_WATCH_INTRADAY_CACHE.get(sym)
    if _hit and time.time() < _hit[0]:
        return _hit[1]
    try:
        r = _http().get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
            "?interval=1m&range=1d",
            headers=HEADERS, timeout=2.5)
        res = ((r.json().get("chart", {}).get("result") or [{}])[0] or {})
        meta = res.get("meta") or {}
        closes = (((res.get("indicators", {}) or {}).get("quote")
                   or [{}])[0] or {}).get("close") or []
        stamps = res.get("timestamp") or []
        bars = [(stamps[i], closes[i]) for i in range(min(len(stamps),
                                                          len(closes)))
                if closes[i] is not None]
        if not bars:
            return None
        prev = num(meta.get("chartPreviousClose")
                   or meta.get("previousClose"))
        data = {"bars": bars, "prev_close": prev}
        with _NEWS_WATCH_CACHE_LOCK:
            while len(_NEWS_WATCH_INTRADAY_CACHE) > 32:
                _NEWS_WATCH_INTRADAY_CACHE.pop(
                    next(iter(_NEWS_WATCH_INTRADAY_CACHE)))
            _NEWS_WATCH_INTRADAY_CACHE[sym] = (time.time() + 45.0, data)
        return data
    except Exception:
        logger.warning("news watch intraday fetch failed: %s", sym,
                       exc_info=True)
        return None


def _bar_close_at(bars, ts):
    """ts 이전(포함) 마지막 봉 종가와 그 봉 시각. 없으면 (None, None)."""
    px = px_ts = None
    for b_ts, close in bars:
        if b_ts > ts:
            break
        px, px_ts = close, b_ts
    return px, px_ts


def _news_watch_reaction(sym_bars, spy_bars, pub_ts, now_ts, sentiment,
                         priority):
    """헤드라인 발행 후 가격 반응 확인.

    발행 시점 종가 → min(지금, 발행+20분) 종가의 종목 등락에서
    같은 구간 SPY 등락을 뺀 시장 대비 움직임(excess, %p)이
    평소 변동 기준을 넘고 헤드라인 성격과 방향이 맞으면 확인.
    기준 = max(하한, min(상한, k × 발행 전 1분봉 실현변동성 ×
    √창길이분)). 고정 %만으로 자르지 않고 종목 평소 변동에 맞춘다.
    반환: 확인 시 dict / 데이터가 충분한데 기준 미달이면 None
    (반응 없음 확정) / 조회 실패·데이터 부족·발행 직후라 판정
    불가면 False. 호출부는 False를 확정으로 기록하지 않고 다음
    사이클에 재시도한다 — 일시적 조회 지연으로 확인 못 한 후보가
    반응 없음으로 묻히면 안 된다 (2026-12-30 교차 검증)."""
    if not sym_bars or not spy_bars:
        return False  # 조회 실패/타임아웃 — 판정 불가, 재시도
    end_ts = min(now_ts, pub_ts + _NEWS_WATCH_REACT_WINDOW_SEC)
    if end_ts - pub_ts < 60:
        return False  # 발행 직후 — 반응이 쌓일 때까지 기다린다

    def _move(data):
        base, base_ts = _bar_close_at(data["bars"], pub_ts)
        if base is None:
            # 발행이 개장 전이면 전일 종가를 쓰지 않는다 — 야간 갭
            # 전체가 뉴스 반응으로 잡혀 개장 직후 오통과한다
            # (2026-12-30 교차 검증). 개장 첫 봉 종가부터 측정해
            # 갭을 제외한다 (개장 순간 반응은 놓치지만 오탐 방지 우선).
            for b_ts, close in data["bars"]:
                if b_ts > pub_ts:
                    base, base_ts = close, b_ts
                    break
        end, end_bar_ts = _bar_close_at(data["bars"], end_ts)
        if not base or not end or end_bar_ts is None \
                or end_bar_ts <= base_ts:
            return None
        # 종료 봉이 측정 끝(end_ts)보다 3분 이상 낡았으면 데이터가
        # 구간을 못 덮은 것이다 — 창 진행 중이면 지연, 창 종료
        # 뒤면 소급 데이터 누락이라 어느 쪽도 낡은 가격으로
        # "반응 없음"을 확정하지 않고 판정 불가로 돌린다.
        # (장 마감에 창이 걸리면 재시도가 30분 만료까지 이어질
        # 뿐, 확정 기록으로 묻히지는 않는다.)
        if end_ts - end_bar_ts > 180:
            return None
        return (end - base) / base * 100.0, base_ts, end_bar_ts

    sym_mv = _move(sym_bars)
    spy_mv = _move(spy_bars)
    if not sym_mv or not spy_mv:
        return False  # 구간을 덮는 봉이 없음 — 판정 불가, 재시도
    stock_pct = sym_mv[0]
    excess = stock_pct - spy_mv[0]
    minutes = max(1.0, min(_NEWS_WATCH_REACT_WINDOW_SEC / 60.0,
                           (sym_mv[2] - sym_mv[1]) / 60.0))
    # 발행 전 최대 90분 1분 수익률 표준편차 = 평소 1분 변동성.
    # 발행 후 구간은 반응 자체라 기준 계산에서 제외한다.
    rets = []
    bars = sym_bars["bars"]
    for i in range(1, len(bars)):
        if bars[i][0] > pub_ts:
            break
        if bars[i][0] < pub_ts - 90 * 60:
            continue
        if bars[i - 1][1]:
            rets.append((bars[i][1] - bars[i - 1][1]) / bars[i - 1][1]
                        * 100.0)
    if len(rets) >= 15:
        mean = sum(rets) / len(rets)
        var = sum((x - mean) ** 2 for x in rets) / len(rets)
        sigma = var ** 0.5
    else:
        sigma = None  # 개장 직후 등 표본 부족 — 하한/상한만으로 판정
    k = _NEWS_WATCH_REACT_K_PRIO if priority else _NEWS_WATCH_REACT_K
    floor = (_NEWS_WATCH_REACT_FLOOR_PRIO if priority
             else _NEWS_WATCH_REACT_FLOOR)
    threshold = floor
    if sigma is not None:
        threshold = max(floor, min(_NEWS_WATCH_REACT_CAP,
                                   k * sigma * (minutes ** 0.5)))
    if sentiment > 0 and excess < threshold:
        return None
    if sentiment < 0 and excess > -threshold:
        return None
    if sentiment == 0 and abs(excess) < threshold:
        return None
    return {"stock_pct": stock_pct, "excess": excess,
            "threshold": threshold, "minutes": minutes,
            "sigma": sigma}


def _news_watch_cd_mem_active(sym, now_ts):
    """메모리 쿨다운 선체크. 만료된 항목은 지워 오래된 만료 시각이
    남지 않게 한다. True여도 해시는 선점하지 않은 상태라 영구
    억제가 아니고, 만료가 KV와 정렬돼 있어 KV가 풀리는 시점에
    메모리도 같이 풀린다."""
    with _GUARD_LOCK:
        exp = _NEWS_WATCH_CD_MEM.get(sym, 0)
        if exp and now_ts >= exp:
            _NEWS_WATCH_CD_MEM.pop(sym, None)
            return False
        return bool(exp)


def _news_watch_hash_mem_add(hash_key):
    """메모리 해시 가드 기록. 상한 초과 시 통째로 비우지 않고
    오래된 순으로 절반만 버린다 — 전체 clear 직후 같은 헤드라인이
    다시 후보가 돼 KV 장애 중 중복 발송되는 것을 막는다."""
    with _GUARD_LOCK:
        _NEWS_WATCH_HASH_MEM[hash_key] = time.time()
        if len(_NEWS_WATCH_HASH_MEM) > 512:
            for _old in list(_NEWS_WATCH_HASH_MEM)[:256]:
                _NEWS_WATCH_HASH_MEM.pop(_old, None)


def _leader_headlines_fresh_fetch(sym, name):
    """최근 1시간 RSS에서 발행 시각이 확인되는 헤드라인 목록.
    반환 (items, is_err). items: [{title, source, pub_ts}] 최신순."""
    try:
        en = LEADER_EN_NAMES.get(sym)
        terms = [sym] + ([en] if en else [name])
        q = "%20OR%20".join(t.replace(" ", "%20") for t in terms)
        url = (f"https://news.google.com/rss/search?q=({q})+when:1h"
               "&hl=en-US&gl=US&ceid=US:en")
        r = _http().get(url, headers=HEADERS, timeout=4.0)
        if r.status_code != 200:
            return [], True
        root = ET_xml.fromstring(r.text)
        now_ts = time.time()
        items = []
        for it in root.findall(".//item"):
            title = it.findtext("title", "")
            source = title.rsplit(" - ", 1)[1] if " - " in title else ""
            title = title.rsplit(" - ", 1)[0] if " - " in title else title
            title = title.strip()
            if not title:
                continue
            if title.startswith("META_") or (title.isupper() and "_" in title):
                continue
            if re_lib.search(r"[A-Z]{2,5}\d{6}[CP]\d{8}", title):
                continue
            pub = it.findtext("pubDate", "")
            if not pub:
                continue  # 신선도 확인 불가 — 속보 후보에서 제외
            try:
                from email.utils import parsedate_to_datetime
                pub_ts = parsedate_to_datetime(pub).timestamp()
            except Exception:
                continue
            if now_ts - pub_ts > 3600:
                continue
            items.append({"title": title, "source": source.strip(),
                          "pub_ts": pub_ts})
        items.sort(key=lambda x: -x["pub_ts"])
        return items, False
    except Exception:
        logger.exception("news watch fetch failed: %s", sym)
        return [], True


def _leader_headlines_fresh(sym, name):
    """캐시+single-flight 래퍼. 기존 _HL_CACHE와 키가 겹치지 않는
    전용 캐시를 쓴다 (나이 기준·TTL이 다름)."""
    with _NEWS_WATCH_CACHE_LOCK:
        _hit = _NEWS_WATCH_CACHE.get(sym)
        _klock = _NEWS_WATCH_KEY_LOCKS.setdefault(sym, threading.Lock())
    if _hit and time.time() < _hit[0]:
        return _hit[1]
    with _klock:
        with _NEWS_WATCH_CACHE_LOCK:
            _hit = _NEWS_WATCH_CACHE.get(sym)
        if _hit and time.time() < _hit[0]:
            return _hit[1]
        _items, _is_err = _leader_headlines_fresh_fetch(sym, name)
        with _NEWS_WATCH_CACHE_LOCK:
            while len(_NEWS_WATCH_CACHE) > 32:
                _NEWS_WATCH_CACHE.pop(next(iter(_NEWS_WATCH_CACHE)))
            _NEWS_WATCH_CACHE[sym] = (
                time.time() + (_NEWS_WATCH_ERR_TTL if _is_err
                               else _NEWS_WATCH_CACHE_TTL), _items)
        return _items


def _leader_headlines_fresh_peek(sym):
    """캐시 선확인. (히트 여부, items) — 히트면 풀 제출 없이 쓴다."""
    with _NEWS_WATCH_CACHE_LOCK:
        _hit = _NEWS_WATCH_CACHE.get(sym)
    if _hit and time.time() < _hit[0]:
        return True, _hit[1]
    return False, []


def send_telegram_news_watch_alert(sym, name, pct, hl, spx_p, now_et,
                                   deadline=None, reaction=None):
    """대형주 속보 텔레그램. 장 마감 후 차단은 _tg_send 게이트가 한다.
    reaction이 있으면 왜 보냈는지(가격 반응 수치)를 문구에 넣고,
    없으면 가격 확인 생략 사건(거래정지·파산)임을 밝힌다."""
    if _is_market_holiday(now_et):
        return {"status": "skipped", "reason": "휴장일"}
    token = os.environ.get("TELEGRAM_BOT_TOKEN") or ""
    chat_ids = _tg_chat_ids()
    if not token or not chat_ids:
        return {"status": "error", "reason": "환경변수 누락"}
    age_min = max(0.0, (time.time() - hl["pub_ts"]) / 60.0)
    src = f" ({hl['source']})" if hl.get("source") else ""
    sym_txt = f"{sym} ({name})" + (f" {pct:+.1f}%" if pct is not None else "")
    if reaction:
        react_txt = (f"헤드라인 후 {reaction['minutes']:.0f}분 "
                     f"{sym} {reaction['stock_pct']:+.2f}% · "
                     f"시장 대비 {reaction['excess']:+.2f}%p")
    else:
        react_txt = "가격 확인 생략 (거래정지·파산)"
    msg = _tg_msg(
        f"📰 대형주 속보 · {sym} · {now_et.strftime('%H:%M')} ET",
        [("종목", sym_txt),
         ("뉴스", f"{hl['title']}{src} · {age_min:.0f}분 전"),
         ("반응", react_txt),
         ("SPX", f"{spx_p:,.2f}" if spx_p else "N/A")],
    )
    results = _tg_send(token, chat_ids, msg, timeout=10, deadline=deadline)
    oks = [r["ok"] for r in results]
    return {"status": "sent" if all(oks) else ("partial" if any(oks) else "error"),
            "results": oks}


def _check_leader_news_watch(spx_p, now_et, budget_sec=6.0):
    """뉴스 자체 감시: 30분 이내 재료성 헤드라인 + 발행 후 20분 창
    가격 반응(시장 대비 평소 변동 초과, 방향 일치)이 확인될 때만
    속보 발송. 거래정지·파산은 가격 확인 생략. 가격 알람
    (_check_leader_news) 뒤에 실행돼 같은 헤드라인은 해시 선점으로
    한 번만 나간다. 단계 전체 6초 데드라인."""
    if now_et.weekday() >= 5 or _is_market_holiday(now_et):
        return None
    if budget_sec < 2.5:
        return None  # 선점 없이 다음 사이클 재시도 (핵심 알람 우선)
    sent = []
    _deadline = time.time() + budget_sec
    # RSS 대기가 반응 조회+발송 예산까지 먹으면 후보가 전부
    # "반응 없음"으로 오판 보류된다 (2026-12-30 교차 검증).
    # 반응 1.5초 + 발송 예약 2.2초를 남기고 RSS 대기를 자른다.
    # 못 받은 피드는 백그라운드에서 캐시가 채워져 다음 사이클에 쓴다.
    _rss_deadline = _deadline - 3.7

    def _wait(f):
        remain = min(_deadline, _rss_deadline) - time.time()
        if not f or remain <= 0:
            return []
        try:
            return f.result(timeout=remain) or []
        except Exception:
            return []

    try:
        # 캐시 히트는 제출 없이, 미스만 병렬 제출
        futs, headlines = {}, {}
        for sym, name in LEADER_SYMBOLS:
            _hit, _items = _leader_headlines_fresh_peek(sym)
            if _hit:
                headlines[sym] = _items
            else:
                futs[sym] = _ext_submit(_leader_headlines_fresh, sym, name)
        for sym, _name in LEADER_SYMBOLS:
            if sym in futs:
                headlines[sym] = _wait(futs[sym])

        now_ts = time.time()
        candidates = []  # (최우선여부, 나이초, sym, name, hl)
        for sym, name in LEADER_SYMBOLS:
            _in_cd = _news_watch_cd_mem_active(sym, now_ts)
            for hl in headlines.get(sym) or []:
                age = now_ts - hl["pub_ts"]
                if age > _NEWS_WATCH_MAX_AGE_SEC:
                    continue
                if not _news_watch_material(hl["title"], sym):
                    continue
                with _GUARD_LOCK:
                    _hk = _news_watch_hash_key(sym, hl["title"])
                    _hash_seen = _hk in _NEWS_WATCH_HASH_MEM
                    _done_exp = _NEWS_WATCH_REACT_DONE.get(_hk, 0)
                    if _done_exp and now_ts >= _done_exp:
                        _NEWS_WATCH_REACT_DONE.pop(_hk, None)
                        _done_exp = 0
                if _hash_seen or _done_exp:
                    continue
                _prio = _news_watch_priority(hl["title"])
                if _in_cd and not _prio:
                    # 쿨다운 중 일반 뉴스는 이번 사이클만 건너뛴다.
                    # 해시를 선점하지 않으므로 영구 억제가 아니고,
                    # 메모리 만료가 KV 만료와 정렬돼 있어 쿨다운이
                    # 풀리면 30분 창 안에 있는 한 다시 평가된다.
                    # 더 오래된 최우선 헤드라인이 뒤에 있을 수 있어
                    # 계속 스캔한다.
                    continue
                candidates.append((_prio, age, sym, name, hl))
                break  # 종목당 최신 (최우선) 재료 헤드라인 1건만
        # 최우선 먼저, 그다음 신선한 순
        candidates.sort(key=lambda c: (not c[0], c[1]))

        # 가격 반응 확인 (2026-12-30): 헤드라인만으로는 보내지 않는다.
        # 후보 종목 + SPY 1분봉을 병렬 조회해 발행 후 20분 창의
        # 시장 대비 움직임을 소급 측정한다. 미확인 후보는 해시·
        # 쿨다운 선점 없이 버려져 다음 사이클에 재평가되고, 30분
        # 창이 만료되면 자연히 사라진다. 거래정지·파산만 생략.
        _react_futs = {}
        _need_spy = False
        for _prio, _age, sym, _name, hl in candidates:
            if _NEWS_WATCH_IMMEDIATE_RE.search(
                    _news_watch_match_title(hl["title"])):
                continue
            _need_spy = True
            if sym not in _react_futs:
                _react_futs[sym] = _ext_submit(_news_watch_intraday, sym)
        if _need_spy:
            _react_futs["SPY"] = _ext_submit(_news_watch_intraday, "SPY")
        _bars = {}
        if _react_futs:
            # 발송 예산(선점+전송)을 남기고 최대 2.5초만 기다린다
            _react_deadline = min(time.time() + 2.5, _deadline - 2.5)
            for _s, _f in _react_futs.items():
                _remain = _react_deadline - time.time()
                if not _f or _remain <= 0:
                    _bars[_s] = None
                    continue
                try:
                    _bars[_s] = _f.result(timeout=_remain)
                except Exception:
                    _bars[_s] = None
        _confirmed = []
        for _prio, _age, sym, name, hl in candidates:
            if _NEWS_WATCH_IMMEDIATE_RE.search(
                    _news_watch_match_title(hl["title"])):
                _confirmed.append((_prio, _age, sym, name, hl, None))
                continue
            _reaction = _news_watch_reaction(
                _bars.get(sym), _bars.get("SPY"), hl["pub_ts"], now_ts,
                _news_watch_sentiment(hl["title"]), _prio)
            if _reaction:
                _confirmed.append((_prio, _age, sym, name, hl, _reaction))
            elif _reaction is False:
                # 조회 실패·데이터 부족 — 확인을 못 한 것이지 반응이
                # 없는 게 아니다. 확정(DONE) 기록 없이 다음 사이클
                # 재시도하고, 계속 실패하면 30분 창 만료로 사라진다.
                logger.info(
                    "news watch held (price data unavailable, retry):"
                    " %s %s", sym, hl["title"][:80])
            else:
                logger.info(
                    "news watch held (no price reaction): %s %s",
                    sym, hl["title"][:80])
                # 데이터가 충분한데 기준 미달로 확정됐고, 반응 창이
                # 끝나고 데이터 지연 유예(3분)까지 지났으면 결과는
                # 더 안 바뀐다 — 30분 만료까지 매분 1분봉을
                # 재조회하지 않게 확정 표시한다.
                if now_ts > hl["pub_ts"] + _NEWS_WATCH_REACT_WINDOW_SEC + 180:
                    with _GUARD_LOCK:
                        while len(_NEWS_WATCH_REACT_DONE) > 512:
                            _NEWS_WATCH_REACT_DONE.pop(
                                next(iter(_NEWS_WATCH_REACT_DONE)))
                        _NEWS_WATCH_REACT_DONE[
                            _news_watch_hash_key(sym, hl["title"])] = \
                            hl["pub_ts"] + _NEWS_WATCH_MAX_AGE_SEC + 600
        candidates = _confirmed
        if not candidates:
            return None

        # 속보 표시에 등락률을 붙인다. 보통은 바로 앞 가격 알람 단계가
        # 같은 캐시(yahoo_leader:rth:*)를 채워 둬 히트한다. 미스인
        # 후보 종목만 병렬로 보충 조회하되 대기는 1.5초로 묶는다 —
        # 못 채우면 기존처럼 등락률 없이 보낸다 (표시 생략 일관성).
        # single-flight라 가격 단계 조회가 진행 중이면 그 결과를 공유한다.
        pct_by_sym = {}
        _pct_futs = {}
        for _prio, _age, sym, _name, _hl, _reaction in candidates:
            if sym in pct_by_sym or sym in _pct_futs:
                continue
            _q = _cache_peek(f"yahoo_leader:rth:{sym}", max_age=600)
            if isinstance(_q, dict) and isinstance(_q.get("pct"), (int, float)):
                pct_by_sym[sym] = _q["pct"]
            else:
                _pct_futs[sym] = _ext_submit(
                    cached, f"yahoo_leader:rth:{sym}", 120,
                    lambda s_=sym: _yahoo_leader(s_))
        if _pct_futs:
            _pct_deadline = min(time.time() + 1.5, _deadline - 2.2)
            for sym, _f in _pct_futs.items():
                _remain = _pct_deadline - time.time()
                _q = None
                if _f and _remain > 0:
                    try:
                        _q = _f.result(timeout=_remain)
                    except Exception:
                        _q = None
                if isinstance(_q, dict) and isinstance(_q.get("pct"), (int, float)):
                    pct_by_sym[sym] = _q["pct"]

        for _prio, _age, sym, name, hl, _reaction in candidates:
            if len(sent) >= _NEWS_WATCH_MAX_PER_CYCLE:
                break
            if not _tg_budget_ok(_deadline):
                break  # 선점 없이 종료 — 다음 사이클 재평가
            hash_key = _news_watch_hash_key(sym, hl["title"])
            hash_val = secrets_lib.token_hex(8)
            claimed = kv_claim(hash_key, 36 * 3600, hash_val,
                               timeout=_tg_claim_timeout(_deadline)) if KV_AVAILABLE else None
            if claimed is False:
                _news_watch_hash_mem_add(hash_key)
                continue
            cd_key = f"leader-news-cd:{now_et.strftime('%Y-%m-%d')}:{sym}"
            cd_val = secrets_lib.token_hex(8)
            cd_claim_ts = time.time()
            # 해시 선점이 예산을 먹었으면 쿨다운 선점은 생략하고 발송
            # (cd=None 경로는 메모리 쿨다운으로 처리됨) — 해제 후 재시도보다
            # 발송 창을 쓰는 게 누락 방지에 맞다
            cd = kv_claim(cd_key, _NEWS_WATCH_COOLDOWN_SEC, cd_val,
                          timeout=_tg_claim_timeout(_deadline)) \
                if KV_AVAILABLE and _tg_budget_ok(_deadline) else None
            if cd is False and not _prio:
                # 쿨다운 중 — 해시 선점을 풀어 둔다. 쿨다운이 끝나기
                # 전에 30분 창이 만료되면 자연히 사라지고, 쿨다운이
                # 먼저 끝나면 다음 사이클에 다시 평가돼 발송될 수
                # 있다 (발송 안 된 뉴스를 영구 억제하지 않는다).
                if claimed:
                    kv_release(hash_key, hash_val,
                               timeout=max(0.3, min(4.0, _deadline - time.time())))
                continue
            # 최우선 뉴스는 쿨다운 선점 실패(cd is False)여도 발송한다.
            # cd 선점에 성공했으면 그 쿨다운이 이후 일반 뉴스를 막는다.
            pct = pct_by_sym.get(sym)
            if pct is None:
                _q = _cache_peek(f"yahoo_leader:rth:{sym}", max_age=600)
                if isinstance(_q, dict) and isinstance(_q.get("pct"), (int, float)):
                    pct = _q["pct"]
            res = send_telegram_news_watch_alert(sym, name, pct, hl, spx_p, now_et,
                                                 deadline=_deadline - 0.8,
                                                 reaction=_reaction)
            if res.get("status") in ("error", "skipped"):
                # 발송 실패 시 선점 해제해 다음 사이클 재시도
                _rel_to = max(0.3, min(4.0, _deadline - time.time()))
                if claimed:
                    kv_release(hash_key, hash_val, timeout=_rel_to)
                if cd:
                    kv_release(cd_key, cd_val, timeout=_rel_to)
                continue
            _news_watch_hash_mem_add(hash_key)
            if cd:
                # 메모리 만료를 KV 선점 시각+쿨다운에 맞춘다. 발송 완료
                # 시각 기준으로 잡으면 메모리만 KV보다 늦게 풀려 그
                # 사이 일반 뉴스가 해시 해제 경로도 없이 건너뛰어진다.
                _guard_put(_NEWS_WATCH_CD_MEM, sym, cd_claim_ts + _NEWS_WATCH_COOLDOWN_SEC)
            elif cd is False and _prio:
                # 최우선 발송은 쿨다운을 이 발송부터 다시 시작한다.
                # KV 키를 덮어써 타 인스턴스도 같은 만료를 보게 한다 —
                # 안 그러면 이 인스턴스 메모리만 2시간 막고 KV/타
                # 인스턴스는 옛 만료로 풀려 역할이 갈린다.
                if KV_AVAILABLE:
                    kv_set(cd_key, cd_val, ex_seconds=_NEWS_WATCH_COOLDOWN_SEC)
                _guard_put(_NEWS_WATCH_CD_MEM, sym, time.time() + _NEWS_WATCH_COOLDOWN_SEC)
            else:
                # KV 오류/미설정(cd is None): 메모리가 유일한 쿨다운
                _guard_put(_NEWS_WATCH_CD_MEM, sym, time.time() + _NEWS_WATCH_COOLDOWN_SEC)
            sent.append({"symbol": sym, "headline": hl["title"],
                         "priority": bool(_prio),
                         "excess": (round(_reaction["excess"], 2)
                                    if _reaction else None)})
    except Exception:
        logger.exception("news watch check failed")
    return sent or None



def _third_friday(year, month):
    """해당 월의 세 번째 금요일 (월간 옵션 만기일) — date 객체 반환."""
    first = datetime(year, month, 1)
    offset = (4 - first.weekday()) % 7  # 금요일 weekday=4
    return (first + timedelta(days=offset + 14)).date()


def _opex_info(target_date):
    """target_date가 옵션 만기일이면 ('monthly'|'quad', is_quad) 반환. 아니면 None.
    3·6·9·12월 세 번째 금요일은 쿼드러플 위칭."""
    tf = _third_friday(target_date.year, target_date.month)
    if target_date != tf:
        return None
    is_quad = target_date.month in (3, 6, 9, 12)
    return ("quad" if is_quad else "monthly", is_quad)


def _opex_item(target, is_tomorrow, now_ts):
    """OpEx 표시 항목 (날짜 계산만으로 판정 — 캘린더 조회와 무관).
    무발표일·캘린더 실패 조기 반환 경로에서도 빠지지 않게 빌더로 분리."""
    _opex = _opex_info(target)
    if not _opex:
        return None
    _kind, _is_quad = _opex
    _close_min = _market_close_min(target)
    _close_ts = ET.localize(datetime(target.year, target.month, target.day,
                                     _close_min // 60, _close_min % 60)).timestamp()
    _prefix = f"[{target.strftime('%m/%d')}] " if is_tomorrow else ""
    if _is_quad:
        _title = f"{_prefix}쿼드러플 위칭 (Quad Witching)"
        _title_en = "Quadruple Witching"
        _sentence = "지수 선물·지수 옵션·주식 옵션·단일주식 선물 동시 만기 — 거래량·변동성 확대 주의. 마감 1시간 헤지 물량 주의."
    else:
        _title = f"{_prefix}월간 옵션 만기일 (OpEx)"
        _title_en = "Monthly Options Expiration"
        _sentence = "SPX·주식 월간 옵션 만기 — 마감 1시간 헤지 물량 주의, 지수 피닝 가능."
    return {
        "title": _title, "title_en": _title_en,
        "time": f"{_close_min // 60:02d}:{_close_min % 60:02d} ET",
        "ts": _close_ts, "passed": (_close_ts <= now_ts), "has_actual": False,
        "impact": "High", "actual": None, "forecast": None, "previous": None,
        "eval_tag": None, "eval_tone": None, "eval_sentence": _sentence,
    }


def get_today_econ_events(now_et, spy_5m_candles, ratio, deadline=None):
    def _econ_fetch(key, ttl, fn, stale_age):
        # deadline이 있으면 잔여 시간 안에서만 기다린다. 잔여 0.6초에
        # cached() 동기 계산(외부 조회·single-flight 대기 최대 8초)을
        # 그대로 실행하면 요청 예산을 넘긴다 — 풀에 올려 잔여만 기다리고
        # 작업은 백그라운드에서 캐시를 채워 다음 폴링에 반영한다.
        hit = _cache_peek(key, max_age=ttl)
        if hit is not None:
            return hit
        if deadline is None:
            return cached(key, ttl, fn)
        remain = deadline - time.time()
        if remain <= 0.5:
            return _cache_peek(key, max_age=stale_age)
        fut = _ext_submit(cached, key, ttl, fn)
        if fut:
            try:
                val = fut.result(timeout=remain)
                if val is not None:
                    return val
            except Exception:
                pass
        return _cache_peek(key, max_age=stale_age)

    events = _econ_fetch("econ_events_data", 1800, fetch_global_econ_calendar, 1800 * 10)
    # fetch_flash_market_news는 내부에서 cached("flash_market_news")를
    # 쓰므로 바깥에서 같은 키로 또 감싸면 single-flight 자기 대기가 된다.
    # 선확인 후 미스면 함수 자체를 풀에 올려 잔여 시간만 기다린다.
    flash_news = _cache_peek("flash_market_news", max_age=180)
    if flash_news is None:
        if deadline is None:
            flash_news = fetch_flash_market_news()
        elif deadline - time.time() > 0.5:
            _ff = _ext_submit(fetch_flash_market_news)
            try:
                flash_news = _ff.result(timeout=deadline - time.time()) if _ff else None
            except Exception:
                flash_news = None
            if flash_news is None:
                flash_news = _cache_peek("flash_market_news", max_age=1800)
        else:
            flash_news = _cache_peek("flash_market_news", max_age=1800)
    flash_news = flash_news or []
    now_ts = now_et.timestamp()
    today = now_et.date()

    def _next_trading_day(d):
        nxt = d + timedelta(days=1)
        while nxt.weekday() >= 5 or _is_market_holiday(nxt):
            nxt += timedelta(days=1)
        return nxt

    # 다음 거래일 (주말·공휴일 건너뛰기) — 금요일 16:00 이후면 월요일이 아닌 다음 거래일
    tomorrow = _next_trading_day(today)

    if not events:
        # 캘린더 실패 시에도 OpEx는 날짜 판정이라 표시. 마감 후에는 대상일이
        # 내일이므로 당일 OpEx가 아니라 내일 OpEx를 본다.
        _after = (now_et.hour * 60 + now_et.minute) >= _market_close_min(now_et)
        _op = _opex_item(tomorrow if _after else today, _after, now_ts)
        return {"items": [_op] if _op else [], "flash_news": flash_news,
                "source": "N/A", "error": "경제 캘린더 조회 실패",
                "target_date": (tomorrow if _after else today).isoformat(),
                "is_tomorrow": _after}

    is_tomorrow = False
    target_items = []

    # 16:00 ET 이후에는 오늘 밤 잔여 일정을 무시하고 익일(내일) 지표를 1순위로 강제 설정
    # (2026-11-10 James: 내일 일정이 없으면 "없음"으로 표시 — 그다음날 것까지 끌어오지 않음)
    if (now_et.hour * 60 + now_et.minute) >= _market_close_min(now_et):
        tomorrow_items = [e for e in events if e["dt"].date() == tomorrow]
        if tomorrow_items:
            target_items = tomorrow_items
            is_tomorrow = True
        else:
            # 내일 일정 없음 — 빈 목록 반환 (오늘 일정으로 되돌아가지 않고, 그다음날도 끌어오지 않음).
            # 단 OpEx는 캘린더에 없는 날짜 판정이라 무발표일이어도 표시한다.
            _op = _opex_item(tomorrow, True, now_ts)
            _ret = {"items": [_op] if _op else [], "flash_news": flash_news,
                    "source": "공식 캘린더 + Flash 속보 엔진",
                    "error": None, "target_date": tomorrow.isoformat(), "is_tomorrow": True}
            if not _op:
                _ret["empty_note"] = f"{tomorrow.strftime('%m/%d')} 일정 없음 (무발표일)"
            return _ret

    # 장중(16:00 ET 이전)이거나 미래 일정이 전혀 없을 때만 당일 이벤트 노출
    if not target_items:
        today_items = [e for e in events if e["dt"].date() == today]
        active_today_items = [e for e in today_items if (now_ts - e["ts"]) <= 3600]
        target_items = active_today_items if active_today_items else today_items
        is_tomorrow = False

    target_items.sort(key=lambda x: x["ts"])
    out_items = []
    for it in target_items:
        passed = (it["ts"] <= now_ts)
        elapsed_sec = int(now_ts - it["ts"]) if passed else 0
        if not is_tomorrow and passed and elapsed_sec > 3600:
            continue

        has_actual = bool(it["actual"])
        prefix = f"[{it['dt'].strftime('%m/%d')}] " if is_tomorrow else ""
        market_reaction = detect_event_market_reaction(it["ts"], spy_5m_candles, ratio) if passed else None
        eval_res = evaluate_econ_result(it["title_en"], it["actual"], it["forecast"], it["previous"], passed, elapsed_sec, market_reaction, deadline=deadline)

        out_items.append({
            "title": f"{prefix}{it['title']}", "title_en": it["title_en"], "time": it["time"],
            "ts": it["ts"], "passed": passed, "has_actual": has_actual, "impact": it.get("impact", "High"),
            "actual": it["actual"], "forecast": it["forecast"], "previous": it["previous"],
            "eval_tag": eval_res["tag"], "eval_tone": eval_res["tone"], "eval_sentence": eval_res["sentence"],
        })

    # 옵션 만기일 (OpEx) — 날짜 계산만으로 판정, ForexFactory에 없음 (2026-11-16, James 요청).
    # 대상일(오늘, 또는 마감 이후엔 내일)이 월 세 번째 금요일이면 항목 추가.
    _op = _opex_item(tomorrow if is_tomorrow else today, is_tomorrow, now_ts)
    if _op:
        out_items.append(_op)
        out_items.sort(key=lambda x: x["ts"])

    return {"items": out_items, "flash_news": flash_news, "source": "공식 캘린더 + Flash 속보 엔진", "error": None,
            "target_date": (target_items[0]["dt"].date().isoformat() if target_items else today.isoformat()),
            "is_tomorrow": is_tomorrow}


# ─────────────────────────────────────────────────────────────
# 캔들 데이터 / CVD / Volume Profile (전 시간대 1분봉 실시간 정밀 합성)
# ─────────────────────────────────────────────────────────────
TF_SPEC = {
    "1m": (1, 2, None),
    "5m": (1, 2, 5),
    "10m": (1, 5, 10),   # 5일치: 주말+휴장 뒤(예: 12/28 월 장전) 베이시스 기준인
                         # 전 거래일 마감-10분 봉(12/24 12:50)이 period=2 범위를 벗어난다
    "15m": (1, 2, 15),
    "30m": (1, 5, 30),    # 30분봉도 5일치 (2일치면 주말 포함 시 1거래일 13봉 < RSI-14 필요 15봉이라 배지 안 뜸 — 2026-12-01 30m RSI 누락 버그)
    "1h": (1, 5, 60),    # 1시간봉도 5일치 실시간 1분봉으로 합성 (장 시작 즉시 1H 봉 생성 + RSI 기간 확보)
}
TF_LABEL = {"1m": "1m", "5m": "5m", "10m": "10m", "15m": "15m", "30m": "30m", "1h": "1H"}
INSTR = {"spx": "$SPX", "spy": "SPY"}


def normalize_tf(tf):
    key = str(tf or "").strip().lower()
    return key if key in TF_SPEC else "10m"


def schwab_candles(token, symbol, freq, days):
    now_ms = int(time.time() * 1000)
    data = schwab_get(
        token,
        "/pricehistory",
        {
            "symbol": symbol,
            "periodType": "day",
            "period": days,
            "frequencyType": "minute",
            "frequency": freq,
            "endDate": now_ms,
            "needExtendedHoursData": "true",
        },
        timeout=5,
    )
    out = []
    if isinstance(data, dict):
        for cd in data.get("candles") or []:
            if isinstance(cd, dict):
                o, h, l, c, t = (
                    num(cd.get("open")),
                    num(cd.get("high")),
                    num(cd.get("low")),
                    num(cd.get("close")),
                    num(cd.get("datetime")),
                )
                if None not in (o, h, l, c, t):
                    out.append({"t": int(t / 1000), "o": o, "h": h, "l": l, "c": c, "v": num(cd.get("volume")) or 0.0})
    return out


def aggregate_candles(candles, minutes):
    groups = OrderedDict()
    _slot_cache = {}  # (날짜, slot_min, dst) -> slot_ts. 5일치 1분봉 ~6,900개에
    # ET.localize를 봉마다 부르던 비용을 슬롯 수(10m 기준 ~700개)로 줄인다.
    for cd in candles:
        dt = datetime.fromtimestamp(cd["t"], ET)
        total_min = dt.hour * 60 + dt.minute

        # 정규장(09:30 = 570분) 기준으로 시간 슬롯 정렬 (09:30~10:29 -> 09:30 봉으로 생성되어 누락 원천 방지)
        # 단, 16:00 이후 봉은 정규 슬롯에 포함시키지 않음 (1H처럼 큰 봉에서 16:00~ 시간외 거래량이 15:30 봉에 섞이는 것 방지)
        # 마감 시각은 그날 기준 — 조기폐장일(13:00) 시간외 봉이 마지막
        # 정규 슬롯(12:30 1H 봉 등)에 섞이지 않게 한다
        if 570 <= total_min < _market_close_min(dt.date()):
            idx = (total_min - 570) // minutes
            slot_min = 570 + idx * minutes
        else:
            slot_min = (total_min // minutes) * minutes

        slot_h, slot_m = divmod(slot_min, 60)
        # DST 해제일(매년 11월 첫 일요일) 01:00~02:00은 두 번 존재 (EDT→EST).
        # 원본 봉(dt)의 DST 오프셋으로 모호시각을 구분해 슬롯 병합 방지.
        _sk = (dt.date(), slot_min, bool(dt.dst()))
        slot_ts = _slot_cache.get(_sk)
        if slot_ts is None:
            _naive = datetime(dt.year, dt.month, dt.day, slot_h, slot_m, 0)
            try:
                slot_ts = int(ET.localize(_naive, is_dst=_sk[2]).timestamp())
            except Exception:
                slot_ts = int(ET.localize(_naive).timestamp())
            _slot_cache[_sk] = slot_ts
        key = (dt.date(), slot_ts)

        if key not in groups:
            groups[key] = {
                "t": slot_ts,
                "o": cd["o"],
                "h": cd["h"],
                "l": cd["l"],
                "c": cd["c"],
                "v": cd["v"],
                "buy_v": cd.get("buy_v", 0.0),
                "sell_v": cd.get("sell_v", 0.0),
            }
        else:
            groups[key]["h"] = max(groups[key]["h"], cd["h"])
            groups[key]["l"] = min(groups[key]["l"], cd["l"])
            groups[key]["c"] = cd["c"]
            groups[key]["v"] += cd["v"]
            groups[key]["buy_v"] += cd.get("buy_v", 0.0)
            groups[key]["sell_v"] += cd.get("sell_v", 0.0)
    return list(groups.values())


def _norm_cdf(z):
    """표준정규분포 누적분포함수 (math.erf 기반)"""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def apply_bvc(candles, window=60):
    """Bulk Volume Classification (Easley / Lopez de Prado / O'Hara):
    틱 데이터 없이 1분봉 단위로 매수/매도 체결량을 추정하는 학계 표준 방식.
    V_buy = V * Phi(dP / sigma) — dP는 봉간 종가 변화, sigma는 직전 window개 봉의 표준편차.
    sigma를 구할 수 없는 구간은 종가 위치(CLV) 방식으로 폴백. (여전히 추정치임)"""
    n = len(candles)
    if n == 0:
        return candles

    closes = [c.get("c") for c in candles]
    opens = [c.get("o") for c in candles]
    deltas = []
    for i, cl in enumerate(closes):
        if cl is None:
            deltas.append(None)
        elif i == 0:
            o = opens[0]
            deltas.append(cl - o if o is not None else 0.0)
        else:
            pc = closes[i - 1]
            deltas.append(cl - pc if pc is not None else 0.0)

    # 세션 경계 갭(시간 간격 > 5분)의 delta는 분류와 σ 윈도우에서 제외한다
    # (감사 사소 14 — 야간 갭이 첫 봉을 캡으로 만들고 σ를 부풀리던 문제).
    gap = [False] * n
    for i in range(1, n):
        t0, t1 = candles[i - 1].get("t"), candles[i].get("t")
        if t0 and t1 and (t1 - t0) > 300:
            gap[i] = True
            deltas[i] = None

    # σ 윈도우(직전 window개 중 유효 delta)를 슬라이딩 합/제곱합으로 유지.
    # 기존 봉마다 윈도우 전체 재계산 O(n·window)은 5일치 ES 1분봉(~6,900개)
    # 기준 수십만 회 연산이었다. 윈도우 정의는 동일하다.
    from collections import deque as _deque
    _win = _deque()  # (인덱스, delta) 유효분만
    _w_sum = 0.0
    _w_sumsq = 0.0
    for i, c in enumerate(candles):
        if i and i % 512 == 0 and _win:
            # 슬라이딩 합/제곱합의 반올림 잔차 누적 방지: 주기적으로
            # 윈도우에서 정확히 재합산한다 (fsum). 큰 변동 봉이 빠져나간
            # 뒤 횡보가 이어지면 잔차만으로 var가 미세 양수가 될 수 있다.
            _w_sum = math.fsum(x for _k, x in _win)
            _w_sumsq = math.fsum(x * x for _k, x in _win)
        d = deltas[i]
        if d is not None and not gap[i]:
            _win.append((i, d))
            _w_sum += d
            _w_sumsq += d * d
        _lo = i - window + 1
        while _win and _win[0][0] < _lo:
            _k, _x = _win.popleft()
            _w_sum -= _x
            _w_sumsq -= _x * _x
        v = c.get("v") or 0.0
        if v <= 0:
            c["buy_v"], c["sell_v"] = 0.0, 0.0
            continue

        ratio = None
        if d is not None and len(_win) >= 10:
            _n = len(_win)
            mean = _w_sum / _n
            var = _w_sumsq / _n - mean * mean
            # 상대 임계치: 실제 분산이 0(동일 delta 반복)인데 슬라이딩
            # 잔차로 var가 1e-16 수준 양수가 되면 d/sqrt(var)가 폭발해
            # CLV 폴백 대신 0.05/0.95 극단 비율이 된다. 규모 대비
            # 무시할 수준이면 분산 0으로 보고 폴백으로 보낸다.
            # 절대 하한도 같이 둔다: d==0 봉만 남으면 _w_sumsq/_n 자체가
            # 잔차 R이 되어 상대 임계 var > 1e-10*R을 통과할 수 있다.
            # σ 1e-5pt 미만은 틱(SPY 0.01/ES 0.25) 대비 분산 0과 같다.
            if var > max(1e-10, 1e-10 * (_w_sumsq / _n + mean * mean)):
                ratio = _norm_cdf(d / math.sqrt(var))

        if ratio is None:
            # 폴백: 종가 위치(CLV) — 종가가 고가에 가까울수록 매수 우세
            o, h, l, cl = c.get("o"), c.get("h"), c.get("l"), c.get("c")
            if None not in (o, h, l, cl) and (h - l) > 1e-9:
                clv = ((cl - l) - (h - cl)) / (h - l)
                ratio = 0.5 + 0.5 * max(-1.0, min(1.0, clv))
            elif cl is not None and o is not None:
                ratio = 0.6 if cl >= o else 0.4

        if ratio is None:
            ratio = 0.5
        ratio = max(0.05, min(0.95, ratio))
        c["buy_v"] = v * ratio
        c["sell_v"] = v * (1.0 - ratio)

    return candles


def split_bar_volume(c):
    """단일봉 폴백용 BVC 간소형: 종가 위치(CLV) 기반 매수/매도 분할 (추정치)"""
    v, o, h, l, cl = c["v"], c["o"], c["h"], c["l"], c["c"]
    if v <= 0:
        return 0.0, 0.0
    rng = h - l
    if rng <= 1e-9:
        return (v * 0.6, v * 0.4) if cl >= o else (v * 0.4, v * 0.6)
    clv = ((cl - l) - (h - cl)) / rng
    buy_ratio = 0.5 + 0.5 * max(-1.0, min(1.0, clv))
    buy_ratio = max(0.05, min(0.95, buy_ratio))
    return v * buy_ratio, v * (1.0 - buy_ratio)


_BASE_DAYS = 5  # 심볼당 1분봉은 5일치 한 번만 조회한다


def _get_base_raw(token, ssym, freq):
    """5일치 1분봉 원본(BVC 전) + 조회 시각. TF마다 days=2/5를 따로
    조회하면 같은 심볼을 중복 호출해 쿼터·CPU를 낭비한다 — 5일치를
    한 번 받아 days<5 요청은 잘라 쓴다. 10m이 5일치를 필요로 하는
    이유(주말+휴장 뒤 베이시스 기준 봉)는 TF_SPEC 주석 참조."""
    def load():
        if not token or not ssym:
            return None
        cs = schwab_candles(token, ssym, freq, _BASE_DAYS)
        if not cs:
            return None
        return (time.time(), cs)

    return cached(f"base_raw:{ssym}:{freq}", 5, load)


_BVC_MEMO = {}  # (ssym, freq, days) -> (fetched_at, BVC 적용 완료 리스트) 최신 1벌만
_BVC_MEMO_LOCK = threading.Lock()


def get_base_candles(token, ssym, freq, days):
    raw = _get_base_raw(token, ssym, freq)
    if not raw:
        return None
    fetched_at, cs = raw
    # BVC 공유: 1h·30m·10m이 같은 5일치 원본을 쓰는데 호출마다
    # apply_bvc를 다시 돌리던 낭비 제거. 같은 원본(fetched_at 동일)에
    # 대한 결과만 공유하고, 반환은 복사본이라 호출부 변형이 새지 않는다.
    # 키에 fetched_at을 넣으면 5초마다 새 스냅샷이 쌓여 5일치 1분봉
    # 리스트가 최대 32벌까지 메모리에 남는다. 키는 (ssym, freq, days)로
    # 고정하고 값의 fetched_at이 같은 원본일 때만 재사용, 아니면 덮어쓴다.
    _mk = (ssym, freq, days)
    with _BVC_MEMO_LOCK:
        _memo = _BVC_MEMO.get(_mk)
    if _memo is not None and _memo[0] == fetched_at:
        return [dict(c) for c in _memo[1]] or None
    if days and days < _BASE_DAYS:
        # Schwab period=days는 달력 48시간이 아니라 최근 days 거래일을
        # 돌려준다. 초 단위로 자르면 월요일 장전(금요일 세션이 48시간
        # 밖)·주말·연휴 구간에서 직전 세션이 통째로 사라진다. 원본에
        # 실제로 존재하는 세션일 목록의 최근 days일치만 남긴다.
        # 선물(/ES 등)은 CME 세션 기준: 18:00 ET 이후 봉은 다음 거래일
        # 세션 소속이다. 달력 날짜로 묶으면 일요일 저녁 봉이 독립된
        # 하루를 차지해 days=2에서 금요일 RTH가 잘리고, 월요일 휴장일·
        # 장 시작 직전에 get_rth_session이 빈 리스트를 돌려준다.
        # 주식은 시간외(18~20시)도 같은 날짜 소속이라 달력 날짜 그대로.
        # 자른 뒤 BVC를 적용해야 기존 days=2 조회와 σ 윈도우가 동일하다
        # (5일치 전체에 BVC를 먼저 적용하면 절단 머리 부분 분류가 달라진다).
        _is_fut = bool(ssym) and ssym.startswith("/")
        _sess_dates = []
        for c in cs:
            _dt = datetime.fromtimestamp(c["t"], ET)
            _sd = _dt.date()
            if _is_fut and _dt.hour >= 18:
                _sd += timedelta(days=1)
            _sess_dates.append(_sd)
        # 휴장일 세션일(예: MLK 월요일 — 일요일 저녁 봉이 그 날짜로
        # 묶인다)은 정규장이 없어 days를 차지하면 안 된다. 차지하면
        # 휴장일 다음 날 장 시작 직전 days=2가 {휴장일, 오늘}만 남아
        # 직전 정규장(금요일)이 잘린다. 정규장이 있는 세션일만 세어
        # 절단 기준일을 정하고, 그 이후 봉(휴장일 globex 포함)은 유지.
        _rth_dates = sorted({d for d in _sess_dates
                             if d.weekday() < 5 and not _is_market_holiday(d)})
        if _rth_dates:
            _cutoff = _rth_dates[-days] if len(_rth_dates) >= days else _rth_dates[0]
            cs = [dict(c) for c, _sd in zip(cs, _sess_dates) if _sd >= _cutoff]
        else:
            _keep = set(sorted(set(_sess_dates))[-days:])
            cs = [dict(c) for c, _sd in zip(cs, _sess_dates) if _sd in _keep]
    else:
        cs = [dict(c) for c in cs]
    if not cs:
        return None
    apply_bvc(cs)  # BVC 매수/매도 분류 (기존 위크-바디 휴리스틱 대체)
    with _BVC_MEMO_LOCK:
        _BVC_MEMO.pop(_mk, None)  # 재삽입으로 최신 순서 유지 (활성 키 퇴출 방지)
        _BVC_MEMO[_mk] = (fetched_at, cs)
        while len(_BVC_MEMO) > 32:
            _BVC_MEMO.pop(next(iter(_BVC_MEMO)))
    return [dict(c) for c in cs]


def get_candles(token, inst, tf):
    key = normalize_tf(tf)

    def load():
        s_freq, s_days, agg = TF_SPEC[key]
        ssym = INSTR.get(inst)
        base = get_base_candles(token, ssym, s_freq, s_days)
        if not base:
            return None
        cs = aggregate_candles(base, agg) if agg else [dict(c) for c in base]
        return {"candles": cs, "source": f"{SRC_SCHWAB} ({ssym} {TF_LABEL[key]})"}

    return cached(f"candles:{inst}:{key}", 20, load)


def es_front_month_local(now=None):
    """ES 근월물 로컬 계산 (API 프로브 불필요 → 콜드스타트에서도 안정).
    만기: 3,6,9,12월 세 번째 금요일. 만기주 목요일부터 다음 월물로 롤오버."""
    if now is None:
        now = datetime.now(ET)
    quarters = [(3, "H"), (6, "M"), (9, "U"), (12, "Z")]
    y = now.year
    cands = []
    for yy in (y, y + 1):
        for mm, code in quarters:
            d1 = datetime(yy, mm, 1)
            first_fri = d1 + timedelta(days=(4 - d1.weekday()) % 7)
            exp = first_fri + timedelta(days=14)
            roll = (exp - timedelta(days=1)).date()  # 만기주 목요일
            cands.append((roll, yy, code))
    cands.sort(key=lambda x: x[0])
    today = now.date()
    for roll, yy, code in cands:
        if today < roll:
            return f"/ES{code}{str(yy)[-2:]}"
    return f"/ESZ{str(y + 1)[-2:]}"


def get_es_candles(token, tf):
    """ES 선물 캔들 (근월물 자동 결정: 로컬 캘린더 우선, 후보 순차 시도, BVC 분류 포함)"""
    key = normalize_tf(tf)

    def load():
        s_freq, s_days, agg = TF_SPEC[key]
        now = datetime.now(ET)
        cands = [es_front_month_local(now)]
        for c in _futures_candidates("/ES", now):
            if c not in cands:
                cands.append(c)
        base, used = None, None
        for ssym in cands:
            b = get_base_candles(token, ssym, s_freq, s_days)
            if b:
                base, used = b, ssym
                break
        if not base:
            return None
        cs = aggregate_candles(base, agg) if agg else [dict(c) for c in base]
        return {"candles": cs, "source": f"{SRC_SCHWAB} (ES {TF_LABEL[key]})", "es_symbol": used}

    return cached(f"candles:es:{key}", 30, load)


def get_rth_session(candles, now_et=None):
    if not candles:
        return [], False, None
    if now_et is None:
        now_et = datetime.now(ET)
    today = now_et.date()
    is_rth = _is_rth(now_et)
    _close_min = _market_close_min(now_et)
    is_after = (now_et.weekday() < 5 and not _is_market_holiday(now_et)
                and (now_et.hour * 60 + now_et.minute) >= _close_min)

    sessions = OrderedDict()
    for c in candles:
        dt = datetime.fromtimestamp(c["t"], ET)
        d = dt.date()
        if _is_market_holiday(d):
            continue
        d_open = int(ET.localize(datetime(d.year, d.month, d.day, 9, 30, 0)).timestamp())
        _cm = _market_close_min(d)
        d_close = int(ET.localize(datetime(d.year, d.month, d.day, _cm // 60, _cm % 60, 0)).timestamp())
        if d_open <= c["t"] < d_close:   # 마감 시작 봉(시간외)은 제외
            sessions.setdefault(d, []).append(c)

    all_dates = sorted(sessions.keys())
    if is_rth and today in sessions:
        return sessions[today], False, today.strftime("%m/%d")
    if is_after and today in sessions:
        return sessions[today], False, today.strftime("%m/%d")
    priors = [d for d in all_dates if d < today]
    if priors:
        return sessions[priors[-1]], True, priors[-1].strftime("%m/%d")
    if all_dates:
        return sessions[all_dates[-1]], (all_dates[-1] != today), all_dates[-1].strftime("%m/%d")
    return [], False, today.strftime("%m/%d")


def get_overnight_session(candles, now_et=None):
    """야간 세션: 전일 18:00 ET ~ 당일 09:30 ET (ES 24시간 거래용).
    장 시작 전 야간 기관 수급 파악용. sess_date는 'MM/DD 18:00→MM/DD 09:30' 형식."""
    if not candles:
        return [], False, None
    if now_et is None:
        now_et = datetime.now(ET)
    today = now_et.date()
    prev = today - timedelta(days=1)
    start_ts = int(ET.localize(datetime(prev.year, prev.month, prev.day, 18, 0, 0)).timestamp())
    end_ts = int(ET.localize(datetime(today.year, today.month, today.day, 9, 30, 0)).timestamp())
    sess = [c for c in candles if start_ts <= c["t"] < end_ts]
    label = f"{prev.strftime('%m/%d')} 18:00→{today.strftime('%m/%d')} 09:30"
    return sess, False, label


def get_es_session(candles, now_et=None):
    """ES 세션 자동 선택 (주말/야간 대응).
    반환: (bars, mode, sess_date)
    mode: rth_live(평일 정규장) | rth_closed(정규장 마감 직후) | overnight_live(야간 실시간) | prior_rth(주말·휴장 → 최근 정규장)"""
    if not candles:
        return [], "prior_rth", None
    if now_et is None:
        now_et = datetime.now(ET)
    wd = now_et.weekday()
    mins = now_et.hour * 60 + now_et.minute

    # 평일 정규장 (휴장일·조기폐장 반영)
    if _is_rth(now_et):
        bars, _, sess_date = get_rth_session(candles, now_et)
        return bars, "rth_live", sess_date

    # 야간 라이브: 평일 18:00~24:00 / 평일 00:00~09:30 / 일요일 18:00~24:00
    # (금요일 18:00 이후는 주말 휴장이므로 제외)
    # 휴장 반영: 저녁 세션은 다음날이 거래일일 때만, 새벽 세션은 당일이
    # 거래일일 때만 라이브다 (12/24 저녁~12/25 오전은 휴장 — overnight_live 아님.
    # 휴장일 저녁이라도 다음날 거래일이면 재개장 세션이라 라이브로 잡힌다).
    _next_day = now_et.date() + timedelta(days=1)
    # 일요일 저녁은 월요일이 휴장일이어도 CME가 개장하므로 라이브로 본다
    _eve_live = mins >= 1080 and (wd == 6 or (_next_day.weekday() < 5
                                              and not _is_market_holiday(_next_day)))
    _morn_live = mins < 570 and wd < 5 and not _is_market_holiday(now_et)
    overnight_now = _eve_live or _morn_live
    if overnight_now and not (wd == 4 and mins >= 1080):
        # 야간 세션 시작일: 일요일 저녁·평일 저녁이면 당일 18:00, 심야(00:00~09:30)면 전일 18:00
        d = now_et.date() if (wd == 6 or mins >= 1080) else (now_et - timedelta(days=1)).date()
        start_ts = int(ET.localize(datetime(d.year, d.month, d.day, 18, 0, 0)).timestamp())
        now_ts = int(now_et.timestamp())
        bars = [c for c in candles if start_ts <= c["t"] <= now_ts]
        return bars, "overnight_live", f"{d.strftime('%m/%d')} 18:00"

    # 그 외: 토요일, 일요일 18:00 이전, 평일 16:00~18:00(휴장), 금요일 18:00~ → 최근 정규장
    bars, is_prior, sess_date = get_rth_session(candles, now_et)
    mode = "rth_closed" if (wd < 5 and _market_close_min(now_et) <= mins < 1080
                            and not _is_market_holiday(now_et)) else "prior_rth"
    return bars, mode, sess_date


def compute_vwap(spy_candles, ratio, now_et=None):
    sess, is_prior, sess_date = get_rth_session(spy_candles, now_et)
    if not sess or not ratio:
        return None
    cum_v = cum_tp = 0.0
    val = None
    for c in sess:
        if c["v"] <= 0:
            continue
        tp = (c["h"] + c["l"] + c["c"]) / 3.0 * ratio
        cum_v += c["v"]
        cum_tp += tp * c["v"]
        val = cum_tp / cum_v
    return {"val": round(val, 2), "is_prior": is_prior, "sess_date": sess_date} if val else None


def compute_volume_profile(spy_candles, ratio, source, now_et=None):
    sess, is_prior, sess_date = get_rth_session(spy_candles, now_et)
    if not sess or not ratio:
        return None
    bins, total = {}, 0.0
    for c in sess:
        if c["v"] <= 0:
            continue
        lo, hi = min(c["l"], c["h"]) * ratio, max(c["l"], c["h"]) * ratio
        b_lo, b_hi = min(c["o"], c["c"]) * ratio, max(c["o"], c["c"]) * ratio
        lo_b, hi_b = int(round(lo / 5.0)) * 5, int(round(hi / 5.0)) * 5
        rng = list(range(lo_b, hi_b + 5, 5))
        if not rng:
            continue
        weights = [2.5 if b_lo - 2.5 <= b <= b_hi + 2.5 else 1.0 for b in rng]
        w_sum = sum(weights)
        for b, w in zip(rng, weights):
            each = c["v"] * (w / w_sum)
            bins[b] = bins.get(b, 0.0) + each
            total += each

    if not bins or total <= 0:
        return None
    keys = sorted(bins)
    poc = max(bins, key=bins.get)
    target = total * 0.70
    cur, lo_i, hi_i = bins[poc], keys.index(poc), keys.index(poc)
    while cur < target and (lo_i > 0 or hi_i < len(keys) - 1):
        up = bins[keys[hi_i + 1]] if hi_i + 1 < len(keys) else -1.0
        dn = bins[keys[lo_i - 1]] if lo_i > 0 else -1.0
        if up >= dn:
            hi_i += 1
            cur += up
        else:
            lo_i -= 1
            cur += dn

    prefix = f"[전일({sess_date}) 마감 · 09:30 ET 리셋] " if is_prior else ""
    return {
        "val": float(keys[lo_i]), "poc": float(poc), "vah": float(keys[hi_i]),
        "bins": [{"p": float(k), "v": round(v, 1)} for k, v in sorted(bins.items())],
        "source": f"{source} x SPX/SPY 환산 · {prefix}{sess_date} 정규장 · 5pt 구간 POC",
    }


def detect_cvd_divergence(bars):
    """고전적 다이버전스: 가격 고점(저점) 시점의 CVD 값을 비교 (세션 3분할: 초반 vs 후반).
    bars: {h, l, cvd_line} 포함. 반환: None 또는 {"type": "bearish"/"bullish", "text": ...}"""
    n = len(bars)
    if n < 12:
        return None
    third = n // 3
    prev, rec = bars[:third], bars[2 * third:]
    if not prev or not rec:
        return None
    cvd_rng = (max(b["cvd_line"] for b in bars) - min(b["cvd_line"] for b in bars)) or 1.0
    # 약세 다이버전스: 가격은 신고가인데 고점 시점 CVD는 하락 (노이즈 방지: CVD 차가 전체 레인지의 3% 초과)
    ph_prev = max(prev, key=lambda b: b["h"])
    ph_rec = max(rec, key=lambda b: b["h"])
    if ph_rec["h"] > ph_prev["h"] and (ph_prev["cvd_line"] - ph_rec["cvd_line"]) > cvd_rng * 0.03:
        return {"type": "bearish",
                "text": f"약세 다이버전스 (가격 고점↑ {ph_prev['h']:,.1f}→{ph_rec['h']:,.1f}, CVD↓) — 매수 압력 약화"}
    # 강세 다이버전스: 가격은 신저가인데 저점 시점 CVD는 상승
    pl_prev = min(prev, key=lambda b: b["l"])
    pl_rec = min(rec, key=lambda b: b["l"])
    if pl_rec["l"] < pl_prev["l"] and (pl_rec["cvd_line"] - pl_prev["cvd_line"]) > cvd_rng * 0.03:
        return {"type": "bullish",
                "text": f"강세 다이버전스 (가격 저점↓ {pl_prev['l']:,.1f}→{pl_rec['l']:,.1f}, CVD↑) — 매도 압력 약화"}
    return None


def compute_cvd(candles, tf_key, source, symbol="SPY", now_et=None, vol_unit="shares", session="rth"):
    """CVD 계산. session="overnight"이면 전일 18:00~당일 09:30 야간 세션,
    session="auto"이면 현재 시각 기준 세션 자동 선택 (정규장/야간LIVE/휴장).
    vol_unit: "shares" 또는 "contracts"(ES 선물)."""
    if not candles:
        return None
    tf_label = TF_LABEL.get(tf_key, tf_key)
    if now_et is None:
        now_et = datetime.now(ET)
    if session == "auto":
        bars, mode, sess_date = get_es_session(candles, now_et)
        is_prior = (mode == "prior_rth")
    elif session == "overnight":
        bars, is_prior, sess_date = get_overnight_session(candles, now_et)
        mode = "overnight_done"
    else:
        bars, is_prior, sess_date = get_rth_session(candles, now_et)
        mode = "prior_rth" if is_prior else "rth_live"
    if not bars:
        return None

    unit_label = "계약" if vol_unit == "contracts" else "주"
    buy = sell = running = 0.0
    out = []
    for c in bars:
        v = c["v"]
        # 1분봉에서 누적된 매수/매도 볼륨(BVC 추정치)을 그대로 합산
        if "buy_v" in c and "sell_v" in c and (c["buy_v"] + c["sell_v"]) > 0:
            b_v, s_v = c["buy_v"], c["sell_v"]
        else:
            b_v, s_v = split_bar_volume(c)

        delta = b_v - s_v
        buy += b_v
        sell += s_v
        running += delta
        out.append({"t": c["t"], "vol": round(v / 1000.0, 2), "is_bull": delta >= 0,
                    "cvd_line": round(running / 1000.0, 2),
                    "h": c["h"], "l": c["l"], "c": c["c"]})

    total = buy + sell
    if total <= 0:
        return None
    buy_pct_raw = buy / total * 100
    buy_pct = int(round(buy_pct_raw))
    sell_pct = 100 - buy_pct
    # 톤은 반올림 전 값으로 판정 (감사 사소 14)
    status, tone = ("Buying Pressure", "bull") if buy_pct_raw >= 53 else (("Selling Pressure", "bear") if buy_pct_raw <= 47 else ("Balanced", "flat"))

    # 다이버전스 + 모멘텀 (최근 6봉 CVD 변화)
    divergence = detect_cvd_divergence(out)
    m_n = min(6, len(out))
    mom_val = out[-1]["cvd_line"] - out[-m_n]["cvd_line"]  # 천 단위
    mom_dir = "up" if mom_val > 0 else ("down" if mom_val < 0 else "flat")
    mom_txt = {"up": "가속↑", "down": "감속↓", "flat": "정체→"}[mom_dir]
    momentum = {"dir": mom_dir, "val": round(mom_val, 2),
                "text": f"CVD 모멘텀 {mom_txt} (최근 {max(1, m_n - 1)}개 구간 {mom_val:+.1f}K {unit_label})"}

    end_ts = bars[-1]["t"]
    _tf_min = {"1m": 1, "5m": 5, "10m": 10, "15m": 15, "30m": 30, "1h": 60}.get(tf_key, 10)
    _win_anchor = end_ts + _tf_min * 60  # 마지막 봉 종료 시각 기준 창 (감사 N7)
    if mode == "overnight_live":
        aggregate_range = f"야간 LIVE ({sess_date} → {now_et.strftime('%m/%d %H:%M')} ET) · {len(bars)}개 {tf_label} 봉"
        prefix, sess_label = "", "야간 LIVE"
    elif mode == "overnight_done":
        aggregate_range = f"야간 ({sess_date} ET) · {len(bars)}개 {tf_label} 봉"
        prefix, sess_label = "", "야간"
    elif mode == "rth_closed":
        _cm = _market_close_min(now_et)
        aggregate_range = f"{sess_date} 정규장 마감 (09:30 ~ {_cm // 60:02d}:{_cm % 60:02d} ET) · {len(bars)}개 {tf_label} 봉"
        prefix, sess_label = "", "정규장"
    else:
        aggregate_range = f"{sess_date} {'전일' if is_prior else ''}정규장 (09:30 ~ {datetime.fromtimestamp(end_ts, ET).strftime('%H:%M:%S ET')}) · {len(bars)}개 {tf_label} 봉"
        prefix = f"[전일({sess_date}) 마감 · 09:30 ET 리셋] " if is_prior else ""
        sess_label = "정규장"

    def fmt_v(v):
        return f"{v/1e6:.2f}M" if v >= 1e6 else (f"{v/1e3:.1f}K" if v >= 1e3 else f"{v:.0f}")

    # 최근 10분/30분/60분 매수/매도 % (2026-12-10: 세션 전체와 함께 표시)
    # 마지막 봉 기준 각 창 이내 봉만 합산 (시계 기준, TF 무관)
    def recent_pct(seconds):
        rb = rs = 0.0
        for c in bars:
            if c["t"] + _tf_min * 60 <= _win_anchor - seconds:
                continue
            if "buy_v" in c and "sell_v" in c and (c["buy_v"] + c["sell_v"]) > 0:
                rb += c["buy_v"]; rs += c["sell_v"]
            else:
                b2, s2 = split_bar_volume(c)
                rb += b2; rs += s2
        rt = rb + rs
        if rt > 0:
            bp_raw = rb / rt * 100
            bp = int(round(bp_raw))
            return bp, 100 - bp, fmt_v(rb), fmt_v(rs), round(bp_raw, 1)
        return None, None, None, None, None

    buy_pct_10, sell_pct_10, buy_vol_10, sell_vol_10, buy_pct_10_raw = recent_pct(600)
    buy_pct_30, sell_pct_30, buy_vol_30, sell_vol_30, buy_pct_30_raw = recent_pct(1800)
    buy_pct_60, sell_pct_60, buy_vol_60, sell_vol_60, buy_pct_60_raw = recent_pct(3600)

    return {
        "source": f"{source} {'· [전일 마감]' if is_prior else ''}",
        "data_time": datetime.fromtimestamp(end_ts, ET).strftime("%m/%d %H:%M:%S ET"),
        "last_bar_time": datetime.fromtimestamp(end_ts, ET).strftime("%H:%M:%S ET"),
        "is_prior": is_prior, "session_date": sess_date, "session_mode": mode,
        "status": f"{status}{' (전일)' if is_prior else ''}", "tone": tone,
        "aggregate_range": aggregate_range,
        "data_desc": f"{symbol} {prefix}{sess_label} · {source} · 체결 압력 CVD (BVC 추정치) · 단위: {unit_label}",
        "buy_pct": buy_pct, "sell_pct": sell_pct, "buy_vol": fmt_v(buy), "sell_vol": fmt_v(sell),
        "buy_pct_10": buy_pct_10, "sell_pct_10": sell_pct_10,
        "buy_vol_10": buy_vol_10, "sell_vol_10": sell_vol_10,
        "buy_pct_30": buy_pct_30, "sell_pct_30": sell_pct_30,
        "buy_vol_30": buy_vol_30, "sell_vol_30": sell_vol_30,
        "buy_pct_60": buy_pct_60, "sell_pct_60": sell_pct_60,
        "buy_pct_60_raw": buy_pct_60_raw, "buy_pct_raw": round(buy_pct_raw, 1),
        "buy_vol_60": buy_vol_60, "sell_vol_60": sell_vol_60,
        "recent_vol": fmt_v(bars[-1]["v"]), "total_vol": fmt_v(total),
        "vol_scale": 1000,  # bars[].vol / cvd_line 단위: 천 단위 → 실제 수량 환산 배율
        "vol_unit": vol_unit, "vol_unit_label": unit_label,
        "divergence": divergence, "momentum": momentum,
        "bars": out, "summary_text": f"CVD Flow: Buy {buy_pct}% / Sell {sell_pct}% in session.",
    }


# ─────────────────────────────────────────────────────────────
# GEX & 방향 분석 & 변동성 쇼크
# ─────────────────────────────────────────────────────────────
def bs_gamma(S, K, T, sigma, r=0.0):
    if S <= 0 or K <= 0 or T <= 0 or sigma <= 0:
        return 0.0
    try:
        d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T))
        pdf = math.exp(-0.5 * d1 * d1) / math.sqrt(2.0 * math.pi)
        g = pdf / (S * sigma * math.sqrt(T))
        return g if math.isfinite(g) else 0.0
    except Exception:
        return 0.0


def ema_series(values, period):
    if not values:
        return []
    k = 2.0 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def rsi_series(closes, period=14):
    if len(closes) < period + 1:
        return []
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_g = sum(gains[:period]) / period
    avg_l = sum(losses[:period]) / period
    calc = lambda g, l: 50.0 if l == 0 and g == 0 else (100.0 if l == 0 else 100.0 - (100.0 / (1.0 + g / l)))
    out = [round(calc(avg_g, avg_l), 1)]
    for i in range(period, len(gains)):
        avg_g = (avg_g * (period - 1) + gains[i]) / period
        avg_l = (avg_l * (period - 1) + losses[i]) / period
        out.append(round(calc(avg_g, avg_l), 1))
    return out


def rsi_early_signal(closes, period=14, ma_period=14, window=4):
    """RSI 조기 경보 신호 — SPY 5분봉 RSI-14 전환 + 이동평균 동의.
    봇의 rsi_turn + rsi_ma_state와 같은 기준 (2026-11-28, James 요청).
    대시보드에서 발송 (봇이 아님). 확정 전환이 아니라 반등/하락 시작 신호라
    오보가 있을 수 있다.
    returns {"dir": "up"|"down"|None, "rsi": float, "ma": float|None, "note": str}
    - dir up: RSI가 과매도(<30)에서 30 위로 돌아섰고 RSI > MA.
    - dir down: RSI가 과매수(>70)에서 70 아래로 돌아섰고 RSI < MA."""
    rs = rsi_series(closes, period=period)
    if not rs:
        return {"dir": None, "rsi": 50.0, "ma": None, "note": ""}
    rsi = rs[-1]
    recent = rs[-window:] if len(rs) >= window else rs
    # 이동평균 (14봉 SMA) — RSI 시리즈의 최근 ma_period개 평균.
    ma = None
    if len(rs) >= ma_period:
        ma = round(sum(rs[-ma_period:]) / ma_period, 1)
    turn, note = None, ""
    if rsi > 30 and min(recent) < 30:
        turn, note = "up", f"RSI 과매도 반전 ({min(recent):.0f}→{rsi:.0f})"
    elif rsi < 70 and max(recent) > 70:
        turn, note = "down", f"RSI 과매수 반전 ({max(recent):.0f}→{rsi:.0f})"
    if not turn or ma is None:
        return {"dir": None, "rsi": rsi, "ma": ma, "note": note}
    if turn == "up" and rsi > ma:
        return {"dir": "up", "rsi": rsi, "ma": ma, "note": note}
    if turn == "down" and rsi < ma:
        return {"dir": "down", "rsi": rsi, "ma": ma, "note": note}
    return {"dir": None, "rsi": rsi, "ma": ma, "note": note}


def rsi_50_signal(closes, period=14, ma_period=14, move_min=10.0, lookback=10):
    """RSI 50선 돌파/이탈 신호 — SPY 5분봉 RSI-14 + 이동평균 동의.
    James 관찰 (2026-11-28): RSI가 50 밑에서 못 뚫으면 하락 추세.
    RSI가 30 미만에서 이동평균을 강하게 뚫고 오르면 상승, 이동평균을
    뚫고 내려가면서 50 밑으로 강하게 뚫으면 하락 (50% 이상 확률).
    조기 경보보다 늦지만 더 확실한 모멘텀 전환 확인.
    횡보장에서 RSI가 50 근처를 오가며 오보를 내는 걸 막기 위해, 50을
    넘는 움직임이 최근 저점/고점 대비 10pt 이상인 '강한' 이동일 때만 발동.
    returns {"dir": "up"|"down"|None, "rsi": float, "ma": float|None, "note": str}
    - dir up: RSI가 50을 위로 돌파 (직전 봉 50 이하 → 지금 50 위) + RSI > MA
      + 최근 저점 대비 10pt 이상 상승.
    - dir down: RSI가 50을 아래로 이탈 (직전 봉 50 이상 → 지금 50 미만) + RSI < MA
      + 최근 고점 대비 10pt 이상 하락."""
    rs = rsi_series(closes, period=period)
    if len(rs) < 2:
        return {"dir": None, "rsi": 50.0, "ma": None, "note": ""}
    rsi, prev = rs[-1], rs[-2]
    ma = None
    if len(rs) >= ma_period:
        ma = round(sum(rs[-ma_period:]) / ma_period, 1)
    if ma is None:
        return {"dir": None, "rsi": rsi, "ma": ma, "note": ""}
    recent = rs[-lookback:] if len(rs) >= lookback else rs
    # 교차가 최근 3봉 안에 있었으면 인정 (크론이 한 번 늦어도 영구 누락 방지)
    _up_ks = [k for k in range(max(1, len(rs) - 3), len(rs)) if rs[k - 1] <= 50 < rs[k]]
    _dn_ks = [k for k in range(max(1, len(rs) - 3), len(rs)) if rs[k - 1] >= 50 > rs[k]]
    if _up_ks and rsi > 50 and rsi > ma and (rsi - min(recent)) >= move_min:
        _k = _up_ks[-1]  # 실제 교차 봉 기준 문구 (직전 봉 prev 아님)
        return {"dir": "up", "rsi": rsi, "ma": ma,
                "note": f"RSI 50 돌파 ({rs[_k - 1]:.0f}→{rs[_k]:.0f})"}
    if _dn_ks and rsi < 50 and rsi < ma and (max(recent) - rsi) >= move_min:
        _k = _dn_ks[-1]
        return {"dir": "down", "rsi": rsi, "ma": ma,
                "note": f"RSI 50 이탈 ({rs[_k - 1]:.0f}→{rs[_k]:.0f})"}
    return {"dir": None, "rsi": rsi, "ma": ma, "note": ""}


def rsi_divergences(candles, period=14, pivot=5, max_each=2):
    """RSI 다이버전스 (Bull/Bear) — SPY 5분봉 가격 저점/고점 vs RSI 저점/고점.
    TradingView RSI 패널의 Bull/Bear 라벨과 같은 기준 (2026-11-29, James 요청).
    - Bull (강세 다이버전스): 가격은 더 낮은 저점, RSI는 더 높은 저점.
      하락 힘이 약해졌다는 뜻, 반등 가능 신호 (확정 아님).
    - Bear (약세 다이버전스): 가격은 더 높은 고점, RSI는 더 낮은 고점.
      상승 힘이 약해졌다는 뜻, 하락 가능 신호 (확정 아님).
    피벗: 앞뒤 pivot봉보다 낮음/높은 봉 (pivot=5, 11봉 창 — TradingView 다이버전스
    지표와 같은 기준. pivot=2(5봉 창)는 잡음이 많아 아침 Bull을 놓치거나 가짜
    Bear를 만들었음 — 2026-12-01 James 지적). RSI 피벗은
    가격 피벗과 ±2봉 안에서 매칭. 차트 표시용이라 거래·알림에는 영향 없음.
    returns [{"type": "bull"|"bear", "idx": int, "rsi": float}] — idx는
    RSI 시리즈(전체) 안의 인덱스. 종류별 최근 max_each개까지."""
    closes = [c["c"] for c in candles]
    lows = [c["l"] for c in candles]
    highs = [c["h"] for c in candles]
    rs = rsi_series(closes, period=period)
    if len(rs) < 10:
        return []
    # RSI[i] ↔ candle[i+14]. RSI와 같은 길이로 자른다.
    n = len(rs)
    _l = lows[period:period + n]
    _h = highs[period:period + n]

    def pivots(vals, kind):
        out = []
        for i in range(pivot, len(vals) - pivot):
            w = vals[i - pivot:i + pivot + 1]
            if kind == "low" and vals[i] == min(w):
                out.append(i)
            elif kind == "high" and vals[i] == max(w):
                out.append(i)
        return out

    def nearest_rsi_pivot(r_pivots, price_idx, tol=2):
        best = None
        for ri in r_pivots:
            if abs(ri - price_idx) <= tol:
                if best is None or abs(ri - price_idx) < abs(best - price_idx):
                    best = ri
        return best

    p_lows = pivots(_l, "low")
    p_highs = pivots(_h, "high")
    r_lows = pivots(rs, "low")
    r_highs = pivots(rs, "high")
    bulls, bears = [], []
    # Bull: 연속된 두 가격 저점 중, 나중 저점이 더 낮고 RSI 저점은 더 높음.
    for k in range(len(p_lows) - 1):
        p1, p2 = p_lows[k], p_lows[k + 1]
        r1 = nearest_rsi_pivot(r_lows, p1)
        r2 = nearest_rsi_pivot(r_lows, p2)
        if r1 is not None and r2 is not None and _l[p2] < _l[p1] and rs[r2] > rs[r1]:
            bulls.append({"type": "bull", "idx": p2, "rsi": round(rs[r2], 1)})
    # Bear: 연속된 두 가격 고점 중, 나중 고점이 더 높고 RSI 고점은 더 낮음.
    for k in range(len(p_highs) - 1):
        p1, p2 = p_highs[k], p_highs[k + 1]
        r1 = nearest_rsi_pivot(r_highs, p1)
        r2 = nearest_rsi_pivot(r_highs, p2)
        if r1 is not None and r2 is not None and _h[p2] > _h[p1] and rs[r2] < rs[r1]:
            bears.append({"type": "bear", "idx": p2, "rsi": round(rs[r2], 1)})
    out = bulls[-max_each:] + bears[-max_each:]
    out.sort(key=lambda d: d["idx"])
    return out


def parse_schwab_chain(data, exp_date):
    contracts = []
    _raw = []
    for side, mkey in (("C", "callExpDateMap"), ("P", "putExpDateMap")):
        for ekey, strikes in (data.get(mkey) or {}).items():
            if ekey.split(":")[0] != exp_date:
                continue
            for skey, arr in (strikes or {}).items():
                for o in arr or []:
                    if not isinstance(o, dict):
                        continue
                    K = num(o.get("strikePrice")) or num(skey)
                    if K is None:
                        continue
                    iv = num(o.get("volatility"))
                    _sym = str(o.get("symbol") or "").strip()
                    # Schwab settlementType은 "P"(PM)/"A"(AM)로 오는 경우가 많다
                    _pm = (str(o.get("settlementType") or "").strip().upper() in ("P", "PM")
                           or _sym.startswith("SPXW"))
                    _raw.append((_pm, {
                        "K": K, "side": side, "oi": num(o.get("openInterest")) or 0.0,
                        "vol": num(o.get("totalVolume")) or num(o.get("volume")) or 0.0,
                        "iv": (iv / 100.0) if iv and 0.01 <= (iv / 100.0) <= 5.0 else None,
                        "gamma": num(o.get("gamma")), "bid": num(o.get("bid")), "ask": num(o.get("ask")), "last": num(o.get("last")),
                    }))
    # 월간 만기일에는 AM(SPX)·PM(SPXW)이 같은 날짜로 함께 온다. 0DTE
    # 판정·거래 대상은 PM(SPXW)이므로 PM이 있으면 PM만 쓴다 (합산 금지).
    if any(pm for pm, _ in _raw):
        contracts = [c for pm, c in _raw if pm]
    else:
        contracts = [c for _, c in _raw]
    return contracts


def fetch_schwab_chain(token, today_date):
    """SPX/SPXW 옵션 체인 조회.
    주말·공휴일에는 만기가 없으므로, 만기가 존재하는 가장 가까운 거래일로
    앞으로 롤링해 조회한다 (최대 7일)."""
    if not token:
        return None, {"reason": "토큰 없음"}

    def try_date(d):
        t = d.isoformat()
        data = schwab_get(token, "/chains", {"symbol": "$SPX", "contractType": "ALL", "strikeCount": 80, "includeUnderlyingQuote": "false", "fromDate": t, "toDate": t}, timeout=6)
        used_sym = "$SPX"
        exps = set()
        if isinstance(data, dict):
            for mk in ("callExpDateMap", "putExpDateMap"):
                for k in (data.get(mk) or {}).keys():
                    exps.add(k.split(":")[0])
        # 월간 만기일에 $SPX가 AM 계약만 반환하면 t in exps라 폴백을
        # 건너뛰고 AM 체인을 그대로 쓰게 된다. PM(SPXW) 계약이 하나도
        # 없으면 $SPXW로 폴백한다.
        _has_pm = False
        if isinstance(data, dict):
            for mk in ("callExpDateMap", "putExpDateMap"):
                for k, strikes in (data.get(mk) or {}).items():
                    if k.split(":")[0] != t:
                        continue
                    for arr in (strikes or {}).values():
                        for o in arr or []:
                            if isinstance(o, dict) and (
                                    str(o.get("settlementType") or "").strip().upper() in ("P", "PM")
                                    or str(o.get("symbol") or "").strip().startswith("SPXW")):
                                _has_pm = True
                                break
                        if _has_pm:
                            break
                    if _has_pm:
                        break
        if t not in exps or not _has_pm:
            data_spxw = schwab_get(token, "/chains", {"symbol": "$SPXW", "contractType": "ALL", "strikeCount": 80, "includeUnderlyingQuote": "false", "fromDate": t, "toDate": t}, timeout=6)
            if isinstance(data_spxw, dict):
                _exps_w = {k.split(":")[0] for mk in ("callExpDateMap", "putExpDateMap") for k in (data_spxw.get(mk) or {}).keys()}
                if t in _exps_w or t not in exps:
                    data, used_sym, exps = data_spxw, "$SPXW", _exps_w
                    _has_pm = used_sym == "$SPXW" and t in exps
        # PM 계약이 끝내 없으면(AM-only + SPXW 조회 실패) 이 날짜를 쓰지
        # 않는다 — AM 체인으로 계산한 GEX는 잘못된 값이라 없는 것보다 나쁘다.
        # 다음 거래일로 롤링해 PM 체인을 찾는다.
        return data, used_sym, (t in exps and _has_pm)

    d = today_date
    data = used_sym = exp = None
    got_response = False
    for _ in range(7):
        # 주말·휴장일(예: 12/25 크리스마스)은 만기가 없으므로 /chains
        # 호출 없이 건너뛴다 — 조기폐장 다음날이 휴장일이면 헛호출 2회 절약.
        if d.weekday() < 5 and not _is_market_holiday(d):
            _data, _sym, ok = try_date(d)
            if isinstance(_data, dict):
                got_response = True
            if ok:
                data, used_sym, exp = _data, _sym, d.isoformat()
                break
        d += timedelta(days=1)
    if not exp:
        return None, {"reason": "만기 없음" if got_response else "체인 응답 없음 (토큰·API 확인)"}

    contracts = parse_schwab_chain(data, exp)
    dte = (datetime.strptime(exp, "%Y-%m-%d").date() - today_date).days
    return ((contracts, exp) if contracts else None), {"used_symbol": used_sym, "is_0dte": dte == 0, "dte_days": dte}


def _abs_pin_strength(by_strike):
    """ABS PIN 자석 강도 (2026-12-23 James 결정: 강함/보통/약함 라벨).

    절대 금액(M$)은 그날 전체 감마 규모에 따라 달라져 단독 판정 금지
    (James 원칙) — 상대 지표 두 개를 조합한다.
    - ratio: 1위 행사가 abs GEX / 2위 행사가 abs GEX. 한 행사가에
      얼마나 몰렸는지. 1.8배 이상이면 2위가 절반 수준이라 핀이 뚜렷하다.
    - share: 1위 / 표시 행사가 전체 abs GEX 합. 25% 이상이면 네 행사가
      중 하나가 전체의 1/4을 차지하는 집중 상태다.
    강함: ratio>=1.8 또는 share>=25% (둘 중 하나만으로 집중 인정)
    약함: ratio<1.3 이고 share<12% (2위와 비슷하고 비중도 낮아 분산)
    그 외 보통. 수량 0/데이터 없으면 (None, None, None) — N/A 원칙.
    abs GEX(|콜|+|풋|) 기준인 이유: abs_pin 행사가 선정 자체가 이 값
    기준이라, 강도도 같은 값으로 재야 카드 숫자와 모순이 없다."""
    vals = sorted((s.get("abs_gex_m", 0) or 0 for s in (by_strike or [])),
                  reverse=True)
    vals = [v for v in vals if v > 0]
    if not vals:
        return None, None, None
    top = vals[0]
    total = sum(vals)
    share = top / total if total > 0 else None
    ratio = top / vals[1] if len(vals) > 1 else None
    if (ratio is not None and ratio >= 1.8) or (share is not None and share >= 0.25):
        strength = "강함"
    elif (ratio is None or ratio < 1.3) and (share is not None and share < 0.12):
        strength = "약함"
    else:
        strength = "보통"
    return strength, (round(ratio, 2) if ratio is not None else None), \
        (round(share, 3) if share is not None else None)


def analyze_gex(contracts, spot, scale, exp_date, now_et, source, diag=None):
    S = spot / scale
    y, m, d = (int(x) for x in exp_date.split("-"))
    _ecm = _market_close_min(datetime(y, m, d).date())  # 조기폐장일 만기 13:00
    exp_dt = ET.localize(datetime(y, m, d, _ecm // 60, _ecm % 60))
    secs = max((exp_dt - now_et).total_seconds(), 600.0)  # 마감 직전 감마 과소 방지 (감사 사소 15)
    T = secs / SECONDS_PER_YEAR

    use = [c for c in contracts if 0.88 * S <= c["K"] <= 1.12 * S and (c["oi"] > 0 or c.get("vol", 0) > 0)]
    if len(use) < 6:
        return None

    per = {}
    gamma_schwab = gamma_calc = 0
    # 진단용: 콜/풋별 감마 출처 집계 (11:00 콜 GEX 실종 진단용)
    gex_side_diag = {"C": {"schwab": 0, "bs": 0, "none": 0}, "P": {"schwab": 0, "bs": 0, "none": 0}}
    for c in use:
        raw_g = c["gamma"]
        g = raw_g or (bs_gamma(S, c["K"], T, c["iv"]) if c["iv"] else None)
        _gsrc = "schwab" if raw_g else ("bs" if c["iv"] else "none")
        gex_side_diag[c["side"]][_gsrc] += 1
        if g:
            gamma_schwab += 1 if raw_g else 0
            gamma_calc += 0 if raw_g else 1

        e = per.setdefault(c["K"], {"call_gex": 0.0, "put_gex": 0.0, "call_oi": 0.0, "put_oi": 0.0,
                                    "call_vol": 0.0, "put_vol": 0.0, "call_qty": 0.0, "put_qty": 0.0,
                                    "iv_call": None, "iv_put": None})
        # GEX 수량 = OI + 당일 거래량 40% (James 결정 2026-12-22).
        # 0DTE OI는 전날 정산분이라 당일 개시 포지션이 빠져 과소평가되고,
        # 거래량 전부는 청산이 섞여 과대평가되므로 일부만 반영한다.
        eff_qty = c["oi"] + 0.4 * c.get("vol", 0.0)
        e["call_qty" if c["side"] == "C" else "put_qty"] += eff_qty
        if c.get("iv") and e["iv_call" if c["side"] == "C" else "iv_put"] is None:
            e["iv_call" if c["side"] == "C" else "iv_put"] = c["iv"]

        if c["side"] == "C":
            e["call_oi"] += c["oi"]
            e["call_vol"] += c.get("vol", 0.0)
        else:
            e["put_oi"] += c["oi"]
            e["put_vol"] += c.get("vol", 0.0)

        if g and eff_qty > 0:
            dg = g * eff_qty * 100.0 * S * S * 0.01
            if c["side"] == "C":
                e["call_gex"] += dg
            else:
                e["put_gex"] -= dg

    if not per:
        return None

    # 월은 현물 바깥쪽에서만 탐색 (감사 C1 — 반대편 월로 쇼크 오발동 방지)
    calls_gex = [k for k, e in per.items() if e["call_gex"] > 0 and k >= S]
    puts_gex = [k for k, e in per.items() if e["put_gex"] < 0 and k <= S]
    call_wall = max(calls_gex, key=lambda k: per[k]["call_gex"]) * scale if calls_gex else None
    put_wall = min(puts_gex, key=lambda k: per[k]["put_gex"]) * scale if puts_gex else None
    net_total = sum(e["call_gex"] + e["put_gex"] for e in per.values())

    # EM: bid/ask 양쪽 유효한 mid만, ATM 거리 상한, 범위 가드 (감사 N10).
    # 정의: ATM 스트래들 가격 (≈0.8σ). 버퍼 공식은 이 정의를 기준으로 한다.
    by_k = {}
    for c in contracts:
        if c.get("bid") and c.get("ask") and c["ask"] >= c["bid"] > 0:
            by_k.setdefault(c["K"], {})[c["side"]] = (c["bid"] + c["ask"]) / 2.0
    both = {k: v for k, v in by_k.items() if "C" in v and "P" in v}
    straddle = None
    if both:
        atm_k = min(both, key=lambda x: abs(x - S))
        if abs(atm_k - S) <= max(10.0 / scale, S * 0.005):
            straddle = both[atm_k]["C"] + both[atm_k]["P"]
    em_pt = straddle * scale if straddle else None
    if em_pt is not None and not (0 < em_pt < S * scale * 0.10):
        em_pt = None

    by_strike = []
    for K, e in sorted(sorted(per.items(), key=lambda kv: abs(kv[0] - S))[:14], key=lambda kv: kv[0]):
        c_gex_val = round(e["call_gex"] / 1e6, 2)
        p_gex_val = round(abs(e["put_gex"]) / 1e6, 2)
        net_gex_m = round((e["call_gex"] + e["put_gex"]) / 1e6, 2)
        abs_gex_m = round(abs(c_gex_val) + p_gex_val, 1)

        by_strike.append({
            "strike": round(K * scale, 1),
            "call_oi": int(e["call_oi"]),
            "put_oi": int(e["put_oi"]),
            "call_vol": int(e["call_vol"]),
            "put_vol": int(e["put_vol"]),
            "call_gex_m": c_gex_val,
            "put_gex_m": p_gex_val,
            "net_gex_m": net_gex_m,
            "abs_gex_m": abs_gex_m,
        })

    abs_pin_strike = None
    abs_pin_val = 0.0
    abs_pin_strength = abs_pin_ratio = abs_pin_share = None
    if by_strike:
        top_pin = max(by_strike, key=lambda s: s.get("abs_gex_m", 0))
        # OI가 없어 전부 0이면 핀 행사가를 만들지 않는다 (밤 시간 N/A 표시)
        if top_pin["abs_gex_m"] > 0:
            abs_pin_strike = top_pin["strike"]
            abs_pin_val = top_pin["abs_gex_m"]
            abs_pin_strength, abs_pin_ratio, abs_pin_share = \
                _abs_pin_strength(by_strike)

    # Max Pain: 옵션 매도자(작성자) 전체 손실이 최소화되는 행사가.
    # 0DTE 만일에는 핀 효과로 종가가 Max Pain 근처로 끌려가는 경향.
    _max_pain = None
    _oi_all = {}
    try:
        for c in contracts:
            e = _oi_all.setdefault(c["K"], {"call_oi": 0.0, "put_oi": 0.0})
            e["call_oi" if c["side"] == "C" else "put_oi"] += c["oi"]
        # OI가 전부 0이면(야간 OI 갱신 전) 모든 행사가의 손실이 0이라
        # min()이 최저 행사가를 가짜 Max Pain으로 반환한다 — 만들지 않는다.
        if _oi_all and sum(e["call_oi"] + e["put_oi"] for e in _oi_all.values()) > 0:
            _strikes = sorted(_oi_all.keys())
            def _writer_loss(px):
                tot = 0.0
                for k, e in _oi_all.items():
                    tot += max(0.0, px - k) * e["call_oi"] + max(0.0, k - px) * e["put_oi"]
                return tot
            _max_pain = min(_strikes, key=_writer_loss) * scale
    except Exception:
        logger.exception("max pain calc failed")
        _max_pain = None
    _before_close = (now_et.hour * 60 + now_et.minute) < _market_close_min(now_et)
    is_0dte_session = bool((_before_close and exp_date == now_et.date().isoformat())
                           or (not _before_close and exp_date > now_et.date().isoformat()))

    # --- Gamma Flip: spot을 움직이며 총 GEX=0인 지점 (표준 정의, 감사 N9) ---
    real_gamma_flip = None
    gamma_flip_note = None
    try:
        def _total_gex_at(s_prime):
            tot = 0.0
            for k, e in per.items():
                iv_c = e.get("iv_call") or e.get("iv_put")
                iv_p = e.get("iv_put") or e.get("iv_call")
                if e["call_qty"] > 0 and iv_c:
                    tot += bs_gamma(s_prime, k, T, iv_c) * e["call_qty"] * 100.0 * s_prime * s_prime * 0.01
                if e["put_qty"] > 0 and iv_p:
                    tot -= bs_gamma(s_prime, k, T, iv_p) * e["put_qty"] * 100.0 * s_prime * s_prime * 0.01
            return tot

        step = max(1.0 / scale, S * 0.001)
        grid = []
        s_cur = S * 0.94
        while s_cur <= S * 1.06:
            grid.append((s_cur, _total_gex_at(s_cur)))
            s_cur += step
        crossings = []
        for (s1, g1), (s2, g2) in zip(grid, grid[1:]):
            # 부호가 실제로 바뀌는 구간만 교차로 인정. OI=0이면 전 구간 0이라
            # 옛 코드는 현물 자체를 가짜 플립으로 반환했다 (2026-12-22 야간).
            if (g1 < 0 < g2) or (g1 > 0 > g2):
                crossings.append(s1 + (s2 - s1) * (0.0 - g1) / (g2 - g1))
        if crossings:
            real_gamma_flip = round(min(crossings, key=lambda x: abs(x - S)) * scale, 1)
            gamma_flip_note = "총 GEX=0 지점 (spot 그리드 재계산)"
        elif all(gv == 0 for _, gv in grid):
            gamma_flip_note = "OI·거래량 없음 — Zero-Gamma 계산 불가"
        else:
            gamma_flip_note = "±6% 구간에 Zero-Gamma 없음"
    except Exception:
        logger.exception("gamma flip calc failed")
        real_gamma_flip = None
        gamma_flip_note = "계산 실패"

    dte_days = (exp_dt.date() - now_et.date()).days
    # 풋/콜 비율 (2026-11-09) — 현물 ±12% 밴드 내 스트라이크 합계 기준.
    # 거래량 비율 = 당일 심리(공포), OI 비율 = 포지셔닝. 1.0 초과면 풋 우세.
    pc_call_vol = sum(e["call_vol"] for e in per.values())
    pc_put_vol = sum(e["put_vol"] for e in per.values())
    pc_call_oi = sum(e["call_oi"] for e in per.values())
    pc_put_oi = sum(e["put_oi"] for e in per.values())
    return {
        "available": True, "source": source, "expiration": exp_date, "is_0dte": is_0dte_session, "dte_days": dte_days, "spot": round(spot, 1),
        "call_wall": round(call_wall, 1) if call_wall else None, "put_wall": round(put_wall, 1) if put_wall else None,
        "gamma_flip": real_gamma_flip, "gamma_flip_note": gamma_flip_note,
        "em_pt": round(em_pt, 1) if em_pt else None, "em_expiration": exp_date, "expected_move": f"±{em_pt:.1f}pt ({em_pt / spot * 100:.2f}%)" if em_pt else None,
        "net_gex": fmt_dollars(net_total),
        "regime": "positive" if net_total > 0 else ("negative" if net_total < 0 else "neutral"),
        "regime_text": ("양(+) 감마 우세 - 딜러 헤지가 변동성 억제" if net_total > 0
                        else "음(−) 감마 우세 - 변동성 증폭 구간" if net_total < 0
                        else "OI·거래량 없음 — 감마 체제 판단 불가" if sum(e["call_qty"] + e["put_qty"] for e in per.values()) <= 0
                        else "중립 감마 — 방향성 헤지 압력 약함"),
        "strike_count": len(per), "by_strike": by_strike,
        "abs_pin_strike": abs_pin_strike,
        "abs_pin_val": abs_pin_val,
        "abs_pin_strength": abs_pin_strength,
        "abs_pin_ratio": abs_pin_ratio,
        "abs_pin_share": abs_pin_share,
        "max_pain": round(_max_pain, 1) if _max_pain else None,
        "gamma_source_note": (f"감마 {gamma_schwab}개 Schwab 제공값, {gamma_calc}개 BS 실시간 계산값"
            f" | 콜 Schwab {gex_side_diag['C']['schwab']}/BS {gex_side_diag['C']['bs']}/없음 {gex_side_diag['C']['none']}"
            f" · 풋 Schwab {gex_side_diag['P']['schwab']}/BS {gex_side_diag['P']['bs']}/없음 {gex_side_diag['P']['none']}"),
        "oi_skew": {
            "call_oi_at_or_above_spot": int(sum(e["call_oi"] for k, e in _oi_all.items() if k >= S)),
            "put_oi_at_or_above_spot": int(sum(e["put_oi"] for k, e in _oi_all.items() if k >= S)),
            "call_oi_below_spot": int(sum(e["call_oi"] for k, e in _oi_all.items() if k < S)),
            "put_oi_below_spot": int(sum(e["put_oi"] for k, e in _oi_all.items() if k < S)),
        },
        "put_call": {
            "vol_ratio": round(pc_put_vol / pc_call_vol, 2) if pc_call_vol else None,
            "oi_ratio": round(pc_put_oi / pc_call_oi, 2) if pc_call_oi else None,
            "put_vol": int(pc_put_vol), "call_vol": int(pc_call_vol),
            "put_oi": int(pc_put_oi), "call_oi": int(pc_call_oi),
        },
    }


def get_gex(token, spx_p, now_et):
    # 예전 opt_width 파라미터는 미호출 optimizer용이라 캐시 키만 갈라
    # 옵션 체인을 불필요하게 재조회하게 했다 — 제거 (프론트도 안 보냄).
    # ratio도 내부에서 쓰지 않아 제거 — 호출부가 ratio 확정(SPY 5m
    # 폴백)을 기다리지 않고 처음부터 병렬 제출할 수 있다.
    if spx_p is None:
        return {"available": False, "source": "N/A", "reason": "SPX 현재가 없음"}
    _mins_now = now_et.hour * 60 + now_et.minute
    start = now_et.date() if _mins_now < _market_close_min(now_et) else now_et.date() + timedelta(days=1)

    def load():
        r, diag = fetch_schwab_chain(token, start)
        if r:
            return analyze_gex(r[0], spx_p, 1.0, r[1], now_et, f"{SRC_SCHWAB} {diag.get('used_symbol','$SPX')} 체인 (OI+거래량40% 기준 GEX)", diag)
        return {"available": False, "source": "N/A", "reason": diag.get("reason") or "옵션 체인 수집 불가"}

    return cached(f"gex:{start.isoformat()}", 60, load) or {"available": False, "source": "N/A", "reason": "GEX 조회 실패"}


def detect_market_shock(spx_p, spy_5m_candles, ratio, gex, cvd, vix_active, now_et):
    if not spx_p:
        return {"active": False}
    today = now_et.date()
    if not _is_rth(now_et):
        return {"active": False}

    today_open_ts = int(ET.localize(datetime(today.year, today.month, today.day, 9, 30, 0)).timestamp())
    today_bars = [c for c in (spy_5m_candles or []) if c["t"] >= today_open_ts]
    # 봉 신선도 게이트 (감사 A6): 마지막 봉이 15분 넘게 오래됐으면 판정하지 않는다
    if today_bars and (now_et.timestamp() - (today_bars[-1]["t"] + 300)) > 900:
        return {"active": False, "stale": True}
    recent_bars = today_bars[-6:] if len(today_bars) >= 2 else []

    reasons, shock_type, level = [], "NORMAL", "NORMAL"
    is_pre_alert = False

    # --- 2026-11-06 수정 (급락 경보 오탐 방지) ---
    # ① 고정 pt 임계값 → 가격 대비 비율 (SPX 7,300 기준: fast 0.25% ≈ 18pt, 15m 0.40% ≈ 29pt)
    # ② 단일 봉 딥은 경보 안 냄: fast 트리거는 직전 봉도 같은 방향이어야 함 (2봉 확인)
    # ③ 레벨 게이트: 당일 시가 대비 실제로 내려가 있어야 하락 경보 (오르는 장의 딥은 신호 아님)
    thr_fast = max(10.0, spx_p * 0.0025)
    thr_fast_crit = max(15.0, spx_p * 0.0035)
    thr_15 = max(16.0, spx_p * 0.004)
    thr_15_crit = max(24.0, spx_p * 0.006)
    session_open = today_bars[0]["o"] * ratio if today_bars and ratio else None

    if len(recent_bars) >= 2 and ratio:
        curr_c = recent_bars[-1]["c"] * ratio
        net_15m = curr_c - (recent_bars[-3]["o"] * ratio if len(recent_bars) >= 3 else recent_bars[0]["o"] * ratio)
        fast_5m = curr_c - (recent_bars[-2]["c"] * ratio)
        prev_5m = (recent_bars[-2]["c"] - recent_bars[-3]["c"]) * ratio if len(recent_bars) >= 3 else None
        down_vs_open = session_open is not None and curr_c <= session_open * 0.999
        up_vs_open = session_open is not None and curr_c >= session_open * 1.001

        fast_down = fast_5m <= -thr_fast and prev_5m is not None and prev_5m <= -thr_fast * 0.5
        fast_up = fast_5m >= thr_fast and prev_5m is not None and prev_5m >= thr_fast * 0.5
        net_down = net_15m <= -thr_15
        net_up = net_15m >= thr_15

        if (fast_down or net_down) and down_vs_open:
            shock_type = "DROP"
            level = "CRITICAL" if (fast_5m <= -thr_fast_crit or net_15m <= -thr_15_crit) else "WARNING"
            val = fast_5m if fast_5m <= -thr_fast else net_15m
            reasons.append(f"단기 급락 압력 발생 ({val:.1f}pt 하락)")

        elif (fast_up or net_up) and up_vs_open:
            shock_type = "SURGE"
            level = "CRITICAL" if (fast_5m >= thr_fast_crit or net_15m >= thr_15_crit) else "WARNING"
            val = fast_5m if fast_5m >= thr_fast else net_15m
            reasons.append(f"단기 급등 모멘텀 발생 (+{val:.1f}pt 상승)")

    if gex and gex.get("available") and gex.get("is_0dte"):
        pw, cw = gex.get("put_wall"), gex.get("call_wall")
        # 월이 현물 반대편이면 무시 (감사 C1 이중 가드)
        if pw and pw > spx_p:
            pw = None
        if cw and cw < spx_p:
            cw = None
        by_strike = gex.get("by_strike", [])
        BUFFER = 10.0  # 2026-11-06: 2.5pt → 10pt (장 초반 노이즈에 월 붕괴 오탐 방지)
        last_close = recent_bars[-1]["c"] * ratio if recent_bars and ratio else None
        # 월 붕괴/돌파는 5분봉 마감으로 확인 (장중 찍고 돌아오는 스파이크는 제외)
        pw_broken = pw and spx_p < (pw - BUFFER) and (last_close is None or last_close < (pw - BUFFER))
        cw_broken = cw and spx_p > (cw + BUFFER) and (last_close is None or last_close > (cw + BUFFER))
        # 월 붕괴도 당일 레벨 게이트 적용 (전날 밤에 이미 뚫린 월을 장 초반에 다시 "붕괴"로 찍지 않음)
        if pw_broken and (session_open is None or spx_p <= session_open * 0.999):
            reasons.append(f"Put Wall 지지선({pw:.1f}) 하향 붕괴 이탈 ({spx_p - pw:.1f}pt)")
            shock_type, level = "DROP", "CRITICAL"

        elif cw_broken and (session_open is None or spx_p >= session_open * 1.001):
            reasons.append(f"Call Wall 저항선({cw:.1f}) 상향 돌파 이탈 (+{spx_p - cw:.1f}pt)")
            shock_type, level = "SURGE", "CRITICAL"

        elif cw and (cw - 10.0 <= spx_p <= cw + BUFFER):
            cw_row = next((s for s in by_strike if abs(s["strike"] - cw) < 1.0), None)
            if cw_row:
                c_vol, c_oi = cw_row.get("call_vol", 0), cw_row.get("call_oi", 0)
                net_gex_m = cw_row.get("net_gex_m", 0)
                vol_threat = (c_oi > 0 and c_vol >= c_oi * 1.5) or (c_vol >= 8000)
                short_gamma = (net_gex_m < 0)
                cvd_bullish = (cvd and not cvd.get("is_prior") and cvd.get("buy_pct", 0) >= 54)

                if (vol_threat or short_gamma) and cvd_bullish:
                    shock_type, level = "SURGE", "CRITICAL"
                    is_pre_alert = True
                    reasons.append(f"Call Wall({cw:.0f}) 돌파 임박 접근 (현재 {spx_p:.1f}, 이격 {cw - spx_p:.1f}pt)")
                    if vol_threat:
                        reasons.append(f"{cw:.0f} Call 거래량({c_vol:,})이 미결제({c_oi:,}) 대비 폭발 (신규 매수벽 공격)")
                    if short_gamma:
                        reasons.append(f"{cw:.0f} Net GEX 음수({net_gex_m}M$)로 딜러 숏 감마 스퀴즈 가속")
                    reasons.append("⚠️ Bear Call Spread 신규 진입 즉시 보류")

        elif pw and (pw - BUFFER <= spx_p <= pw + 10.0):
            pw_row = next((s for s in by_strike if abs(s["strike"] - pw) < 1.0), None)
            if pw_row:
                p_vol, p_oi = pw_row.get("put_vol", 0), pw_row.get("put_oi", 0)
                vol_threat = (p_oi > 0 and p_vol >= p_oi * 1.5) or (p_vol >= 8000)
                cvd_bearish = (cvd and not cvd.get("is_prior") and cvd.get("sell_pct", 0) >= 54)

                if vol_threat and cvd_bearish:
                    shock_type, level = "DROP", "CRITICAL"
                    is_pre_alert = True
                    reasons.append(f"Put Wall({pw:.0f}) 지지선 붕괴 임박 접근 (현재 {spx_p:.1f}, 이격 {spx_p - pw:.1f}pt)")
                    reasons.append(f"{pw:.0f} Put 거래량({p_vol:,})이 미결제({p_oi:,}) 대비 폭발 (지지선 이탈 위험)")
                    reasons.append("⚠️ Bull Put Spread 신규 진입 즉시 보류")

        if not is_pre_alert:
            if shock_type == "SURGE" and pw and spx_p <= pw + 10.0:
                return {"active": False}
            if shock_type == "DROP" and cw and spx_p >= cw - 10.0:
                return {"active": False}

    if cvd and not cvd.get("is_prior"):
        if cvd.get("sell_pct", 0) >= 65 and shock_type == "DROP":
            reasons.append(f"매도 우위 체결 압력 추정 (Sell {cvd['sell_pct']}%)")
        elif cvd.get("buy_pct", 0) >= 65 and shock_type == "SURGE":
            reasons.append(f"매수 우위 체결 압력 추정 (Buy {cvd['buy_pct']}%)")

    if vix_active and shock_type == "DROP":
        vix_pct = vix_active.get("change_pct")
        if vix_pct and vix_pct >= 6.0:
            reasons.append(f"0DTE 변동성(VIX1D) 스파이크 폭등 (+{vix_pct:.1f}%)")

    is_active = len(reasons) > 0 and (shock_type in ("DROP", "SURGE"))

    if is_pre_alert:
        title = "🚨 [감마 스퀴즈 경보] Call Wall 돌파 임박" if shock_type == "SURGE" else "🚨 [감마 플러시 경보] Put Wall 붕괴 임박"
    else:
        title = (
            "🚨 [변동성 쇼크 · 급락 경보]"
            if shock_type == "DROP" and level == "CRITICAL"
            else (
                "⚠️ [변동성 쇼크 · 하방 주의보]"
                if shock_type == "DROP"
                else ("🚀 [변동성 쇼크 · 급등 경보]" if level == "CRITICAL" else "⚡ [변동성 쇼크 · 상방 모멘텀]")
            )
        )

    return {
        "active": is_active,
        "type": shock_type,
        "level": level,
        "title": title,
        "elapsed_text": now_et.strftime("%H:%M ET"),
        "details": reasons,
        # wall 래치 단계는 문구("임박")가 아닌 명시 필드로 전달 — 문구 변경에
        # 래치 키가 조용히 깨지지 않게 한다
        "wall_stage": "pre" if is_pre_alert else "break",
        # 안정적인 쇼크 식별자 — timestamp(초 단위)는 매 폴링 바뀌어
        # 프론트 비프 중복 방지의 키로 쓸 수 없다
        "alert_id": f"{now_et.strftime('%Y-%m-%d')}:{shock_type}:{level}:"
                    f"{'pre' if is_pre_alert else 'break'}",
        "timestamp": now_et.strftime("%H:%M:%S ET"),
    }


def analyze_tf(candles):
    closes = [c["c"] for c in candles]
    if len(closes) < 15:
        return None
    e5, e13, e21 = ema_series(closes, 5), ema_series(closes, 13), ema_series(closes, 21)
    # 동률 구간은 0 (감사 N1 — 완전 횡보가 -4.0 하락으로 기울던 문제).
    # 상대 임계 0.01%: 그 안의 차이는 노이즈로 본다.
    def _cmp(a, b):
        if b and abs(a - b) <= abs(b) * 0.0001:
            return 0.0
        return 1.0 if a > b else -1.0
    p_vs_e5 = _cmp(closes[-1], e5[-1])
    e5_vs_e13 = _cmp(e5[-1], e13[-1])
    e13_vs_e21 = _cmp(e13[-1], e21[-1])
    e5_slope = _cmp(e5[-1], e5[-2]) if len(e5) >= 2 else 0.0

    rs = rsi_series(closes, period=9)
    rsi_val = rs[-1] if rs else 50.0
    rsi_score = 1.0 if rsi_val >= 55 else (-1.0 if rsi_val <= 45 else 0.0)

    score = max(-6.0, min(6.0, p_vs_e5 + e5_vs_e13 + e13_vs_e21 + e5_slope + rsi_score))
    label, tone = (
        ("상승 우세", "bull")
        if score >= 3.0
        else (
            ("상승 편향", "bull")
            if score >= 1.2
            else (("중립", "flat") if score > -1.2 else (("하락 편향", "bear") if score > -3.0 else ("하락 우세", "bear")))
        )
    )
    return {"score": round(score, 1), "status": label, "tone": tone}


def _em_today(gex, now_et):
    """당일 만기 EM만 반환. 16:00 이후 내일 만기 EM으로 바뀌어도
    당일 판정(전환 무효화·노이즈)에 섞이지 않게 한다 (감사 N11)."""
    if isinstance(gex, dict) and gex.get("em_expiration") == now_et.date().isoformat():
        return gex.get("em_pt")
    return None


_REV_LATCH_MEM = {}  # {sess_date: flips} KV 오류 시 덮어쓰기 방지용 사본
_REV_INV_MEM = set()  # 무효화된 전환 키 — KV 순단 시 confirmed 부활 방지
_REV_INV_KV_DONE = set()  # KV 반영이 확인된 무효 키 — 매 폴링 kv_claim 반복 방지


def detect_trend_reversal(spy_5m_bars, ratio, vwap_calc, cvd_det, spx_p, now_et, econ_events, em_pt=None):
    """장중 추세 전환 감지 (전 구간) — '직전 확립 추세'가 깨졌는지 신호로 판정.
    세그먼트 방식: 완료된 5분봉을 순서대로 걸으며 추세 구간을 확정하고, 전환이
    확정되면 그 지점부터 새 추세 구간으로 재무장한다 (하루 여러 번 감지 가능).
    신호 (전부 마감 기준): ① VWAP 반대 마감 (5분봉 2연속) ② 구조 방어선 종가 돌파
    (상승 추세: 최근 고점 형성 구간의 최저 저점 / 하락 추세: 그 반대)
    ③ CVD 반전 (최근 30분 흐름이 세그먼트 누적 수급의 50%↑ 반대 + 극값 대비 50% 되돌림).
    확정 조건 (2026-12-22 James 요청, 확정 지연 해소): 가격 신호 ①②가 둘 다
    충족되면 확정한다. ③ CVD는 가장 느린 신호라 필수 조건에서 뺐다 (경보
    카운트와 표시에는 계속 쓴다). ①② 중 하나가 N/A면 남은 하나 + ③으로 확정.
    10분봉→5분봉 전환으로 봉 마감 대기(최대 10분→5분)와 VWAP 2연속
    (최대 20분→10분) 지연도 절반으로 줄였다.
    세그먼트 이동폭 <10pt면 횡보로 보고 신호를 내지 않는다. 확정 기록은 KV에 하루 래치.
    em_pt: 당일 예상 움직임 — 무효화 기준을 적응형으로 만든다 (2026-11-18).
    고정 5pt는 고변동성 날 노이즈에 불과하므로 max(5, EM×0.08)을 쓴다."""
    out = {"available": False, "state": "pre", "seg_dir": None, "seg_from": None,
           "seg_change": None, "defense": None,
           "signals": {"vwap": None, "orr": None, "cvd": None},
           "sig_count": 0, "sig_total": 0, "new_dir": None, "confirmed_at": None,
           "flips": [], "next_event": None, "new_flip": None, "new_flips": [], "new_warn": None, "new_early": None, "new_invalidation": None, "note": ""}
    if not spy_5m_bars or not ratio or now_et is None:
        return out
    sess, is_prior, sess_date = get_rth_session(spy_5m_bars, now_et)
    if is_prior or not sess:
        return out
    out["available"] = True

    def _mins(t):
        d = datetime.fromtimestamp(t, ET)
        return d.hour * 60 + d.minute

    def _hm(mins):
        return f"{mins // 60:02d}:{mins % 60:02d}"

    # 임박/직후 고영향 이벤트 (10:00·14:00 등 시간대 무관 — 전환 주의 구간 표시용)
    try:
        now_ts0 = now_et.timestamp()
        best = None
        for it in (econ_events or {}).get("items") or []:
            if datetime.fromtimestamp(it["ts"], ET).date() != now_et.date():
                continue
            dm = (it["ts"] - now_ts0) / 60.0
            if -10 <= dm <= 20 and (best is None or abs(dm) < abs(best[0])):
                best = (dm, it)
        if best:
            out["next_event"] = {"title": best[1].get("title") or "경제지표",
                                 "time": datetime.fromtimestamp(best[1]["ts"], ET).strftime("%H:%M"),
                                 "mins": round(best[0])}
    except Exception:
        logger.debug("suppressed exception at line 4244", exc_info=True)

    S = [{"t": c["t"], "m": _mins(c["t"]), "o": c["o"] * ratio, "h": c["h"] * ratio,
          "l": c["l"] * ratio, "c": c["c"] * ratio, "v": c.get("v") or 0} for c in sess]
    if not S:
        return out

    # 완료된 5분봉 + 봉별 누적 VWAP (2026-12-22: 10분봉에서 전환해 확정 지연 절반)
    now_ts = now_et.timestamp()
    buckets = {}
    for b in S:
        bk = (b["m"] // 5) * 5
        buckets.setdefault(bk, []).append(b)
    bars5 = []
    cum_v = cum_tp = 0.0
    for bk in sorted(buckets):
        bs = buckets[bk]
        for b in bs:
            if b["v"] > 0:
                cum_v += b["v"]
                cum_tp += (b["h"] + b["l"] + b["c"]) / 3.0 * b["v"]
        end_ts = bs[0]["t"] - (bs[0]["m"] - bk) * 60 + 300
        if end_ts <= now_ts:
            bars5.append({"m": bk, "o": bs[0]["o"], "h": max(x["h"] for x in bs),
                          "l": min(x["l"] for x in bs), "c": bs[-1]["c"],
                          "vwap": (cum_tp / cum_v) if cum_v > 0 else None})
    if not bars5:
        out["state"] = "forming"
        out["note"] = "추세 형성 중"
        return out

    cvd_map = {}
    for b in (cvd_det or {}).get("bars") or []:
        if b.get("cvd_line") is not None:
            cvd_map[_mins(b["t"])] = b["cvd_line"]

    _cvd_first = min(cvd_map) if cvd_map else None

    def _cvd_at(minute):
        # CVD 봉은 10분 단위. 5분봉(마감 minute+5) 판정에는 그 시점까지
        # 완료된 버킷만 쓴다 — 미래 구간 누수 방지 (감사 N13).
        v = cvd_map.get(((minute - 5) // 10) * 10)
        if (v is None and _cvd_first is not None and 570 <= _cvd_first < 600
                and 570 <= minute <= 580):
            # 장 시작 경계: 첫 봉(09:30)은 09:20 버킷을 조회해 항상 None이
            # 되고 오전 첫 세그먼트 start_cvd가 영구히 비었다. 첫 버킷
            # (09:30~09:40 누적)을 읽으면 미래 데이터가 섞이므로, 개장
            # 시점 누적값인 0을 쓴다 (CVD는 세션 시작부터 누적).
            # 보정은 개장 직후 10분까지만 — 첫 CVD 봉이 늦게 시작하는
            # 날(예: 09:55) 10:00 구간까지 0.0으로 채우면 데이터 없음이
            # "수급 0"으로 둔갑해 반전 판정을 오염시킨다.
            return 0.0
        return v

    def _fresh_seg(i, d, px, cvd0):
        return {"dir": d, "start_i": i, "start_px": px, "start_cvd": cvd0,
                "established_i": None,
                "from_min": bars5[i]["m"], "ext": px, "ext_cvd": cvd0,
                "defense": None, "vwap_ok": None,
                "hi": px, "lo": px, "min_l_since_hi": None, "max_h_since_lo": None,
                "def_up": None, "def_dn": None}

    def _pillars(i, sg):
        """i번 봉 마감 시점, 세그먼트 sg 기준 3신호 평가. sg는 i 이전 상태여야 한다."""
        d = sg["dir"]
        if not d:
            return {"vwap": None, "orr": None, "cvd": None}
        ds = 1 if d > 0 else -1
        sig = {"vwap": None, "orr": None, "cvd": None}
        # 버퍼: 선을 살짝 건드린 마감은 돌파로 안 친다 (횡보 휩소 확정 방지).
        # EM 비례 가변 — 고변동성 날일수록 버퍼가 커진다.
        _buf_def = max(2.0, em_pt * 0.04) if em_pt else 2.0
        _buf_vw = max(1.0, em_pt * 0.02) if em_pt else 1.0
        # ① VWAP 반대 마감 (극값 봉에서 VWAP을 지킨 추세만 인정 — 반대편 추세는 N/A)
        if sg["vwap_ok"] and i >= 1:
            vw1, vw0 = bars5[i]["vwap"], bars5[i - 1]["vwap"]
            if vw1 and vw0:
                sig["vwap"] = bool((bars5[i]["c"] - vw1) * ds < -_buf_vw
                                   and (bars5[i - 1]["c"] - vw0) * ds < -_buf_vw)
        # ② 구조 방어선 종가 돌파 (버퍼 이상 넘어서 마감)
        if sg["defense"] is not None:
            sig["orr"] = bool((bars5[i]["c"] - sg["defense"]) * ds < -_buf_def)
        # ③ CVD 반전
        cvd_i = _cvd_at(bars5[i]["m"])
        cvd_i3 = _cvd_at(bars5[i - 6]["m"]) if i >= 6 else None  # 30분 전 (5분봉 6개)
        if cvd_i is not None and cvd_i3 is not None and sg["start_cvd"] is not None and sg["ext_cvd"] is not None:
            gain = sg["ext_cvd"] - sg["start_cvd"]
            if gain * ds <= 0:
                sig["cvd"] = False  # 세그먼트 방향과 반대 수급 — 반전 신호 아님
            elif abs(gain) >= 2.0:
                d30 = cvd_i - cvd_i3
                sig["cvd"] = bool(d30 * ds <= -0.5 * abs(gain) and (cvd_i - sg["ext_cvd"]) * ds <= -0.5 * abs(gain))
        return sig

    flips = []
    _last_prev_seg = None  # 마지막 봉 판정 기준 스냅샷 (표시 일관성용)
    last_flip_end = None  # 확정 쿨다운 기준 (횡보에서 확정이 연발되는 것 방지)
    seg = _fresh_seg(0, 0, bars5[0]["o"], _cvd_at(bars5[0]["m"]))
    for i, b in enumerate(bars5):
        cvd_i = _cvd_at(b["m"])
        # 판정용 직전 상태 스냅샷 (감사 N2 — 현재 봉이 극값/방어선을 먼저
        # 갱신한 뒤 같은 봉으로 판정하던 순서 문제 수정)
        prev_seg = dict(seg)
        _last_prev_seg = prev_seg
        # 극값·방어선 추적 (양방향 — 방향 확정 전에도 유지)
        if seg["min_l_since_hi"] is None or b["l"] < seg["min_l_since_hi"]:
            seg["min_l_since_hi"] = b["l"]
        if seg["max_h_since_lo"] is None or b["h"] > seg["max_h_since_lo"]:
            seg["max_h_since_lo"] = b["h"]
        if b["h"] > seg["hi"]:
            seg["def_up"] = seg["min_l_since_hi"]
            seg["hi"] = b["h"]
            seg["min_l_since_hi"] = b["l"]
            if seg["dir"] > 0:
                seg["ext"], seg["ext_cvd"] = b["h"], cvd_i
                seg["defense"] = seg["def_up"]
                seg["vwap_ok"] = bool(b["vwap"] and b["c"] > b["vwap"])
        if b["l"] < seg["lo"]:
            seg["def_dn"] = seg["max_h_since_lo"]
            seg["lo"] = b["l"]
            seg["max_h_since_lo"] = b["h"]
            if seg["dir"] < 0:
                seg["ext"], seg["ext_cvd"] = b["l"], cvd_i
                seg["defense"] = seg["def_dn"]
                seg["vwap_ok"] = bool(b["vwap"] and b["c"] < b["vwap"])
        # 방향 확정 (시작가 대비 ±10pt 먼저 도달한 쪽)
        if seg["dir"] == 0:
            up_move = seg["hi"] - seg["start_px"]
            dn_move = seg["start_px"] - seg["lo"]
            if up_move >= 10 or dn_move >= 10:
                seg["dir"] = 1 if up_move >= dn_move else -1
                seg["established_i"] = i
                if seg["dir"] > 0:
                    seg["ext"], seg["defense"] = seg["hi"], seg["def_up"]
                    seg["ext_cvd"] = _cvd_at(bars5[seg["start_i"]]["m"])
                    for j in range(seg["start_i"], i + 1):
                        if bars5[j]["h"] == seg["hi"]:
                            seg["ext_cvd"] = _cvd_at(bars5[j]["m"])
                            seg["vwap_ok"] = bool(bars5[j]["vwap"] and bars5[j]["c"] > bars5[j]["vwap"])
                            break
                else:
                    seg["ext"], seg["defense"] = seg["lo"], seg["def_dn"]
                    for j in range(seg["start_i"], i + 1):
                        if bars5[j]["l"] == seg["lo"]:
                            seg["ext_cvd"] = _cvd_at(bars5[j]["m"])
                            seg["vwap_ok"] = bool(bars5[j]["vwap"] and bars5[j]["c"] < bars5[j]["vwap"])
                            break
            continue
        # 재시작 세그먼트(dir 즉시 지정)도 ±10pt 도달 시 확립 시각 기록
        if seg["dir"] and seg.get("established_i") is None \
                and abs(seg["ext"] - seg["start_px"]) >= 10:
            seg["established_i"] = i
        # 세그먼트 실패 처리: 확립(±10pt) 전에 종가가 시작가에서 반대 방향으로 10pt 이상
        # 밀리면 실패로 보고 반대 방향 세그먼트로 재시작한다. 전환 기록·알림 대상은 아님
        # (확립된 추세의 전환이 아니라, 실패한 반등/눌림의 정리 — 감지기가 죽은
        #  세그먼트에 갇혀 종일 전환 판정을 못 하는 것을 방지)
        if abs(seg["ext"] - seg["start_px"]) < 10 and (b["c"] - seg["start_px"]) * seg["dir"] <= -10:
            nd = -seg["dir"]
            # 확립 절벽 완화 (감사 사소 17): 극값에서 25pt 이상 되돌린 큰
            # 역행은 조용히 재시작하지 않고 전환으로 기록한다.
            if (seg["ext"] - b["c"]) * seg["dir"] >= 25 and i - seg["start_i"] >= 6:
                if last_flip_end is None or (b["m"] + 5) - last_flip_end >= 45:
                    last_flip_end = b["m"] + 5
                    flips.append({"at": _hm(b["m"] + 5), "end_min": b["m"] + 5,
                                  "from": "up" if seg["dir"] > 0 else "down",
                                  "to": "up" if nd > 0 else "down",
                                  "signals": ["극값 대비 25pt 이상 역행"],
                                  "px": round(b["c"], 1)})
            seg = _fresh_seg(i, nd, b["c"], cvd_i)
            seg["hi"] = seg["lo"] = b["c"]
            continue
        # 전환 판정 (확립된 세그먼트, 최소 6봉=30분 경과) — 직전 상태 기준
        established = abs(prev_seg["ext"] - prev_seg["start_px"]) >= 10
        if established and i - prev_seg["start_i"] >= 6:
            sig = _pillars(i, prev_seg)
            # 가격 신호(①VWAP ②방어선)가 둘 다 충족되면 확정. 하나가 N/A면
            # 남은 하나 + CVD로 확정. CVD 단독으로는 확정하지 않는다.
            core = [sig["vwap"], sig["orr"]]
            core_avail = [v for v in core if v is not None]
            confirmed = bool(core_avail) and all(core_avail) and \
                (len(core_avail) == 2 or sig["cvd"] is True)
            # 확정 쿨다운 45분: 진짜 전환이 45분 안에 두 번 확정되는 경우는
            # 드물고, 횡보 휩소 확정 연발을 막는다. 쿨다운 중 조건이 유지되면
            # 쿨다운이 끝난 봉에서 확정되고, 가격이 되돌아가면 확정 없이 끝난다.
            if confirmed and last_flip_end is not None and (b["m"] + 5) - last_flip_end < 45:
                confirmed = False
            if confirmed:
                last_flip_end = b["m"] + 5
                nd = -seg["dir"]
                _sig_rows = []
                if sig.get("vwap"):
                    _sig_rows.append("VWAP 반대 마감 (5분봉 2연속)")
                if sig.get("orr"):
                    _sig_rows.append("구조 방어선 종가 돌파")
                if sig.get("cvd"):
                    _sig_rows.append("CVD 흐름 반전")
                flips.append({"at": _hm(b["m"] + 5), "end_min": b["m"] + 5,
                              "from": "up" if seg["dir"] > 0 else "down",
                              "to": "up" if nd > 0 else "down",
                              "signals": _sig_rows,
                              "px": round(b["c"], 1)})  # 확정가 (전환 봉 종가) — 무효화 판정 기준
                seg = _fresh_seg(i, nd, b["c"], cvd_i)
                seg["hi"] = seg["lo"] = b["c"]
                continue

    # 현재 세그먼트 표시 정보 + 실시간 신호
    _disp_seg = None
    last_i = len(bars5) - 1
    if seg["dir"]:
        out["seg_dir"] = "up" if seg["dir"] > 0 else "down"
        out["seg_from"] = _hm(seg["from_min"])
        _ei = seg.get("established_i")
        # 확립 봉의 마감 시각(+5) — flip at 등 다른 곳과 일관 (시작 분이면 5분 이름)
        out["seg_established_at"] = _hm(bars5[_ei]["m"] + 5) if _ei is not None and _ei < len(bars5) else out["seg_from"]
        out["seg_change"] = round(seg["ext"] - seg["start_px"], 1)
        # 루프 판정과 같은 직전 상태 기준으로 표시 신호를 평가한다
        # (장대 양방향 봉에서 현재 봉 극값이 방어선을 먼저 바꿔 표시가
        # 판정과 어긋나는 것 방지). 세그먼트가 재시작됐으면 현재 seg 사용.
        _disp_seg = seg
        if (_last_prev_seg and _last_prev_seg.get("dir") == seg["dir"]
                and _last_prev_seg.get("start_i") == seg["start_i"]):
            _disp_seg = _last_prev_seg
        # 표시 방어선도 판정 기준(_disp_seg)과 같은 값으로 — 갱신된
        # seg["defense"]를 내보내면 신호(orr)와 화면 레벨이 어긋난다
        out["defense"] = round(_disp_seg["defense"], 1) if _disp_seg.get("defense") is not None else None
        sig = _pillars(last_i, _disp_seg)
        # ②번 실시간 보정: 현재가도 방어선 버퍼 밖에 있어야 유지로 인정
        if sig["orr"] and _disp_seg.get("defense") is not None:
            # 판정(_pillars)과 같은 직전 상태 방어선으로 실시간 보정한다
            cur_px = spx_p or bars5[-1]["c"]
            _buf_def = max(2.0, em_pt * 0.04) if em_pt else 2.0
            sig["orr"] = bool((cur_px - _disp_seg["defense"]) * (1 if _disp_seg["dir"] > 0 else -1) < -_buf_def)
        out["signals"] = sig
        vals = [v for v in sig.values() if v is not None]
        out["sig_total"] = len(vals)
        out["sig_count"] = sum(1 for v in vals if v)

    # 확정 기록 KV 래치 (인스턴스 간 데이터 편차에도 기록 유지)
    latch_key = f"rev:{sess_date}"
    stored = []
    _latch_kv_err = False
    raw = kv_get(latch_key) if KV_AVAILABLE else None
    if raw is KV_ERROR:
        # 일시 오류를 빈 기록으로 오인해 다른 인스턴스의 래치를 덮어쓰지
        # 않는다. 메모리 사본으로 판정만 이어가고 쓰기는 건너뛴다.
        _latch_kv_err = True
        with _GUARD_LOCK:
            stored = list(_REV_LATCH_MEM.get(sess_date) or [])
        logger.warning("rev latch KV error - keeping memory copy, skipping write")
    elif raw:
        try:
            stored = json.loads(raw) or []
        except Exception:
            logger.exception("rev latch parse failed")
            stored = []
    now_min0 = now_et.hour * 60 + now_et.minute

    def _flip_min(f):
        try:
            hh, mm = (f.get("at") or "0:0").split(":")
            return int(hh) * 60 + int(mm)
        except Exception:
            return None

    merged = list(stored)
    _dirty = False
    new_flips = []
    for f in flips:
        f_min = f.get("end_min")
        # 같은 방향·15분 이내 기존 기록은 같은 전환으로 본다 (감사 사소 1 —
        # 입력 차이로 확정 봉이 밀려도 중복 발송 방지)
        same = None
        for mf in merged:
            mf_min = _flip_min(mf)
            if (mf.get("to") == f["to"] and mf_min is not None and f_min is not None
                    and abs(mf_min - f_min) <= 15):
                same = mf
                break
        if same is not None:
            if same.get("px") is None and f.get("px") is not None:
                same["px"] = f["px"]
                _dirty = True
            continue
        merged.append({"at": f["at"], "from": f["from"], "to": f["to"], "px": f.get("px")})
        _dirty = True
        # 나이 게이트 (감사 A2): 30분 넘은 소급 확정은 기록만 하고 알람하지 않는다
        if f_min is not None and now_min0 - f_min <= 30:
            new_flips.append({"at": f["at"], "from": f["from"], "to": f["to"],
                              "signals": f.get("signals")})
        else:
            logger.info("stale flip latched without alert: %s", f["at"])
    merged.sort(key=lambda f: f.get("at") or "")
    with _GUARD_LOCK:
        _REV_LATCH_MEM[sess_date] = list(merged)
        for _old_day in [d for d in _REV_LATCH_MEM if d != sess_date]:
            _REV_LATCH_MEM.pop(_old_day, None)
    # 장 마감 후 재실행은 표시 전용: 닫힌 봉 재평가로 rev 래치를 다시
    # 쓰지 않는다 (알림 후보 차단과 같은 기준, 아래 _after_close와 동일).
    _after_close_latch = (now_et.weekday() < 5 and not _is_market_holiday(now_et)
                          and now_min0 >= _market_close_min(now_et))
    if _dirty and KV_AVAILABLE and not _latch_kv_err and not _after_close_latch:
        kv_set(latch_key, json.dumps(merged), ex_seconds=36 * 3600)
    out["flips"] = merged
    out["new_flips"] = new_flips
    out["new_flip"] = new_flips[-1] if new_flips else None
    # 이번 워크에서 재현된 확정 시각 집합 (유령 확정 무효 알람 방지, 사소 1)
    reproduced = {(f["at"], f["to"]) for f in flips}
    last_flip = None
    if merged:
        lf = merged[-1]
        last_flip = {"at": lf.get("at"), "to": lf.get("to"),
                     "end_min": _flip_min(lf), "px": lf.get("px"),
                     "reproduced": (lf.get("at"), lf.get("to")) in reproduced
                     or any(mf.get("to") == lf.get("to") and _flip_min(mf) is not None
                            and lf_min is not None and abs(_flip_min(mf) - lf_min) <= 15
                            for mf in flips for lf_min in [_flip_min(lf)])}

    now_min = now_et.hour * 60 + now_et.minute
    recent = bool(last_flip and last_flip.get("end_min") is not None and now_min - last_flip["end_min"] <= 20)
    # 확정 무효화: 현재가가 확정가(전환 봉 종가)에서 반대 방향으로 이탈하면
    # 확정 표시는 즉시 해제하고 실시간 상태로 복귀한다 (기록 자체는 flips에 남음).
    # 기준 적응형 (2026-11-18): 고정 5pt는 고EM 날 노이즈에 불과.
    # max(5, EM×0.08) — 평상시(EM<62.5)엔 5pt 그대로, EM 130이면 ~10.4pt.
    inv_thresh = max(5.0, em_pt * 0.08) if em_pt else 5.0
    invalidated = False       # 실제 무효화 (가격 이탈 또는 래치 확인) — 래치·알람 대상
    inv_unknown = False       # KV 조회 불명 — 표시 보류만, 래치·알람 금지
    if last_flip and last_flip.get("px") is not None:
        _ds = 1 if last_flip.get("to") == "up" else -1
        _cur = spx_p or (bars5[-1]["c"] if bars5 else None)
        if _cur is not None and (_cur - last_flip["px"]) * _ds < -inv_thresh:
            invalidated = True
        if not invalidated:
            # 무효 래치: 한 번 무효화된 확정은 가격이 되돌아와도 부활하지 않는다
            # (텔레그램은 1회성으로 이미 발송됐는데 웹 배지만 확정으로 되돌아가던 문제)
            _inv_key = f"rev-inv:{sess_date}:{last_flip['at']}:{last_flip['to']}"
            with _GUARD_LOCK:
                _inv_seen = _inv_key in _REV_INV_MEM
            if _inv_seen:
                invalidated = True
            elif KV_AVAILABLE:
                _inv_raw = kv_get(_inv_key)
                if _inv_raw is KV_ERROR:
                    # 조회 불명: confirmed 표시는 보류하되 실제 무효화로
                    # 취급하지 않는다. 예전에는 invalidated=True로 흘러
                    # 영구 래치+가짜 무효 텔레그램까지 발송되는 회귀가 있었다.
                    logger.warning("rev-inv KV error - display hold only, no latch/alert")
                    inv_unknown = True
                elif _inv_raw:
                    invalidated = True
                    with _GUARD_LOCK:
                        _REV_INV_MEM.add(_inv_key)
                        _REV_INV_KV_DONE.add(_inv_key)  # KV에 이미 있음 — 재선점 불필요

    if last_flip and recent and not invalidated and not inv_unknown:
        out["state"] = "confirmed"
        out["confirmed_at"] = last_flip["at"]
        out["new_dir"] = last_flip["to"]
        out["note"] = f"{last_flip['at']} 방향 전환 확정"
    elif not seg["dir"] or abs(seg["ext"] - seg["start_px"]) < 10:
        out["state"] = "forming" if now_min < 600 else "flat"
        out["note"] = "추세 형성 중" if out["state"] == "forming" else "뚜렷한 추세 없음 — 감지 대기"
    elif out["sig_count"] >= 2:
        out["state"] = "warn"
        out["note"] = "전환 경보 — 신호 2개 충족"
    elif out["sig_count"] == 1:
        out["state"] = "watch"
        out["note"] = "전환 조짐 — 신호 1개"
    else:
        out["state"] = "hold"
        out["note"] = "추세 유지 중"
    if invalidated and out["state"] in ("flat", "forming", "hold"):
        out["note"] = f"{last_flip['at']} 전환 무효 (확정가 이탈)"
    elif inv_unknown and last_flip and recent:
        out["note"] = f"{last_flip['at']} 전환 확정 여부 확인 중 (KV 조회 오류)"
    # 경보/조기 후보 — 중복 방지는 발송 함수의 원자 선점이 담당한다 (감사 A3:
    # 감지기가 먼저 래치하면 발송 실패 시 영구 누락). 나이 게이트 30분 (A2).
    _last_bar_end = bars5[-1]["m"] + 5 if bars5 else None
    _fresh_bar = _last_bar_end is not None and now_min - _last_bar_end <= 30
    if out["state"] == "warn" and seg["dir"] and _fresh_bar:
        out["new_warn"] = {
            "seg_from": out["seg_from"], "seg_dir": out["seg_dir"],
            "sig_count": out["sig_count"], "sig_total": out["sig_total"],
            "at": _hm(_last_bar_end),
        }
    # new_early 판정도 표시(out["defense"])와 같은 직전 상태(_disp_seg)
    # 기준으로 — 갱신 후 seg를 쓰면 장대 양방향 봉에서 화면 방어선과
    # 조기 경보 판정선이 순간 어긋난다.
    _early_seg = _disp_seg if (_disp_seg and _disp_seg.get("dir") == seg["dir"]
                               and _disp_seg.get("start_i") == seg["start_i"]) else seg
    if out["state"] in ("hold", "watch") and _early_seg["dir"] and _early_seg["defense"] is not None \
            and abs(_early_seg["ext"] - _early_seg["start_px"]) >= 10 and last_i - _early_seg["start_i"] >= 6 and _fresh_bar:
        ds = 1 if _early_seg["dir"] > 0 else -1
        _b5 = bars5[-1]
        _def_break = (_b5["c"] - _early_seg["defense"]) * ds < 0
        _vwap_opp = (not _early_seg["vwap_ok"]) or bool(_b5["vwap"] and (_b5["c"] - _b5["vwap"]) * ds < 0)
        if _def_break and _vwap_opp:
            out["new_early"] = {
                "seg_from": out["seg_from"], "seg_dir": out["seg_dir"],
                "at": _hm(_b5["m"] + 5),
            }

    # 무효 표시 래치 + 텔레그램 후보. 발송 중복은 발송 선점이 막는다.
    # 유령 확정(이번 워크에서 재현 안 됨)은 20분 지난 경우 알람하지 않는다 (사소 1).
    # 장 마감 후 재실행: 닫힌 당일 봉 재평가는 표시 전용이다. 알림
    # 후보(new_*)를 만들지 않는다 (텔레그램 마감 게이트와 이중 방어 —
    # 마감 직후 확정/무효 후보가 다음 폴링까지 살아남는 것 방지).
    _after_close = (now_et.weekday() < 5 and not _is_market_holiday(now_et)
                    and now_min >= _market_close_min(now_et))
    out["after_close"] = bool(_after_close)
    if _after_close:
        out["new_flips"] = []
        out["new_flip"] = None
        out["new_warn"] = None
        out["new_early"] = None
        # 무효 래치/알람도 마감 후에는 만들지 않는다 (표시 note는 유지)
        invalidated = False

    if invalidated and last_flip:
        ikey = f"rev-inv:{sess_date}:{last_flip['at']}:{last_flip['to']}"
        with _GUARD_LOCK:
            _REV_INV_MEM.add(ikey)
            _inv_kv_done = ikey in _REV_INV_KV_DONE
        # KV 반영이 확인된 키는 다시 선점하지 않는다. 예전에는 가격이
        # 이탈 상태를 유지하는 한 매 폴링(수 초 간격)마다 SET NX가
        # 나가 KV 쓰기 쿼터를 계속 소모했다. 선점 결과 True(내가 씀)·
        # False(이미 있음) 모두 반영 확인이라 done에 넣고, None(KV 오류)
        # 일 때만 다음 폴링에 재시도한다.
        if KV_AVAILABLE and not _inv_kv_done:
            if kv_claim(ikey, 36 * 3600) is not None:
                with _GUARD_LOCK:
                    _REV_INV_KV_DONE.add(ikey)
        # 날짜가 지난 키는 세트에서 정리 (인스턴스 장기 가동 시 누적 방지).
        # intersection_update를 락 없이 하면 동시 add와 겹쳐 RuntimeError
        # 위험이 있어 정리 전체를 락 안에서 한다.
        with _GUARD_LOCK:
            if len(_REV_INV_MEM) > 128 or len(_REV_INV_KV_DONE) > 128:
                _today_tag = f":{sess_date}:"
                _REV_INV_MEM.intersection_update(
                    {k for k in _REV_INV_MEM if _today_tag in k})
                _REV_INV_KV_DONE.intersection_update(
                    {k for k in _REV_INV_KV_DONE if _today_tag in k})
        _age = now_min - last_flip["end_min"] if last_flip.get("end_min") is not None else None
        if _age is not None and _age <= 60 and (last_flip.get("reproduced") or _age <= 20):
            out["new_invalidation"] = {"at": last_flip["at"], "to": last_flip["to"],
                                       "px": last_flip["px"], "thresh": round(inv_thresh, 1),
                                       "cur": round(_cur, 1) if _cur else None}

    return out


def _direction_basis_note(now_et):
    """방향 카드 기준 라벨 (표시 전용, 2026-12-28 James).
    프리장/장외에는 전날 정규장 봉이 EMA 배경으로 남아 갭이 희석되고,
    SPX RSI는 직전 종가에 멈춰 있다. 개장 초반도 전날 배경이 섞인다.
    점수 계산은 건드리지 않고 기준만 밝힌다."""
    if now_et is None:
        return None
    mins = now_et.hour * 60 + now_et.minute
    trading = now_et.weekday() < 5 and not _is_market_holiday(now_et)
    if trading and 570 <= mins < 630:
        return "개장 초반 · 전날 배경 섞임"
    if trading and mins >= _market_close_min(now_et):
        return "장 마감 후 · 직전 정규장 배경 포함 · RSI 당일 종가 기준"
    if not _is_rth(now_et):
        return "전일 배경 포함 · 프리장 갭 미반영 · RSI 전일 종가 기준"
    return None


def build_direction(tf_results, tf_sources, spx_p, vwap_calc, c1h, cvd_data, ma_stage=None,
                    now_et=None):
    avail = {k: v for k, v in tf_results.items() if v}
    if not avail:
        return {"available": False, "source": "N/A", "reason": "실시간 봉 수집 불가"}

    weights = {"5m": 0.35, "1m": 0.25, "15m": 0.25, "1h": 0.15}
    score = sum(weights[k] * avail[k]["score"] for k in avail) / sum(weights[k] for k in avail)

    # VWAP·CVD 보정은 대칭 ±1.25 (2026-12-17: +1.0/-1.5 비대칭이 하락 쪽으로
    # 기울어 있어 봇과 동일하게 대칭으로 맞춤)
    # 전일 세션 VWAP는 방향 보정에 쓰지 않는다 (감사 N6)
    vwap_diff = (spx_p - vwap_calc["val"]) if (
        spx_p and vwap_calc and vwap_calc.get("val") and not vwap_calc.get("is_prior")) else None
    if vwap_diff is not None:
        # 연속 보정: ±10pt에서 ±1.25 포화 (계단 점프 제거, 감사 N15)
        score += max(-1.25, min(1.25, vwap_diff / 10.0 * 1.25))
    # CVD 톤은 최근 60분 기준 (2026-12-17: 세션 누적 매수%는 48~52%에 머물러
    # 톤이 거의 안 바뀌므로 보정이 사실상 죽어 있었음. 봇 진입 게이트와 같은 기준,
    # 기준선 53/47 동일. 60분 값이 없으면 세션 톤으로 폴백)
    cvd_tone = None
    if cvd_data and not cvd_data.get("is_prior"):
        _bp60 = cvd_data.get("buy_pct_60_raw")
        if _bp60 is None:
            _bp60 = cvd_data.get("buy_pct_60")
        if _bp60 is not None:
            cvd_tone = "bull" if _bp60 >= 53 else ("bear" if _bp60 <= 47 else "flat")
            # 연속 보정: 50% 중심, 53/47에서 ±0.75, 58/42에서 ±1.25 포화 (감사 N15)
            _tone_adj = max(-1.25, min(1.25, (_bp60 - 50.0) / 3.0 * 0.75))
        else:
            cvd_tone = cvd_data.get("tone")
            _tone_adj = 0.75 if cvd_tone == "bull" else (-0.75 if cvd_tone == "bear" else 0.0)
        div = cvd_data.get("divergence") or {}
        _div_adj = -0.5 if div.get("type") == "bearish" else (0.5 if div.get("type") == "bullish" else 0.0)
        mom = cvd_data.get("momentum") or {}
        _mom_adj = 0.25 if mom.get("dir") == "up" else (-0.25 if mom.get("dir") == "down" else 0.0)
        # CVD 파생 항목 합산 상한 ±1.25 (삼중 계상 방지, 감사 N15)
        score += max(-1.25, min(1.25, _tone_adj + _div_adj + _mom_adj))

    score = max(-6.0, min(6.0, score))
    _score_r = round(score, 1)  # 라벨과 표시를 같은 값으로 판정 (감사 N15)
    label, tone = (
        ("상승 우세", "bull")
        if _score_r >= 3.0
        else (
            ("상승 편향", "bull")
            if _score_r >= 1.2
            else (("중립", "flat") if _score_r > -1.2 else (("하락 편향", "bear") if _score_r > -3.0 else ("하락 우세", "bear")))
        )
    )
    match_pct = int(round(sum(1 for v in avail.values() if v["tone"] == tone) / len(avail) * 100))

    evidence = []
    if vwap_diff is not None:
        evidence.append(
            {
                "title": "VWAP 위치",
                "signal": "bull" if vwap_diff > 0 else ("bear" if vwap_diff < 0 else "flat"),
                "text": f"현재가가 당일 VWAP {'위' if vwap_diff > 0 else '아래'} ({vwap_diff:+.2f}pt)",
            }
        )
    if cvd_data:
        _bp60 = cvd_data.get("buy_pct_60")
        if _bp60 is not None:
            _st = "Buying Pressure" if cvd_tone == "bull" else ("Selling Pressure" if cvd_tone == "bear" else "Balanced")
            _txt = f"{_st} · 최근 60분 (Buy {_bp60}% / Sell {cvd_data.get('sell_pct_60')}%)"
        else:
            _txt = f"{cvd_data['status']} (Buy {cvd_data['buy_pct']}% / Sell {cvd_data['sell_pct']}%)"
        evidence.append(
            {
                "title": "CVD 볼륨 압력",
                "signal": cvd_tone or cvd_data["tone"],
                "text": _txt,
            }
        )
        div = cvd_data.get("divergence") or {}
        if div.get("type"):
            evidence.append(
                {
                    "title": "CVD 다이버전스",
                    "signal": "bear" if div["type"] == "bearish" else "bull",
                    "text": div.get("text", ""),
                }
            )
        mom = cvd_data.get("momentum") or {}
        if mom.get("dir") in ("up", "down"):
            evidence.append(
                {
                    "title": "CVD 모멘텀",
                    "signal": "bull" if mom["dir"] == "up" else "bear",
                    "text": mom.get("text", ""),
                }
            )

    if ma_stage:
        _above = [n for n in (50, 150, 200) if ma_stage["side"].get(n) == "above"]
        _below = [n for n in (50, 150, 200) if ma_stage["side"].get(n) == "below"]
        _near = [n for n in (50, 150, 200) if ma_stage["side"].get(n) == "near"]
        _parts = []
        if _above:
            _parts.append("·".join(str(n) for n in _above) + "선 위")
        if _below:
            _parts.append("·".join(str(n) for n in _below) + "선 아래")
        if _near:
            _parts.append("·".join(str(n) for n in _near) + "선 근처")
        _stage_label = (f"{ma_stage['stage_up']}단계" if ma_stage.get("lines_available", 3) >= 3
                        else f"{ma_stage['stage_up']}/{ma_stage.get('lines_available')}단계 (선 부족)")
        _txt = (_stage_label
                + (f" {ma_stage['alignment']}" if ma_stage.get("alignment") else "")
                + " — " + ", ".join(_parts))
        _lvl200 = (ma_stage.get("sma_spx") or {}).get(200)
        if _lvl200:
            _txt += f" (200선 {_lvl200:,.0f})"
        _all_near = bool(_near) and not _above and not _below
        evidence.append(
            {
                "title": "MA 단계 (1분봉)",
                "signal": "flat" if _all_near else (
                    "bull" if ma_stage["stage_up"] >= 2 else ("bear" if ma_stage["stage_up"] == 0 else "flat")),
                "text": _txt,
            }
        )

    # 요약 문구는 실제 CVD 톤을 보고 쓴다 (2026-12-28 James 사진: CVD 매도
    # 우세인데 종합 tone만 보고 "체결 압력이 상승 쪽"으로 찍히던 문제).
    # 모멘텀(종합 tone)과 체결 압력(CVD 톤)이 다르면 분리해서 표시한다.
    _mom_txt = "상승" if tone == "bull" else ("하락" if tone == "bear" else "중립")
    if cvd_tone is None:
        _why = "전일 세션 값이라 반영하지 않았습니다" if (cvd_data and cvd_data.get("is_prior")) \
            else "반영할 기준 데이터가 없습니다"
        summary = f"단기 모멘텀은 {_mom_txt} 쪽입니다. 체결 압력(CVD)은 {_why}. {match_pct}% 일치."
    elif cvd_tone == tone:
        summary = (f"단기 모멘텀과 체결 압력이 모두 중립입니다. {match_pct}% 일치."
                   if tone == "flat" else
                   f"단기 모멘텀과 체결 압력이 {_mom_txt} 쪽입니다. {match_pct}% 일치.")
    else:
        _cvd_txt = ("매수 우세" if cvd_tone == "bull"
                    else ("매도 우세" if cvd_tone == "bear" else "중립"))
        summary = (f"단기 모멘텀은 {_mom_txt}이나, 체결 압력(CVD)은 {_cvd_txt}입니다. "
                   f"{match_pct}% 일치.")
    basis_note = _direction_basis_note(now_et)
    if basis_note:
        summary += f" ({basis_note})"

    return {
        "available": True,
        "score": _score_r,
        "score_text": f"{_score_r:+.1f}",
        "status": label,
        "tone": tone,
        "match_pct": match_pct,
        "summary": summary,
        "basis_note": basis_note,
        "tfs": {k: ({**avail[k], "source": tf_sources.get(k)} if k in avail else None) for k in ("1h", "15m", "5m", "1m")},
        "evidence": evidence,
        "source": "Charles Schwab (SPY) · 0DTE EMA(5/13/21)·VWAP·ES CVD 결합",
    }


# ─────────────────────────────────────────────────────────────
# API 엔드포인트
# ─────────────────────────────────────────────────────────────
_LAST_RATIO = {"v": None, "ts": 0.0}


def _safe_ratio(spx_p, spy_p):
    """SPX/SPY 비율 범위 가드 (감사 N4). 상식 범위(9.0~11.0) 밖이면 None.
    성공 시 마지막 비율을 캐시해 SPX 시세 일시 결측 때 MA 알람 표시가
    SPY 원값(729.40)으로 떨어지지 않게 한다 (2026-12-23 James 사진)."""
    if not spx_p or not spy_p or spy_p <= 0:
        return None
    r = spx_p / spy_p
    if not (9.0 <= r <= 11.0):
        return None
    _LAST_RATIO["v"] = r
    _LAST_RATIO["ts"] = time.time()
    return r


def _rth_completed_closes(bars, now_et, max_sessions=2):
    """최근 정규장 세션들의 완료 5분봉 종가 (감사 N14 — 시간외·미완성 봉 제외)."""
    if not bars:
        return []
    now_ts = now_et.timestamp()
    by_date = {}
    for c in bars:
        if c["t"] + 300 > now_ts:
            continue
        dt = datetime.fromtimestamp(c["t"], ET)
        mins = dt.hour * 60 + dt.minute
        if dt.weekday() < 5 and not _is_market_holiday(dt) and 570 <= mins < _market_close_min(dt):
            by_date.setdefault(dt.date(), []).append(c)
    dates = sorted(by_date)[-max_sessions:]
    return [c["c"] for d in dates for c in by_date[d]]


def _cron_ok(request: Request):
    """크론 인증: CRON_SECRET와 Authorization 헤더 상수시간 대조 (감사 C3).
    미설정 시 fail-closed."""
    return _admin_ok(request)


def _sanitize_tg_result(res):
    """응답에서 chat_id·상세 결과를 제거한다 (감사 S5)."""
    if isinstance(res, dict):
        return {"status": res.get("status"), "reason": res.get("reason")}
    return res


# ─────────────────────────────────────────────────────────────
# 오늘 장세 흐름 알람 (2026-12-24 James 요청)
# 매일 09:25 ET쯤 그날 흐름을 상승 쪽/하락 쪽/애매함으로 보여주는
# 텔레그램 1회 발송. 봇 체제 점수(며칠 단위)와 같은 부호 체계
# (양수=상승 우세)에 프리장 방향을 붙인 참고 알람이다.
# "판정" 단어는 확정처럼 느껴져 쓰지 않는다 (James). 문구는 흐름·점수%·
# 5일 평균·5일 상승폭·VIX1D만 간소하게.
# 적중률은 매일 기록해 다음 거래일에 전 거래일 실제 종가 방향과 대조해
# 누적한다 (애매함 제외). 기록이 쌓이기 전에는 백테스트 약 61%
# (신호일 18일 중 11일, 표본 작음)임을 명시한다.
# 09:25는 정규장 전이라 check_shock의 RTH 게이트 앞에서 실행하고,
# _tg_send의 마감 후 차단 게이트(16:00/조기폐장 13:00)에는 걸리지 않는다.
# ─────────────────────────────────────────────────────────────
_REGIME_WINDOW = (565, 580)  # 09:25~09:40 ET (놓치면 09:40까지 늦게라도, 이후 스킵)
_REGIME_SENT_MEM = {}        # date -> 발송 시각 (KV 선점의 메모리 가드)
_REGIME_THRESHOLD = 2.0      # |점수| >= 2.0이면 상승/하락 쪽, 미만이면 애매함
_REGIME_MAX_SCORE = 8.5      # 항목 캡 합계 (1.5+1.5+1+1+1.5+1+1) — 점수 % 변환 분모
_REGIME_HISTORY_KEY = "regime-history"  # 적중률 기록 (JSON 리스트, 최근 120건)
_REGIME_HISTORY_MEM = []     # KV 불가 시 메모리 폴백
_REGIME_LOCK = threading.Lock()  # 장세 알람 동시 실행 직렬화 (기록 중복 방지)
_REGIME_BACKTEST = "백테스트 61%"  # 기록 쌓이기 전 참고 수치 (11/18, 표본 작음)


def _regime_clamp(x, cap):
    return max(-cap, min(cap, x))


def _regime_score(inp):
    """장세 점수화 (순수 함수 — 합성 테스트 대상).
    inp: closes(직전 세션들 SPX 종가 오름차순, 마지막=전종), prev_close,
    prev_high, prev_low, implied(ES 내재 SPX), spy_pct(프리장 방향 %),
    spy_label, vix1d, vix1d_pct.
    항목별 점수는 상대 크기 비례·상한 캡 — 고정 이진 판정이 아니다.
    데이터 없는 항목은 점수에서 빼고 missing에 명시한다 (가짜 판정 금지).
    핵심 데이터(내재 SPX/전종) 결측이거나 결측 3개 이상이면 애매함 강제."""
    items, missing = [], []
    closes = [c for c in (inp.get("closes") or []) if c]
    prev_close = inp.get("prev_close")
    implied = inp.get("implied")
    avg5 = rise5_pct = None  # 문구 표시용 (점수 계산과 별개로 그대로 노출)

    # 1) 5일 평균 위치: 내재 SPX가 최근 5일 종가 평균 위/아래인지
    if implied and len(closes) >= 3:
        avg5 = sum(closes[-5:]) / len(closes[-5:])
        d = (implied / avg5 - 1.0) * 100.0
        items.append(("5일 평균 위치", _regime_clamp(d / 0.5, 1.0) * 1.5,
                      f"내재 {implied:,.1f} vs {len(closes[-5:])}일 평균 {avg5:,.1f} ({d:+.2f}%)"))
    else:
        missing.append("5일 평균 위치")
    # 2) 5일 상승폭: 내재 SPX vs 5거래일 전 종가. closes[-1]=전종
    # (1거래일 전)이므로 5거래일 전은 closes[-5]. 예전에는 1h 5일치에서
    # 당일을 빼 종가가 4개뿐이라 closes[-6] 분기가 사실상 불가능했고
    # 3~4거래일 전 기준으로 계산됐다 — 일봉 조회로 종가를 확보한다.
    if implied and len(closes) >= 3:
        base = closes[-5] if len(closes) >= 5 else closes[0]
        r = (implied / base - 1.0) * 100.0
        rise5_pct = r
        items.append(("5일 상승폭", _regime_clamp(r / 2.0, 1.0) * 1.5,
                      f"{r:+.2f}% (내재 기준)"))
    else:
        missing.append("5일 상승폭")
    # 3) 전일 방향
    if len(closes) >= 2:
        r = (closes[-1] / closes[-2] - 1.0) * 100.0
        items.append(("전일 방향", _regime_clamp(r / 1.0, 1.0) * 1.0,
                      f"전일 {r:+.2f}%"))
    else:
        missing.append("전일 방향")
    # 4) 전고/전저 돌파 (내재 SPX 기준)
    ph, pl = inp.get("prev_high"), inp.get("prev_low")
    if implied and ph and pl:
        if implied > ph:
            items.append(("전고/전저 돌파", 1.0, f"전고 {ph:,.1f} 상향 돌파"))
        elif implied < pl:
            items.append(("전고/전저 돌파", -1.0, f"전저 {pl:,.1f} 하향 이탈"))
        else:
            items.append(("전고/전저 돌파", 0.0,
                          f"전고 {ph:,.1f}·전저 {pl:,.1f} 사이"))
    else:
        missing.append("전고/전저 돌파")
    # 5) 야간 ES 움직임: 내재 SPX vs 전종
    if implied and prev_close:
        d = (implied / prev_close - 1.0) * 100.0
        items.append(("야간 ES", _regime_clamp(d / 0.5, 1.0) * 1.5,
                      f"내재 {implied:,.1f} vs 전종 {prev_close:,.1f} ({d:+.2f}%)"))
    else:
        missing.append("야간 ES")
    # 6) 프리장 방향 (SPY 장전 등락 — ES와 겹치는 재료라 가중치 낮게)
    spy_pct = inp.get("spy_pct")
    if spy_pct is not None:
        items.append((inp.get("spy_label") or "프리장 방향",
                      _regime_clamp(spy_pct / 0.5, 1.0) * 1.0,
                      f"SPY {spy_pct:+.2f}%"))
    else:
        missing.append("프리장 방향")
    # 7) VIX1D 변화 (하락=위험선호라 부호 반대)
    vix_pct = inp.get("vix1d_pct")
    if vix_pct is not None:
        items.append(("VIX1D", _regime_clamp(-vix_pct / 10.0, 1.0) * 1.0,
                      f"{inp.get('vix1d'):.2f} ({vix_pct:+.1f}%)"
                      if inp.get("vix1d") else f"{vix_pct:+.1f}%"))
    else:
        missing.append("VIX1D")

    score = round(sum(s for _, s, _ in items), 2)
    core_missing = not implied or not prev_close
    if core_missing or len(missing) >= 3:
        verdict = "애매함"
    elif score >= _REGIME_THRESHOLD:
        verdict = "상승 쪽"
    elif score <= -_REGIME_THRESHOLD:
        verdict = "하락 쪽"
    else:
        verdict = "애매함"
    return {"verdict": verdict, "score": score,
            "score_pct": round(score / _REGIME_MAX_SCORE * 100),
            "items": items, "missing": missing,
            "core_missing": core_missing,
            "avg5": avg5, "rise5_pct": rise5_pct}


def _daily_candle_date(t_ms):
    """일봉 타임스탬프 → 거래일. Schwab 일봉 datetime의 기준 시각이
    문서로 확정되지 않아(ET 자정/UTC 자정/장 시작 등 가능) 안전하게
    해석한다: UTC 자정으로 내려오면 ET로는 전날 19~20시라 날짜가
    하루 밀리고 월요일 봉이 일요일로 판정돼 버려진다. ET 저녁
    시각이면 다음 날 거래일로 본다 (일봉이 저녁에 찍힐 이유는
    UTC 자정 표기뿐이다)."""
    dt = datetime.fromtimestamp(t_ms / 1000, ET)
    d = dt.date()
    if dt.hour >= 18:
        d += timedelta(days=1)
    return d


def _regime_daily_closes(token, ratio, now_et, prev_close=None):
    """일봉(최근 1개월)에서 직전 세션 종가/고/저를 SPX 기준으로 반환.
    (closes 오름차순, prev_high, prev_low) 또는 None. 5일 평균·5일
    상승폭이 실제로 5거래일 기준이 되려면 전종 포함 최소 5개 종가가
    필요한데, 1h 5일치(당일 제외)로는 4개뿐이라 일봉을 따로 받는다.
    $SPX 일봉을 직접 쓴다 — SPY 일봉에 현재 비율을 곱하면 최근
    5거래일 안에 SPY 배당락(약 0.3%)이 낄 때 과거 종가가 부풀려진다.
    $SPX 조회 실패 시에만 SPY 일봉×비율로 폴백한다. 하루 1회 알람
    재료라 10분 캐시로 충분하다."""
    def load(symbol):
        def _load():
            data = schwab_get(token, "/pricehistory",
                              {"symbol": symbol, "periodType": "month", "period": 1,
                               "frequencyType": "daily", "frequency": 1,
                               "needExtendedHoursData": "false"}, timeout=5)
            by_date = {}
            if isinstance(data, dict):
                for cd in data.get("candles") or []:
                    if not isinstance(cd, dict):
                        continue
                    c, h, l, t = (num(cd.get("close")), num(cd.get("high")),
                                  num(cd.get("low")), num(cd.get("datetime")))
                    if None in (c, h, l, t) or c <= 0:
                        continue
                    d = _daily_candle_date(t)
                    if d < now_et.date() and d.weekday() < 5 and not _is_market_holiday(d):
                        by_date[d] = (d, c, h, l)  # 같은 날짜 중복 봉은 마지막 것
            rows = [by_date[d] for d in sorted(by_date)]
            return rows or None
        return cached(f"regime-daily:{symbol}:{now_et.date().isoformat()}", 600, _load)

    def _valid(rows, scale):
        if not rows or len(rows) < 5:
            return False
        # 마지막 봉이 전 거래일이 아니면 낡은/밀린 데이터 — 기준일이
        # 어긋난 채 5일 평균을 계산하느니 폴백으로 넘긴다.
        if rows[-1][0] != _prev_trading_day(now_et.date()):
            return False
        # 마지막 종가가 Schwab 전종과 크게 다르면 날짜 해석/심볼이
        # 틀린 것으로 본다 (배당락 왜곡 0.3% 수준은 통과).
        if prev_close and abs(rows[-1][1] * scale / prev_close - 1.0) > 0.02:
            return False
        return True

    rows = load("$SPX")
    if _valid(rows, 1.0):
        closes = [c for _d, c, _h, _l in rows[-10:]]
        _d, _c, ph, pl = rows[-1]
        return closes, ph, pl
    if ratio:
        rows = load("SPY")
        if _valid(rows, ratio):
            closes = [c * ratio for _d, c, _h, _l in rows[-10:]]
            _d, _c, ph, pl = rows[-1]
            return closes, ph * ratio, pl * ratio
    return None


def _regime_inputs(token, now_et):
    """판정 재료 수집 — 대시보드가 이미 받는 Schwab 시세/캔들 재사용.
    SPY 1h 5일치에서 직전 세션 종가/고/저, ES 10m에서 베이시스 기준봉."""
    quotes = get_all_quotes(token) or {}
    spx_q, spy_q = quotes.get("spx") or {}, quotes.get("spy") or {}
    es_q, vix_q = quotes.get("es") or {}, quotes.get("vix1d") or {}
    prev_close = num(spx_q.get("prev_close"))
    # 장전 SPX 호가는 전종에 멈춰 있어 비율은 전종/SPY 전종으로 잡는다
    ratio = None
    if prev_close and num(spy_q.get("prev_close")):
        ratio = prev_close / spy_q["prev_close"]
        if not (9.0 <= ratio <= 11.0):
            ratio = None

    closes, prev_high, prev_low = [], None, None
    _daily = _regime_daily_closes(token, ratio, now_et, prev_close)
    if _daily:
        closes, prev_high, prev_low = _daily
    spy_1h = None if _daily else get_candles(token, "spy", "1h")
    if spy_1h and ratio:
        by_date = {}
        for c in spy_1h.get("candles") or []:
            dt = datetime.fromtimestamp(c["t"], ET)
            if dt.date() < now_et.date() and 570 <= dt.hour * 60 + dt.minute < _market_close_min(dt.date()):
                by_date.setdefault(dt.date(), []).append(c)
        for d in sorted(by_date):
            closes.append(by_date[d][-1]["c"] * ratio)
        if by_date:
            last_day = by_date[sorted(by_date)[-1]]
            prev_high = max(c["h"] for c in last_day) * ratio
            prev_low = min(c["l"] for c in last_day) * ratio
    if prev_close and closes:
        closes[-1] = prev_close  # 마지막 종가는 Schwab 전종이 정확
    elif prev_close:
        closes = [prev_close]

    # 내재 SPX: ES 현재가 + 베이시스(전종 - 전 거래일 마감-10분 ES 종가)
    implied = None
    es_now = num(es_q.get("price"))
    if es_now and prev_close:
        es_ref = None
        es_c = get_es_candles(token, "10m")
        if es_c:
            ref_day = now_et.date() - timedelta(days=1)
            while ref_day.weekday() >= 5 or _is_market_holiday(ref_day):
                ref_day -= timedelta(days=1)
            ref_min = _market_close_min(ref_day) - 10
            for c in es_c.get("candles") or []:
                dt = datetime.fromtimestamp(c["t"], ET)
                if dt.date() == ref_day and dt.hour * 60 + dt.minute == ref_min:
                    es_ref = c.get("c")
        if es_ref:
            implied = es_now + (prev_close - es_ref)
        elif num(es_q.get("change_pct")) is not None:
            implied = prev_close * (1.0 + es_q["change_pct"] / 100.0)
    if implied is None and prev_close and num(spy_q.get("change_pct")) is not None:
        implied = prev_close * (1.0 + spy_q["change_pct"] / 100.0)

    mins = now_et.hour * 60 + now_et.minute
    return {
        "closes": closes, "prev_close": prev_close,
        "prev_high": prev_high, "prev_low": prev_low,
        "implied": implied,
        "spy_pct": num(spy_q.get("change_pct")),
        "spy_label": "프리장 방향" if mins < 570 else "개장 직후 방향",
        "vix1d": num(vix_q.get("price")),
        "vix1d_pct": num(vix_q.get("change_pct")),
        # VIX(30일) — 기간구조 역전 참고 표시용 (점수에는 안 들어감).
        # get_all_quotes가 이미 $VIX를 받아오므로 추가 조회 없음.
        "vix": num((quotes.get("vix") or {}).get("price")),
    }


def _regime_history_load():
    """적중률 기록 로드. KV 오류면 메모리 폴백 (KV를 덮어쓰지 않음)."""
    if KV_AVAILABLE:
        raw = kv_get(_REGIME_HISTORY_KEY)
        if raw is KV_ERROR:
            with _GUARD_LOCK:
                return [dict(r) for r in _REGIME_HISTORY_MEM], False
        if raw:
            try:
                hist = json.loads(raw)
                if isinstance(hist, list):
                    return hist, True
            except Exception:
                logger.exception("regime-history parse failed - reinitializing")
        return [], True
    with _GUARD_LOCK:
        return [dict(r) for r in _REGIME_HISTORY_MEM], False


def _regime_history_save(hist, kv_ok):
    hist = hist[-120:]
    with _GUARD_LOCK:
        _REGIME_HISTORY_MEM[:] = [dict(r) for r in hist]
    if kv_ok and KV_AVAILABLE:
        kv_set(_REGIME_HISTORY_KEY, json.dumps(hist))
    return hist


def _prev_trading_day(d):
    d = d - timedelta(days=1)
    while d.weekday() >= 5 or _is_market_holiday(d):
        d -= timedelta(days=1)
    return d


def _regime_grade_history(hist, today, prev_close):
    """전 거래일 기록을 실제 종가 방향과 대조해 적중/실패 확정.
    기록의 base_close(기록일 전종) vs 오늘 본 prev_close(전 거래일 종가).
    애매함은 집계 제외(hit=None). 전 거래일이 아닌 오래된 미확정 기록은
    여러 날 방향이 섞이므로 확정 없이 제외한다. 변경 여부 반환."""
    changed = False
    prev_day = _prev_trading_day(today).strftime("%Y-%m-%d")
    for rec in hist:
        if rec.get("graded"):
            continue
        if rec.get("date") == prev_day and prev_close and rec.get("base_close"):
            actual_pct = (prev_close / rec["base_close"] - 1.0) * 100.0
            rec["actual_pct"] = round(actual_pct, 2)
            if rec.get("flow") == "상승 쪽":
                rec["hit"] = actual_pct > 0
            elif rec.get("flow") == "하락 쪽":
                rec["hit"] = actual_pct < 0
            else:
                rec["hit"] = None  # 애매함 — 집계 제외
            rec["graded"] = True
            changed = True
        elif rec.get("date", "") < prev_day:
            rec["hit"] = None
            rec["graded"] = True  # 오래돼 대조 불가 — 집계 제외
            changed = True
    return changed


def _regime_accuracy_text(hist):
    """참고 행 문구. 실제 기록이 10건 이상 쌓이면 실제 적중률,
    그 전에는 백테스트 수치임을 명시한다."""
    graded = [r for r in hist if r.get("graded") and r.get("hit") is not None]
    hits, total = sum(1 for r in graded if r["hit"]), len(graded)
    if total >= 10:
        return f"실제 적중률 {hits}/{total} ({hits / total * 100:.0f}%) · 참고용"
    if total > 0:
        return f"{_REGIME_BACKTEST} · 실제 기록 {hits}/{total} 쌓이는 중 · 참고용"
    return f"{_REGIME_BACKTEST} · 기록 쌓이는 중 · 참고용"


def _regime_msg(result, inp, now_et, accuracy_text=None):
    """간소 문구 (James 합의): 흐름·점수%·5일 평균·5일 상승폭·VIX1D만.
    데이터 없는 행은 생략하고 부족 항목만 한 줄로 명시 (가짜값 금지)."""
    rows = [("흐름", result["verdict"]),
            ("점수", f"{result['score_pct']:+d}%")]
    implied = inp.get("implied")
    if result.get("avg5") and implied:
        side = "현재가 평균 위" if implied > result["avg5"] else "현재가 평균 아래"
        rows.append(("5일 평균", f"{result['avg5']:,.0f} ({side})"))
    if result.get("rise5_pct") is not None:
        rows.append(("5일 상승폭", f"{result['rise5_pct']:+.2f}%"))
    vix1d, vix_pct = inp.get("vix1d"), inp.get("vix1d_pct")
    if vix1d:
        direction = (" · 상승 중" if vix_pct and vix_pct > 0 else
                     " · 하락 중" if vix_pct and vix_pct < 0 else "")
        rows.append(("VIX1D", f"{vix1d:.2f}{direction}"))
    # VIX 기간구조 역전 경고 행만 유지 (점수 무변경 — 역전 다음 날 상승
    # 경향 2026년 23/30, 공포 정점 온도계로만 읽는다).
    vix = inp.get("vix")
    if vix1d and vix and vix > 0 and vix1d / vix > 1.0:
        rows.append(("VIX 기간구조",
                     "⚠ 역전 중 — 공포 정점 가능 "
                     "(역전 다음 날 상승 경향, 2026년 23/30)"))
    if result["missing"]:
        rows.append(("데이터 부족", ", ".join(result["missing"])))
    rows.append(("참고", accuracy_text or _regime_accuracy_text([])))
    return _tg_msg(
        f"🧭 오늘 장세 흐름 · {now_et.strftime('%H:%M')} ET (최근 5일 기준)",
        rows)


def _check_regime_alert(now_et):
    # 크론이 겹쳐 동시에 들어와도 발송·기록이 한 번만 일어나게 직렬화.
    # 이미 실행 중이면 이번 호출은 건너뛴다 (실행 중인 쪽이 처리).
    if not _REGIME_LOCK.acquire(blocking=False):
        return {"status": "skipped", "reason": "장세 알람 처리 중"}
    try:
        return _check_regime_alert_locked(now_et)
    finally:
        _REGIME_LOCK.release()


def _check_regime_alert_locked(now_et):
    """09:25~09:40 창에 하루 1회 장세 흐름 발송. 창 밖/휴장일이면 None.
    핵심 데이터가 일시적으로 없으면 09:38 전까지는 선점 없이 재시도하고,
    그래도 없으면 애매함+부족 항목 명시로 보낸다.
    발송 전에 전 거래일 기록을 실제 종가 방향과 대조해 적중률을 갱신하고,
    발송 성공 시 오늘 흐름을 기록한다 (같은 날 중복 기록 방지)."""
    if now_et.weekday() >= 5 or _is_market_holiday(now_et):
        return None
    mins = now_et.hour * 60 + now_et.minute
    if not (_REGIME_WINDOW[0] <= mins <= _REGIME_WINDOW[1]):
        return None
    today = now_et.strftime("%Y-%m-%d")
    claim_key = f"regime-alert:{today}"
    with _GUARD_LOCK:
        _sent_mem = today in _REGIME_SENT_MEM
    if _sent_mem:
        return {"status": "skipped", "reason": "이미 발송됨 (메모리)"}
    if KV_AVAILABLE and kv_exists(claim_key) is True:
        _guard_put(_REGIME_SENT_MEM, today)
        return {"status": "skipped", "reason": "이미 발송됨 (KV)"}
    token, _ = get_schwab_token()
    if not token:
        return {"status": "error", "reason": "Schwab 토큰 없음"}
    inp = _regime_inputs(token, now_et)
    result = _regime_score(inp)
    if result["core_missing"] and mins < 578:  # 09:38 전이면 다음 분 재시도
        return {"status": "error", "reason": "핵심 데이터 부족 — 재시도",
                "missing": result["missing"]}
    hist, kv_ok = _regime_history_load()
    if _regime_grade_history(hist, now_et.date(), inp.get("prev_close")):
        hist = _regime_history_save(hist, kv_ok)
    msg = _regime_msg(result, inp, now_et, _regime_accuracy_text(hist))
    res = _tg_claim_send(claim_key, 36 * 3600, msg, _REGIME_SENT_MEM, today)
    if res.get("status") in ("sent", "partial"):
        if not any(r.get("date") == today for r in hist):
            hist.append({"date": today, "flow": result["verdict"],
                         "score_pct": result["score_pct"],
                         "base_close": inp.get("prev_close"),
                         "graded": False, "hit": None})
            _regime_history_save(hist, kv_ok)
    return {**_sanitize_tg_result(res), "verdict": result["verdict"],
            "score": result["score"], "score_pct": result["score_pct"]}


@app.get("/api/check-shock")
def check_shock(request: Request):
    """외부 크론용 경량 쇼크 체크 — 브라우저가 꺼져 있어도 텔레그램 알람 발송.
    각 감지기는 예외 격리돼 하나가 실패해도 나머지는 실행된다 (감사 A7)."""
    if not _cron_ok(request):
        return JSONResponse({"status": "unauthorized"}, status_code=401)

    now_et = datetime.now(ET)
    # 장세 판정은 09:25(정규장 전) 발송이라 RTH 게이트 앞에서 실행한다.
    # 창 밖이면 즉시 None이라 정규장 사이클 비용은 없다.
    regime_tg = None
    try:
        regime_tg = _check_regime_alert(now_et)
    except Exception:
        logger.exception("check-shock regime failed")
        regime_tg = {"status": "error", "reason": "regime_failed"}
    if not _is_rth(now_et):
        # 매크로 긴급 속보는 밤·주말에도 보낸다 (2026-12-31 James 승인,
        # 마감 후 차단의 유일한 예외). 크론이 이 시간에도 돌아야 발송되며,
        # 코드로는 크론 스케줄을 바꿀 수 없다 — cron-job.org에서 밤/주말
        # 시간대까지 확장해야 한다 (안내 별도). Schwab 조회는 하지 않는다.
        macro_tg = None
        try:
            macro_tg = _check_macro_flash_telegram(
                deadline=time.time() + 15.0)
        except Exception:
            logger.exception("check-shock macro flash failed")
            macro_tg = {"status": "error", "reason": "macro_flash_failed"}
        return {"status": "skipped", "reason": "RTH 아님/휴장일",
                "regime": regime_tg,
                "macro_flash": macro_tg,
                "now_et": now_et.strftime("%m/%d %H:%M ET")}

    token, _ = get_schwab_token()
    if not token:
        return {"status": "error", "reason": "Schwab 토큰 없음"}

    quotes = get_all_quotes(token) or {}
    q_spx, q_spy = quotes.get("spx"), quotes.get("spy")
    spx_p = q_spx["price"] if q_spx else None
    if not spx_p:
        return {"status": "error", "reason": "SPX 호가 없음"}
    ratio = _safe_ratio(spx_p, q_spy["price"]) if q_spy else None

    _cs_t0 = time.time()  # check_shock 전체 예산 기준 (뉴스 단계 배분용)
    # 서로 독립인 조회(SPY 1m/5m, ES, GEX)는 병렬로 미리 던진다 — 콜드
    # 스타트·캐시 만료가 겹칠 때 순차 대기가 핵심 알람을 늦추지 않게.
    # GEX는 ratio를 쓰지 않으므로 ratio 확정(SPY 5m 폴백)을 기다리지 않는다.
    def _submit(fn, *a):
        try:
            return _MD_POOL.submit(fn, *a)
        except Exception:
            return None

    def _collect(fut, timeout=12):
        if fut is None:
            return None
        try:
            return fut.result(timeout=timeout)
        except Exception:
            return None

    _spy_1m_fut = _submit(get_candles, token, "spy", "1m")
    _spy_5m_fut = _submit(get_candles, token, "spy", "5m")
    _es_fut = _submit(get_es_candles, token, "10m")
    _gex_fut = _submit(get_gex, token, spx_p, now_et)
    spy_5m = _collect(_spy_5m_fut)
    if spy_5m is None and _spy_5m_fut is None:
        spy_5m = get_candles(token, "spy", "5m")
    spy_5m_bars = spy_5m.get("candles") if spy_5m else []
    if ratio is None and spy_5m_bars:
        ratio = _safe_ratio(spx_p, spy_5m_bars[-1].get("c"))
    try:
        es_c = _collect(_es_fut)
        if es_c is None and _es_fut is None:
            es_c = get_es_candles(token, "10m")
        cvd_cron = compute_cvd(es_c["candles"], "10m", es_c["source"], "ES", now_et,
                               vol_unit="contracts", session="auto") if es_c else None
    except Exception:
        logger.exception("check-shock cvd failed")
        cvd_cron = None

    gex = _collect(_gex_fut)
    if gex is None and _gex_fut is None:
        try:
            gex = get_gex(token, spx_p, now_et)
        except Exception:
            logger.exception("check-shock gex failed")
            gex = None
    em_today = _em_today(gex, now_et)  # 당일 만기 EM만 당일 판정에 사용 (감사 N11)

    vix_target = quotes.get("vix1d") or quotes.get("vix")

    shock_alert = {"active": False}
    try:
        shock_alert = detect_market_shock(spx_p, spy_5m_bars, ratio, gex, cvd_cron, vix_target, now_et)
    except Exception:
        logger.exception("check-shock shock detect failed")

    # 핵심 알람(쇼크·전환·RSI·MA)을 뉴스 체크보다 먼저 보낸다.
    # 뉴스 단계는 외부 RSS/Yahoo 대기가 길어(최대 7+6초) 앞에 두면
    # 콜드 스타트·캐시 만료가 겹칠 때 뒤쪽 핵심 알람 실행 자체가
    # 함수 제한에 걸려 사라질 수 있다. 뉴스는 뒤에서 남은 예산만큼만.
    tg = None
    if shock_alert and shock_alert.get("active"):
        try:
            tg = _sanitize_tg_result(send_telegram_shock_alert(shock_alert, spx_p))
        except Exception:
            logger.exception("check-shock shock send failed")
            tg = {"status": "error"}

    rev_tg = {}
    try:
        vwap_c = compute_vwap(spy_5m_bars, ratio, now_et) if spy_5m_bars else None
        reversal_c = detect_trend_reversal(spy_5m_bars, ratio, vwap_c, cvd_cron, spx_p, now_et, {},
                                           em_pt=em_today)
        _confirmed_results = [
            _sanitize_tg_result(send_telegram_reversal_alert(flip, spx_p))
            for flip in reversal_c.get("new_flips") or []]
        if _confirmed_results:
            rev_tg["confirmed"] = (_confirmed_results[0] if len(_confirmed_results) == 1
                                   else _confirmed_results)
        if reversal_c.get("new_warn"):
            rev_tg["warn"] = _sanitize_tg_result(send_telegram_warn_alert(reversal_c["new_warn"], spx_p))
        if reversal_c.get("new_early"):
            rev_tg["early"] = _sanitize_tg_result(send_telegram_rev_early_alert(reversal_c["new_early"], spx_p))
        if reversal_c.get("new_invalidation"):
            rev_tg["invalidation"] = _sanitize_tg_result(
                send_telegram_invalidation_alert(reversal_c["new_invalidation"], spx_p))
    except Exception:
        logger.exception("check-shock reversal failed")
        rev_tg = {"error": "reversal_failed"}

    # RSI 알림: 정규장 완료 봉만 (감사 N14)
    closes_rth = _rth_completed_closes(spy_5m_bars, now_et)
    early_tg = {}
    try:
        _sig = rsi_early_signal(closes_rth)
        if _sig.get("dir"):
            early_tg = _sanitize_tg_result(send_telegram_early_alert(_sig, spx_p))
    except Exception:
        logger.exception("check-shock rsi early failed")
        early_tg = {"error": "rsi_early_failed"}
    fifty_tg = {}
    try:
        _sig50 = rsi_50_signal(closes_rth)
        if _sig50.get("dir"):
            fifty_tg = _sanitize_tg_result(send_telegram_50_alert(_sig50, spx_p))
    except Exception:
        logger.exception("check-shock rsi50 failed")
        fifty_tg = {"error": "rsi50_failed"}

    ma_tg = {}
    try:
        # 다른 조회(spy_5m/es_c/gex)와 같은 규칙: 제출 자체가 실패했을
        # 때만 동기 폴백한다. 타임아웃·빈 응답에서 동기 재시도를 하면
        # 이미 실패한 조회를 한 번 더 기다려 핵심 알람 뒤쪽을 늦춘다.
        spy_1m_c = _collect(_spy_1m_fut, timeout=5)
        if spy_1m_c is None and _spy_1m_fut is None:
            spy_1m_c = get_candles(token, "spy", "1m")
        ma_stage_c, ma_events_c = check_ma_cross(
            spy_1m_c.get("candles") if spy_1m_c else None, now_et)
        if ma_events_c:
            ma_tg = _sanitize_tg_result(send_telegram_ma_alert(ma_events_c, ma_stage_c, spx_p, now_et, ratio))
    except Exception:
        logger.exception("check-shock ma failed")
        ma_tg = {"error": "ma_failed"}

    # 뉴스 단계는 핵심 알람 뒤, 남은 예산 안에서만 (전체 소프트 예산
    # 30초 — 1분 크론 주기 안쪽. 예산 부족이면 선점 없이 다음 사이클).
    # 매크로 긴급 속보를 뉴스 단계 맨 앞에 둔다 — 관세 포고·공습 검토는
    # 대형주 뉴스보다 급하고, 뒤 단계 예산은 경과 시간 기준으로 자동 축소.
    macro_tg = None
    try:
        macro_tg = _check_macro_flash_telegram(
            deadline=time.time() + min(8.0, 30.0 - (time.time() - _cs_t0)))
    except Exception:
        logger.exception("check-shock macro flash failed")
        macro_tg = {"status": "error", "reason": "macro_flash_failed"}

    # 가격 알람 → 뉴스 자체 감시 순서는 유지한다 (같은 헤드라인 해시
    # 공유로 중복 발송 방지).
    leader = None
    try:
        leader = _check_leader_news(
            spx_p, now_et, budget_sec=min(7.0, 24.0 - (time.time() - _cs_t0)))
    except Exception:
        logger.exception("check-shock leader failed")

    news_watch = None
    try:
        news_watch = _check_leader_news_watch(
            spx_p, now_et, budget_sec=min(6.0, 30.0 - (time.time() - _cs_t0)))
    except Exception:
        logger.exception("check-shock news watch failed")

    return {"status": "checked",
            "alert": shock_alert.get("title") if shock_alert.get("active") else None,
            "telegram": tg, "leader": leader, "news_watch": news_watch,
            "macro_flash": macro_tg,
            "regime": regime_tg,
            "reversal": rev_tg,
            "early_warning": early_tg, "fifty": fifty_tg, "ma": ma_tg,
            "now_et": now_et.strftime("%m/%d %H:%M ET")}



@app.get("/api/refresh-token")
def refresh_token_cron(request: Request):
    if not _admin_ok(request):
        return JSONResponse({"status": "unauthorized"}, status_code=401)
    token, msg = get_schwab_token(force_refresh=True)
    return {"status": "ok" if token else "error", "message": msg}


_IV_RANK_CACHE = (None, None)  # (날짜, hist) 당일 메모리 캐시
_IV_RANK_LOCK = threading.Lock()


def _iv_rank_result(hist, vix):
    """히스토리+현재 VIX → rank 결과. 당일 아침 값만 히스토리에 들어가므로
    장중 VIX가 1년 고/저를 돌파하면 rank가 0~100 밖으로 나갈 수 있어
    클램프한다 (표시는 0~100% 척도)."""
    vals = [v for _, v in hist if isinstance(v, (int, float)) and v > 0]
    if len(vals) < 20:
        return {"rank": None, "note": f"적립 중 ({len(vals)}/20일)"}
    lo, hi = min(vals), max(vals)
    rank = 0.0 if hi <= lo else round((vix - lo) / (hi - lo) * 100.0, 1)
    rank = max(0.0, min(100.0, rank))
    return {"rank": rank, "vix": round(vix, 2), "lo": round(lo, 2),
            "hi": round(hi, 2), "days": len(vals)}


def _get_iv_rank(vix_q, now_et):
    """IV Rank = (현재 VIX - 1년 최저) / (1년 최고 - 1년 최저) * 100.
    히스토리는 JSON blob 1개로 관리해 KV 호출을 1~2회로 제한 (365회 순차 조회 금지).
    KV 없으면 None."""
    try:
        if not KV_AVAILABLE:
            return None
        vix = (vix_q or {}).get("price")
        if not vix or vix <= 0:
            return None
        today = now_et.strftime("%Y-%m-%d")
        # 히스토리는 하루 1회만 추가되는데 당일 캐시가 없어 part=quotes·
        # full 폴링마다 KV 읽기가 발생했다. 같은 날짜면 메모리 사본 사용.
        global _IV_RANK_CACHE
        with _IV_RANK_LOCK:
            _cached_day, _cached_hist = _IV_RANK_CACHE
        if _cached_day == today and _cached_hist is not None:
            hist = list(_cached_hist)
        else:
            hist = None
        if hist is not None:
            return _iv_rank_result(hist, vix)
        hist = []
        raw = kv_get("ivrank:hist:v1")
        if raw is KV_ERROR:
            return None  # 일시 오류를 빈 이력으로 오인해 1년치를 덮어쓰지 않는다
        if raw:
            try:
                hist = json.loads(raw)
            except Exception:
                logger.exception("ivrank hist parse failed")
                return None  # 손상 시에도 덮어쓰지 않는다 (수동 복구 여지 보존)
            if not isinstance(hist, list):
                return None
        _persisted = True
        if not hist or hist[-1][0] != today:
            hist.append([today, round(vix, 2)])
            hist = hist[-400:]
            _persisted = kv_set("ivrank:hist:v1", json.dumps(hist),
                                ex_seconds=400 * 86400)
        if _persisted:
            with _IV_RANK_LOCK:
                _IV_RANK_CACHE = (today, list(hist))
        # 쓰기 실패 시 메모리 캐시를 갱신하지 않는다 — 갱신하면 그날
        # 첫 요청의 일시 실패로 하루 종일 재시도가 사라진다. 다음
        # 폴링이 KV를 다시 읽어 append+쓰기를 재시도한다.
        return _iv_rank_result(hist, vix)
    except Exception:
        return None


# ─────────────────────────────────────────────────────────────
# 대시보드 사용자 인증 (1인 1비밀번호 + 1비밀번호 1기기 바인딩)
#  - Vercel 환경변수 DASHBOARD_USERS = JSON {"james": "pw1", "a": "pw2"}
#  - /api/login → 토큰 발급 (KV, 7일) → 이후 /api/market-data는 Bearer 토큰 필수
#  - 기기 바인딩: 같은 계정의 다른 device_id 로그인은 403 차단
#  - 관리자(/api/admin/unbind): 기기 바인딩 해제 + 해당 사용자 토큰 전부 무효화
# ─────────────────────────────────────────────────────────────
_USERS_CACHE = (None, None)  # (raw_env, result) 튜플 1개로 원자 교체


def _dashboard_users():
    """DASHBOARD_USERS 파싱 → (users_dict, error_detail). 환경변수는 프로세스
    수명 동안 불변이라 원문 문자열 기준으로 캐싱하고, 값이 바뀌면 재파싱한다.
    매 폴링(_presence_payload)마다 정규식+json.loads를 돌리지 않기 위함."""
    global _USERS_CACHE
    raw_env = os.environ.get("DASHBOARD_USERS", "") or ""
    cached_raw, cached_result = _USERS_CACHE
    if cached_result is not None and cached_raw == raw_env:
        return dict(cached_result[0]), cached_result[1]
    result = _parse_dashboard_users(raw_env)
    _USERS_CACHE = (raw_env, result)
    return dict(result[0]), result[1]


def _parse_dashboard_users(raw):
    """모바일 키보드 입력 대비: BOM·제로폭 문자 제거, 스마트 따옴표→일반,
    후행 쉼표 제거, 작은따옴표 JSON도 허용.
    NBSP(\u00a0)는 JSON 공백이 아니라 토큰 사이에 있으면 파싱을 깨므로
    제거한다. 일반 공백은 JSON이 허용하고 비밀번호에 포함될 수 있어
    지우지 않는다 (의도된 동작)."""
    diag = ""
    raw = raw.strip().lstrip("\ufeff").replace("\u00a0", "").replace("\u200b", "").replace("\ufeff", "")
    raw = raw.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    if not raw:
        return {}, "값이 비어있음 (환경변수 추가 후 재배포 필요)" + diag
    raw = re_lib.sub(r",\s*([}\]])", r"\1", raw)
    try:
        d = json.loads(raw)
    except Exception as e:
        try:
            d = json.loads(raw.replace("'", '"'))
        except Exception:
            pos = getattr(e, "pos", None)
            hint = f" (오류 위치: {pos}번째 문자)" if pos is not None else ""
            return {}, f"JSON 형식 오류{hint} (예: {{\"james\": \"pw\"}}){diag} [예외:{type(e).__name__}]"
    if not isinstance(d, dict):
        return {}, "JSON이 객체 형식이 아님" + diag
    if not d:
        return {}, "사용자가 비어있음" + diag
    return d, None


def _tok_key(token):
    """토큰 원문 대신 해시를 KV 키로 사용 (감사 사소 7 — KV 유출 시 세션 보호)."""
    return "auth:tok:" + hashlib.sha256(token.encode()).hexdigest()


@app.post("/api/login")
async def api_login(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "잘못된 요청"}, status_code=400)
    if not isinstance(body, dict):
        return JSONResponse({"ok": False, "error": "잘못된 요청"}, status_code=400)
    # KV 블로킹 호출이 이벤트 루프를 막지 않게 스레드풀에서 실행
    # (로그인 중 동시 폴링이 KV 왕복 시간만큼 멈추던 문제).
    return await run_in_threadpool(_api_login_sync, body)


def _api_login_sync(body):
    user = str(body.get("user", "")).strip()
    password = body.get("password", "")
    device_id = str(body.get("device_id", "")).strip()
    force = bool(body.get("force", False))
    # 입력 검증 (감사 사소 10)
    if (not re_lib.fullmatch(r"[A-Za-z0-9_.-]{1,64}", user or "")
            or not isinstance(password, str) or len(password) > 512
            or not device_id or len(device_id) > 128):
        return JSONResponse({"ok": False, "error": "잘못된 요청"}, status_code=400)
    users, uerr = _dashboard_users()
    if not users:
        return JSONResponse({"ok": False, "error": f"서버 설정 필요: DASHBOARD_USERS {uerr}"}, status_code=503)
    if not KV_AVAILABLE:
        return JSONResponse({"ok": False, "error": "인증 저장소 미설정"}, status_code=503)
    # 브루트포스 방어: 5회 실패 시 5분 잠금. KV 오류 시 fail-closed (감사 S1)
    fails_raw = kv_get(f"auth:fail:{user}")
    if fails_raw is KV_ERROR:
        return JSONResponse({"ok": False, "error": "인증 저장소 오류"}, status_code=503)
    try:
        fails = int(fails_raw or 0)
    except Exception:
        fails = 0
    if fails >= 5:
        return JSONResponse({"ok": False, "error": "5회 실패로 5분간 잠김"}, status_code=429)
    expected = users.get(user)
    if not expected or not _ct_eq(str(expected), password):
        # 원자 INCR — 동시 실패가 읽기→증가→쓰기 경합으로 카운트를
        # 덮어써 잠금(5회)을 우회하지 못하게 한다.
        kv_cmd("EVAL",
               "local n = redis.call('INCR', KEYS[1]) "
               "redis.call('EXPIRE', KEYS[1], 300) return n",
               "1", f"auth:fail:{user}")
        return JSONResponse({"ok": False, "error": "아이디 또는 비밀번호가 일치하지 않습니다"}, status_code=401)
    # 성공 경로 원자화: 잠금 확인·기기 바인딩·takeover rev 증가·실패
    # 카운트 초기화를 Lua 한 번으로 — 동시 로그인이 바인딩을 덮어쓰거나
    # 잠금을 우회하지 못하게 한다. 반환 {-1:잠김, -2:takeover 필요, 0:성공}
    # 토큰을 미리 발급해 Lua 안에서 바인딩과 함께 저장한다 — 바인딩만
    # 바뀌고 토큰 저장이 실패해 기존 기기만 로그아웃되는 경계 케이스 제거.
    _new_token = secrets_lib.token_urlsafe(32)
    _lua_login = (
        "local fails = tonumber(redis.call('GET', KEYS[1]) or '0') "
        "if fails >= 5 then return {-1, 0} end "
        "local rev = tonumber(redis.call('GET', KEYS[2]) or '0') "
        "local dev = redis.call('GET', KEYS[3]) "
        "if dev then local ok, dec = pcall(cjson.decode, dev) "
        "if ok and type(dec) == 'table' and dec.device_id and dec.device_id ~= ARGV[1] then "
        "if ARGV[2] == '0' then return {-2, rev} end "
        "rev = rev + 1 redis.call('SET', KEYS[2], rev) end end "
        "redis.call('SET', KEYS[3], '{\"device_id\":' .. ARGV[3] .. "
        "',\"rev\":' .. rev .. '}', 'EX', 2592000) "
        "redis.call('SET', KEYS[4], '{\"user\":' .. ARGV[4] .. "
        "',\"device_id\":' .. ARGV[3] .. ',\"rev\":' .. rev .. '}', 'EX', 604800) "
        "redis.call('SET', KEYS[1], '0', 'EX', 300) "
        "return {0, rev}")
    _lr = kv_cmd("EVAL", _lua_login, "4",
                 f"auth:fail:{user}", f"auth:rev:{user}", f"auth:dev:{user}",
                 _tok_key(_new_token),
                 device_id, "1" if force else "0", json.dumps(device_id),
                 json.dumps(user))
    if _lr is KV_ERROR or not isinstance(_lr, (list, tuple)) or len(_lr) < 2:
        return JSONResponse({"ok": False, "error": "인증 저장소 오류"}, status_code=503)
    if int(_lr[0]) == -1:
        return JSONResponse({"ok": False, "error": "5회 실패로 5분간 잠김"}, status_code=429)
    if int(_lr[0]) == -2:
        return JSONResponse({"ok": False, "error": "TAKEOVER_REQUIRED",
                             "message": "다른 기기에서 이미 사용 중입니다. 이 기기로 전환하시겠습니까?"}, status_code=403)
    token = _new_token  # Lua 안에서 바인딩과 원자적으로 저장 완료
    _record_auth_last_bg(user)
    return {"ok": True, "token": token, "user": user}


def _record_auth_last_bg(user):
    """마지막 로그인 시각 기록. 읽는 곳이 없는 정보성 기록이라 응답
    경로에서 동기 KV 왕복(최대 4초 타임아웃)을 기다리지 않는다.
    백그라운드 제출이 실패하거나 서버리스 동결로 유실돼도 로그인
    자체에는 영향이 없다."""
    def _write():
        try:
            kv_set(f"auth:last:{user}",
                   datetime.now(ET).strftime("%Y-%m-%d %H:%M"))
        except Exception:
            logger.debug("auth:last write failed: %s", user, exc_info=True)
    try:
        _ext_submit(_write)
    except Exception:
        logger.debug("auth:last submit failed: %s", user, exc_info=True)


def _require_auth(request: Request):
    """Bearer 토큰 검증 → 사용자명 반환 (실패 시 None). KV 오류 시 fail-closed.
    동기 KV 호출(GET+MGET 2회)이므로 async 라우트에서 직접 부르면 이벤트
    루프를 막는다. 현재 호출처는 동기 라우트 get_market_data뿐이라
    FastAPI 스레드풀에서 실행돼 문제없다 — async 라우트에서 쓸 때는
    run_in_threadpool로 감쌀 것."""
    if AUTH_DISABLED:
        return "guest"
    try:
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return None
        token = auth[7:].strip()
        if not token or len(token) > 128:
            return None
        # 토큰 조회 1회 + rev·기기 바인딩 MGET 1회 = 왕복 2회.
        # 예전 Lua 1회 방식은 KEYS에 선언 안 된 auth:rev:/auth:dev: 키를
        # 스크립트 안에서 동적으로 만들어 조회했다 — 미선언 키 접근이라
        # 걷어냈다. 주의: 이 MGET도 해시 태그({user})가 없어 순수 Redis
        # Cluster에서는 동일하게 CROSSSLOT이 난다. 실제 환경은 Upstash
        # REST(단일 리전 프록시)라 정상 동작하고, 클러스터 호환이 목적이
        # 아니다. 클러스터로 옮기려면 auth:rev:{user} 형태로 키 이름을
        # 바꾸는 마이그레이션이 필요하고, 그때 기존 토큰은 전부 무효가
        # 되므로(전원 재로그인) 지금은 하지 않는다. user를 알아야
        # rev/dev 키를 만들 수 있어 왕복 1회로는 줄일 수 없다.
        raw = kv_get(_tok_key(token))
        if raw is KV_ERROR or not raw:
            return None
        info = json.loads(raw)
        if not isinstance(info, dict):
            return None
        user = info.get("user")
        if not user:
            return None
        pair = kv_cmd("MGET", f"auth:rev:{user}", f"auth:dev:{user}")
        if pair is KV_ERROR or not isinstance(pair, (list, tuple)) or len(pair) < 2:
            return None
        rev_raw, dev_raw = pair[0], pair[1]
        try:
            rev = int(rev_raw or 0)
        except Exception:
            return None
        if info.get("rev", 0) != rev:
            return None
        if not dev_raw:
            return None
        bound = json.loads(dev_raw)
        if not isinstance(bound, dict) or bound.get("device_id") != info.get("device_id"):
            return None
        return user
    except Exception:
        logger.exception("auth check failed")
        return None


@app.post("/api/admin/unbind")
async def api_admin_unbind(request: Request):
    """관리자: 특정 사용자의 기기 바인딩 해제 + 토큰 전부 무효화"""
    if not _admin_ok(request):
        return JSONResponse({"ok": False}, status_code=401)
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}
    user = str(body.get("user", "")).strip()
    if not re_lib.fullmatch(r"[A-Za-z0-9_.-]{1,64}", user or ""):
        return JSONResponse({"ok": False, "error": "user 필요"}, status_code=400)
    # 동기 KV 호출이 이벤트 루프를 막지 않게 스레드풀에서 실행
    return await run_in_threadpool(_api_admin_unbind_sync, user)


def _api_admin_unbind_sync(user):
    # rev 원자 INCR — 읽기→증가 경합으로 무효화된 옛 rev가 되살아나지 않게
    _new_rev = kv_cmd("INCR", f"auth:rev:{user}")
    if _new_rev is KV_ERROR:
        return JSONResponse({"ok": False, "error": "인증 저장소 오류"}, status_code=503)
    kv_cmd("DEL", f"auth:dev:{user}")
    return {"ok": True, "user": user}


@app.post("/api/logout")
async def api_logout(request: Request):
    """사용자 로그아웃: 현재 토큰 무효화. 기기 바인딩은 토큰의 rev·기기가
    현재 바인딩과 일치할 때만 해제한다 (감사 사소 8 — 옛 토큰으로 현재
    바인딩을 풀 수 없음)."""
    auth = request.headers.get("Authorization", "")
    token = auth[7:].strip() if auth.startswith("Bearer ") else ""
    # 동기 KV 호출(최대 5회)이 이벤트 루프를 막지 않게 스레드풀에서 실행
    return await run_in_threadpool(_api_logout_sync, token)


def _api_logout_sync(token):
    if token:
        raw = kv_get(_tok_key(token))
        info = None
        if raw is not KV_ERROR and raw:
            try:
                info = json.loads(raw)
            except Exception:
                info = None
        kv_cmd("DEL", _tok_key(token))
        if info and info.get("user"):
            user = info["user"]
            rev_raw = kv_get(f"auth:rev:{user}")
            dev_raw = kv_get(f"auth:dev:{user}")
            try:
                rev = int(rev_raw or 0) if rev_raw is not KV_ERROR else None
                bound = json.loads(dev_raw) if dev_raw is not KV_ERROR and dev_raw else {}
            except Exception:
                rev, bound = None, {}
            if rev is not None and info.get("rev", 0) == rev \
                    and bound.get("device_id") == info.get("device_id"):
                kv_cmd("DEL", f"auth:dev:{user}")
    return {"ok": True}



_PRES_BLOB_KEY = "presence:all"  # 구 블롭 (해시 전환 후 읽기 폴백용)
_PRES_HASH_KEY = "presence:hash"
_PRES_LOCAL = {"blob": {}, "fetched_at": 0.0, "wrote": {}}


def _admin_user(users):
    """관리자(접속자 표시를 볼 수 있는 사용자): ADMIN_USER 환경변수가
    우선하고, 없으면 DASHBOARD_USERS의 첫 번째 사용자가 소유자."""
    env_admin = (os.environ.get("ADMIN_USER") or "").strip()
    if env_admin and env_admin in users:
        return env_admin
    return next(iter(users), None)


def _presence_blob(force=False):
    """presence 조회 (인스턴스 메모리 20초 캐시 — KV 명령 절약).
    사용자별 해시 필드(HSET/HGETALL)라 동시 접속이 서로의 시각을
    덮어쓰지 않는다 (예전 단일 JSON 블롭 read-modify-write 경합).
    해시가 비어 있으면 구 블롭을 읽어 전환 직후 표시가 끊기지 않게 한다."""
    now = time.time()
    with _GUARD_LOCK:
        if not force and now - _PRES_LOCAL["fetched_at"] <= 20:
            return dict(_PRES_LOCAL["blob"])
    blob = {}
    raw = kv_cmd("HGETALL", _PRES_HASH_KEY)
    if raw is KV_ERROR:
        with _GUARD_LOCK:
            _PRES_LOCAL["fetched_at"] = now
            _PRES_LOCAL["kv_ok"] = False
            return dict(_PRES_LOCAL["blob"])
    if isinstance(raw, dict):
        blob = {k: v for k, v in raw.items()}
    elif isinstance(raw, (list, tuple)):
        blob = {raw[i]: raw[i + 1] for i in range(0, len(raw) - 1, 2)}
    if not blob:
        legacy = kv_get(_PRES_BLOB_KEY)
        if legacy is not KV_ERROR and legacy:
            try:
                parsed = json.loads(legacy)
                if isinstance(parsed, dict):
                    blob = parsed
            except Exception:
                blob = {}
    with _GUARD_LOCK:
        _PRES_LOCAL["kv_ok"] = True
        _PRES_LOCAL["blob"] = blob
        _PRES_LOCAL["fetched_at"] = now
    return dict(blob)


def _presence_touch(user):
    """접속 하트비트: 자기 해시 필드만 HSET — 다른 사용자 기록과 경합 없음.
    사용자당 60초에 1회만 KV에 쓴다."""
    try:
        if not user or user == "guest":
            return
        now = time.time()
        with _GUARD_LOCK:
            if now - _PRES_LOCAL["wrote"].get(user, 0) < 60:
                return
            _PRES_LOCAL["wrote"][user] = now
        if kv_cmd("HSET", _PRES_HASH_KEY, user, str(int(now))) is KV_ERROR:
            with _GUARD_LOCK:
                _PRES_LOCAL["wrote"].pop(user, None)  # 다음 폴링 재시도
            return
        with _GUARD_LOCK:
            _PRES_LOCAL["blob"][user] = int(now)
    except Exception:
        logger.debug("presence touch failed", exc_info=True)


def _presence_payload(user):
    """관리자 전용 접속자 목록 (이름·온라인 여부·마지막 접속 경과).
    관리자가 아니면 None → 프론트 칩이 숨겨진다."""
    try:
        users, _e = _dashboard_users()
        if not users or _admin_user(users) != user:
            return None
        now = time.time()
        blob = _presence_blob()
        lst = []
        for name in users:
            ts = blob.get(name)
            ago = int(now - float(ts)) if ts else None
            lst.append({"name": name, "ago_sec": ago,
                        "online": (ago is not None and ago <= 120)})
        return {"admin": True, "users": lst}
    except Exception:
        return None


@app.get("/api/market-data")
def get_market_data(request: Request, rsi_tf: str = "1H", cvd_tf: str = "10m", part: str = "full"):
    # 대시보드 인증: 토큰 없으면 데이터 차단 (잠금화면 장식 문제 해결)
    auth_user = _require_auth(request)
    if not auth_user:
        return JSONResponse({"status": "unauthorized", "error": "로그인이 필요합니다"}, status_code=401)
    _presence_touch(auth_user)  # 접속 하트비트 (관리자 접속자 표시용)
    t0 = time.time()
    # 응답 데드라인 (초과 시 느린 섹션은 폴백으로 대체). Vercel Pro라
    # Hobby 10초 제한은 아니지만, 폴링 응답이 늘어지지 않게 자체 예산을
    # 유지하고 알람 동기 발송도 이 예산 안에서 끝낸다.
    RESP_BUDGET = 8.5

    def _dispatch_alert(fn, *args):
        """알람 동기 발송. 예전에는 BackgroundTasks(응답 후 실행)였는데,
        서버리스 인스턴스가 응답 직후 동결되면 kv_claim 선점만 걸린 채
        발송이 끊겨 그 알람이 TTL(전환 36시간) 동안 영구 누락될 수 있다
        (크론도 선점된 것으로 보고 건너뜀). 알람 이벤트는 하루 몇 번뿐이라
        그 폴링 응답이 발송 시간만큼 늦어지는 트레이드오프를 감수한다.
        예산이 이미 소진됐으면 선점 없이 건너뛴다 — 1분 크론(check-shock,
        동기 발송)이 같은 이벤트를 잡고, 크론이 죽어 있어도 다음 폴링이
        다시 시도한다. 남은 예산을 deadline으로 넘겨 KV 선점·텔레그램
        발송·실패 시 선점 해제까지 예산 안에서 끝나게 한다 (예전에는
        _tg_send 내부 데드라인이 최소 8초라 예산을 넘길 수 있었다).
        SWR 캐시 갱신·auth:last 같은 정보성 백그라운드 작업은 유실돼도
        다음 폴링이 메우므로 그대로 둔다."""
        # 진입 검사는 수신 측(_tg_budget_ok)과 같은 deadline·같은
        # 최소 예산으로 한다. 예전에는 진입 기준(2.0초)이 수신 측
        # 최소 예산(2.2초)보다 느슨해 경과 6.0~6.5초 구간에서 진입
        # 직후 수신 측이 즉시 스킵하는 중복 체크만 발생했다.
        _deadline = t0 + RESP_BUDGET - 0.3
        if not _tg_budget_ok(_deadline):
            logger.warning("alert dispatch skipped (budget) - cron/next poll retries: %s",
                           getattr(fn, "__name__", fn))
            return
        try:
            fn(*args, deadline=_deadline)
        except Exception:
            logger.exception("alert dispatch failed: %s", getattr(fn, "__name__", fn))

    def _safe_result(fut, fallback=None, label="section"):
        # 예산 소진 뒤에도 Future마다 최소 0.5초씩 기다리면 남은 섹션
        # 9~11개 × 0.5초가 얹혀 응답 예산을 넘긴다. remain<=0이면
        # 이미 끝난 것만 회수하고 나머지는 즉시 fallback으로 넘긴다.
        remain = RESP_BUDGET - (time.time() - t0)
        if remain <= 0:
            if fut.done() and not fut.cancelled():
                try:
                    return fut.result()
                except Exception:
                    logger.warning("market-data section failure: %s", label)
            else:
                logger.warning("market-data budget exhausted, section skipped: %s", label)
            return fallback
        try:
            return fut.result(timeout=remain)
        except Exception:
            logger.warning("market-data section timeout/failure: %s", label)
            return fallback

    now_et = datetime.now(ET)
    now_str = now_et.strftime("%m/%d %H:%M:%S ET")

    token, schwab_msg = get_schwab_token()
    quotes = get_all_quotes(token) or {}
    q_spx, q_spy = quotes.get("spx"), quotes.get("spy")
    spx_p = q_spx["price"] if q_spx else None
    ratio_q = _safe_ratio(spx_p, q_spy["price"]) if q_spy else None

    def slim(q):
        return {"price": q["price"], "change": q["change"], "change_pct": q.get("change_pct"), "source": q["source"]} if q else None

    # 경량 모드 (프론트 시세 폴링 전용): 무거운 캔들·GEX·CVD 조회를 건너뛰고
    # 헤더 시세·금리·IV Rank만 반환한다 — 시세 갱신이 무거운 분석에 막히지 않게 분리
    if part == "quotes":
        used_q = [q["source"] for q in quotes.values() if q]
        schwab_cnt_q = sum(1 for s in used_q if src_kind(s) == "schwab")
        _q_age_q = cache_age("quotes")
        _stale_q = f" · 시세 {_q_age_q:.0f}초 전" if (_q_age_q is not None and _q_age_q > 30) else ""
        return {
            "status": "success",
            "timestamp": now_str,
            "data_age_sec": round(_q_age_q) if _q_age_q is not None else None,
            "source_summary": f"Schwab {schwab_cnt_q} · Realtime Hybrid{_stale_q}",
            "schwab_status": schwab_msg,
            "dashboard_version": DASHBOARD_VERSION,
            "presence": _presence_payload(auth_user),
            "spx": q_spx,
            "es": quotes.get("es"),
            "vix1d": slim(quotes.get("vix1d")),
            "vix": slim(quotes.get("vix")),
            "iv_rank": _get_iv_rank(quotes.get("vix"), now_et),
            "breadth": _compute_breadth(q_spy, quotes.get("rsp")),
            "wti": quotes.get("wti"),
            "brent": quotes.get("brent"),
        }

    r_key, c_key = normalize_tf(rsi_tf), normalize_tf(cvd_tf)
    spy_tf_set = {"1h", "15m", "5m", "1m", c_key}
    # ES는 실제로 읽는 것만 제출한다: UI CVD(c_key) + 고정 10m.
    # 10m은 야간 레벨(_compute_levels)과 방향/전환/쇼크 CVD(cvd_fixed)의
    # 기준이라 UI TF와 무관하게 항상 있어야 한다 — 빠지면 TF를 10m 외로
    # 바꿀 때 야간 고/저가 사라지고 전환 CVD 신호가 None으로 빠진다.
    es_tf_set = {c_key, "10m"}

    ex = _MD_POOL  # 요청마다 풀을 만들지 않는다 (스레드 폭증 방지)
    _md_futures = []
    try:
        f_spy_all = {k: ex.submit(get_candles, token, "spy", k) for k in spy_tf_set}
        f_es_all = {k: ex.submit(get_es_candles, token, k) for k in es_tf_set}
        f_spx_r = ex.submit(get_candles, token, "spx", r_key)
        f_gex = ex.submit(get_gex, token, spx_p, now_et)
        f_cal = ex.submit(cached, "econ_events_data", 1800, fetch_global_econ_calendar)
        f_news = ex.submit(fetch_flash_market_news)
        _md_futures = (list(f_spy_all.values()) + list(f_es_all.values())
                       + [f_spx_r, f_gex, f_cal, f_news])

        # 데드라인 기반 수집: 느린 섹션은 폴백으로 대체하고 전체 응답을 보호
        # (미완료 작업은 백그라운드에서 계속되어 캐시를 채움 — 다음 폴링에서 반영)
        spy_all_c = {k: _safe_result(f, label=f"spy_candles:{k}") for k, f in f_spy_all.items()}
        es_all_c = {k: _safe_result(f, label=f"es_candles:{k}") for k, f in f_es_all.items()}
        spx_r = _safe_result(f_spx_r, label="spx_candles")
        spy_c = spy_all_c.get(c_key)
        es_c = es_all_c.get(c_key)
        gex = _safe_result(f_gex, label="gex") or {"available": False, "source": "timeout"}
        _ = _safe_result(f_cal, label="econ_calendar")
        _ = _safe_result(f_news, label="flash_news")
    finally:
        # 공유 풀은 종료하지 않는다. 데드라인을 넘긴 미실행 작업만 취소해
        # 오래된 요청의 작업이 풀에 쌓이지 않게 한다 (실행 중 작업은 캐시를 채움).
        for _fut in _md_futures:
            _fut.cancel()

    spy_5m = spy_all_c.get("5m")
    ratio = ratio_q or (_safe_ratio(spx_p, spy_5m["candles"][-1].get("c"))
                        if (spy_5m and spy_5m.get("candles")) else None)
    # 장외 비율 왜곡 방지: 장외에는 SPX 종가가 고정된 채 SPY 시세만 ES를 따라 움직여
    # ratio_q가 튀고(예: 10.03→10.13), SPY 환산 레벨(VP·VWAP·전환 방어선)이 통째로 밀린다.
    # → 장외에서는 최근 정규장 세션의 종가 캔들끼리의 비율로 고정한다 (표시되는 세션과 동일 기준).
    _is_rth_now = _is_rth(now_et)
    if not _is_rth_now and spy_5m and spy_5m.get("candles") and spx_r and spx_r.get("candles"):
        _spy_sess, _, _sd_spy = get_rth_session(spy_5m["candles"], now_et)
        _spx_sess, _, _sd_spx = get_rth_session(spx_r["candles"], now_et)
        if _spy_sess and _spx_sess and _sd_spy == _sd_spx and _spy_sess[-1]["c"]:
            ratio = _safe_ratio(_spx_sess[-1]["c"], _spy_sess[-1]["c"]) or ratio

    spy_5m_bars = spy_5m.get("candles") if spy_5m else []
    econ_events = get_today_econ_events(now_et, spy_5m_bars, ratio, deadline=t0 + RESP_BUDGET)

    # VP/VWAP 환산비: 표시 세션이 종료된 상태(장전·장후·주말)에서는 실시간 비율을 쓰지 않는다.
    # $SPX 호가는 직전 종가에 멈춰 있는데 SPY만 시간외로 움직여 비율이 틀어지기 때문
    # (2026-10-22 06:26 사례: SPY 장전 -0.94% → VP 전체가 당일 고점보다 +75pt 위에 표시됨).
    # 종료된 세션은 SPX 세션 종가(동결된 spx_p) ÷ 세션 마지막 SPY 캔들 종가로 환산한다.
    ratio_vp = ratio
    _sess_bars, _sess_prior, _ = get_rth_session(spy_5m_bars, now_et)
    _rth_now = _is_rth_now  # 위에서 계산한 값 재사용 (중복 변수 제거)
    if _sess_bars and spx_p and not (_rth_now and not _sess_prior):
        if _sess_bars[-1].get("c"):
            ratio_vp = _safe_ratio(spx_p, _sess_bars[-1]["c"]) or ratio_vp
    vwap_calc = compute_vwap(spy_5m_bars, ratio_vp, now_et) if spy_5m else None
    vp = compute_volume_profile(spy_5m_bars, ratio_vp, spy_5m["source"], now_et) if (spy_5m and ratio_vp) else None
    # CVD는 ES 선물 기준 (SPX 선행 수급, 단위: 계약). 세션 자동 선택 (정규장/야간LIVE/휴장).
    # ES 실패 시 SPY로 폴백 (카드가 비지 않도록). 사유를 기록해 UI에 표시.
    def _cvd_es(_sess):
        if not es_c or not es_c.get("candles"):
            return None
        _lt = es_c["candles"][-1].get("t", 0)
        return cached(f"cvd:es:{c_key}:{_sess}:{_lt}", 20, lambda: compute_cvd(es_c["candles"], c_key, es_c["source"], "ES", now_et, vol_unit="contracts", session=_sess))
    cvd = _cvd_es("auto")
    cvd_overnight = _cvd_es("overnight")
    if cvd is None and spy_c:
        es_reason = "ES 캔들 수신 실패" if not es_c else "ES 거래량 없음"
        cvd = compute_cvd(spy_c["candles"], c_key, spy_c["source"], "SPY", now_et)
        if cvd:
            cvd["fallback_note"] = f"SPY 대체 표시 ({es_reason} — ES 복구 시 자동 전환)"

    # 거래량 게이지 (2026-11-19) — CVD 카드 세션에 맞춤 (야간/본장). 알림 문구 형태.
    if cvd:
        _vg = _session_vol_gauge(es_c.get("candles") if es_c else None,
                                 cvd.get("session_mode"), now_et)
        if _vg:
            cvd["vol_gauge"] = _vg

    rsi = None
    if spx_r and spx_r.get("candles"):
        rs = rsi_series([c["c"] for c in spx_r["candles"]])
        if rs:
            cur = rs[-1]
            # SPX 지수는 정규장 외에 멈춰 있어 RSI가 직전 종가 기준이다 (표시 전용)
            _rsi_basis = None
            if not _is_rth_now:
                _mins = now_et.hour * 60 + now_et.minute
                _rsi_basis = ("당일 종가 기준"
                              if (now_et.weekday() < 5 and not _is_market_holiday(now_et)
                                  and _mins >= _market_close_min(now_et))
                              else "전일 종가 기준")
            rsi = {
                "val": cur,
                "status": "과매수" if cur >= 70 else ("과매도" if cur <= 30 else ("상승" if cur >= 55 else ("하락" if cur <= 45 else "중립"))),
                "source": f"{spx_r['source']} · Wilder RSI(14)",
                "basis_note": _rsi_basis,
            }

    # RSI 차트 (2026-11-27, James 요청 — 전화기 TradingView RSI 패널 수준):
    # SPY 5분봉 RSI-14 시리즈. 봇 진입 게이트(rsi_turn)와 같은 기준.
    # 백엔드가 이미 가진 5분봉으로 계산만 해서 보내므로 추가 비용 없음
    # (새 API 호출·새 데이터 없음, 응답에 숫자 ~100개만 추가).
    rsi_chart = None
    try:
        _spy5 = spy_all_c.get("5m") if isinstance(spy_all_c, dict) else None
        if _spy5 and _spy5.get("candles"):
            _c5 = _spy5["candles"]
            _rs5 = rsi_series([c["c"] for c in _c5])
            if _rs5:
                # RSI 값은 closes[14]부터 나오므로, 값과 시간은 뒤에서 맞춘다.
                # RSI[i] ↔ candle _c5[14+i]. 뒤 100개만 차트에 쓴다.
                _n = 100
                _vals = _rs5[-_n:]
                # 이동평균선 (14봉 SMA): 전체 RSI 시리즈로 계산해야 차트 처음부터
                # 그릴 수 있다. 표시 구간(뒤 100개)만으로 계산하면 앞 14봉이 비어
                # 이동평균선이 늦게 시작한다 (2026-11-28 James 지적).
                _ma_full = []
                for _i in range(len(_rs5)):
                    if _i >= 13:
                        _ma_full.append(round(sum(_rs5[_i - 13:_i + 1]) / 14, 1))
                    else:
                        _ma_full.append(None)
                _ma = _ma_full[-len(_vals):]
                _tc = _c5[-len(_vals):]
                _times = []
                for _c in _tc:
                    try:
                        _times.append(datetime.fromtimestamp(int(_c["t"]), ET).strftime("%H:%M"))
                    except Exception:
                        _times.append("")
                # RSI 다이버전스 (Bull/Bear 라벨, 2026-11-29 James 요청).
                # rsi_divergences의 idx는 전체 RSI 시리즈 기준이라 차트
                # 표시 구간(뒤 100개) 기준으로 변환. 구간 밖은 제외.
                _divs = []
                try:
                    _off = len(_rs5) - len(_vals)
                    for _d in rsi_divergences(_c5):
                        _ci = _d["idx"] - _off
                        if 0 <= _ci < len(_vals):
                            _divs.append({"type": _d["type"], "idx": _ci,
                                          "rsi": _d["rsi"]})
                except Exception:
                    _divs = []
                rsi_chart = {
                    "tf": "5m", "period": 14,
                    "series": [round(float(v), 1) for v in _vals],
                    "ma": _ma,
                    "times": _times,
                    "divergences": _divs,
                    "prices": [round(float(c["c"]), 2) for c in _tc],  # SPY 종가 (RSI 차트에 가격선 표시, 2026-12-01 James 요청 — CVD 차트 흰색 가격선처럼)
                    "source": "SPY 5m · Wilder RSI(14)",
                }
    except Exception:
        rsi_chart = None

    tf_results, tf_sources = {}, {}
    for k in ("1h", "15m", "5m", "1m"):
        d = spy_all_c.get(k)
        tf_results[k] = analyze_tf(d["candles"]) if (d and d.get("candles")) else None
        tf_sources[k] = d["source"] if d else None

    c1h = spy_all_c["1h"]["candles"] if (spy_all_c.get("1h") and spy_all_c["1h"].get("candles")) else []

    # 방향/노이즈/감지기용 CVD는 UI 선택 TF와 무관하게 ES 10m 고정 (감사 N7)
    cvd_fixed = None
    es_10m = es_all_c.get("10m")
    try:
        if es_10m and es_10m.get("candles"):
            _lt10 = es_10m["candles"][-1].get("t", 0)
            cvd_fixed = cached(f"cvd:es:10m:auto:{_lt10}", 20,
                               lambda: compute_cvd(es_10m["candles"], "10m", es_10m["source"],
                                                   "ES", now_et, vol_unit="contracts", session="auto"))
    except Exception:
        logger.exception("fixed cvd failed")
    if cvd_fixed is None:
        cvd_fixed = cvd
    cvd_det = cvd_fixed

    em_today = _em_today(gex, now_et)  # 당일 만기 EM만 당일 판정에 사용 (감사 N11)

    # 1분봉 MA 단계 — 예외 격리 (감사 A7)
    ma_stage, ma_events = None, []
    try:
        spy_1m_d = spy_all_c.get("1m")
        ma_stage, ma_events = check_ma_cross(
            spy_1m_d.get("candles") if spy_1m_d else None, now_et)
        if ma_stage and ratio:
            ma_stage["sma_spx"] = {n: v * ratio for n, v in ma_stage["sma"].items()}
    except Exception:
        logger.exception("ma stage failed")
    direction = build_direction(tf_results, tf_sources, spx_p, vwap_calc, c1h, cvd_fixed,
                                ma_stage=ma_stage, now_et=now_et)
    if ma_events and _rth_now:
        _dispatch_alert(send_telegram_ma_alert, ma_events, ma_stage, spx_p, now_et, ratio)

    try:
        reversal = detect_trend_reversal(spy_5m_bars, ratio, vwap_calc, cvd_det, spx_p,
                                         now_et, econ_events, em_pt=em_today)
    except Exception:
        logger.exception("reversal detect failed")
        reversal = {"available": False, "state": "pre", "flips": [], "note": "감지 오류"}
    for _flip in reversal.get("new_flips") or []:
        _dispatch_alert(send_telegram_reversal_alert, _flip, spx_p)
    if reversal.get("new_warn"):
        # 전환 경보 텔레그램 — 확정보다 한 봉 먼저 (발송 가드는 함수 내부)
        _dispatch_alert(send_telegram_warn_alert, reversal["new_warn"], spx_p)
    if reversal.get("new_early"):
        # 방향 조기 경보 텔레그램 — 5분봉 기준 미확정 heads-up (발송 가드는 함수 내부)
        _dispatch_alert(send_telegram_rev_early_alert, reversal["new_early"], spx_p)
    if reversal.get("new_invalidation"):
        # 전환 무효 텔레그램 — 확정가가 이탈된 순간 (발송 가드는 함수 내부)
        _dispatch_alert(send_telegram_invalidation_alert, reversal["new_invalidation"], spx_p)

    # 적응형 노이즈 구간 종료 시각 (2026-11-24, v2 2026-12-14) — 방향이 잡힌 시각을
    # KV에 기록하고 최근 5일 중앙값으로 종료 시각을 정한다. 방향 카드에 표시 (표시 전용).
    try:
        direction["noise_zone"] = _noise_track_settle(
            reversal, cvd_fixed, now_et, em_pt=em_today,
            dir_score=direction.get("score"),
        )
    except Exception:
        logger.exception("noise track failed")
        direction["noise_zone"] = None

    vix_target = quotes.get("vix1d") or quotes.get("vix")
    try:
        shock_alert = detect_market_shock(spx_p, spy_5m_bars, ratio, gex, cvd_fixed,
                                          vix_target, now_et)
    except Exception:
        logger.exception("shock detect failed")
        shock_alert = {"active": False}
    if shock_alert and shock_alert.get("active"):
        _dispatch_alert(send_telegram_shock_alert, shock_alert, spx_p)

    # 매크로 긴급 속보 텔레그램 (v47) — 주 경로는 check-shock 크론이고
    # 폴링은 보조다. 크론이 밤 시간대에 안 돌아도 화면을 보는 동안은
    # 발송되며, 중복은 사건 단위 KV 선점이 막는다. 이미 확보한
    # flash_news를 그대로 넘긴다 — 안 넘기면 직전 수집이 타임아웃됐거나
    # 캐시가 막 만료된 경우 응답 직전에 RSS 동기 재조회(최대 4.5초)가
    # 돌아 응답 예산을 넘길 수 있다. 빈 목록이어도 재조회하지 않고
    # 크론/다음 폴링이 잡는다.
    _flash_items = (econ_events or {}).get("flash_news") or []
    _dispatch_alert(
        lambda deadline=None: _check_macro_flash_telegram(
            deadline=deadline, items=_flash_items))

    # IV Rank (6) — VIX 일별 종가를 KV에 적립해 1년 랭크 계산 (크레딧 매도 타이밍 잣대)
    iv_rank = _get_iv_rank(quotes.get("vix"), now_et)

    # 지지/저항 레벨 (2026-11-10) — 야간 ES 고/저 + 전일 고/저/종가 (표시/기록용)
    es_10m_c = (es_10m or {}).get("candles") if es_10m else None
    es_p = (quotes.get("es") or {}).get("price")
    # 전종은 Schwab closePrice(prev_close) 직접 사용. price-change 복원은
    # 장전 netChange가 전일 등락으로 남아 있으면 이틀 전 종가가 될 수
    # 있어 정규장 시작 후에만 폴백으로 쓴다 (실데이터 대조 불가 — 안전측).
    spx_prev_close = None
    if q_spx:
        spx_prev_close = q_spx.get("prev_close")
        if spx_prev_close is None and _rth_now and q_spx.get("change") is not None:
            spx_prev_close = q_spx["price"] - q_spx["change"]
    levels = _compute_levels(spx_p, es_p, c1h, es_10m_c, ratio_vp, now_et, spx_prev_close)

    used = [q["source"] for q in quotes.values() if q]
    schwab_cnt = sum(1 for s in used if src_kind(s) == "schwab")
    _q_age = cache_age("quotes")
    _stale_note = f" · 시세 {_q_age:.0f}초 전" if (_q_age is not None and _q_age > 30) else ""

    return {
        "status": "success",
        "timestamp": now_str,
        "data_age_sec": round(_q_age) if _q_age is not None else None,
        "source_summary": f"Schwab {schwab_cnt} · Realtime Hybrid{_stale_note}",
        "schwab_status": schwab_msg,
        "dashboard_version": DASHBOARD_VERSION,
        "shock_alert": shock_alert,
        "spx": q_spx,
        "es": quotes.get("es"),
        "vix1d": slim(quotes.get("vix1d")),
        "vix": slim(quotes.get("vix")),
        "iv_rank": iv_rank,
        "breadth": _compute_breadth(q_spy, quotes.get("rsp")),
        "levels": levels,
        "econ_events": econ_events,
        "overnight": _build_overnight(now_et, (quotes.get("es") or {}).get("price"),
                                      deadline=t0 + RESP_BUDGET - 0.3,
                                      es_prev=(quotes.get("es") or {}).get("prev_close")),
        "wti": quotes.get("wti"),
        "brent": quotes.get("brent"),
        "volume_profile": vp,
        "gex": gex,
        "rsi": rsi,
        "rsi_chart": rsi_chart,
        "cvd": cvd,
        "cvd_overnight": cvd_overnight,
        "direction": direction,
        "reversal": reversal,
        "presence": _presence_payload(auth_user),
    }


@app.post("/api/admin/oauth-state")
async def api_admin_oauth_state(request: Request):
    """Schwab 재인증용 state 발급 (관리자 전용, 10분 유효).
    인가 URL에 &state=<발급값>을 붙이면 콜백에서 대조한다 (감사 S2)."""
    if not _admin_ok(request):
        return JSONResponse({"ok": False}, status_code=401)
    # 동기 KV 호출이 이벤트 루프를 막지 않게 스레드풀에서 실행
    return await run_in_threadpool(_api_admin_oauth_state_sync)


def _api_admin_oauth_state_sync():
    state = secrets_lib.token_urlsafe(24)
    if not kv_set("schwab:oauth_state", state, ex_seconds=600):
        return JSONResponse({"ok": False, "error": "KV 저장 실패"}, status_code=503)
    return {"ok": True, "state": state, "expires_in": 600}


@app.get("/api/callback", response_class=HTMLResponse)
def schwab_callback(request: Request, code: Optional[str] = None, state: Optional[str] = None):
    """Schwab OAuth 콜백. state 검증 (감사 S2):
    - SCHWAB_OAUTH_STATE 환경변수가 있으면 반드시 일치해야 한다.
    - 관리자 발급 state가 KV에 있으면 반드시 일치해야 한다(1회용).
    - 둘 다 없으면 기존 수동 인증 흐름을 깨지 않기 위해 허용하되 로그를 남긴다.
    토큰 저장이 실제로 성공했을 때만 성공을 표시하고 인메모리 토큰도 동기화한다."""
    if not code:
        return HTMLResponse("<h1>인증 실패</h1>", status_code=400)
    env_state = (os.environ.get("SCHWAB_OAUTH_STATE") or "").strip()
    pending_state = kv_get("schwab:oauth_state") if KV_AVAILABLE else None
    if pending_state is KV_ERROR:
        if not env_state:
            # 발급된 1회용 state가 있었는지 알 수 없는 상태다. None으로
            # 내려 검증을 건너뛰면 fail-open이 된다. KV가 죽어 있으면
            # 어차피 아래 토큰 저장도 실패(503)하므로, 여기서 거부하고
            # 재인증을 안내하는 쪽이 안전하고 수동 흐름도 깨지지 않는다.
            logger.warning("schwab callback: oauth_state KV error - fail-closed")
            return HTMLResponse(
                "<h1>인증 실패 (일시 오류)</h1><p>state 확인에 실패했습니다. "
                "잠시 후 다시 인증하세요.</p>", status_code=503)
        pending_state = None  # env state로 검증하므로 KV 조회 실패 무관
    if env_state:
        if not state or not _ct_eq(state, env_state):
            logger.warning("schwab callback state mismatch (env)")
            return HTMLResponse("<h1>인증 실패 (state 불일치)</h1>", status_code=403)
    elif pending_state:
        if not state or not _ct_eq(state, str(pending_state)):
            logger.warning("schwab callback state mismatch (pending)")
            return HTMLResponse("<h1>인증 실패 (state 불일치)</h1>", status_code=403)
        kv_cmd("DEL", "schwab:oauth_state")
    else:
        logger.warning("schwab callback without state verification - "
                       "set SCHWAB_OAUTH_STATE or issue state via /api/admin/oauth-state")
    app_key = os.environ.get("SCHWAB_APP_KEY")
    app_secret = os.environ.get("SCHWAB_SECRET")
    if not app_key or not app_secret:
        logger.error("schwab callback: SCHWAB_APP_KEY/SECRET missing")
        return HTMLResponse("<h1>서버 설정 오류</h1><p>SCHWAB_APP_KEY/SECRET 환경변수가 없습니다.</p>",
                            status_code=503)
    redirect_uri = os.environ.get("SCHWAB_REDIRECT_URI") or str(request.url).split("?")[0]
    try:
        res = _http().post(
            "https://api.schwabapi.com/v1/oauth/token",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri},
            auth=(app_key, app_secret),
            timeout=8,
        )
    except Exception as e:
        logger.exception("schwab callback token exchange error")
        return HTMLResponse(f"<h1>토큰 교환 오류</h1><p>{html_lib.escape(type(e).__name__)}</p>", status_code=502)
    if res.status_code != 200:
        return HTMLResponse("<h1>토큰 교환 실패</h1>", status_code=400)
    try:
        body = res.json()
    except Exception:
        logger.exception("schwab callback: non-JSON 200 response")
        return HTMLResponse("<h1>토큰 교환 오류</h1><p>Schwab 응답을 해석할 수 없습니다.</p>",
                            status_code=502)
    if not isinstance(body, dict):
        return HTMLResponse("<h1>토큰 교환 오류</h1><p>Schwab 응답 형식이 올바르지 않습니다.</p>",
                            status_code=502)
    refresh_token = body.get("refresh_token")
    access_token = body.get("access_token")
    ttl = int(num(body.get("expires_in")) or 1800)
    if not refresh_token or not access_token:
        return HTMLResponse("<h1>토큰 응답 불완전</h1>", status_code=502)
    now = time.time()
    saved = False
    if KV_AVAILABLE:
        ok1 = kv_set(KV_KEY_REFRESH, refresh_token, ex_seconds=REFRESH_TOKEN_TTL)
        ok2 = kv_set(KV_KEY_ACCESS, access_token, ex_seconds=ttl)
        ok3 = kv_set(KV_KEY_ACCESS_EXP, str(now + ttl), ex_seconds=ttl)
        env_hash = _env_refresh_hash()
        if env_hash:
            kv_set("schwab:refresh_env_hash", env_hash, ex_seconds=REFRESH_TOKEN_TTL)
        saved = bool(ok1 and ok2 and ok3)
    with _TOKEN_LOCK:
        _old_token = _TOKEN.get("value")
        _TOKEN["value"] = access_token
        _TOKEN["exp"] = now + max(60, ttl - 120)
        _TOKEN["refreshed_at"] = now
        if _old_token and _old_token != access_token:
            _token_mark_dead(_old_token)  # 교체 전 토큰을 dead로 (순서 주의)
    if not saved:
        logger.error("schwab callback token save failed (KV unavailable or write error)")
        return HTMLResponse(
            "<h1>⚠️ 토큰 저장 실패</h1><p>인증은 됐지만 KV에 저장되지 않았습니다. "
            "KV 설정을 확인하고 다시 인증하세요.</p>", status_code=503)
    return HTMLResponse("<h1>✅ Schwab 인증 성공</h1><p>토큰이 저장되었습니다. 이 창을 닫아도 됩니다.</p>")
