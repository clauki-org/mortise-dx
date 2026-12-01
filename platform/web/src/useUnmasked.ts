// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Bản gốc của trường dữ liệu cá nhân cho danh sách và chi tiết dòng (ADR 0094, cách làm ở catalogMask.ts): đọc thêm
// một câu bằng vai trò được xem bản gốc, chỉ cho các dòng đang hiện, rồi thay vào bản đã che. Người xem không có vai
// trò đó thì không gửi gì và dòng giữ bản che. Câu thêm lỗi thì cũng giữ bản che: hiện ít hơn chứ không hiện sai.

import { useMemo } from "react";
import { useQuery } from "urql";
import type { CatalogNode, Row } from "./catalog";
import { mergeRaw, rawPlan, rawQuery, rawVariables } from "./catalogMask";
import { rolesOf } from "./menu";
import { useSession } from "./session";

export function useUnmasked(node: CatalogNode, rows: Row[], names: string[]): Row[] {
  const { getToken } = useSession();
  const plan = rawPlan(node, names, rolesOf(getToken()));
  const role = plan?.role;
  // urql so context theo tham chiếu: đối tượng mới mỗi lần vẽ thì câu đọc chạy lại mãi.
  const context = useMemo(() => (role ? { role } : undefined), [role]);
  const [{ data }] = useQuery<{ rows: Row[] }>({
    query: plan ? rawQuery(node, plan) : "query { __typename }",
    variables: rawVariables(node, rows),
    context,
    // Như câu đọc của danh sách: bản gốc đọc lại từ máy chủ, không hiện mãi bản cũ đã lưu.
    requestPolicy: "cache-and-network",
    pause: !plan || rows.length === 0,
  });
  return mergeRaw(node, rows, plan, data?.rows);
}
