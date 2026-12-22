import io
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

import nara_monitor
from nara_monitor import (
    is_excluded,
    is_relevant,
    is_within_notify_hours,
    mask_keyword_noise,
    normalize_key,
)


KST = ZoneInfo("Asia/Seoul")


def kst_datetime(hour, minute):
    return datetime(2026, 12, 23, hour, minute, tzinfo=KST)


class TestKeywordNoiseMasking(unittest.TestCase):
    """단어 안에 다른 키워드 글자가 우연히 겹치는 "가짜 일치"를 지우는지 확인한다."""

    MASKED_TITLES = [
        # 인재개발원·인재개발 안의 "재개발"·"개발"
        ("2027~2028년도 경상북도인재개발원 구내식당 조리보조 위탁용역", "재개발"),
        ("충청남도인재개발원 청사 청소 용역", "인재개발"),
        # 교재·소재 개발 안의 "...재개발"
        ("초 중등 재외동포용 한국어 교재 개발을 위한 교육과정 연구", "교재개발"),
        ("신소재 개발 사업화 타당성 검토 용역", "소재개발"),
        # 다른 뜻의 동형어·복합어
        ("구상권 행사 법률 검토 용역", "구상권"),
        ("구상나무 식재 공원 조성사업", "구상나무"),
        ("재생에너지 보급사업 입지 분석 용역", "재생에너지"),
        ("재생골재 야적장 입지 분석 용역", "재생골재"),
        ("조사료 재배단지 입지 분석 용역", "조사료"),
        ("도시가스 공급시설 정비 용역", "도시가스"),
        ("취약계층 도시락 배달 실태 조사 용역", "도시락"),
        ("도로명주소 안내판 정비 용역", "도로명주소"),
        ("정밀발효 기술 기반 합성생물학 산업화 타당성 연구용역", "산업화"),
        ("방수 조성물 생산시설 입지 분석 용역", "조성물"),
    ]

    def test_noise_words_are_masked(self):
        for title, noise in self.MASKED_TITLES:
            with self.subTest(title=title):
                masked = mask_keyword_noise(normalize_key(title))
                self.assertNotIn(noise, masked)
                self.assertIn("□", masked)

    def test_genuine_planning_words_are_not_masked(self):
        for title in [
            "○○지구 주택재개발정비사업 정비계획 수립 용역",
            "우두동 도시개발사업 개발계획수립 및 기본실시설계용역",
            "도시재생활성화계획 수립 및 후보지 조사 용역",
            "도시재생산업 활성화 지원 조사 용역",
            "○○ 도시계획시설(도로) 결정 변경 실시설계용역",
        ]:
            with self.subTest(title=title):
                normalized = normalize_key(title)
                self.assertEqual(mask_keyword_noise(normalized), normalized)


