// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Ô chuyển app và thanh bên theo app đang mở (ADR 0078): danh sách app lấy từ menu đã lọc (menu.ts), app hiện tại
// suy từ đường dẫn, mục của app chia nhóm theo loại thành phần, và nút tạo mới trỏ tới biểu mẫu của gói. Phần vẽ ở
// AppSwitcher.tsx, Shell.tsx và CreateActions.tsx. Không có React và không có tên gói hay chữ của lĩnh vực nào: tên
// app đọc từ bảng, tên nhóm là tên loại thành phần của Tầng 2.

import { itemPath, type MenuGroup, type MenuItem, type MenuLink, menuIcon, packageGroups } from "./menu";
import { APP_ICONS, type AppIcon } from "./welcome";

/**
 * Một app trên ô chuyển app: mở app là mở mục đầu tiên trên menu của nó. Biểu tượng là của gói (`icon` trong
 * app.yaml), không phải của mục đầu: mục đầu của nhiều gói cùng là trang tổng quan hay danh sách, nên các app trông
 * giống nhau.
 */
export type AppEntry = { app: string; name: string; to: string; icon?: AppIcon };

/** Biểu tượng của các gói đang bật ở tenant của người xem (platform.app_icons). */
export const APP_ICONS_QUERY = "query { platform_app_icons { app icon } }";
export type AppIconsData = { platform_app_icons: { app: string; icon: string }[] };

/** Mã gói theo biểu tượng; giá trị ngoài danh mục (gói cũ hơn giao diện) bị bỏ, app đó dùng hình chung. */
export function appIcons(data: AppIconsData | undefined): Map<string, AppIcon> {
  const icons = new Map<string, AppIcon>();
  for (const row of data?.platform_app_icons ?? []) {
    const icon = APP_ICONS.find((known) => known === row.icon);
    if (icon) icons.set(row.app, icon);
  }
  return icons;
}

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
 * App trên ô chuyển app: gói có ít nhất một mục lên menu, theo thứ tự của menu (nhóm mẫu của lõi đứng cuối). Mở app là
 * mở mục đầu tiên theo thứ tự trên thanh bên.
 */
export function appEntries(items: MenuItem[], icons: Map<string, AppIcon> = new Map()): AppEntry[] {
  const groups = packageGroups(items);
  const ordered = [...groups.filter((g) => !g.collapsible), ...groups.filter((g) => g.collapsible)];
  return ordered.flatMap((group) => {
    const first = kindGroups(items, group.id)[0]?.links[0];
    if (!first) return [];
    const icon = icons.get(group.id);
    return [{ app: group.id, name: group.label, to: first.to, ...(icon ? { icon } : {}) }];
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

/**
 * Mục của app trên thanh bên: một danh sách liền, xếp theo loại thành phần như kindGroups nhưng không in tên loại. Mỗi
 * loại thường chỉ có một mục, nên in tên loại thì gần như mục nào cũng có một tiêu đề riêng, thanh bên rối mắt; tên
 * mục của gói đã nói nó là gì.
 */
export function appGroup(items: MenuItem[], app: string): MenuGroup | null {
  const links = kindGroups(items, app).flatMap((group) => group.links);
  if (links.length === 0) return null;
  const label = packageGroups(items).find((group) => group.id === app)?.label ?? app;
  return { id: app, label, links, collapsible: false, unlabelled: true };
}

/**
 * Nhóm của thanh bên: mục của app đang hiện (nếu có) ngay dưới ô chuyển app, mục dùng chung cuối cùng. Đổi app thì
 * phần đổi theo nằm sát ô vừa bấm; mục dùng chung đứng giữa thì menu của app bị đẩy xuống cuối, người dùng phải tìm.
 */
export function sidebarGroups(shared: MenuGroup, items: MenuItem[], app: string | null): MenuGroup[] {
  const own = app ? appGroup(items, app) : null;
  return own ? [own, shared] : [shared];
}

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
