// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nút sửa dòng đang xem trên màn hình chi tiết (detail.edit, ADR 0054), đặt bởi CatalogRecord.tsx. Gói khai `when`
// thì nút chỉ hiện khi Hasura trả lại dòng đang xem dưới điều kiện đó, đọc bằng vai trò của biểu mẫu (editGate.ts);
// không khai thì nút hiện như trước cho mọi ai có vai trò đó.

import { useEffect, useMemo } from "react";
import { useQuery } from "urql";
import { CatalogForm } from "./CatalogForm";
import { type CatalogNode, keyOf, type Row } from "./catalog";
import { gateWhere } from "./editGate";
import { rowQuery } from "./formUpdate";
import { heldRole, rolesOf } from "./menu";
import { useSession } from "./session";
import { claimsOf } from "./token";

type Props = { node: CatalogNode; row: Row; onSaved: () => void; primary: boolean };

/** Dòng đang xem thỏa `when` của nút sửa: undefined khi chưa biết. Không khai `when` thì luôn đúng. */
function useEditable(node: CatalogNode, row: Row): boolean | undefined {
  const { getToken } = useSession();
  const edit = node.detail?.edit;
  const token = getToken();
  // Cùng vai trò mà CatalogForm ghim cho nút sửa: vai trò đầu tiên trong role của biểu mẫu mà token có.
  const held = edit ? heldRole(edit.form.role, rolesOf(token)) : "user";
  const role = held ?? "user";
  const sub = claimsOf(token).sub;
  const key = keyOf(node);
  // urql dựng câu ngay cả khi tạm dừng, nên không có nút sửa thì vẫn cần một tên bảng hợp lệ.
  const table = edit?.form.submit.update ?? node.source;
  // Token thiếu vai trò thì Hasura từ chối cả câu đọc; CatalogForm đã ẩn nút trong trường hợp đó.
  const skip = !edit?.when || typeof sub !== "string" || held === undefined;
  const context = useMemo(() => ({ role }), [role]);
  const [{ data, error }] = useQuery<{ rows: Row[] }>({
    query: rowQuery(table, [key]),
    variables: { where: edit?.when && typeof sub === "string" ? gateWhere(key, row[key], edit.when, sub) : {} },
    context,
    // Bộ nhớ đệm không phân biệt vai trò, và quyền theo dòng có thể đã đổi từ lần đọc trước.
    requestPolicy: "network-only",
    pause: skip,
  });
  // Cột hay quan hệ trong `when` nằm ngoài quyền đọc của vai trò thì câu hỏi luôn lỗi và nút không bao giờ hiện;
  // make check-fast chưa đối chiếu, nên ghi ra console để người viết gói thấy.
  useEffect(() => {
    if (error) console.warn(`Không kiểm được quyền sửa dòng của ${table}: ${error.message}`);
  }, [error, table]);
  if (!edit?.when) return true;
  if (skip) return false;
  // Lỗi khi hỏi thì ẩn nút: hiện ra mà lưu không được còn tệ hơn thiếu nút, và trang vẫn đọc được bình thường.
  if (error) return false;
  return data ? data.rows.length > 0 : undefined;
}

export function CatalogEdit({ node, row, onSaved, primary }: Props) {
  const editable = useEditable(node, row);
  const edit = node.detail?.edit;
  if (!edit || !editable) return null;
  return (
    <CatalogForm
      label={edit.label}
      form={edit.form}
      target={{ kind: "update", key: keyOf(node), keyValue: row[keyOf(node)] }}
      onSaved={onSaved}
      primary={primary}
    />
  );
}
