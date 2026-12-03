// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm khi nào nút sửa của màn hình chi tiết hiện (CatalogEdit.tsx): có `when` thì chỉ khi Hasura trả lại dòng đang
// xem dưới điều kiện đó, hỏi bằng vai trò của biểu mẫu với mã người dùng đã thay; không có `when` thì như trước. Client
// giả trả kết quả ngay, dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { User } from "oidc-client-ts";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { Client, type Exchange, makeResult, type Operation, Provider } from "urql";
import { describe, expect, it } from "vitest";
import { map, pipe } from "wonka";
import { CatalogEdit } from "./CatalogEdit";
import type { CatalogNode } from "./catalog";
import { SessionContext } from "./session";

function clientWith(rows: unknown[], sent: Operation[]): Client {
  const exchange: Exchange = () => (ops$) =>
    pipe(
      ops$,
      map((op) => {
        sent.push(op);
        return makeResult(op, { data: { rows } });
      }),
    );
  return new Client({ url: "/v1/graphql", exchanges: [exchange] });
}

function node(when?: Record<string, unknown>): CatalogNode {
  return {
    source: "app_example_items",
    fields: [{ name: "name", label: "Tên" }],
    list: { columns: ["name"] },
    detail: {
      edit: {
        label: "Sửa dòng",
        when,
        form: {
          title: "Sửa",
          fields: [{ name: "name", label: "Tên", type: "string" }],
          submit: { label: "Lưu", update: "app_example_items", version: "updated_at" },
          done: { message: "Đã lưu" },
        },
      },
    },
  };
}

function render(config: CatalogNode, rows: unknown[], sent: Operation[] = []): string {
  const payload = btoa(JSON.stringify({ sub: "u-1", realm_access: { roles: ["user"] } }));
  const session = { user: {} as User, getToken: () => `x.${payload}.y` };
  return renderToStaticMarkup(
    <MantineProvider>
      <MemoryRouter>
        <SessionContext.Provider value={session}>
          <QueryClientProvider client={new QueryClient()}>
            <Provider value={clientWith(rows, sent)}>
              <CatalogEdit node={config} row={{ id: "r-9", name: "A" }} onSaved={() => {}} primary={false} />
            </Provider>
          </QueryClientProvider>
        </SessionContext.Provider>
      </MemoryRouter>
    </MantineProvider>,
  );
}

const own = { created_by: { _eq: "X-Hasura-User-Id" } };

describe("CatalogEdit", () => {
  it("không khai when: nút hiện, không hỏi thêm", () => {
    const sent: Operation[] = [];
    expect(render(node(), [], sent)).toContain("Sửa dòng");
    expect(sent).toHaveLength(0);
  });

  it("có when và dòng thỏa: nút hiện; câu hỏi mang khóa, mã người dùng và vai trò của biểu mẫu", () => {
    const sent: Operation[] = [];
    expect(render(node(own), [{ id: "r-9" }], sent)).toContain("Sửa dòng");
    expect(sent[0]?.variables).toEqual({ where: { _and: [{ id: { _eq: "r-9" } }, { created_by: { _eq: "u-1" } }] } });
    expect(sent[0]?.context.role).toBe("user");
  });

  it("có when mà dòng không thỏa: không có nút", () => {
    const sent: Operation[] = [];
    expect(render(node(own), [], sent)).not.toContain("Sửa dòng");
    // Client giả trả kết quả ngay (bài trên thấy nút), nên nút ẩn ở đây vì câu hỏi trả về không dòng nào, không phải
    // vì đang chờ.
    expect(sent.some((op) => op.kind === "query")).toBe(true);
  });
});