class TestIsExcluded(unittest.TestCase):
    """사용자 제외 기준(감리·폐기물·환경정비 등)이 제목에서 걸리는지 확인한다."""

    EXCLUDED_TITLES = [
        # 감리용역
        "도시계획도로 감리용역",
        "OO지구 개발사업 감리 용역",
        "하수도정비 중점관리지역(센텀배수분구) 정비사업 감독권한대행 등 건설사업관리용역",
        "옥수하이츠 외 2개 단지 재개발임대주택 품질개선 공사 감독권한대행 등 건설사업관리 건설엔지니어링",
        # 건설폐기물 / 폐기물 처리
        "건설폐기물 처리 용역",
        "생활폐기물 처리 용역",
        "건설폐기물처리용역",
        "구지, 현풍, 다사지역 노후관로 정비사업 폐기물 운반 및 처리 용역",
        "현풍천 상리교 일원 산책로 정비사업 임목폐기물 운반 및 처리 용역",
        # 안전점검 수행기관
        "안전점검 수행기관 지정 공고",
        "안전점검수행기관 지정 공고",
        # 환경정비
        "2026년 마을 환경정비 용역",
        "하천 환경정비 용역",
        # 출퇴근차량·임차용역
        "출퇴근차량 임차용역",
        "업무용 차량 임차 용역",
        "청사 임차용역",
        # 지역역량강화
        "지역역량강화사업 용역",
        # 통신기기 교체
        "행정전화 통신기기 교체",
        "통신기기교체용역",
        # 유지관리
        "청사 유지관리 용역",
        # 유동광고물
        "유동광고물 정비용역",
        "유동 광고물 정비용역",
        # 장비제조산업
        "장비제조산업 육성 용역",
        "장비 제조산업 지원 용역",
        # 공공시설물 디자인 개선
        "공공시설물 디자인 개선 및 설계용역",
        "공공시설물디자인개선용역",
        # 교육 콘텐츠 개발
        "AI·AX 교육 콘텐츠 개발",
        "교육콘텐츠개발용역",
        # 기존 제외 키워드 유지
        "복사기 임차 용역",
        "프린터 임차 용역",
        "승강기 유지보수 용역",
        "소방시설 점검 용역",
        "홈페이지 유지보수 용역",
        "전산장비 유지보수 용역",
        "정보시스템 유지보수 용역",
    ]

    ALLOWED_TITLES = [
        "우두동 도시개발사업 개발계획수립 및 기본실시설계용역",
        "OO지구 도시환경정비사업 정비계획 수립 및 정비구역 지정 용역",
        "도시환경정비사업 정비계획 수립 용역",
        "철원군 생활밀착형 도시재생 스마트기술 지원사업",
        "OO 도시기본계획 수립 용역",
        "민락~고산지구 연결도로 기본 및 실시설계용역",
        "OO 산업단지 계획 변경 타당성 조사 용역",
        "OO지구 택지개발사업 사업화 전략 수립 용역",
        "도시철도망 구축계획 수립 용역",
        "행정중심복합도시 공공시설물 정비계획 수립 용역",
        "OO 도시계획시설(도로) 결정 변경 실시설계용역",
        "도시정비사업 정비계획 수립 용역",
        "도시재생활성화계획 수립 및 후보지 조사 용역",
    ]

    def test_excluded(self):
        for title in self.EXCLUDED_TITLES:
            with self.subTest(title=title):
                self.assertTrue(
                    is_excluded(normalize_key(title)),
                    f"제외되어야 하는 제목: {title}",
                )

    def test_allowed(self):
        for title in self.ALLOWED_TITLES:
            with self.subTest(title=title):
                self.assertFalse(
                    is_excluded(normalize_key(title)),
                    f"제외되면 안 되는 제목: {title}",
                )


class TestIsRelevant(unittest.TestCase):
    """키워드·분야 필터와 제외 필터를 함께 적용한 최종 판정."""

    RELEVANT_TITLES = [
        "우두동 도시개발사업 개발계획수립 및 기본실시설계용역",
        "OO지구 도시환경정비사업 정비계획 수립 및 정비구역 지정 용역",
        "철원군 생활밀착형 도시재생 스마트기술 지원사업",
        "OO 도시기본계획 수립 용역",
        "민락~고산지구 연결도로 기본 및 실시설계용역",
        "OO 산업단지 계획 변경 타당성 조사 용역",
        "OO지구 택지개발사업 사업화 전략 수립 용역",
        "도시철도망 구축계획 수립 용역",
        "행정중심복합도시 공공시설물 정비계획 수립 용역",
        "OO 도시계획시설(도로) 결정 변경 실시설계용역",
        "도시정비사업 정비계획 수립 용역",
        "도시재생활성화계획 수립 및 후보지 조사 용역",
        # 마스킹 도입 뒤에도 정상 용역은 그대로 통과해야 한다
        "OO지구 주택재개발사업 정비계획 수립 및 정비구역 지정 용역",
        "경상북도인재개발원 주변 도시계획도로 개설 기본 및 실시설계 용역",
        "도시재생사업으로서 재생에너지 활용 계획 수립 용역",
        "도시재생산업 육성 기본계획 수립 용역",
        "○○지구 도시개발사업 교통성검토 및 교통영향평가용역",
    ]

    IRRELEVANT_TITLES = [
        "도시계획도로 감리용역",
        "도시 도로 유지관리 정비 용역",
        "도시재생 지역역량강화 용역",
        "도시 유동광고물 정비용역",
        "장비제조산업 육성 기본계획 수립 용역",
        "행정중심복합도시 공공시설물 디자인 개선 및 설계용역",
        "도시 교육 콘텐츠 개발 사업",
        "도시 통신기기 교체 설계 용역",
        "도시 하천 환경정비 용역",
        "도시계획도로 출퇴근차량 임차용역",
        "도시환경 폐기물 처리 설계 용역",
        "도시 안전점검 수행기관 지정 공고",
        "도시 도로 차량 임차 설계용역",
        "도시개발 건설폐기물 처리 계획 용역",
        "하수도정비 중점관리지역(센텀배수분구) 정비사업 감독권한대행 등 건설사업관리용역",
        "구지, 현풍, 다사지역 노후관로 정비사업 폐기물 운반 및 처리 용역",
        # 단어 안에 다른 키워드 글자가 겹쳐 걸리는 오탐 (기관명·일반어)
        "2027~2028년도 경상북도인재개발원 구내식당 조리보조 위탁용역",
        "충청남도인재개발원 청사 청소 용역",
        "초 중등 재외동포용 한국어 교재 개발을 위한 교육과정 연구",
        "신소재 개발 사업화 타당성 검토 용역",
        "재생에너지 보급사업 입지 분석 용역",
        "재생골재 야적장 입지 분석 용역",
        "조사료 재배단지 입지 분석 용역",
        "도시가스 공급시설 정비 용역",
        "취약계층 도시락 배달 실태 조사 용역",
        "도로명주소 안내판 정비 용역",
        "정밀발효 기술 기반 합성생물학 산업화 타당성 연구용역",
        "방수 조성물 생산시설 입지 분석 용역",
    ]

    def test_relevant(self):
        for title in self.RELEVANT_TITLES:
            with self.subTest(title=title):
                self.assertTrue(is_relevant(title), title)

    def test_irrelevant(self):
        for title in self.IRRELEVANT_TITLES:
            with self.subTest(title=title):
                self.assertFalse(is_relevant(title), title)


