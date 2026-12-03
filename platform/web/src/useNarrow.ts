// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình hẹp (dưới cỡ `sm` của theme, cùng mốc thanh bên thu vào nút menu ở Shell.tsx). Danh mục (CatalogTable.tsx),
// nhật ký (AuditPage.tsx) và thanh trên đổi cách vẽ theo cờ này, vì bảng nhiều cột không vừa bề ngang điện thoại.

import { getBreakpointValue, useMantineTheme } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";

export function useNarrow(): boolean {
  const { breakpoints } = useMantineTheme();
  // Đọc ngay lúc vẽ lần đầu, không đợi effect: đợi thì điện thoại thấy bảng rồi mới nhảy sang thẻ. Ngoài trình duyệt
  // (kiểm thử dựng HTML) không có matchMedia nên là màn hình rộng, giữ cách vẽ mà các bài kiểm đang đọc.
  const px = getBreakpointValue("sm", breakpoints) - 0.1;
  return useMediaQuery(`(max-width: ${px}px)`, undefined, { getInitialValueInEffect: false });
}
