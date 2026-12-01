// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử nhóm "Hồ sơ" và "Văn bản" của trang tìm chung (ADR 0093): chỗ có tài liệu đính kèm lấy từ menu, tệp tìm qua
// hàm tìm của bảng nối (không qua platform_file_texts), đường tới tệp đi qua dòng cha bằng quyền người xem, tệp không có
// chỗ mở được thì bị bỏ, và hồ sơ trỏ đúng mục theo dõi.

import { describe, expect, it } from "vitest";
import type { CaseSummary } from "./cases";
import type { CatalogNode } from "./catalog";
import type { MenuItem } from "./menu";
import { caseEntries, casePath, caseProcesses } from "./searchCases";
import {
  type Fetch,
  type FileResult,
  filePlaces,
  fileSearchQuery,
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

/** Hasura giả: bảng -> dòng người xem đọc được; lọc theo `_in` của biến where như Hasura, hàm tìm trả nguyên bảng. */
function hasura(tables: Record<string, Row[]>): Fetch {
  return async (query, variables) => {
    const table = /rows: (\w+)\(/.exec(query)?.[1] ?? "";
    if (table.endsWith("_file_search")) return tables[table] ?? [];
    const where = variables.where as Record<string, { _in: unknown[] }>;
    const [column, condition] = Object.entries(where)[0] as [string, { _in: unknown[] }];
    return (tables[table] ?? []).filter((row) => condition._in.includes(row[column]));
  };
}

/** Dòng nối mà hàm tìm trả: cột tệp, khóa dòng chứa tệp, và tệp qua quan hệ file_text. */
const link = (id: string, documentId: number): Row => ({
  file_id: id,
  document_id: documentId,
  file_text: { file_id: id, name: `${id}.pdf`, status: "done" },
});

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
      app_x_documents: [{ id: 7, folder_code: "chung/a" }],
      app_x_folders: [{ code: "chung/a" }],
    });
    const [place] = filePlaces([entry({})]);
    const paths = await placePaths(place as never, [link("f1", 7)], read);
    expect(paths.get("f1")).toBe("/apps/x/folders/chung%2Fa/documents/7");
  });

  it("drops a file whose parent row the viewer cannot read", async () => {
    // Thư mục riêng của người khác: Hasura trả dòng nối nhưng không trả dòng tài liệu.
    const read = hasura({ app_x_documents: [] });
    const [place] = filePlaces([entry({})]);
    expect((await placePaths(place as never, [link("f1", 7)], read)).size).toBe(0);
  });
});

describe("placePaths at the outer level", () => {
  const register = entry({
    item: "register",
    config: { source: "app_x_documents", fields: [], list: { columns: ["title"] }, detail: { documents } },
  });

  it("checks the record itself even when the link row is visible", async () => {
    // Bảng nối cho đọc rộng hơn bảng của dòng: dòng nối có, dòng chứa tệp thì người xem không đọc được.
    const read = hasura({ app_x_documents: [] });
    const [place] = filePlaces([register]);
    expect((await placePaths(place as never, [link("f1", 7)], read)).size).toBe(0);
  });

  it("links to the record when both rows are visible", async () => {
    const read = hasura({ app_x_documents: [{ id: 7 }] });
    const [place] = filePlaces([register]);
    expect((await placePaths(place as never, [link("f1", 7)], read)).get("f1")).toBe("/apps/x/register/7");
  });
});

describe("withSnippets", () => {
  const file: FileResult = { file_id: "f1", name: "a.pdf", status: "done", path: "/p", place: "Ổ đĩa", documents };

  it("asks snippets only for the shown files, through their link table", async () => {
    let asked: unknown;
    let text = "";
    const read: Fetch = async (query, variables) => {
      asked = variables.where;
      text = query;
      return [{ file_text: { file_id: "f1", snippet: "… Trường mầm non …" } }];
    };
    const result = await withSnippets([file], "truong", read);
    expect(asked).toEqual({ file_id: { _in: ["f1"] } });
    expect(text).toContain("rows: app_x_document_files(where: $where) { file_text {");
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
  it("searches through the link table function, never the platform table", () => {
    const query = fileSearchQuery(documents);
    expect(query).toContain("rows: app_x_document_files_file_search(args: { q: $q }, limit: $limit)");
    expect(query).not.toContain("platform_file_texts");
    expect(query).not.toContain("pages");
  });

  it("keeps search order, drops files without a place and cuts to the limit", async () => {
    const read = hasura({
      app_x_document_files_file_search: [link("f1", 9), link("f4", 1), link("f2", 1), link("f3", 1)],
      app_x_documents: [{ id: 1, folder_code: "mo" }],
      app_x_folders: [{ code: "mo" }],
    });
    const result = await placedFiles(filePlaces([entry({})]), "q", read, 2);
    expect(result.files.map((file) => file.file_id)).toEqual(["f4", "f2"]);
    expect(result.files[0]?.place).toBe("Ổ đĩa");
    expect(result.failed).toEqual([]);
  });

  it("searches a link table shared by two places once", async () => {
    const searched: string[] = [];
    const tables = hasura({
      app_x_document_files_file_search: [link("f1", 1)],
      app_x_documents: [{ id: 1, folder_code: "mo" }],
      app_x_folders: [{ code: "mo" }],
    });
    const read: Fetch = async (query, variables) => {
      if (query.includes("_file_search")) searched.push(query);
      return tables(query, variables);
    };
    const result = await placedFiles(filePlaces([entry({}), entry({ item: "again" })]), "q", read, 10);
    expect(searched).toHaveLength(1);
    expect(result.files.map((file) => file.file_id)).toEqual(["f1"]);
  });

  it("reports a place whose search failed without losing the others", async () => {
    const other = { ...documents, source: "app_y_document_files" };
    const broken = entry({
      item: "broken",
      label: "Hỏng",
      config: { source: "app_y_items", fields: [], list: { columns: ["name"] }, detail: { documents: other } },
    });
    const ok = hasura({
      app_x_document_files_file_search: [link("f1", 1)],
      app_x_documents: [{ id: 1, folder_code: "mo" }],
      app_x_folders: [{ code: "mo" }],
    });
    const read: Fetch = async (query, variables) => {
      if (query.includes("app_y_document_files_file_search")) throw new Error("gói chưa cài lại");
      return ok(query, variables);
    };
    const result = await placedFiles(filePlaces([broken, entry({})]), "q", read, 10);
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
