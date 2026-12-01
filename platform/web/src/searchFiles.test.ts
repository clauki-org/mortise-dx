// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử nhóm "Hồ sơ" và "Văn bản" của trang tìm chung (ADR 0093): chỗ có tài liệu đính kèm lấy từ menu, đường tới
// tệp đi qua dòng cha bằng quyền người xem, tệp không có chỗ mở được thì bị bỏ, và hồ sơ trỏ đúng mục theo dõi.

import { describe, expect, it } from "vitest";
import type { CaseSummary } from "./cases";
import type { CatalogNode } from "./catalog";
import type { MenuItem } from "./menu";
import { caseEntries, casePath, caseProcesses } from "./searchCases";
import {
  type Fetch,
  type FileHit,
  type FileResult,
  filePlaces,
  placedFiles,
  placePaths,
  type Row,
  withSnippets,
} from "./searchFiles";

const documents = { title: "Bản tệp", source: "app_x_document_files", via: "document_id", file: "file_id" };
const folders: CatalogNode = {
  source: "app_x_folders",
  key: "code",
  fields: [],
  list: { columns: ["name"] },
  detail: {
    children: [
      {
        id: "documents",
        label: "Tài liệu",
        via: "folder_code",
        source: "app_x_documents",
        fields: [],
        list: { columns: ["title"] },
        detail: { documents },
      },
    ],
  },
};

const entry = (overrides: Partial<MenuItem>): MenuItem => ({
  app: "x",
  app_name: "X",
  item: "folders",
  label: "Ổ đĩa",
  component: "catalog",
  config: folders,
  roles: null,
  icon: null,
  on_menu: true,
  ...overrides,
});

