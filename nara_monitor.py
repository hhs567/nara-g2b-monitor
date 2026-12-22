
import os
import re
import json
import time
import sys
import requests
import xml.etree.ElementTree as ET

from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import unquote

# ==========================================
# 1. 기본 설정
# ==========================================

KST = ZoneInfo("Asia/Seoul")

SERVICE_KEY = os.getenv("G2B_SERVICE_KEY", "").strip()
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

# 조회 범위(분): 24시간(1440분).
# GitHub App에 workflows 쓰기 권한이 없어 워크플로 파일의 env 줄
# (LOOKBACK_MINUTES: 180)을 아직 고치지 못했으므로, 남아 있는 예전
# 환경변수에 덜이지 않도록 새 이름 NARA_LOOKBACK_MINUTES 로 읽는다.
LOOKBACK_MINUTES = int(os.getenv("NARA_LOOKBACK_MINUTES", "1440"))

# 알림 허용 시간대(KST): 기본 08:00 이상 ~ 22:00 미만
# 환경변수 NARA_NOTIFY_START_HOUR / NARA_NOTIFY_END_HOUR 로 조정할 수 있다.
NOTIFY_START_HOUR = int(os.getenv("NARA_NOTIFY_START_HOUR", "8"))
NOTIFY_END_HOUR = int(os.getenv("NARA_NOTIFY_END_HOUR", "22"))

SEEN_FILE = Path("seen_ids.json")

TIMEOUT = 35
RETRIES = 3
PAGE_SIZE = 100
# 24시간 조회 시 하루 1,000건 이상 쌓일 수 있어 최대 3,000건(30페이지)까지 넘긴다.
MAX_PAGES = 30
MAX_SEEN = 20000

# ==========================================
# 2. 검색 키워드
# ==========================================

KEYWORDS = [
    "계획", "설계", "정비", "구상",
    "타당성", "지정", "재생", "조성",
    "시행", "개발", "검토", "후보지",
    "전략", "조사", "사업화"
]

# 도시계획 관련 2차 필터
FIELD_KEYWORDS = [
    "도시", "도시계획", "도시개발",
    "도시기본", "도시관리", "도시재생",
    "산업", "산업단지", "국가산단",
    "국가산업단지", "산단",
    "교통", "도로", "철도", "역세권",
    "주거", "주택", "공공주택",
    "택지", "지역개발", "균형발전",
    "공간", "공간계획", "국토",
    "토지", "입지", "지구단위",
    "생활권", "신도시", "정비사업",
    "재개발", "재건축", "공원",
    "녹지", "경관", "관광",
    "지역활성화", "농촌공간",
    "기본계획", "관리계획"
]

# 명백히 관련성이 낮은 공고를 제외
# (scheduled-actions/📢-나라장터-사전규격-알림/action.md 의 사용자 제외 기준과 동기화)
# normalize_key 가 공백을 제거하므로 띄어쓰기 변형("폐기물 처리" / "폐기물처리" 등)은
# 한 항목으로 함께 걸린다.
EXCLUDE_KEYWORDS = [
    # 기존 유지보수·임차 제외
    "전산장비 유지보수",
    "정보시스템 유지보수",
    "홈페이지 유지보수",
    "소방시설 점검",
    "승강기 유지보수",
    "복사기 임차",
    "프린터 임차",
    # 감리용역 (건설사업관리용역은 감리의 공식 명칭으로 함께 제외)
    "감리",
    "건설사업관리",
    # 건설폐기물 / 폐기물 처리 용역
    "건설폐기물",
    "폐기물처리",
    # 안전점검 수행기관 지정 공고
    "안전점검 수행기관",
    # 환경정비 용역
    "환경정비",
    # 출퇴근차량·임차용역
    "출퇴근차량",
    "임차용역",
    "차량 임차",
    # 지역역량강화용역
    "지역역량강화",
    # 통신기기 교체
    "통신기기 교체",
    # 유지관리 용역
    "유지관리",
    # 유동광고물 정비용역
    "유동광고물",
    # 장비제조산업
    "장비제조산업",
    # 공공시설물 디자인 개선
    "공공시설물 디자인 개선",
    # 교육 콘텐츠 개발
    "교육 콘텐츠 개발"
]

