// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm cách thành phần trợ lý hiện câu trả lời: mỗi câu trích hiện đúng câu nguyên văn dịch vụ trả về, kèm tên văn
// bản và nhãn vị trí; mô hình đã trả lời và nơi nó chạy nằm trong mục "Chi tiết" đóng sẵn; lời từ chối hiện lý do,
// không ghi mô hình.
// Dựng ra HTML bằng react-dom/server, không cần trình duyệt.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DocumentsAnswer, Result } from "./Assistant";
import type { Answer, Citation } from "./assistant";

const amendment: Citation = {
  document_id: "example-rules-amendment",
  title: "Quyết định mẫu sửa quy chế đặt phòng họp (hư cấu)",
  passage_id: "art-1",
  label: "Điều 1",
  sentence: "Phòng họp được đặt trước tối đa 14 ngày.",
  ocr: false,
};

const MODEL = { name: "model-x", provider: "openai-compatible", location: "api", host: "llm.example.test" } as const;

function render(answer: Answer): string {
  return renderToStaticMarkup(
    <MantineProvider>
      <DocumentsAnswer answer={answer} />
    </MantineProvider>,
  );
}

describe("Result", () => {
  it("hiện câu trả lời và từng câu trích kèm tên văn bản và nhãn", () => {
    const html = render({
      outcome: "answered",
      answer: "Tối đa 14 ngày.",
      reason: null,
      citations: [amendment],
      model: MODEL,
    });
    expect(html).toContain("Tối đa 14 ngày.");
    // Dòng mô hình là chữ kỹ thuật: trong "Chi tiết" đóng sẵn, sau câu trích.
    expect(html).toMatch(/<details(?![^>]* open)[^>]*><summary[^>]*>Chi tiết<\/summary>/);
    expect(html.indexOf("<details")).toBeGreaterThan(html.indexOf("<blockquote"));
    expect(html.indexOf("Trả lời bởi model-x, qua API llm.example.test")).toBeGreaterThan(html.indexOf("<details"));
    // Màn hình hỏi chung dùng Result riêng và ghi mô hình trong "Chi tiết" của nó.
    const bare = renderToStaticMarkup(
      <MantineProvider>
        <Result answer={{ outcome: "answered", answer: "a", reason: null, citations: [], model: MODEL }} />
      </MantineProvider>,
    );
    expect(bare).not.toContain("Trả lời bởi");
    expect(html).toContain("<blockquote");
    expect(html).toContain(amendment.sentence);
    expect(html).toContain(`${amendment.title}, ${amendment.label}`);
    expect(html).not.toContain("chữ nhận dạng");
  });

  it("ghi rõ câu trích lấy từ chữ nhận dạng của tệp", () => {
    const scanned: Citation = {
      ...amendment,
      document_id: "6f1c2b0e-1111-4000-8000-000000000001",
      title: "quyet-dinh-scan.pdf",
      label: "Trang 1, đoạn 2",
      ocr: true,
    };
    const html = render({ outcome: "answered", answer: "a", reason: null, citations: [scanned], model: null });
    expect(html).toContain("quyet-dinh-scan.pdf, Trang 1, đoạn 2, chữ nhận dạng từ ảnh, có thể sai so với bản gốc");
  });

  it("hiện lý do khi từ chối", () => {
    const html = render({
      outcome: "refused",
      answer: null,
      reason: "Không có đoạn đủ gần câu hỏi.",
      citations: [],
      model: null,
    });
    expect(html).toContain("Không có đoạn đủ gần câu hỏi.");
    expect(html).not.toContain("Trả lời bởi");
    expect(html).not.toContain("<blockquote");
  });

  it("hiện câu đầy đủ đã hỏi thay cho câu hỏi tiếp, cả khi từ chối", () => {
    const html = render({
      outcome: "refused",
      answer: null,
      reason: "Ngoài phạm vi.",
      citations: [],
      model: null,
      understood_as: "Phòng họp đặt trước được bao lâu?",
    });
    expect(html).toContain("Hiểu là: Phòng họp đặt trước được bao lâu?");
    expect(render({ outcome: "refused", answer: null, reason: "x", citations: [], model: null })).not.toContain(
      "Hiểu là",
    );
  });
});