class TestPrespecImpactAssessmentExclusion(unittest.TestCase):
    """사전규격에만 전략·환경·교통·재해영향평가 제외를 적용한다."""

    PRESPEC_IMPACT_TITLES = [
        # 전략·환경영향평가
        "중산간도로 확장사업(봉개~와산) 전략 및 환경영향평가용역(사업수행 능력평가)",
        "○○ 도시개발사업 전략환경영향평가 용역",
        "○○ 도시개발사업 환경영향평가 용역",
        "○○ 도시개발사업 소규모 환경영향평가 용역",
        "○○ 도시계획시설(공원) 조성사업 전략 및 환경영향평가 용역",
        "○○ 도시관리계획 전략·환경영향평가 용역",
        "○○ 도시개발사업 환경 영향 평가 용역",
        "○○ 도시개발사업 전략 환경 영향 평가 용역",
        # 교통영향평가
        "○○지구 도시개발사업 교통성검토 및 교통영향평가용역",
        "○○ 도시개발사업 교통영향평가 용역",
        "○○ 도시개발사업 교통 영향 평가 용역",
        "○○ 도시계획도로 개설사업 교통영향평가 용역",
        # 재해영향평가
        "도시계획도로 개설사업 재해영향평가 용역",
        "○○ 도시개발사업 재해영향평가 용역",
        "○○ 도시개발사업 재해 영향 평가 용역",
        "○○ 도시개발사업 소규모 재해영향평가 용역",
        # 교통·재해가 함께 들어간 제목
        "○○ 도시개발사업 교통및재해영향평가 용역",
        "○○ 도시개발사업 교통·재해영향평가 용역",
        "○○ 도시개발사업 교통 및 재해 영향 평가 용역",
    ]

    PRESPEC_NORMAL_TITLES = [
        "우두동 도시개발사업 개발계획수립 및 기본실시설계용역",
        "OO지구 도시환경정비사업 정비계획 수립 및 정비구역 지정 용역",
        "철원군 생활밀착형 도시재생 스마트기술 지원사업",
        "OO 도시기본계획 수립 용역",
        "도시재생활성화계획 수립 및 후보지 조사 용역",
        # "교통"·"재해"가 들어가도 영향평가가 아니면 그대로 알림 대상
        "○○ 도시교통계획 수립 용역",
        "○○지구 도시개발사업 교통개선계획 수립 용역",
        "○○ 도시계획도로 재해예방사업 기본 및 실시설계 용역",
        "○○ 도시재난 재해예방 종합계획 수립 용역",
        "○○ 도시계획 수립 용역",
    ]

    def test_prespec_excludes_impact_assessments(self):
        for title in self.PRESPEC_IMPACT_TITLES:
            with self.subTest(title=title):
                self.assertTrue(
                    is_excluded(normalize_key(title), "사전규격"),
                    f"사전규격 제외 대상: {title}",
                )
                self.assertFalse(
                    is_relevant(title, "사전규격"),
                    f"사전규격 알림 대상이 아님: {title}",
                )

    def test_prespec_keeps_normal(self):
        for title in self.PRESPEC_NORMAL_TITLES:
            with self.subTest(title=title):
                self.assertFalse(
                    is_excluded(normalize_key(title), "사전규격"),
                    f"사전규격에서 제외되면 안 됨: {title}",
                )
                self.assertTrue(
                    is_relevant(title, "사전규격"),
                    f"사전규격 알림 대상: {title}",
                )

    def test_other_categories_unchanged(self):
        for category in ("발주계획", "입찰공고"):
            for title in self.PRESPEC_IMPACT_TITLES:
                with self.subTest(category=category, title=title):
                    self.assertFalse(
                        is_excluded(normalize_key(title), category),
                        f"{category}에는 사전규격 전용 제외를 적용하지 않음: {title}",
                    )
                    self.assertTrue(
                        is_relevant(title, category),
                        f"{category} 판정은 그대로: {title}",
                    )

    def test_category_default_unchanged(self):
        for title in self.PRESPEC_IMPACT_TITLES:
            with self.subTest(title=title):
                self.assertFalse(is_excluded(normalize_key(title)))
                self.assertTrue(is_relevant(title))