# 키워드 부분 문자열이 다른 단어·기관명 안에 우연히 겹쳐 생기는 오탐("가짜 일치")을 막기 위한 표현.
# 키워드 1차·2차 판정 전에 이 표현들을 자리표시자(MASK_CHAR)로 바꿔 지운다.
# 예) "경상북도인재개발원 구내식당 조리보조 위탁용역"의 "인재개발" 안에 있는
#     "재개발"(FIELD_KEYWORDS)·"개발"(KEYWORDS)이 도시정비·개발 공고로 잘못 걸림.
#     "교재개발"·"소재개발"의 "...재개발", "재생에너지"의 "재생", "조사료"의 "조사"도 같은 유형.
# 스스로가 도시계획·건설 분야 뜻을 가진 말(도시개발, 도시재생, 재개발사업, 정비사업 등)은 넣지 않는다.
# 제외(exclude) 판정은 원래 제목 그대로 하므로 여기에 넣지 않아도 된다.
KEYWORD_NOISE_WORDS = [
    # 기관명·"~재 + 개발" 복합어: 안에 "재개발"이 우연히 들어감
    "인재개발원",
    "인재개발",
    "교재개발",
    "소재개발",
    "자재개발",
    "골재개발",
    # "구상"이 다른 뜻(구상권·구상금·구상나무)으로 쓰인 경우
    "구상권",
    "구상금",
    "구상나무",
    # "재생"이 재활용·신재생에너지 뜻으로 쓰인 경우 (도시재생과 무관)
    "재생에너지",
    "재생골재",
    "재생아스콘",
    "재생토너",
    "재생용지",
    "재생플라스틱",
    "재생섬유",
    "재생타이어",
    "재생잉크",
    # "조사"가 사료 뜻(조사료)으로 쓰인 경우
    "조사료",
    # "도시"가 "도시가스"·"도시락" 안에 들어간 경우
    "도시가스",
    "도시락",
    # "도로"가 주소·안내판(도로명) 뜻으로 쓰인 경우
    "도로명주소",
    "도로명판",
    # "산업"이 "산업화"(다른 분야의 상품화·양산)로 쓰인 경우
    "산업화",
    # "조성"이 재료의 성분(조성물) 뜻으로 쓰인 경우
    "조성물",
]

# 마스킹 자리표시자: 어떤 키워드에도 걸리지 않고, 앞뒤 글자가 붙어 새 키워드를 만들지 않는다.
MASK_CHAR = "□"

# 제외 키워드에 걸리더라도 정상 도시계획 용역이 오탐으로 빠지지 않게 예외 처리할 표현.
# 예: "도시환경정비사업"(도시정비법상 정비사업)은 "환경정비" 제외 대상이 아니다.
EXCLUDE_EXCEPTIONS = [
    "도시환경정비"
]

# 사전규격에만 적용하는 제외 유형
# (사용자 요청: "사전규격중에 전략 및 환경영향평가 제외해죠", 뒤이어 "교통이랑 재해도 제외해죠")
# normalize_key 가 공백을 지우므로 "환경 영향 평가", "전략 및 환경영향평가",
# "전략·환경영향평가", "소규모 환경영향평가", "교통 영향 평가", "재해 영향 평가",
# "소규모 재해영향평가", "교통및재해영향평가", "교통·재해영향평가" 모두
# 각각 "환경영향평가"·"교통영향평가"·"재해영향평가" 로 걸린다.
# "교통계획"·"도시교통"·"재해예방" 같은 일반 표현은 걸리지 않는다.
# 발주계획·입찰공고에는 적용하지 않는다.
PRESPEC_EXCLUDE_KEYWORDS = [
    "전략환경영향평가",
    "환경영향평가",
    "교통영향평가",
    "재해영향평가",
]

# 단어가 떨어져 있어 단순 부분 문자열로는 걸리지 않는 제외 유형 (정규화된 제목 기준)
EXCLUDE_PATTERNS = [
    # "폐기물 운반 및 처리 용역", "임목폐기물 운반 및 처리" 등
    r"폐기물.{0,10}처리"
]

