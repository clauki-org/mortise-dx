// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Câu báo danh sách trống của danh mục (bảng, thẻ, Kanban ở CatalogTable.tsx, CatalogKanban.tsx; Lịch ở
// CatalogCalendar.tsx). Câu không nhắc tới quyền: nhắc tới thì người đọc tưởng mình bị chặn. Câu chỉ nói danh sách
// không có gì để hiện, nên đúng cả khi bảng trống lẫn khi có dòng mà người xem không được thấy.

/** Nhãn của danh mục viết thường chữ đầu để đặt giữa câu; nhãn mở đầu bằng chữ viết tắt ("UBND") thì giữ nguyên. */
export function inSentence(label: string): string {
  const [first = "", second = ""] = label;
  return second !== "" && second === second.toLowerCase() ? first.toLowerCase() + label.slice(1) : label;
}

/** Câu của danh sách trống, ví dụ "Chưa có phiếu xuất nào để hiện." */
export const emptyListTitle = (label: string) => `Chưa có ${inSentence(label)} nào để hiện.`;

/** Câu của lịch không có dòng nào trong khoảng ngày đang xem. */
export const emptyRangeTitle = (label: string) => `Không có ${inSentence(label)} nào trong khoảng ngày này.`;
