# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử đơn vị cho make knowledge-fetch, knowledge-find, knowledge-check (ADR 0082): danh sách nguồn chính
# thức, bộ tách điều, khoản và lọc địa chỉ mà Gemini trả về. Chữ mẫu do dự án tự viết, không phải văn bản
# thật; phản hồi Gemini là giả, không gọi mạng. make check-fast chạy tệp này.

import importlib.util
import os
import sys
import unittest

import knowledge_gemini as gemini
import knowledge_split
import yaml
from knowledge_extract import from_html, has_text_layer
from knowledge_sources import refusal, suggest_id

SAMPLE = """CHÍNH PHỦ
NGHỊ ĐỊNH MẪU
Căn cứ Luật Mẫu;

Chương I
QUY ĐỊNH CHUNG

Điều 1. Phạm vi điều chỉnh
Nghị định này quy định về việc mẫu
dùng cho kiểm thử.

Điều 2. Nguyên tắc
1. Diện tích được tính theo kích thước
thông thủy, gồm:
a) phòng làm việc;
b) phòng họp.
2. Năm 2025 áp dụng mức
2025. Dòng này là chữ ngắt dòng, không phải khoản.
12

Điều 3. Định nghĩa
Trong Nghị định này, các từ ngữ dưới đây được hiểu như sau:
1. Trụ sở là nơi làm việc.
3. Dòng này không phải khoản 2 nên thuộc khoản 1.
2. Cơ sở là nơi hoạt động theo
Mục 2 Chương II của Nghị định này.

Chương H ĐIỀU KHOẢN THI HÀNH

Điều 4. Hiệu lực
Nghị định này có hiệu lực từ ngày ký.
Điều 5. Bộ trưởng các bộ chịu trách nhiệm thi hành Nghị định này.
Nơi nhận:
- Các bộ;
TM. CHÍNH PHỦ
"""