/** Hasura giả: bảng -> dòng người xem đọc được; lọc theo `_in` của biến where như Hasura. */
function hasura(tables: Record<string, Row[]>): Fetch {
  return async (query, variables) => {
    const table = /rows: (\w+)\(/.exec(query)?.[1] ?? "";
    const where = variables.where as Record<string, { _in: unknown[] }>;
    const [column, condition] = Object.entries(where)[0] as [string, { _in: unknown[] }];
    return (tables[table] ?? []).filter((row) => condition._in.includes(row[column]));
  };
}

const hit = (id: string): FileHit => ({ file_id: id, name: `${id}.pdf`, status: "done" });

describe("filePlaces", () => {
  it("finds documents nested in children and skips hidden items and other components", () => {
    const places = filePlaces([entry({}), entry({ item: "hidden", hidden: true }), entry({ component: "form" })]);
    expect(places).toHaveLength(1);
    expect(places[0]?.chain.map((node) => node.source)).toEqual(["app_x_folders", "app_x_documents"]);
  });
});

describe("placePaths", () => {
  it("walks from the link row up to the outer record", async () => {
    const read = hasura({
      app_x_document_files: [{ file_id: "f1", document_id: 7 }],
      app_x_documents: [{ id: 7, folder_code: "chung/a" }],
      app_x_folders: [{ code: "chung/a" }],
    });
    const [place] = filePlaces([entry({})]);
    const paths = await placePaths(place as never, ["f1"], read);
    expect(paths.get("f1")).toBe("/apps/x/folders/chung%2Fa/documents/7");
  });

  it("drops a file whose parent row the viewer cannot read", async () => {
    // Thư mục riêng của người khác: Hasura trả dòng nối nhưng không trả dòng tài liệu.
    const read = hasura({ app_x_document_files: [{ file_id: "f1", document_id: 7 }], app_x_documents: [] });
    const [place] = filePlaces([entry({})]);
    expect((await placePaths(place as never, ["f1"], read)).size).toBe(0);
  });
});

describe("placePaths at the outer level", () => {
  const register = entry({
    item: "register",
    config: { source: "app_x_documents", fields: [], list: { columns: ["title"] }, detail: { documents } },
  });

  it("checks the record itself even when the link row is visible", async () => {
    // Bảng nối cho đọc rộng hơn bảng của dòng: dòng nối có, dòng chứa tệp thì người xem không đọc được.
    const read = hasura({ app_x_document_files: [{ file_id: "f1", document_id: 7 }], app_x_documents: [] });
    const [place] = filePlaces([register]);
    expect((await placePaths(place as never, ["f1"], read)).size).toBe(0);
  });

  it("links to the record when both rows are visible", async () => {
    const read = hasura({
      app_x_document_files: [{ file_id: "f1", document_id: 7 }],
      app_x_documents: [{ id: 7 }],
    });
    const [place] = filePlaces([register]);
    expect((await placePaths(place as never, ["f1"], read)).get("f1")).toBe("/apps/x/register/7");
  });
});

describe("withSnippets", () => {
  const file: FileResult = { file_id: "f1", name: "a.pdf", status: "done", path: "/p", place: "Ổ đĩa" };

  it("asks snippets only for the shown files", async () => {
    let asked: unknown;
    const read: Fetch = async (_query, variables) => {
      asked = variables.ids;
      return [{ file_id: "f1", snippet: "… Trường mầm non …" }];
    };
    const result = await withSnippets([file], "truong", read);
    expect(asked).toEqual(["f1"]);
    expect(result).toEqual({ files: [{ ...file, snippet: "… Trường mầm non …" }], failed: false });
  });

  it("keeps the files and reports when snippets cannot be read", async () => {
    const read: Fetch = async () => {
      throw new Error("lỗi mạng");
    };
    expect(await withSnippets([file], "truong", read)).toEqual({ files: [file], failed: true });
  });
});

describe("placedFiles", () => {
  it("keeps search order, drops files without a place and cuts to the limit", async () => {
    const read = hasura({
      app_x_document_files: [
        { file_id: "f2", document_id: 1 },
        { file_id: "f3", document_id: 1 },
        { file_id: "f4", document_id: 1 },
      ],
      app_x_documents: [{ id: 1, folder_code: "mo" }],
      app_x_folders: [{ code: "mo" }],
    });
    const result = await placedFiles([hit("f1"), hit("f4"), hit("f2"), hit("f3")], filePlaces([entry({})]), read, 2);
    expect(result.files.map((file) => file.file_id)).toEqual(["f4", "f2"]);
    expect(result.files[0]?.place).toBe("Ổ đĩa");
    expect(result.failed).toEqual([]);
  });

  it("reports a place whose query failed without losing the others", async () => {
    const broken = entry({ item: "broken", label: "Hỏng", config: { ...folders, source: "app_y_folders" } });
    const ok = hasura({
      app_x_document_files: [{ file_id: "f1", document_id: 1 }],
      app_x_documents: [{ id: 1, folder_code: "mo" }],
      app_x_folders: [{ code: "mo" }],
    });
    let calls = 0;
    const read: Fetch = async (query, variables) => {
      calls += 1;
      if (calls === 1) throw new Error("chưa đăng ký bảng");
      return ok(query, variables);
    };
    const result = await placedFiles([hit("f1")], filePlaces([broken, entry({})]), read, 10);
    expect(result.failed).toEqual(["Hỏng"]);
    expect(result.files.map((file) => file.file_id)).toEqual(["f1"]);
  });
});

describe("search cases", () => {
  const tracking = entry({ item: "track", component: "cases", config: { title: "Theo dõi", processes: ["req"] } });
  const summary: CaseSummary = {
    id: "p/1",
    process: "req",
    started: "2026-12-01T00:00:00Z",
    ended: null,
    outcome: null,
    outcomeName: null,
    current: [],
    variables: {},
  };

  it("takes processes from visible tracking items and links to the case page", () => {
    const entries = caseEntries([tracking, entry({}), { ...tracking, item: "hidden", hidden: true }]);
    expect(entries.map((candidate) => candidate.item)).toEqual(["track"]);
    expect(caseProcesses(entries)).toEqual(["req"]);
    expect(casePath(entries, summary)).toBe("/apps/x/track/p%2F1");
    expect(casePath(entries, { ...summary, process: "other" })).toBeUndefined();
  });
});
