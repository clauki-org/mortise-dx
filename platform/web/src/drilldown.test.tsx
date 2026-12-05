// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm số trỏ về bản ghi nguồn (ADR 0072): điều kiện có tên đọc từ ?preset= và ghi lại lên đường dẫn, tên lạ không áp
// gì; điều kiện cộng vào tìm, lọc và vào lần xuất; thẻ số có source thành liên kết tới danh sách với điều kiện đó, chữ
// của thẻ không đổi, không có liên kết khi mục danh mục không trên menu hay khi khối nằm trong chi tiết một dòng; danh
// sách mở bằng điều kiện hiện nhãn, gửi đúng vai trò của điều kiện, không dẫn tới chi tiết khi vai trò khác vai trò
// mặc định, và không đọc khi token thiếu vai trò; phần chỉnh của org giữ nguyên source và presets; danh mục khai role
// đọc danh sách và chi tiết bằng vai trò đầu tiên token có. Dựng ra HTML bằng react-dom/server với client urql giả.

import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { User } from "oidc-client-ts";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router";
import { Client, type Exchange, type Operation, Provider } from "urql";
import { describe, expect, it } from "vitest";
import { filter, fromValue, mergeMap, pipe } from "wonka";
import { BlockContext, type BlockPlace } from "./blockContext";
import type { CatalogConfig } from "./catalog";
import { describeConditions, exportVariables } from "./catalogExport";
import { activePreset, presetPath, presetProblems, readRole } from "./catalogPresets";
import { emptyState, listVariables, readState, writeState } from "./catalogQuery";
import { mergeConfig } from "./configOverrides";
import { DashboardPanel } from "./DashboardPanel";
import type { DashboardConfig } from "./dashboardConfig";
import type { MenuItem } from "./menu";
import { PackagePage } from "./PackagePage";
import { SessionContext } from "./session";

const catalog: CatalogConfig = {
  title: "Danh mục",
  source: "app_example_items",
  fields: [
    { name: "code", label: "Mã" },
    { name: "status", label: "Tình trạng", choices: [{ value: "retired", label: "Ngừng dùng" }] },
  ],
  list: { columns: ["code", "status"], filters: ["status"] },
  presets: {
    retired: { label: "Đối tượng ngừng dùng", where: { status: { _eq: "retired" } } },
    orphan: { label: "Chưa ai phụ trách", role: "manager", where: { _not: { owners: {} } } },
  },
};

const dashboard: DashboardConfig = {
  title: "Tổng quan",
  panels: [
    {
      id: "t",
      title: "Tổng",
      description: "Số của đơn vị.",
      graphql: { field: "app_example_totals" },
      cards: [
        { column: "n", label: "Ngừng dùng", description: "Đếm.", source: { item: "items", preset: "retired" } },
        { column: "m", label: "Số khác", description: "Đếm." },
      ],
    },
  ],
};

const item = (name: string, component: string, config: unknown): MenuItem => ({
  app: "example",
  app_name: "Gói mẫu",
  item: name,
  label: name,
  component,
  config,
  roles: null,
  icon: null,
  on_menu: true,
});

type Sent = { variables: unknown; role: unknown };

/** Client giả: menu, ghi đè, trường tùy chỉnh trả cố định; câu khác trả một dòng mỗi trường gốc, cột lá là "7". */
function fakeClient(menu: MenuItem[], sent: Sent[]): Client {
  const answer = (operation: Operation) => {
    const definition = operation.query.definitions[0] as unknown as {
      selectionSet: { selections: { name: { value: string }; alias?: { value: string }; selectionSet?: unknown }[] };
    };
    const roots = definition.selectionSet.selections;
    const fixed: Record<string, unknown> = {
      platform_menu_items: menu,
      platform_config_overrides_by_tenant: [],
      platform_custom_fields: [],
    };
    const data: Record<string, unknown> = {};
    for (const field of roots) {
      const name = field.name.value;
      if (name in fixed) data[name] = fixed[name];
      else data[field.alias?.value ?? name] = [{ id: "7", code: "A-7", status: "retired", n: 3, m: 4 }];
    }
    if (!roots.some((field) => field.name.value in fixed)) {
      sent.push({ variables: operation.variables, role: operation.context.role });
    }
    return fromValue({ operation, data, stale: false, hasNext: false });
  };
  const exchange: Exchange = () => (operations) =>
    pipe(
      operations,
      filter((operation) => operation.kind === "query"),
      mergeMap(answer),
    );
  return new Client({ url: "/v1/graphql", exchanges: [exchange] });
}

