"""재발송 관문(2026-12-06) — 이미 다른 통 끝에 붙어 나간 조각을 다시 보내지 않는다"""
import sys
import unittest
from pathlib import Path
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "ops"))
import resend  # noqa: E402

SENT = [("2026-12-02T18:47", "옥타 3Q26 뉴팩트 정리 (어닝콜 반영) OKTA\n\n■ 콜 인사이트\n· 4Q OPM 가이던스 24~25%(est. 26.4%)의 낮은 폭은 증원 재개와 맞물린 것")]


def f(text):
    p = Path(tempfile.mkdtemp()) / "x_4.txt"
    p.write_text(text, encoding="utf-8")
    return p


class T(unittest.TestCase):
    def test_fragment_already_sent(self):   # 2026-12-06 사고 사례
        v, _ = resend.judge(f("■ 콜 인사이트\n· 4Q OPM 가이던스 24~25%(est. 26.4%)의 낮은 폭은 증원 재개와 맞물린 것으로 봐야 합니다"), SENT)
        self.assertEqual(v, "이미 발송")

    def test_generic_header_not_a_match(self):
        v, _ = resend.judge(f("■ 콜 인사이트\n· 전혀 다른 회사의 처음 보는 문장으로 아직 보낸 적 없음"), SENT)
        self.assertEqual(v, "미발송")

    def test_title_only_is_uncertain(self):
        v, _ = resend.judge(f("어떤 회사 3Q26 정리\n본문에 목록 줄이 없다"), SENT)
        self.assertEqual(v, "불확실")


if __name__ == "__main__":
    unittest.main()
