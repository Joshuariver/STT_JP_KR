import tempfile
import unittest
from pathlib import Path

import subtitle


class KanjiToDigits(unittest.TestCase):
    def test_amounts_become_digits(self):
        self.assertEqual(subtitle.kanji_to_digits("株価は六万千六十円"), "株価は61,060円")
        self.assertEqual(subtitle.kanji_to_digits("四万五千七百六十九円"), "45,769円")
        self.assertEqual(subtitle.kanji_to_digits("三億二千万人"), "320,000,000人")
        self.assertEqual(subtitle.kanji_to_digits("二千二十六年"), "2026年")

    def test_words_and_vague_amounts_stay(self):
        for text in ["一緒", "三井住友", "万一", "千葉", "十分", "数百万", "何千回", "二三百人", "一人",
                     "5千万円", "１千億円", "二点五兆円", "億万長者", "万万歳", "笑止千万", "数千二百", "十万億"]:
            self.assertEqual(subtitle.kanji_to_digits(text), text)


JA = ("1\n00:00:01,000 --> 00:00:02,000\n株価は六万千\n六十円\n\n"
      "2\n00:00:03,000 --> 00:00:04,500\nありがとう\n")


class Process(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.mp3 = Path(tmp.name) / "뉴스.mp3"
        self.mp3.write_bytes(b"")
        self.ja = self.mp3.with_suffix(".ja.srt")
        self.ko = self.mp3.with_suffix(".ko.srt")
        self.heard = []
        self.asked = []

    def transcribe(self, mp3):
        self.heard.append(mp3)
        return JA

    def translate(self, text, attempt):
        self.asked.append(text)
        return {"株価は61,060円": "주가는 61,060엔", "ありがとう": "고마워"}[text]

    def run_it(self, translate=None, force=False):
        return subtitle.process(self.mp3, self.transcribe, translate or self.translate, force)

    def test_writes_both_files_with_same_numbers_and_times(self):
        self.assertEqual(self.run_it(), [])
        self.assertEqual(self.ja.read_text(encoding="utf-8"), JA)
        self.assertEqual(self.ko.read_text(encoding="utf-8"),
                         "1\n00:00:01,000 --> 00:00:02,000\n주가는 61,060엔\n\n"
                         "2\n00:00:03,000 --> 00:00:04,500\n고마워\n")

    def test_keeps_edited_japanese_and_translates_it(self):
        self.ja.write_text(JA, encoding="utf-8-sig")
        self.run_it()
        self.assertEqual(self.heard, [])
        self.assertTrue(self.ko.exists())

    def test_skips_existing_korean_unless_forced(self):
        self.run_it()
        self.ko.write_text("검수함", encoding="utf-8")
        self.run_it()
        self.assertEqual(self.ko.read_text(encoding="utf-8"), "검수함")
        self.assertEqual(len(self.asked), 2)
        self.run_it(force=True)
        self.assertEqual(len(self.heard), 2)
        self.assertIn("고마워", self.ko.read_text(encoding="utf-8"))

    def test_retries_a_bad_line_once(self):
        for bad in ["", "ありがとう", "Thank you", "죄송하지만 번역할 수 없습니다"]:
            with self.subTest(bad=bad):
                def flaky(text, attempt):
                    return bad if attempt == 0 else self.translate(text, attempt)
                self.assertEqual(self.run_it(flaky, force=True), [])
                self.assertIn("고마워", self.ko.read_text(encoding="utf-8"))

    def test_marks_lines_that_fail_twice_and_goes_on(self):
        def refuses(text, attempt):
            return "" if text == "ありがとう" else self.translate(text, attempt)
        self.assertEqual(self.run_it(refuses), [2])
        ko = self.ko.read_text(encoding="utf-8")
        self.assertIn("주가는 61,060엔", ko)
        self.assertTrue(ko.endswith("00:00:04,500\n(불명확) ありがとう\n"), ko)

    def test_leaves_no_korean_file_when_the_translator_dies(self):
        def dies(text, attempt):
            raise OSError("server gone")
        with self.assertRaises(OSError):
            self.run_it(dies)
        self.assertFalse(self.ko.exists())

    def test_does_not_mix_a_new_japanese_file_with_an_old_korean_one(self):
        self.ko.write_text("검수함", encoding="utf-8")
        self.run_it()
        self.assertFalse(self.ja.exists())
        self.assertEqual(self.heard, [])

    def test_malformed_japanese_file_is_reported_without_its_text(self):
        self.ja.write_text("1\n00:00:01,000 --> 00:00:02,000\n一\n\nひみつ\n", encoding="utf-8")
        with self.assertRaises(RuntimeError) as caught:
            self.run_it()
        self.assertNotIn("ひみつ", str(caught.exception))


class FailureDetection(unittest.TestCase):
    def test_refusals_and_untranslated_text(self):
        for korean in ["죄송합니다. 해당 내용은 번역해 드릴 수 없습니다.", "東京株式市場 입니다"]:
            self.assertTrue(subtitle.failed_translation("東京株式市場です", korean), korean)

    def test_good_translations_are_kept(self):
        self.assertFalse(subtitle.failed_translation("この本は翻訳できない", "이 책은 번역할 수 없다"))
        self.assertFalse(subtitle.failed_translation("2026年", "2026"))


if __name__ == "__main__":
    unittest.main()