# ==========================================
# 3. 나라장터 API
# ==========================================

API_CONFIG = {
    "발주계획": {
        "url": (
            "https://apis.data.go.kr/1230000/ao/"
            "OrderPlanSttusService/"
            "getOrderPlanSttusListServc"
        ),
        "date_start": "inqryBgnDt",
        "date_end": "inqryEndDt"
    },
    "사전규격": {
        "url": (
            "https://apis.data.go.kr/1230000/ao/"
            "HrcspSsstndrdInfoService/"
            "getPublicPrcureThngInfoServc"
        ),
        "date_start": "inqryBgnDt",
        "date_end": "inqryEndDt"
    },
    "입찰공고": {
        "url": (
            "https://apis.data.go.kr/1230000/ad/"
            "BidPublicInfoService/"
            "getBidPblancListInfoServc"
        ),
        "date_start": "inqryBgnDt",
        "date_end": "inqryEndDt"
    }
}

# ==========================================
# 4. 공통 함수
# ==========================================

def log(message):
    print(message, flush=True)


def now_kst():
    return datetime.now(KST)


def is_within_notify_hours(now, start_hour=NOTIFY_START_HOUR, end_hour=NOTIFY_END_HOUR):
    """KST 기준 알림 허용 시간대(시작 시각 이상, 종료 시각 미만)인지 판정한다."""
    return start_hour <= now.hour < end_hour


def clean_text(value):
    if value is None:
        return ""
    return str(value).strip()


def first_value(item, fields):
    for field in fields:
        value = clean_text(item.get(field))
        if value:
            return value
    return ""


def normalize_key(value):
    return re.sub(r"\s+", "", clean_text(value)).lower()


# 긴 표현부터 먼저 지워야 "인재개발원" → "인재개발"처럼 겹쳐 지워지지 않는다.
NOISE_WORDS_NORMALIZED = sorted(
    {normalize_key(w) for w in KEYWORD_NOISE_WORDS},
    key=len,
    reverse=True,
)


def is_excluded(normalized, category=None):
    """정규화된 제목이 제외 키워드에 걸리는지 판정한다.

    category 가 "사전규격" 이면 사전규격 전용 제외 유형(전략·환경·교통·재해영향평가)도 적용한다.
    """
    text = normalized

    for exception in EXCLUDE_EXCEPTIONS:
        text = text.replace(
            normalize_key(exception), ""
        )

    if any(re.search(p, text) for p in EXCLUDE_PATTERNS):
        return True

    if category == "사전규격" and any(
        normalize_key(k) in text
        for k in PRESPEC_EXCLUDE_KEYWORDS
    ):
        return True

    return any(
        normalize_key(k) in text
        for k in EXCLUDE_KEYWORDS
    )


def mask_keyword_noise(normalized):
    """키워드 판정 전에 우연한 부분 문자열 일치를 만드는 표현을 지운다."""
    text = normalized

    for word in NOISE_WORDS_NORMALIZED:
        text = text.replace(word, MASK_CHAR)

    return text


def is_relevant(title, category=None):
    normalized = normalize_key(title)

    if not normalized:
        return False

    searchable = mask_keyword_noise(normalized)

    first_pass = any(
        normalize_key(k) in searchable
        for k in KEYWORDS
    )

    second_pass = any(
        normalize_key(k) in searchable
        for k in FIELD_KEYWORDS
    )

    excluded = is_excluded(normalized, category=category)

    return first_pass and second_pass and not excluded


def load_seen():
    if not SEEN_FILE.exists():
        return set()

    try:
        data = json.loads(
            SEEN_FILE.read_text(encoding="utf-8")
        )

        if isinstance(data, list):
            return set(str(x) for x in data)

        if isinstance(data, dict):
            return set(str(x) for x in data.keys())

    except Exception as e:
        log(f"[기존 ID 읽기 오류] {e}")

    return set()