class TestNotifyHours(unittest.TestCase):
    """KST 기준 알림 허용 시간대(08:00 이상 ~ 22:00 미만)를 확인한다."""

    BOUNDARY_CASES = [
        (7, 59, False),
        (8, 0, True),
        (21, 59, True),
        (22, 0, False),
        (0, 0, False),
        (4, 9, False),
    ]

    def test_default_notify_hour_boundaries(self):
        for hour, minute, expected in self.BOUNDARY_CASES:
            with self.subTest(hour=hour, minute=minute):
                self.assertEqual(
                    is_within_notify_hours(kst_datetime(hour, minute)),
                    expected,
                )

    def test_custom_notify_hours(self):
        self.assertFalse(
            is_within_notify_hours(kst_datetime(9, 0), start_hour=10, end_hour=18)
        )
        self.assertTrue(
            is_within_notify_hours(kst_datetime(10, 0), start_hour=10, end_hour=18)
        )
        self.assertTrue(
            is_within_notify_hours(kst_datetime(17, 59), start_hour=10, end_hour=18)
        )
        self.assertFalse(
            is_within_notify_hours(kst_datetime(18, 0), start_hour=10, end_hour=18)
        )

    def test_outside_hours_skips_without_api_or_touching_seen(self):
        with TemporaryDirectory() as tmpdir:
            seen_path = Path(tmpdir) / "seen_ids.json"
            original = '["existing-id"]\n'
            seen_path.write_text(original, encoding="utf-8")
            output = io.StringIO()

            with (
                patch.object(
                    nara_monitor,
                    "now_kst",
                    return_value=kst_datetime(4, 9),
                ),
                patch.object(nara_monitor, "SEEN_FILE", seen_path),
                patch.object(
                    nara_monitor,
                    "request_api",
                    side_effect=AssertionError("API를 호출하면 안 됩니다."),
                ),
                patch.object(
                    nara_monitor,
                    "send_telegram",
                    side_effect=AssertionError("텔레그램으로 발송하면 안 됩니다."),
                ),
                redirect_stdout(output),
            ):
                result = nara_monitor.main()

            self.assertIsNone(result)
            self.assertEqual(seen_path.read_text(encoding="utf-8"), original)
            log_text = output.getvalue()
            self.assertIn("2026-12-23T04:09:00+09:00", log_text)
            self.assertIn(
                "알림 허용 시간(08:00~22:00 KST) 외라 조회·발송을 건너뜁니다.",
                log_text,
            )


if __name__ == "__main__":
    unittest.main()
