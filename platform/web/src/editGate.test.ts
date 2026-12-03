// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Điều kiện hiện nút sửa (detail.edit.when): thay mã người dùng, ghép với khóa của dòng, và lỗi cấu hình.

import { describe, expect, it } from "vitest";
import { gateWhere, whenProblems, withUser } from "./editGate";

describe("withUser", () => {
  it("thay X-Hasura-User-Id ở mọi tầng, kể cả qua quan hệ và trong mảng", () => {
    const when = {
      _and: [{ created_by: { _eq: "X-Hasura-User-Id" } }, { status: { _eq: "draft" } }],
      assignments: { user_id: { _eq: "x-hasura-user-id" } },
    };
    expect(withUser(when, "u-1")).toEqual({
      _and: [{ created_by: { _eq: "u-1" } }, { status: { _eq: "draft" } }],
      assignments: { user_id: { _eq: "u-1" } },
    });
  });

  it("giữ nguyên giá trị khác", () => {
    expect(withUser({ n: { _gt: 3 }, ok: { _eq: true }, gone: { _is_null: true } }, "u-1")).toEqual({
      n: { _gt: 3 },
      ok: { _eq: true },
      gone: { _is_null: true },
    });
  });
});

describe("gateWhere", () => {
  it("ghép khóa của dòng đang xem với điều kiện đã thay mã người dùng", () => {
    expect(gateWhere("id", "r-9", { created_by: { _eq: "X-Hasura-User-Id" } }, "u-1")).toEqual({
      _and: [{ id: { _eq: "r-9" } }, { created_by: { _eq: "u-1" } }],
    });
  });
});

describe("whenProblems", () => {
  it("không khai thì không lỗi; điều kiện theo người dùng thì hợp lệ", () => {
    expect(whenProblems(undefined)).toEqual([]);
    expect(whenProblems({ created_by: { _eq: "X-Hasura-User-Id" } })).toEqual([]);
  });

  it("từ chối điều kiện rỗng hay không phải đối tượng", () => {
    expect(whenProblems({})).toHaveLength(1);
    expect(whenProblems([{ a: 1 }])).toHaveLength(1);
    expect(whenProblems("created_by")).toHaveLength(1);
  });

  it("từ chối biến phiên khác mã người dùng: trình duyệt không có giá trị để thay", () => {
    expect(whenProblems({ tenant_id: { _eq: "X-Hasura-Tenant-Id" } })).toEqual([
      "when chỉ dùng được biến X-Hasura-User-Id, không dùng được X-Hasura-Tenant-Id",
    ]);
  });
});
