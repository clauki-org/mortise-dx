// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nhãn của điều kiện có tên đang áp trên danh sách ngoài cùng (ADR 0072), đặt giữa tiêu đề và ô tìm: người xem biết
// danh sách đang chỉ có các dòng tạo nên một con số, và bỏ được điều kiện để về cả danh sách. Điều kiện chọn ở
// catalogPresets.ts; Catalog.tsx quyết định có đọc danh sách không. Ở đây không có tên bảng hay chữ của lĩnh vực nào.

import { Alert, Button, Group, Paper, Text } from "@mantine/core";
import type { Drill } from "./catalogPresets";

type Props = {
  drill: Drill;
  /** Token có vai trò của điều kiện; không có thì danh sách không đọc, nhãn báo vì sao */
  allowed: boolean;
  /** Dòng không dẫn tới chi tiết, vì danh sách đọc bằng vai trò khác vai trò của màn hình chi tiết */
  unlinked: boolean;
  onClear: () => void;
};

/** Token không có vai trò nào trong `role` của danh mục: không đọc bằng vai trò khác thay thế, báo vì sao. */
export function NoReadRole({ title }: { title: string }) {
  return (
    <Alert color="yellow" title={`Không mở được "${title}"`}>
      <Text size="sm">Tài khoản đang đăng nhập không có vai trò được đọc danh mục này.</Text>
    </Alert>
  );
}

export function CatalogPreset({ drill, allowed, unlinked, onClear }: Props) {
  const clear = (
    <Button variant="light" size="xs" onClick={onClear}>
      Bỏ điều kiện, xem cả danh sách
    </Button>
  );
  if (!allowed) {
    // Không đọc bằng vai trò mặc định thay thế: danh sách khi đó có ít dòng hơn mà vẫn mang nhãn của con số.
    return (
      <Alert color="yellow" title={`Không mở được danh sách "${drill.label}"`}>
        <Text size="sm" mb="xs">
          Danh sách này chỉ dành cho tài khoản thấy mọi dòng của đơn vị. Tài khoản đang đăng nhập không có quyền đó.
        </Text>
        {clear}
      </Alert>
    );
  }
  return (
    <Paper withBorder radius="md" p="sm" role="group" aria-label="Điều kiện đang áp">
      <Group justify="space-between" gap="sm">
        <div>
          <Text size="sm" fw={600}>
            Đang xem: {drill.label}
          </Text>
          {unlinked && (
            <Text size="sm">
              Danh sách đọc mọi dòng của đơn vị nên không mở chi tiết từ đây; bỏ điều kiện để mở dòng được giao cho bạn.
            </Text>
          )}
        </div>
        {clear}
      </Group>
    </Paper>
  );
}
