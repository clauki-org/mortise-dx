// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nút tạo mới trên đầu danh sách, trang và trang theo dõi hồ sơ (`actions` trong cấu hình, ADR 0078): mỗi nút là liên
// kết tới một biểu mẫu của chính gói, biểu mẫu đã ra khỏi menu nhưng vẫn mở được theo địa chỉ. Nút chỉ hiện khi
// người xem đọc được mục biểu mẫu (appNav.ts createLinks), như mục menu dành cho vai trò khác thì không có trên menu.

import { Button, Group } from "@mantine/core";
import { IconPlus } from "@tabler/icons-react";
import { Link } from "react-router";
import { type CreateAction, createLinks } from "./appNav";
import { usePackageMenu } from "./PackagePage";

export function CreateActions({ app, actions }: { app: string; actions: CreateAction[] | undefined }) {
  const { items } = usePackageMenu();
  const links = createLinks(items, app, actions);
  if (links.length === 0) return null;
  return (
    <Group gap="xs">
      {links.map((link) => (
        <Button key={link.to} component={Link} to={link.to} leftSection={<IconPlus size={16} aria-hidden="true" />}>
          {link.label}
        </Button>
      ))}
    </Group>
  );
}