function render(node: React.ReactNode, path: string, roles: string[], sent: Sent[] = [], menu?: MenuItem[]) {
  const payload = btoa(JSON.stringify({ realm_access: { roles } }));
  const session = { user: { profile: { tenant: ["xa-a"] } } as unknown as User, getToken: () => `x.${payload}.y` };
  const items = menu ?? [item("items", "catalog", catalog), item("reports", "dashboard", dashboard)];
  return renderToStaticMarkup(
    <MantineProvider>
      <MemoryRouter initialEntries={[path]}>
        <SessionContext value={session}>
          <QueryClientProvider client={new QueryClient()}>
            <Provider value={fakeClient(items, sent)}>
              <Routes>
                <Route path="/apps/:app/:item/*" element={node} />
              </Routes>
            </Provider>
          </QueryClientProvider>
        </SessionContext>
      </MemoryRouter>
    </MantineProvider>,
  );
}

describe("điều kiện có tên trên đường dẫn", () => {
  it("đọc và ghi preset cùng các tham số khác", () => {
    const state = readState(new URLSearchParams("q=x&preset=retired&page=2"));
    expect(state.preset).toBe("retired");
    expect(writeState(state).toString()).toBe("q=x&page=2&preset=retired");
    expect(readState(new URLSearchParams("preset=")).preset).toBeUndefined();
  });

  it("tên lạ hay tên của thuộc tính có sẵn không áp điều kiện nào; vai trò bỏ trống là user", () => {
    expect(activePreset(catalog, { ...emptyState, preset: "nope" })).toBeUndefined();
    expect(activePreset(catalog, { ...emptyState, preset: "constructor" })).toBeUndefined();
    expect(activePreset(catalog, { ...emptyState, preset: "retired" })).toEqual({
      id: "retired",
      label: "Đối tượng ngừng dùng",
      role: "user",
      where: { status: { _eq: "retired" } },
    });
    expect(activePreset(catalog, { ...emptyState, preset: "orphan" })?.role).toBe("manager");
  });

  it("báo điều kiện thiếu nhãn, where rỗng hay vai trò sai luật tên", () => {
    const bad = {
      ...catalog,
      presets: {
        a: { label: " ", where: { x: 1 } },
        b: { label: "B", where: {} },
        c: { label: "C", role: "X-1", where: { x: 1 } },
      },
    } as CatalogConfig;
    expect(presetProblems(bad)).toEqual([
      'điều kiện "a" cần nhãn',
      'điều kiện "b" cần where là một điều kiện của Hasura',
      'điều kiện "c" khai vai trò "X-1" không hợp lệ',
    ]);
    expect(presetProblems(catalog)).toEqual([]);
  });

  it("điều kiện cộng vào tìm, lọc bằng _and, kể cả khi xuất; đầu tệp ghi nhãn của điều kiện", () => {
    const where = { status: { _eq: "retired" } };
    const state = { ...emptyState, filters: { status: "retired" }, preset: "retired" };
    expect(listVariables(catalog, state, where).where).toEqual({ _and: [where, { status: { _eq: "retired" } }] });
    expect(exportVariables(catalog, state, 10, where).where).toEqual(listVariables(catalog, state, where).where);
    expect(describeConditions(catalog, state, "Đối tượng ngừng dùng")).toMatch(/^Điều kiện: Đối tượng ngừng dùng; /);
    expect(presetPath("/apps/example/items", "a b")).toBe("/apps/example/items?preset=a%20b");
  });
});

describe("phần chỉnh của org (ADR 0060)", () => {
  it("đổi nhãn, ẩn trường hay khối không làm mất source của thẻ và presets của danh mục", () => {
    const board = mergeConfig("dashboard", dashboard, [{ kind: "label", target: "t.n", value: "Đã đổi" }]);
    const card = (board.config as DashboardConfig).panels[0]?.cards?.[0];
    expect(card).toMatchObject({ label: "Đã đổi", source: { item: "items", preset: "retired" } });
    const list = mergeConfig("catalog", catalog, [
      { kind: "label", target: "code", value: "Mã mới" },
      { kind: "hidden", target: "status", value: true },
    ]);
    expect((list.config as CatalogConfig).presets).toEqual(catalog.presets);
  });
});

