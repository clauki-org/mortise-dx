// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm trang "Văn bản của trợ lý" (unitDocuments.ts, UnitDocumentsParts.tsx, ADR 0118): tệp không phải .docx hay quá
// cỡ bị chặn trước khi gửi; lời gọi tải lên gửi nguyên tệp, tên văn bản trong địa chỉ và không gửi đơn vị; lời nhắc về
// API mô hình ngoài chỉ hiện khi bản cài dùng API đó; chỉ văn bản đơn vị tải lên có nút xóa; nút tính lại chỉ hiện khi
// còn đoạn thiếu véc-tơ. Dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DocumentTable, ExternalModelNote, IndexStatus } from "./UnitDocumentsParts";
import {
  DOCX_TYPE,
  downloadName,
  fileProblem,
  publicSource,
  titleFromFile,
  titleProblem,
  type UnitDocument,
  type UnitDocuments,
  uploadDocument,
} from "./unitDocuments";

const html = (node: ReactNode) =>
  renderToStaticMarkup(<MantineProvider>{node}</MantineProvider>).replace(/<style[^>]*>[^<]*<\/style>/g, "");
const noop = () => undefined;

const uploaded: UnitDocument = {
  document_id: "unit-3350c5ede442",
  title: "Quy chế làm việc",
  app: "unit",
  source: "unit",
  created_at: "2026-12-05T10:06:36Z",
  passages: 4,
  embedded: 0,
  status: "missing_vectors",
  file_id: "149c68f7-0db3-44ad-b018-d5d1bc4487b7",
  source_url: "/v1/files/149c68f7-0db3-44ad-b018-d5d1bc4487b7/content",
  uploaded_by: "s-admin",
};
const packaged: UnitDocument = {
  ...uploaded,
  document_id: "nd-155-2025",
  title: "Nghị định mẫu",
  app: "facilities-commune",
  source: "package",
  status: "ready",
  embedded: 4,
  file_id: null,
  source_url: "https://example.org/nd-155",
  uploaded_by: null,
};
const listing = (patch: Partial<UnitDocuments> = {}): UnitDocuments => ({
  documents: [uploaded, packaged],
  missing_vectors: 4,
  indexing: false,
  index_error: null,
  external_model: null,
  max_bytes: 10 * 1024 * 1024,
  ...patch,
});
const file = (name: string, size: number) => new File([new Uint8Array(size)], name, { type: DOCX_TYPE });

afterEach(() => vi.unstubAllGlobals());

describe("kiểm tệp và tên trước khi gửi", () => {
  it("chỉ nhận .docx trong giới hạn cỡ", () => {
    expect(fileProblem(file("quy-che.docx", 10), 100)).toBeNull();
    expect(fileProblem(file("QUY-CHE.DOCX", 10), 100)).toBeNull();
    expect(fileProblem(file("quy-che.doc", 10), 100)).toContain(".docx");
    expect(fileProblem(file("quy-che.pdf", 10), 100)).toContain(".docx");
    expect(fileProblem(file("quy-che.docx", 101), 100)).toContain("giới hạn");
    expect(fileProblem(file("quy-che.docx", 0), 100)).toBe("Tệp rỗng.");
    expect(fileProblem(null, 100)).toContain("Chọn tệp");
  });

  it("tên văn bản bắt buộc, gợi ý từ tên tệp", () => {
    expect(titleProblem("  ")).toContain("Nhập tên");
    expect(titleProblem("x".repeat(201))).toContain("200");
    expect(titleProblem("Quy chế")).toBeNull();
    expect(titleFromFile("quy-che_lam-viec.docx")).toBe("quy che lam viec");
    expect(downloadName('Quy chế: "mới"')).toBe("Quy chế mới.docx");
    expect(downloadName("///")).toBe("van-ban.docx");
  });

  it("chỉ mở nguồn công bố là địa chỉ web", () => {
    expect(publicSource(packaged)).toBe("https://example.org/nd-155");
    expect(publicSource(uploaded)).toBeNull();
  });
});

describe("tải lên", () => {
  it("gửi nguyên tệp, tên trong địa chỉ, không gửi đơn vị", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(uploaded), { status: 201 }));
    vi.stubGlobal("fetch", fetchMock);
    const chosen = file("quy-che.docx", 10);
    await uploadDocument("tok", chosen, " Quy chế làm việc ");
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/v1/assistant/documents?title=Quy+ch%E1%BA%BF+l%C3%A0m+vi%E1%BB%87c&name=quy-che.docx");
    expect(init.body).toBe(chosen);
    expect((init.headers as Record<string, string>)["Content-Type"]).toBe(DOCX_TYPE);
    expect(url).not.toContain("tenant");
  });

  it("lỗi của dịch vụ đi lên nguyên văn", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ error: "Tệp có macro" }), { status: 422 })),
    );
    await expect(uploadDocument("tok", file("a.docx", 1), "A")).rejects.toThrow("Tệp có macro");
  });
});

describe("các phần của trang", () => {
  it("nhắc về API mô hình ngoài chỉ khi bản cài dùng API đó", () => {
    expect(html(<ExternalModelNote model={null} />)).toBe("");
    const shown = html(<ExternalModelNote model={{ host: "generativelanguage.googleapis.com", model: "m" }} />);
    expect(shown).toContain("generativelanguage.googleapis.com");
    expect(shown).toContain("Không tải lên văn bản mật");
  });

  it("chỉ văn bản đơn vị tải lên có nút xóa", () => {
    const table = html(<DocumentTable rows={[uploaded, packaged]} onOpen={noop} onDelete={noop} />);
    expect(table.match(/>Xóa</g)).toHaveLength(1);
    expect(table).toContain("Đơn vị tải lên");
    expect(table).toContain("Cài sẵn theo gói");
    expect(table).toContain("Chưa tính véc-tơ");
    expect(table).toContain("Sẵn sàng");
  });

  it("nút tính lại chỉ hiện khi còn đoạn thiếu véc-tơ và chưa đang tính", () => {
    const status = (patch: Partial<UnitDocuments>) =>
      html(<IndexStatus data={listing(patch)} pending={false} error={null} onReindex={noop} />);
    expect(status({})).toContain("Tính lại chỉ mục tìm kiếm");
    expect(status({ missing_vectors: 0 })).toBe("");
    expect(status({ indexing: true })).not.toContain("Tính lại chỉ mục tìm kiếm");
    expect(status({ index_error: "Chưa tính được véc-tơ: Ollama chưa chạy" })).toContain("Ollama chưa chạy");
  });
});
