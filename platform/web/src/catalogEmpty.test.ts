// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm câu danh sách trống (catalogEmpty.ts): nhãn đặt giữa câu viết thường chữ đầu, chữ viết tắt giữ nguyên.

import { describe, expect, it } from "vitest";
import { emptyListTitle, emptyRangeTitle, inSentence } from "./catalogEmpty";

describe("câu danh sách trống", () => {
  it("viết thường chữ đầu của nhãn thường, giữ chữ viết tắt", () => {
    expect(inSentence("Phiếu xuất")).toBe("phiếu xuất");
    expect(inSentence("UBND xã")).toBe("UBND xã");
    expect(inSentence("Ổ đĩa")).toBe("ổ đĩa");
    expect(inSentence("")).toBe("");
  });

  it("không nói tới quyền của tài khoản", () => {
    expect(emptyListTitle("Dòng hàng")).toBe("Chưa có dòng hàng nào để hiện.");
    expect(emptyRangeTitle("Bảng tin")).toBe("Không có bảng tin nào trong khoảng ngày này.");
    expect(emptyListTitle("Tin cần đọc")).not.toMatch(/tài khoản|quyền/);
  });
});
