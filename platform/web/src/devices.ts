// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Đọc thiết bị của đơn vị cho màn hình "Thiết bị" (DevicesPage.tsx, ADR 0105): GET /v1/context/entities bằng token
// người xem, context-api lọc theo tenant trong token (ADR 0012). Ở đây có lời gọi và cách đổi entity NGSI-LD thành
// dòng; không có React để kiểm thử bằng hàm thuần.

import { callApi } from "./api";
import type { Entity } from "./dashboardSources";

/** Số thiết bị hiện tối đa; context-api nhận limit tới 1000, hỏi thêm một để biết còn thiết bị bị bỏ. */
export const DEVICE_LIMIT = 200;

// iot-bridge ghi mỗi thiết bị thành entity loại Device (core/iot-bridge/app/message.py); entity loại khác không do
// thiết bị gửi qua MQTT nên không thuộc màn hình này.
export const DEVICE_PATH = `/v1/context/entities?type=Device&limit=${DEVICE_LIMIT + 1}`;

export type Reading = { name: string; value: unknown; observedAt: string | null };

export type Device = { id: string; name: string; readings: Reading[] };

export const fetchDevices = (token: string | undefined) => callApi<Entity[]>(DEVICE_PATH, token);

/** Mã ngắn của thiết bị: phần sau `urn:ngsi-ld:Device:`, đúng tên trong devices/simulator/devices.yaml. */
export const deviceName = (id: string) => id.replace(/^urn:ngsi-ld:Device:/, "");

/**
 * Mỗi entity một thiết bị, theo mã; mỗi thuộc tính có `value` là một số đo, theo tên. Thuộc tính không có `value`
 * (quan hệ, @context) không phải số đo nên bỏ, để không hiện thành ô trống.
 */
export function devices(entities: Entity[]): Device[] {
  return entities
    .map((entity) => ({ id: entity.id, name: deviceName(entity.id), readings: readings(entity) }))
    .sort((a, b) => a.name.localeCompare(b.name, "vi"));
}

function readings(entity: Entity): Reading[] {
  const found: Reading[] = [];
  for (const [name, property] of Object.entries(entity)) {
    if (typeof property !== "object" || property === null || !("value" in property)) continue;
    const { value, observedAt } = property as { value: unknown; observedAt?: unknown };
    found.push({ name, value, observedAt: typeof observedAt === "string" ? observedAt : null });
  }
  return found.sort((a, b) => a.name.localeCompare(b.name, "vi"));
}
