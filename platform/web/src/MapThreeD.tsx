// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần giao diện của chế độ 3D trên trang bản đồ (ADR 0114): nút chuyển 2D, 3D ở đầu trang và dòng chú giải nói chiều
// cao của khối nghĩa là gì. MapPanel.tsx đặt chúng khi có ít nhất một điểm thành khối; khối dựng ở useMapBlocks.ts.

import { SegmentedControl, Text } from "@mantine/core";
import type { Extrude } from "./mapBlocks";

const MODES = [
  { value: "2d", label: "2D" },
  { value: "3d", label: "3D" },
];

/**
 * Nhóm nút chọn một: một điểm dừng Tab, phím mũi tên đổi chế độ. Tên nhóm nói rõ hai chế độ, vì "2D", "3D" đọc riêng
 * không cho người dùng trình đọc màn hình biết bản đồ đổi thế nào.
 */
export function ViewSwitch({ threeD, onChange }: { threeD: boolean; onChange: (threeD: boolean) => void }) {
  return (
    <SegmentedControl
      aria-label="Kiểu xem bản đồ: phẳng (2D) hay nổi khối theo số liệu (3D)"
      data={MODES}
      value={threeD ? "3d" : "2d"}
      onChange={(value) => onChange(value === "3d")}
    />
  );
}

/**
 * Chiều cao là số liệu của gói nhân một tỉ lệ, không phải chiều cao thật của công trình: ghi rõ tỉ lệ để người xem
 * không đọc khối như hình công trình.
 */
export function HeightLegend({ extrude }: { extrude: Extrude }) {
  const meters = extrude.meters.toLocaleString("vi-VN");
  return (
    <Text size="sm">
      Chiều cao khối khi xem 3D: {extrude.label}, mỗi đơn vị cao {meters} m trên bản đồ. Chưa có số liệu thì là chấm
      phẳng.
    </Text>
  );
}
