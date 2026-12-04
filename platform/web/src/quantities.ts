// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nhãn tiếng Việt và đơn vị của các đại lượng đo mà thiết bị thường gửi, cho màn hình "Số đo thiết bị" và khối thiết
// bị trên trang chi tiết (DevicesPage.tsx, ADR 0105). Đây là đại lượng vật lý chung, không phải từ của nghiệp vụ nào,
// nên nằm ở Tầng 2. Tên không có trong bảng hiện nguyên như thiết bị gửi: thiết bị mới vẫn đọc được, chỉ thiếu nhãn.
// Cùng nhãn, đơn vị với bộ giả lập (devices/simulator/rhythm.py), để hai màn hình nói cùng một chữ.

export type Quantity = { label: string; unit: string };

const QUANTITIES: Record<string, Quantity> = {
  temperature: { label: "Nhiệt độ", unit: "°C" },
  humidity: { label: "Độ ẩm", unit: "%" },
  energy: { label: "Điện năng", unit: "kWh" },
  power: { label: "Công suất", unit: "kW" },
  occupied: { label: "Có người", unit: "" },
};

export const quantityOf = (name: string): Quantity | undefined => QUANTITIES[name];

/** Nhãn của một số đo cho người đọc; tên lạ giữ nguyên. */
export const quantityLabel = (name: string): string => QUANTITIES[name]?.label ?? name;
