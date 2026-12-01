// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trường dữ liệu cá nhân của danh mục (`masked` của trường, ADR 0094). Che nằm ở CSDL: vai trò mặc định không đọc
// được cột gốc, chỉ đọc computed field đã che. Ở đây chỉ có hai việc. Một, câu đọc chọn computed field dưới bí danh
// là tên trường (`contact_phone: contact_phone_masked`), nên mọi phần hiển thị, xuất tệp vẫn đọc `row[tên trường]` mà
// không biết có che. Hai, người có một vai trò trong `roles` thì đọc thêm cột gốc của đúng các dòng đang hiện bằng
// vai trò đó rồi thay vào. Không đổi vai trò của cả câu đọc: vai trò khác thấy tập dòng khác (user chỉ thấy cơ sở
// được phân công), danh sách sẽ đổi theo người xem. Không có React ở đây để kiểm thử bằng hàm thuần.

import { type CatalogNode, type Field, keyOf, type Row } from "./catalog";

/** Trường được che có tên này trong loại đối tượng, hay undefined. */
const maskedField = (node: CatalogNode, name: string): Field | undefined =>
  node.fields.find((field) => field.name === name && field.masked !== undefined);

/** Tên đặt trong phần chọn cột: trường được che đọc computed field dưới bí danh là tên trường. */
export function selectName(node: CatalogNode, name: string): string {
  const field = maskedField(node, name);
  return field?.masked ? `${name}: ${field.masked.field}` : name;
}

/** Cột để xếp theo một trường: trường được che xếp theo bản đã che, vai trò mặc định không xếp được theo cột gốc. */
export function sortColumn(node: CatalogNode, name: string): string {
  return maskedField(node, name)?.masked?.field ?? name;
}

/** Lần đọc cột gốc: vai trò dùng và các trường được che trong `names`; undefined khi không cần đọc thêm. */
export type RawPlan = { role: string; names: string[] };

/**
 * Vai trò đầu tiên của người xem được đọc bản gốc của mọi trường được che đang hiện. Quyền thật do Hasura kiểm: token
 * không có vai trò thì Hasura từ chối header, nên ở đây chỉ tránh gửi một yêu cầu chắc chắn bị từ chối.
 */
export function rawPlan(node: CatalogNode, names: string[], roles: string[]): RawPlan | undefined {
  const fields = [...new Set(names)].map((name) => maskedField(node, name)).filter((field) => field !== undefined);
  if (fields.length === 0) return undefined;
  const role = fields[0]?.masked?.roles.find(
    (candidate) => fields.every((field) => field.masked?.roles.includes(candidate)) && roles.includes(candidate),
  );
  return role ? { role, names: fields.map((field) => field.name) } : undefined;
}

/** Câu đọc cột gốc của các dòng theo khóa, gửi bằng vai trò của RawPlan. */
export function rawQuery(node: CatalogNode, plan: RawPlan): string {
  const source = node.source;
  return `query($where: ${source}_bool_exp!) { rows: ${source}(where: $where) { ${keyOf(node)} ${plan.names.join(" ")} } }`;
}

export function rawVariables(node: CatalogNode, rows: Row[]) {
  return { where: { [keyOf(node)]: { _in: rows.map((row) => row[keyOf(node)]) } } };
}

/** Dòng đã thay bản che bằng bản gốc đọc được; dòng không có trong kết quả gốc giữ bản che. */
export function mergeRaw(node: CatalogNode, rows: Row[], plan: RawPlan | undefined, raw: Row[] | undefined): Row[] {
  if (!plan || !raw) return rows;
  const key = keyOf(node);
  const byKey = new Map(raw.map((row) => [row[key], row]));
  return rows.map((row) => {
    const found = byKey.get(row[key]);
    if (!found) return row;
    return { ...row, ...Object.fromEntries(plan.names.map((name) => [name, found[name]])) };
  });
}