def load_script(name: str):
    path = os.path.join(os.path.dirname(__file__), name)
    spec = importlib.util.spec_from_file_location(name.replace("-", "_").removesuffix(".py"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AllowlistTest(unittest.TestCase):
    def test_accepts_official(self):
        for url in (
            "https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/6/155-cp.signed.pdf",
            "https://vanban.chinhphu.vn/?pageid=27160&docid=1",
            "https://vbpl.vn/TW/Pages/vbpq-toanvan.aspx?ItemID=1",
            "https://www.vbpl.vn/a",
            "https://VBPL.VN/a",
            "https://vbpl.vn:443/a",
        ):
            self.assertIsNone(refusal(url), url)

    def test_refuses_others(self):
        for url in (
            "http://vbpl.vn/a",
            "https://thuvienphapluat.vn/van-ban/a",
            "https://evilvbpl.vn/a",
            "https://vbpl.vn.evil.com/a",
            "https://vbpl.vn@evil.com/a",
            "https://vbpl.vn:8443/a",
            "https://chinhphu.vn.example/a",
            "https://baochinhphu.vn/a",
            "https://xaydungchinhsach.chinhphu.vn/a",
            "https://moj.gov.vn/a",
            "file:///etc/passwd",
            "vbpl.vn/a",
        ):
            self.assertIsNotNone(refusal(url), url)

    def test_suggest_id(self):
        self.assertEqual(suggest_id("155/2025/NĐ-CP"), "nd-155-2025")
        self.assertEqual(suggest_id("Thông tư 12/2026/TT-BTC"), "tt-12-2026")
        self.assertIsNone(suggest_id("Nghị định về trụ sở"))


class SplitTest(unittest.TestCase):
    def setUp(self):
        self.passages = knowledge_split.split(SAMPLE)
        self.by_id = {p["id"]: p for p in self.passages}

    def test_ids_and_labels(self):
        self.assertEqual(
            [(p["id"], p["label"]) for p in self.passages],
            [
                ("art-1", "Điều 1"),
                ("art-2-cl-1", "Điều 2 khoản 1"),
                ("art-2-cl-2", "Điều 2 khoản 2"),
                ("art-3", "Điều 3"),
                ("art-3-cl-1", "Điều 3 khoản 1"),
                ("art-3-cl-2", "Điều 3 khoản 2"),
                ("art-4", "Điều 4"),
                ("art-5", "Điều 5"),
            ],
        )

    def test_text_joined_and_points_kept(self):
        self.assertEqual(self.by_id["art-1"]["text"], "Nghị định này quy định về việc mẫu dùng cho kiểm thử.")
        self.assertEqual(
            self.by_id["art-2-cl-1"]["text"],
            "Diện tích được tính theo kích thước thông thủy, gồm:\na) phòng làm việc;\nb) phòng họp.",
        )

    def test_wrapped_number_and_page_number_not_clause(self):
        self.assertEqual(
            self.by_id["art-2-cl-2"]["text"],
            "Năm 2025 áp dụng mức 2025. Dòng này là chữ ngắt dòng, không phải khoản.",
        )
        self.assertIn("3. Dòng này không phải khoản 2", self.by_id["art-3-cl-1"]["text"])

    def test_chapter_title_and_signature_dropped(self):
        everything = " ".join(p["text"] for p in self.passages)
        self.assertNotIn("ĐIỀU KHOẢN THI HÀNH", everything)
        self.assertNotIn("Nơi nhận", everything)
        self.assertEqual(self.by_id["art-4"]["text"], "Nghị định này có hiệu lực từ ngày ký.")

    def test_wrapped_chapter_reference_stays(self):
        self.assertEqual(
            self.by_id["art-3-cl-2"]["text"],
            "Cơ sở là nơi hoạt động theo Mục 2 Chương II của Nghị định này.",
        )

    def test_one_line_article_kept(self):
        self.assertEqual(
            self.by_id["art-5"]["text"], "Bộ trưởng các bộ chịu trách nhiệm thi hành Nghị định này."
        )

    def test_decomposed_unicode(self):
        import unicodedata

        passages = knowledge_split.split(unicodedata.normalize("NFD", "Điều 7. Tên\n1. Một khoản."))
        self.assertEqual(passages[0]["label"], "Điều 7 khoản 1")

    def test_render_round_trip(self):
        document = {
            "id": "mau-1-2026",
            "title": "Nghị định mẫu",
            "source": {"url": "https://vbpl.vn/a", "sha256": "0" * 64, "retrieved": "2026-11-29"},
            "passages": self.passages,
        }
        text = knowledge_split.render(document, ocr=True)
        self.assertTrue(text.startswith("# SPDX-FileCopyrightText"))
        self.assertIn("OCR", text)
        self.assertEqual(yaml.safe_load(text), document)


class ExtractTest(unittest.TestCase):
    def test_text_layer(self):
        page = "chữ " * 100
        self.assertTrue(has_text_layer(f"{page}\f{page}\f"))
        self.assertFalse(has_text_layer("Ký bởi: Cổng\f\f\f"))

    def test_html(self):
        html = (
            "<html><head><title>x</title><script>var a=1;</script></head><body><nav>Trang chủ</nav>"
            "<div><p>Điều 1. Phạm vi</p><p>Nghị định &amp; mẫu.</p></div>"
            "<footer>Liên hệ</footer></body></html>"
        )
        text = from_html(html.encode(), "utf-8")
        self.assertEqual(knowledge_split.split(text)[0]["text"], "Nghị định & mẫu.")
        self.assertNotIn("Trang chủ", text)


GEMINI = {
    "candidates": [
        {
            "content": {
                "parts": [
                    {
                        "text": '```json\n[{"number": "369/2026/NĐ-CP", "title": "Sửa đổi", '
                        '"issued": "2026-10-01", "status": "còn hiệu lực"}]\n```'
                    }
                ]
            },
            "groundingMetadata": {
                "groundingChunks": [
                    {"web": {"uri": "https://redirect/1", "title": "chinhphu.vn"}},
                    {"web": {"uri": "https://redirect/2", "title": "thuvienphapluat.vn"}},
                    {"web": {"uri": "https://redirect/3", "title": "lookalike"}},
                    {"web": {"uri": "https://redirect/4", "title": "lỗi"}},
                    {"web": {"uri": "https://redirect/5", "title": "chinhphu.vn"}},
                    {"retrievedContext": {}},
                ]
            },
        }
    ]
}
RESOLVED = {
    "https://redirect/1": "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/10/369-cp.pdf",
    "https://redirect/2": "https://thuvienphapluat.vn/van-ban/369",
    "https://redirect/3": "https://chinhphu.vn.example/369",
    "https://redirect/4": None,
    "https://redirect/5": "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/10/369-cp.pdf",
}


class GeminiTest(unittest.TestCase):
    def test_only_official_unique(self):
        found = gemini.candidates(GEMINI, RESOLVED.get)
        self.assertEqual([item["url"] for item in found], [RESOLVED["https://redirect/1"]])

    def test_documents_and_command(self):
        named = gemini.documents(GEMINI)
        self.assertEqual(named[0]["number"], "369/2026/NĐ-CP")
        url = RESOLVED["https://redirect/1"]
        self.assertEqual(gemini.id_for(url, named), "nd-369-2026")
        command = gemini.fetch_command("facilities-commune", "https://vbpl.vn/a?b=1&c=2", "nd-1-2026")
        self.assertIn("URL='https://vbpl.vn/a?b=1&c=2'", command)

    def test_empty_or_broken_answer(self):
        self.assertIsNone(gemini.documents({}))
        self.assertEqual(gemini.candidates({}, RESOLVED.get), [])
        broken = {"candidates": [{"content": {"parts": [{"text": "[không phải JSON"}]}}]}
        self.assertIsNone(gemini.documents(broken))
        prose = {"candidates": [{"content": {"parts": [{"text": "Không tìm thấy."}]}}]}
        self.assertIsNone(gemini.documents(prose))
        number = {"candidates": [{"content": {"parts": [{"text": '[{"number": 369}]'}]}}]}
        self.assertEqual(gemini.documents(number), [{"number": "369"}])

    def test_check_report_and_exit(self):
        check = load_script("knowledge-check.py")
        original = gemini.resolve
        gemini.resolve = RESOLVED.get
        try:
            document = {"id": "nd-155-2025", "title": "Nghị định 155/2025/NĐ-CP"}
            with open(os.devnull, "w", encoding="utf-8") as sink:
                stdout, sys.stdout = sys.stdout, sink
                try:
                    new = check.report("facilities-commune", document, GEMINI, {"nd-155-2025"})
                    known = check.report(
                        "facilities-commune", document, GEMINI, {"nd-155-2025", "nd-369-2026"}
                    )
                    empty = {"candidates": [{"content": {"parts": [{"text": "[]"}]}}]}
                    nothing = check.report("facilities-commune", document, empty, {"nd-155-2025"})
                    with self.assertRaises(SystemExit):
                        check.report("facilities-commune", document, {}, {"nd-155-2025"})
                finally:
                    sys.stdout = stdout
        finally:
            gemini.resolve = original
        self.assertEqual((new, known, nothing), (True, False, False))


if __name__ == "__main__":
    unittest.main(verbosity=1)