def save_seen(seen):
    values = sorted(seen)

    if len(values) > MAX_SEEN:
        values = values[-MAX_SEEN:]

    temp_file = SEEN_FILE.with_suffix(".tmp")

    temp_file.write_text(
        json.dumps(values, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    temp_file.replace(SEEN_FILE)


# ==========================================
# 5. API 응답 해석
# ==========================================

def xml_to_dict(element):
    children = list(element)

    if not children:
        return clean_text(element.text)

    result = {}

    for child in children:
        tag = child.tag.split("}")[-1]
        value = xml_to_dict(child)

        if tag in result:
            if not isinstance(result[tag], list):
                result[tag] = [result[tag]]
            result[tag].append(value)
        else:
            result[tag] = value

    return result


def parse_response(response, category):
    body = response.content

    if not body or not body.strip():
        raise ValueError("API 응답 본문이 비어 있습니다.")

    content_type = response.headers.get(
        "Content-Type", ""
    ).lower()

    preview = response.text[:350].replace("\n", " ")

    log(f"[API] {category} Content-Type: {content_type}")

    stripped = body.lstrip()

    try:
        if stripped.startswith(b"{") or stripped.startswith(b"["):
            return response.json()

        if stripped.startswith(b"<"):
            root = ET.fromstring(body)
            return {root.tag.split("}")[-1]: xml_to_dict(root)}

        # 응답 첫 글자만으로 구분되지 않을 때
        try:
            return response.json()
        except ValueError:
            root = ET.fromstring(body)
            return {root.tag.split("}")[-1]: xml_to_dict(root)}

    except Exception as e:
        raise ValueError(
            f"응답 해석 실패: {e}; "
            f"본문 앞부분: {preview}"
        )


def find_api_error(data):
    if not isinstance(data, dict):
        return ""

    # 공공데이터포털 공통 오류
    for key in ("OpenAPI_ServiceResponse", "errorResponse"):
        if key in data:
            return f"{key}: {str(data[key])[:500]}"

    response = data.get("response", data)

    if not isinstance(response, dict):
        return ""

    header = response.get("header", {})

    if not isinstance(header, dict):
        return ""

    code = clean_text(header.get("resultCode"))
    message = clean_text(header.get("resultMsg"))

    if code and code not in ("00", "0", "000"):
        return f"API 오류 코드 {code}: {message}"

    return ""


def extract_items(data):
    if not isinstance(data, dict):
        return []

    response = data.get("response", data)

    if not isinstance(response, dict):
        return []

    body = response.get("body", response)

    if not isinstance(body, dict):
        return []

    items = body.get("items", [])

    if isinstance(items, dict):
        items = items.get("item", [])

    if isinstance(items, dict):
        return [items]

    if isinstance(items, list):
        return [x for x in items if isinstance(x, dict)]

    return []


def extract_total(data):
    response = data.get("response", data)

    if not isinstance(response, dict):
        return 0

    body = response.get("body", response)

    if not isinstance(body, dict):
        return 0

    try:
        return int(body.get("totalCount", 0))
    except (TypeError, ValueError):
        return 0


# ==========================================
# 6. API 호출
# ==========================================

def request_api(category, config, start, end, page):
    # Decoding 인증키를 기본으로 사용
    # 환경변수에 인코딩된 키가 있으면 한 번 디코딩
    key = unquote(SERVICE_KEY)

    params = {
        "serviceKey": key,
        "numOfRows": PAGE_SIZE,
        "pageNo": page,
        "type": "json",
        "inqryDiv": "1",
        config["date_start"]: start,
        config["date_end"]: end
    }

    last_error = None

    for attempt in range(1, RETRIES + 1):
        try:
            log(
                f"[API] {category} "
                f"페이지 {page}, 시도 {attempt}/{RETRIES}"
            )

            response = requests.get(
                config["url"],
                params=params,
                timeout=TIMEOUT
            )

            log(f"[API] HTTP {response.status_code}")

            response.raise_for_status()

            data = parse_response(response, category)

            error = find_api_error(data)

            if error:
                raise ValueError(error)

            if not isinstance(data, dict):
                raise ValueError(
                    "API 응답의 최상위 구조가 올바르지 않습니다."
                )

            return data

        except (
            requests.RequestException,
            ValueError,
            ET.ParseError
        ) as e:
            last_error = e
            log(f"[API 오류] {category}: {e}")

            if attempt < RETRIES:
                time.sleep(attempt * 2)

    raise RuntimeError(
        f"{category} API {RETRIES}회 실패: {last_error}"
    )


def fetch_category(category, config, start, end):
    all_items = []

    for page in range(1, MAX_PAGES + 1):
        data = request_api(
            category, config, start, end, page
        )

        items = extract_items(data)
        total = extract_total(data)

        log(
            f"[{category}] 페이지 {page}: "
            f"{len(items)}건, 전체 {total}건"
        )

        all_items.extend(items)

        if not items:
            break

        if len(items) < PAGE_SIZE:
            break

        if total > 0 and page * PAGE_SIZE >= total:
            break

    return all_items


# ==========================================
# 7. 공고 정보 정리
# ==========================================

TITLE_FIELDS = [
    "orderPlanNm",
    "orderPlanName",
    "bsnsNm",
    "prdctClsfcNoNm",
    "prdctNm",
    "bfSpecNm",
    "preSpecNm",
    "bidNtceNm",
    "bidPblancNm",
    "ntceNm",
    "servcNm",
    "cntrctNm",
    "prcrmntNm",
    "pblancNm"
]

ID_FIELDS = [
    "orderPlanNo",
    "orderPlanUntyNo",
    "orderPlanRegNo",
    "bfSpecRgstNo",
    "bfSpecRgstNoSeq",
    "preSpecRgstNo",
    "bidNtceNo",
    "bidPblancNo",
    "ntceNo",
    "rgstNo"
]

ORG_FIELDS = [
    "ntceInsttNm",
    "dminsttCdNm",
    "dminsttNm",
    "orderInsttNm",
    "insttNm",
    "dmandInsttNm",
    "prcrmntInsttNm"
]

DATE_FIELDS = [
    "rgstDt",
    "opengDt",
    "bidNtceDt",
    "ntceDt",
    "orderPlanDt",
    "bfSpecRgstDt"
]

AMOUNT_FIELDS = [
    "asignBdgtAmt",
    "asignBdgtAmnt",
    "asignBdgt",
    "bdgtAmt",
    "presmptPrce",
    "presmptPrceAmt",
    "orderPlanAmt"
]

URL_FIELDS = [
    "bidNtceDtlUrl",
    "bfSpecDtlUrl",
    "bidNtceUrl",
    "detailUrl",
    "ntceUrl",
    "url"
]


def format_amount(value):
    value = clean_text(value)

    if not value:
        return "미표시"

    try:
        number = int(float(value.replace(",", "")))
        return f"{number:,}원"
    except ValueError:
        return value


def make_notice(category, item):
    title = first_value(item, TITLE_FIELDS)

    if not title:
        # 실제 응답의 필드명을 확인하기 위한 진단
        log(
            f"[제목 필드 없음] {category} "
            f"필드 목록: {list(item.keys())[:30]}"
        )
        return None

    notice_id = first_value(item, ID_FIELDS)
    org = first_value(item, ORG_FIELDS)
    date = first_value(item, DATE_FIELDS)
    amount = first_value(item, AMOUNT_FIELDS)
    url = first_value(item, URL_FIELDS)

    # 번호가 없을 경우 제목·기관·날짜로 중복 판별
    unique_id = (
        f"{category}|{notice_id}"
        if notice_id
        else f"{category}|{title}|{org}|{date}"
    )

    return {
        "category": category,
        "id": unique_id,
        "notice_no": notice_id,
        "title": title,
        "org": org or "미표시",
        "date": date or "미표시",
        "amount": format_amount(amount),
        "url": url
    }


# ==========================================
# 8. 텔레그램 알림
# ==========================================

def send_telegram(message):
    if not BOT_TOKEN or not CHAT_ID:
        raise RuntimeError(
            "텔레그램 환경변수가 설정되지 않았습니다."
        )

    url = (
        f"https://api.telegram.org/"
        f"bot{BOT_TOKEN}/sendMessage"
    )

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": message,
            "disable_web_page_preview": "true"
        },
        timeout=30
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            f"텔레그램 발송 실패: "
            f"{result.get('description', '알 수 없는 오류')}"
        )


