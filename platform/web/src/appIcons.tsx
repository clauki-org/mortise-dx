// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Hình cho ý nghĩa biểu tượng của gói (`icon` trong app.yaml) trên thẻ ở trang chào (ADR 0077). Nhập tĩnh từng hình
// như menuIcons.tsx: tra theo tên lúc chạy thì bản build chứa cả bộ hình, và tệp công khai khai được hình bất kỳ.

import {
  IconApps,
  IconBook,
  IconBuilding,
  IconCalendar,
  IconCar,
  IconCash,
  IconChartBar,
  IconChecklist,
  IconClipboardList,
  IconFileText,
  IconFolder,
  IconHeartbeat,
  IconMap2,
  IconNews,
  IconPackage,
  IconTool,
  IconUsers,
  type TablerIcon,
} from "@tabler/icons-react";
import type { AppIcon } from "./welcome";

// Record theo AppIcon: thêm ý nghĩa vào danh mục mà quên hình thì tsc báo.
const APP_ICON_SHAPES: Record<AppIcon, TablerIcon> = {
  building: IconBuilding,
  box: IconPackage,
  checklist: IconChecklist,
  news: IconNews,
  folder: IconFolder,
  tool: IconTool,
  document: IconFileText,
  chart: IconChartBar,
  car: IconCar,
  calendar: IconCalendar,
  users: IconUsers,
  clipboard: IconClipboardList,
  map: IconMap2,
  book: IconBook,
  cash: IconCash,
  heart: IconHeartbeat,
};

/** Hình của thẻ gói, chỉ để nhìn nhanh: aria-hidden vì tên gói đứng ngay cạnh. Gói không khai thì hình chung. */
export function AppIconShape({ icon, size = 24 }: { icon?: AppIcon; size?: number }) {
  const Shape = icon ? APP_ICON_SHAPES[icon] : IconApps;
  return <Shape size={size} stroke={1.75} aria-hidden="true" />;
}
