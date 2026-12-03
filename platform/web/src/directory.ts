// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Danh bạ người dùng của đơn vị (core.users, ADR 0097) để hiện họ tên thay cho tên đăng nhập hay mã tài khoản. Gói ghi
// tên đăng nhập của người làm (x-hasura-user-name), nhật ký ghi mã tài khoản (sub); danh bạ nối hai thứ đó với tên
// hiển thị. Không tìm thấy (người đã rời đơn vị, danh bạ chưa đồng bộ, đọc lỗi) thì giữ nguyên giá trị đã lưu: hiện ít
// hơn chứ không hiện sai người. Hook đọc danh bạ ở useDirectory.ts.

export type Person = { sub: string; username: string; display_name: string };
export type DirectoryData = { core_users: Person[] };

// Mọi vai trò đọc được danh bạ của đơn vị mình (core/hasura/tables.yaml); không cần vai trò riêng.
export const DIRECTORY_QUERY = "query Directory { core_users { sub username display_name } }";

export type Directory = { byUsername: Map<string, string>; bySub: Map<string, string> };

export const EMPTY_DIRECTORY: Directory = { byUsername: new Map(), bySub: new Map() };

/**
 * Bảng tra tên hiển thị theo tên đăng nhập và theo mã tài khoản; người không có tên hiển thị thì bỏ qua. Kiểm kiểu
 * từng giá trị vì kết quả đến từ mạng: một dòng lạ không được làm hỏng cả bảng đang vẽ.
 */
export function directoryOf(people: Person[] | undefined): Directory {
  const named = (people ?? []).filter(
    (person) =>
      typeof person.display_name === "string" &&
      person.display_name.trim() !== "" &&
      typeof person.username === "string" &&
      typeof person.sub === "string",
  );
  return {
    byUsername: new Map(named.map((person) => [person.username, person.display_name])),
    bySub: new Map(named.map((person) => [person.sub, person.display_name])),
  };
}

/** Họ tên của người có tên đăng nhập này; không có trong danh bạ thì trả lại đúng tên đăng nhập. */
export function personName(directory: Directory, username: unknown): unknown {
  if (typeof username !== "string") return username;
  return directory.byUsername.get(username) ?? username;
}