def build_message(notice):
    message = (
        "📢 나라장터 신규 용역 공고\n\n"
        f"📌 구분: {notice['category']}\n"
        f"📋 용역명: {notice['title']}\n"
        f"🏢 발주기관: {notice['org']}\n"
        f"💰 금액: {notice['amount']}\n"
        f"📅 등록일: {notice['date']}\n"
    )

    if notice["notice_no"]:
        message += (
            f"🔎 공고번호: {notice['notice_no']}\n"
        )

    if notice["url"].startswith(("https://", "http://")):
        message += f"\n🔗 {notice['url']}"

    return message


# ==========================================
# 9. 메인 실행
# ==========================================

def main():
    log("=" * 65)
    log("[시작] 나라장터 용역 모니터링")
    current = now_kst()
    log(f"[현재시간] {current.isoformat()}")

    if not is_within_notify_hours(current):
        allowed_hours = (
            f"{NOTIFY_START_HOUR:02d}:00~{NOTIFY_END_HOUR:02d}:00 KST"
        )
        log(
            f"[건너뜀] 알림 허용 시간({allowed_hours}) 외라 "
            "조회·발송을 건너뜁니다."
        )
        log("=" * 65)
        return

    log(
        f"[조회범위] 최근 {LOOKBACK_MINUTES}분 "
        f"(최대 {MAX_PAGES}페이지 × {PAGE_SIZE}건)"
    )

    if not SERVICE_KEY:
        raise RuntimeError(
            "G2B_SERVICE_KEY 환경변수가 없습니다."
        )

    if not BOT_TOKEN:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN 환경변수가 없습니다."
        )

    if not CHAT_ID:
        raise RuntimeError(
            "TELEGRAM_CHAT_ID 환경변수가 없습니다."
        )

    seen = load_seen()
    log(f"[기존 ID] {len(seen)}건")

    end_dt = now_kst()
    start_dt = end_dt - timedelta(
        minutes=LOOKBACK_MINUTES
    )

    start = start_dt.strftime("%Y%m%d%H%M")
    end = end_dt.strftime("%Y%m%d%H%M")

    log(f"[조회기간] {start} ~ {end}")

    all_notices = []
    failures = []

    for category, config in API_CONFIG.items():
        log("-" * 65)
        log(f"[{category} 조회] {start} ~ {end}")

        try:
            items = fetch_category(
                category, config, start, end
            )

            log(f"[{category}] 원본 {len(items)}건")

            matched = 0

            for item in items:
                notice = make_notice(category, item)

                if notice and is_relevant(notice["title"], category):
                    all_notices.append(notice)
                    matched += 1

            log(f"[{category}] 필터 통과 {matched}건")

        except Exception as e:
            failures.append(category)
            log(f"[{category} 조회 실패] {e}")

    log("-" * 65)

    # 세 API 모두 실패하면 성공으로 처리하지 않음
    if len(failures) == len(API_CONFIG):
        raise RuntimeError(
            "발주계획·사전규격·입찰공고 "
            "API 조회가 모두 실패했습니다."
        )

    if failures:
        log(
            "[주의] 일부 API 조회 실패: "
            + ", ".join(failures)
        )

    log(f"[필터링 완료] {len(all_notices)}건")

    sent_count = 0
    checked_ids = set()

    for notice in all_notices:
        unique_id = notice["id"]

        if unique_id in seen:
            continue

        if unique_id in checked_ids:
            continue

        checked_ids.add(unique_id)

        message = build_message(notice)

        try:
            send_telegram(message)
            seen.add(unique_id)
            sent_count += 1

            # 중간에 오류가 발생해도 발송된 ID 보존
            save_seen(seen)

            log(
                f"[알림 성공] "
                f"{notice['category']} / "
                f"{notice['title']}"
            )

            time.sleep(0.5)

        except Exception as e:
            log(
                f"[텔레그램 오류] "
                f"{notice['title']}: {e}"
            )
            raise

    save_seen(seen)

    log("=" * 65)
    log(f"[완료] 신규 알림 {sent_count}건")
    log(f"[최종 ID] {len(seen)}건")
    log("=" * 65)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"[치명적 오류] {e}")
        sys.exit(1)
