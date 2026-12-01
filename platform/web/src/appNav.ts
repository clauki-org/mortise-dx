// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Ô chuyển app và thanh bên theo app đang mở (ADR 0078): danh sách app lấy từ menu đã lọc (menu.ts), app hiện tại
// suy từ đường dẫn, mục của app chia nhóm theo loại thành phần, và nút tạo mới trỏ tới biểu mẫu của gói. Phần vẽ ở
// AppSwitcher.tsx, Shell.tsx và CreateActions.tsx. Không có React và không có tên gói hay chữ của lĩnh vực nào: tên
// app đọc từ bảng, tên nhóm là tên loại thành phần của Tầng 2.

import { itemPath, type MenuGroup, type MenuIcon, type MenuItem, type MenuLink, menuIcon, packageGroups } from "./menu";

// Mô tả ngắn của gói (`description` trong app.yaml) cho ô chuyển app. Truy vấn riêng với menu: view lỗi hay chưa cấp
// quyền thì ô chuyển app chỉ hiện tên, menu vẫn chạy. Danh sách app vẫn dựng từ menu, vì menu đã lọc vai trò và gói tắt.
export const APP_DESCRIPTIONS_QUERY = "query { platform_apps_by_tenant { app description } }";
export type AppDescriptionsData = { platform_apps_by_tenant: { app: string; description: string | null }[] };

/** Một app trên ô chuyển app: mở app là mở mục đầu tiên trên menu của nó. */
export type AppEntry = { app: string; name: string; description: string | null; to: string; icon: MenuIcon | null };

// Loại thành phần thành nhóm trên thanh bên, theo thứ tự hiện. Trang tổng quan đứng đầu vì là lối vào của app; loại
// không có ở đây (biểu mẫu còn trên menu, bảng việc, luật) vào nhóm cuối để không mục nào biến mất khỏi menu.
const KIND_GROUPS: { label: string; components: string[] }[] = [
  { label: "Trang", components: ["page"] },
  { label: "Danh mục", components: ["catalog"] },
  { label: "Theo dõi", components: ["cases"] },
  { label: "Bảng điều hành", components: ["dashboard"] },
  { label: "Báo cáo", components: ["report"] },
  { label: "Bản đồ", components: ["map"] },
  { label: "Trợ lý", components: ["assistant"] },
  { label: "Biểu mẫu", components: ["form"] },
];
const OTHER_GROUP = "Khác";

export const kindOf = (component: string) =>
  KIND_GROUPS.find((group) => group.components.includes(component))?.label ?? OTHER_GROUP;
const kindRank = (label: string) => {
  const index = KIND_GROUPS.findIndex((group) => group.label === label);
  return index < 0 ? KIND_GROUPS.length : index;
};

/** Mục lên menu của một app, theo thứ tự sau phần chỉnh: bỏ khối, biểu mẫu đã đưa thành nút và mục org đã ẩn. */
const menuEntries = (items: MenuItem[], app: string) =>
  items.filter((entry) => entry.app === app && !entry.hidden && entry.on_menu !== false);

/**
 * Nhóm của app trên thanh bên, mỗi loại thành phần một nhóm. Trong nhóm giữ thứ tự của gói sau phần chỉnh thứ tự
 * (ADR 0060), nên đưa mục lên, xuống ở chế độ Chỉnh sửa vẫn đổi chỗ giữa các mục cùng loại.
 */
export function kindGroups(items: MenuItem[], app: string): MenuGroup[] {
  const groups = new Map<string, MenuLink[]>();
  for (const entry of menuEntries(items, app)) {
    const label = kindOf(entry.component);
    groups.set(label, [
      ...(groups.get(label) ?? []),
      { to: itemPath(entry), label: entry.label, icon: menuIcon(entry.icon) },
    ]);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => kindRank(a) - kindRank(b))
    .map(([label, links]) => ({ id: `${app}:${label}`, label, links, collapsible: false }));
}

/**
 * Vị trí (trong thứ tự chung của gói) của các mục cùng nhóm loại với mục ở `index`. Chế độ Chỉnh sửa đưa mục lên,
 * xuống tới mục cùng nhóm kề bên: đổi chỗ với mục khác loại thì thanh bên không thấy đổi, vì hai mục ở hai nhóm.
 */
export function kindPositions(components: string[], index: number): number[] {
  const kind = kindOf(components[index] ?? "");
  return components.flatMap((component, at) => (kindOf(component) === kind ? [at] : []));
}

/**
 * App trên ô chuyển app: gói có ít nhất một mục lên menu, theo thứ tự của menu (nhóm mẫu của lõi đứng cuối). Mô tả
 * đọc riêng (`descriptions`); thiếu thì chỉ có tên. Mở app là mở mục đầu tiên theo thứ tự trên thanh bên.
 */
export function appEntries(items: MenuItem[], descriptions: Map<string, string>): AppEntry[] {
  const groups = packageGroups(items);
  const ordered = [...groups.filter((g) => !g.collapsible), ...groups.filter((g) => g.collapsible)];
  return ordered.flatMap((group) => {
    const first = kindGroups(items, group.id)[0]?.links[0];
    if (!first) return [];
    const description = descriptions.get(group.id) || null;
    return [{ app: group.id, name: group.label, description, to: first.to, icon: first.icon }];
  });
}

/** Mã app trong đường dẫn /apps/<app>/...; trang dùng chung (trang chủ, việc của tôi) không có. */
export function appFromPath(pathname: string): string | null {
  const match = /^\/apps\/([^/]+)/.exec(pathname);
  if (!match?.[1]) return null;
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return null;
  }
}

/**
 * App mà thanh bên hiện: app trong đường dẫn, không có thì app mở gần nhất. App phải còn trên ô chuyển app: gói vừa
 * bị tắt hay mục dành cho vai trò khác thì thanh bên không giữ menu của nó.
 */
export function shownApp(pathname: string, last: string | null, apps: AppEntry[]): string | null {
  const wanted = appFromPath(pathname) ?? last;
  return apps.some((entry) => entry.app === wanted) ? wanted : null;
}

/** Nhóm của thanh bên: mục dùng chung luôn đứng đầu, rồi nhóm của app đang hiện (nếu có). */
export const sidebarGroups = (shared: MenuGroup, items: MenuItem[], app: string | null): MenuGroup[] =>
  app ? [shared, ...kindGroups(items, app)] : [shared];

/** Nút tạo mới mà gói khai (`actions` của danh sách, trang, theo dõi hồ sơ): mở biểu mẫu `form` của chính gói. */
export type CreateAction = { form: string; label: string };

/**
 * Nút hiện được: biểu mẫu có trong menu người xem đọc được (đã lọc theo vai trò) và org không ẩn nó (ADR 0060). Mục
 * thiếu thì không có nút, như mục menu dành cho vai trò khác thì không có trên menu.
 */
export function createLinks(items: MenuItem[], app: string, actions: CreateAction[] | undefined) {
  return (actions ?? []).flatMap((action) => {
    const entry = items.find((e) => e.app === app && e.item === action.form && e.component === "form");
    return entry && !entry.hidden ? [{ to: itemPath(entry), label: action.label }] : [];
  });
}