describe("thẻ số trỏ về bản ghi nguồn", () => {
  it("con số là liên kết tới danh sách với điều kiện; chữ của thẻ không đổi; thẻ không khai source không có liên kết", () => {
    const html = render(<DashboardPanel config={dashboard} app="example" />, "/apps/example/reports", ["user"]);
    expect(html).toContain('href="/apps/example/items?preset=retired"');
    expect(html).toContain('aria-label="Ngừng dùng: 3, xem danh sách"');
    expect(html.match(/href="\/apps\/example\/items/g)).toHaveLength(1);
  });

  it("không có liên kết khi mục danh mục không trên menu của người xem", () => {
    const menu = [item("reports", "dashboard", dashboard)];
    const html = render(
      <DashboardPanel config={dashboard} app="example" />,
      "/apps/example/reports",
      ["user"],
      [],
      menu,
    );
    expect(html).not.toContain("preset=");
  });

  it("không có liên kết khi khối đã lọc theo dòng đang xem: số chỉ đếm dòng đó, danh sách thì không", () => {
    const place: BlockPlace = {
      app: "example",
      item: "reports",
      record: { app: "example", item: "items", source: "app_example_items", key: "id", id: "7", row: {} },
      attach: { source: "app_example_totals", column: "item_id" },
    };
    const node = (
      <BlockContext value={place}>
        <DashboardPanel config={dashboard} app="example" />
      </BlockContext>
    );
    expect(render(node, "/apps/example/items/7", ["user"])).not.toContain("preset=");
  });
});

describe("danh sách mở bằng điều kiện", () => {
  it("hiện nhãn có nút bỏ, gửi vai trò của điều kiện, dòng vẫn dẫn tới chi tiết khi vai trò là user", () => {
    const sent: Sent[] = [];
    const html = render(<PackagePage />, "/apps/example/items?preset=retired", ["user"], sent);
    expect(html).toContain("Đang xem: Đối tượng ngừng dùng");
    expect(html).toContain("Bỏ điều kiện, xem cả danh sách");
    expect(html).toContain('href="/apps/example/items/7"');
    expect(sent.map((entry) => entry.role)).toContain("user");
  });

  it("vai trò khác user: gửi vai trò đó, chỉ dạng bảng, dòng không dẫn tới chi tiết và nhãn nói vì sao", () => {
    const sent: Sent[] = [];
    const html = render(<PackagePage />, "/apps/example/items?preset=orphan", ["user", "manager"], sent);
    expect(sent).toContainEqual({
      role: "manager",
      variables: expect.objectContaining({ where: { _and: [{ _not: { owners: {} } }] } }),
    });
    expect(html).toContain("A-7");
    expect(html).not.toContain('href="/apps/example/items/7"');
    expect(html).not.toContain("Kiểu hiển thị");
    expect(html).toContain("không mở chi tiết từ đây");
  });

  it("token thiếu vai trò của điều kiện: không đọc danh sách, không xuất, báo và cho bỏ điều kiện", () => {
    const sent: Sent[] = [];
    const html = render(<PackagePage />, "/apps/example/items?preset=orphan", ["user"], sent);
    expect(html).toContain("Không mở được danh sách");
    expect(html).toContain("Bỏ điều kiện, xem cả danh sách");
    expect(html).not.toContain("A-7");
    expect(sent.filter((entry) => entry.role === "manager")).toEqual([]);
  });
});

describe("vai trò đọc của danh mục", () => {
  const ranked: CatalogConfig = { ...catalog, role: ["manager", "tenant_admin", "user"] };
  const menu = [item("items", "catalog", ranked)];
  // Câu đọc dòng của danh mục có biến; câu đọc tên đơn vị của đầu trang thì không, và không thuộc danh mục.
  const reads = (sent: Sent[]) => sent.filter((entry) => Object.keys(entry.variables as object).length > 0);

  it("vai trò đầu tiên token có; danh mục không khai role đọc bằng vai trò mặc định như trước", () => {
    expect(readRole(ranked, ["user", "manager"])).toBe("manager");
    expect(readRole(ranked, ["user", "tenant_admin"])).toBe("tenant_admin");
    expect(readRole(ranked, ["user"])).toBe("user");
    expect(readRole(ranked, ["rollup_reader"])).toBeUndefined();
    expect(readRole(catalog, [])).toBe("user");
    expect(presetProblems({ ...catalog, role: ["manager", "X-1"] })).toEqual(['vai trò đọc "X-1" không hợp lệ']);
  });

  it("lãnh đạo đọc danh sách và chi tiết bằng manager, dòng vẫn dẫn tới chi tiết; cán bộ không gửi header vai trò", () => {
    const head: Sent[] = [];
    const list = render(<PackagePage />, "/apps/example/items", ["user", "manager"], head, menu);
    expect(head.map((entry) => entry.role)).toContain("manager");
    expect(list).toContain('href="/apps/example/items/7"');
    const detail: Sent[] = [];
    render(<PackagePage />, "/apps/example/items/7", ["user", "manager"], detail, menu);
    expect(reads(detail).length).toBeGreaterThan(0);
    expect(reads(detail).every((entry) => entry.role === "manager")).toBe(true);
    const clerk: Sent[] = [];
    render(<PackagePage />, "/apps/example/items", ["user"], clerk, menu);
    expect(reads(clerk).length).toBeGreaterThan(0);
    expect(reads(clerk).every((entry) => entry.role === undefined)).toBe(true);
  });

  it("điều kiện có tên cùng vai trò đọc của danh mục thì dòng dẫn tới chi tiết", () => {
    const html = render(<PackagePage />, "/apps/example/items?preset=orphan", ["user", "manager"], [], menu);
    expect(html).toContain('href="/apps/example/items/7"');
    expect(html).not.toContain("không mở chi tiết từ đây");
  });

  it("token không có vai trò nào trong danh sách: không đọc, báo vì sao", () => {
    const sent: Sent[] = [];
    const html = render(<PackagePage />, "/apps/example/items", ["rollup_reader"], sent, menu);
    expect(html).toContain("không có vai trò được đọc danh mục này");
    expect(html).not.toContain("A-7");
    expect(reads(sent)).toEqual([]);
  });
});
