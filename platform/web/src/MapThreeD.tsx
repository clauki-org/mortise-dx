// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần giao diện của chế độ 3D trên trang bản đồ (ADR 0114): nút chuyển 2D, 3D ở đầu trang, dòng chú giải nói khối
// nghĩa là gì, nút xoay và dòng chỉ cách xoay trên khung. MapPanel.tsx và MapCanvas.tsx đặt chúng khi có ít nhất một
// điểm thành khối; khối dựng ở useMapBlocks.ts.

import { ActionIcon, Group, SegmentedControl, Text, Tooltip } from "@mantine/core";
import { IconFocus2, IconRotate2, IconRotateClockwise2 } from "@tabler/icons-react";
import type { Map as MapLibre } from "maplibre-gl";
import type { Extrude } from "./mapBlocks";
import type { Parts } from "./mapBuildings";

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

const lower = (text: string) => text.toLocaleLowerCase("vi");

/**
 * Chú giải của lớp có thành phần: nói mỗi khối, mỗi lớp của khối là gì theo nhãn của gói, và nói rõ hình là sơ đồ,
 * để người xem không đọc khối như hình công trình có thật (ADR 0114).
 */
export function PartsLegend({ parts }: { parts: Parts }) {
  return (
    <Text size="sm">
      Khi xem 3D, mỗi {lower(parts.label)} là một khối, mỗi {lower(parts.level_label)} là một lớp có dải sẫm; khối nằm
      trên nền chung của điểm. Hình chỉ là sơ đồ dựng từ số liệu đã khai, không phải hình dáng hay kích thước thật.
    </Text>
  );
}

// Mỗi lần bấm xoay một phần tám vòng: đủ khác để thấy mặt bên kia của khối, tám lần là về hướng cũ.
const TURN = 45;

/**
 * Nút xoay và nút về toàn cảnh, đè lên góc trên bên trái của khung. Kéo chuột phải đã xoay được nhưng ít người biết;
 * nút cho người chỉ dùng bàn phím hay chuột một nút cũng xoay được.
 */
export function CameraButtons({ map, onOverview }: { map: MapLibre; onOverview: () => void }) {
  const turn = (degrees: number) => map.easeTo({ bearing: map.getBearing() + degrees, duration: 400 });
  const buttons = [
    { label: "Xoay trái", icon: IconRotate2, action: () => turn(-TURN) },
    { label: "Xoay phải", icon: IconRotateClockwise2, action: () => turn(TURN) },
    { label: "Xem toàn bộ các điểm", icon: IconFocus2, action: onOverview },
  ];
  return (
    <Group gap={4} pos="absolute" top={10} left={10} style={{ zIndex: 2 }}>
      {buttons.map(({ label, icon: Icon, action }) => (
        <Tooltip key={label} label={label}>
          <ActionIcon variant="default" size="lg" aria-label={label} onClick={action}>
            <Icon size={18} stroke={1.8} />
          </ActionIcon>
        </Tooltip>
      ))}
    </Group>
  );
}

/** `parts`: có điểm mang thành phần bên trong, bấm khối thì danh sách của nó hiện dưới bản đồ. */
export function RotateHint({ parts }: { parts: boolean }) {
  return (
    <Text size="xs" c="dimmed" px="sm" pb="xs">
      Xoay, nghiêng: kéo bằng chuột phải, hay giữ Ctrl rồi kéo; trên màn hình cảm ứng dùng hai ngón tay.
      {parts && " Bấm một khối để xem chi tiết bên dưới bản đồ."}
    </Text>
  );
}
