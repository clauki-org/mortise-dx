// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Điều kiện hiện nút sửa dòng đang xem (detail.edit.when, ADR 0054): gói chép điều kiện dòng của quyền update ở
// hasura/tables.yaml, thành phần hỏi Hasura bằng vai trò của biểu mẫu xem dòng đang xem có thỏa không. Không có
// bước này thì người không sửa được vẫn thấy nút, mở hộp sửa, bấm Lưu mà không dòng nào đổi. CatalogEdit.tsx dùng
// các hàm ở đây; catalog.ts kiểm cấu hình bằng whenProblems.

/** Biến phiên của Hasura mà điều kiện dùng được; giao diện thay bằng `sub` trong token trước khi gửi. */
export const USER_ID = "X-Hasura-User-Id";

const isUserId = (value: string) => value.toLowerCase() === USER_ID.toLowerCase();

/**
 * Điều kiện với mọi giá trị "X-Hasura-User-Id" thay bằng mã người dùng. Hasura chỉ tự thay biến phiên trong quyền
 * khai ở máy chủ; gửi nguyên chữ trong biến của truy vấn thì nó so với chính chuỗi đó và không dòng nào khớp.
 */
export function withUser(value: unknown, sub: string): unknown {
  if (typeof value === "string") return isUserId(value) ? sub : value;
  if (Array.isArray(value)) return value.map((item) => withUser(item, sub));
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([name, inner]) => [name, withUser(inner, sub)]));
  }
  return value;
}

/** Điều kiện đọc dòng đang xem: đúng khóa, và thỏa điều kiện sửa của gói. */
export function gateWhere(key: string, keyValue: unknown, when: Record<string, unknown>, sub: string) {
  return { _and: [{ [key]: { _eq: keyValue } }, withUser(when, sub)] };
}

/** Chuỗi trong điều kiện trông như biến phiên của Hasura (X-Hasura-...). */
function sessionNames(value: unknown): string[] {
  if (typeof value === "string") return /^x-hasura-/i.test(value) ? [value] : [];
  if (Array.isArray(value)) return value.flatMap(sessionNames);
  if (value && typeof value === "object") return Object.values(value).flatMap(sessionNames);
  return [];
}

/**
 * Lỗi của điều kiện: biến phiên khác mã người dùng không có giá trị trên trình duyệt, nên điều kiện sẽ luôn sai và nút
 * không bao giờ hiện. Lọc theo tenant thì không cần khai: quyền đọc của vai trò đã lọc.
 */
export function whenProblems(when: unknown): string[] {
  if (when === undefined) return [];
  if (!when || typeof when !== "object" || Array.isArray(when) || Object.keys(when).length === 0) {
    return ["when phải là một điều kiện bool_exp có ít nhất một cột"];
  }
  return sessionNames(when)
    .filter((name) => !isUserId(name))
    .map((name) => `when chỉ dùng được biến ${USER_ID}, không dùng được ${name}`);
}
