import unittest

from nara_monitor import is_excluded, is_relevant, normalize_key


class TestIsExcluded(unittest.TestCase):
    """사용자 제외 기준(감리·폐기물·환경정비 등)이 제목에서 걸리는지 확인한다."""

    EXCLUDED_TITLES = [
        # 감리용역
        "도시계획도로 감리용역",
        "OO지구 개발사업 감리 용역",
        # 건설폐기물 / 폐기물 처리
        "건설폐기물 처리 용역",
        "생활폐기물 처리 용역",
        "건설폐기물처리용역",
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
    ]

    def test_relevant(self):
        for title in self.RELEVANT_TITLES:
            with self.subTest(title=title):
                self.assertTrue(is_relevant(title), title)

    def test_irrelevant(self):
        for title in self.IRRELEVANT_TITLES:
            with self.subTest(title=title):
                self.assertFalse(is_relevant(title), title)


if __name__ == "__main__":
    unittest.main()
