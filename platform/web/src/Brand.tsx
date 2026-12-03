// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Tên và logo của bản cài (branding.ts), dùng ở thanh trên (Shell.tsx); trang chào vẽ tên và logo riêng theo
// welcome.css. Chỉ gồm phần tử inline, để đặt được trong tiêu đề hay đoạn chữ của nơi gọi; ngữ nghĩa (tiêu đề cấp 1
// hay không) do nơi gọi quyết định.

import { Box } from "@mantine/core";
import { useBranding } from "./branding";

// Tên dài hơn chỗ của nơi gọi thì cắt bằng dấu ba chấm thay vì đẩy chuông và nút tài khoản ra ngoài màn hình; chữ đủ
// vẫn nằm trong phần tử nên trình đọc màn hình đọc đủ tên.
const ELLIPSIS = { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 } as const;

// compact: trên màn hình hẹp chỉ hiện tên ngắn, để thanh trên không đẩy nút đăng xuất ra ngoài.
export function Brand({ compact = false }: { compact?: boolean }) {
  const { name, shortName, logo } = useBranding();
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: "var(--mantine-spacing-xs)", maxWidth: "100%" }}>
      {/* Logo đứng cạnh tên nên là ảnh trang trí: alt rỗng để trình đọc màn hình không đọc tên hai lần. */}
      {logo && <img src={logo} alt="" style={{ height: "1.5em", width: "auto", flexShrink: 0 }} />}
      {compact && shortName !== name ? (
        <>
          <Box component="span" visibleFrom="sm" style={ELLIPSIS}>
            {name}
          </Box>
          <Box component="span" hiddenFrom="sm" style={ELLIPSIS}>
            {shortName}
          </Box>
        </>
      ) : (
        <span style={ELLIPSIS}>{name}</span>
      )}
    </span>
  );
}
