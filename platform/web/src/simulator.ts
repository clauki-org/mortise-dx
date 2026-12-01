// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần không có React của trang "Giả lập thiết bị" (ADR 0104): lời gọi API điều khiển bộ giả lập qua cổng
// (/v1/simulator, chỉ có khi bản cài bật SIMULATOR_CONTROL), cách biết bản cài có bật hay không, và chữ hiện trên
// trang. Tên, đơn vị và giá trị bấm nhanh của số đo do bộ giả lập trả về, nên trang không biết số đo nào trước.
// SimulatorPage.tsx vẽ; Shell.tsx thêm mục menu khi API trả lời.

import { useQuery } from "@tanstack/react-query";
import { ApiError, callApi } from "./api";
import { rolesOf } from "./menu";

const ADMIN_ROLE = "tenant_admin";
const BASE = "/v1/simulator/devices";

export type Reading = number | boolean;
export type SimState = "normal" | "override" | "silent" | "dropout";
export type SimDevice = {
  device: string;
  measurements: Record<string, Reading>;
  overrides: Record<string, Reading>;
  state: SimState;
  lastSentAt: string | null;
};
export type MeasurementInfo = { label: string; unit: string; presets: Reading[] };
export type SimSnapshot = { devices: SimDevice[]; measurements: Record<string, MeasurementInfo> };

/** Chỉ quản trị đơn vị điều khiển được; bộ giả lập kiểm lại vai trò và tenant trong token. */
export const canControlSimulator = (accessToken: string | undefined) => rolesOf(accessToken).includes(ADMIN_ROLE);

export const fetchSimulator = (token: string | undefined) => callApi<SimSnapshot>(BASE, token);

const devicePath = (device: string) => `${BASE}/${encodeURIComponent(device)}`;

export const setOverride = (token: string | undefined, device: string, measurement: string, value: Reading) =>
  callApi<SimDevice>(`${devicePath(device)}/overrides/${encodeURIComponent(measurement)}`, token, {
    method: "PUT",
    body: JSON.stringify({ value }),
  });

export const silence = (token: string | undefined, device: string) =>
  callApi<SimDevice>(`${devicePath(device)}/silence`, token, { method: "POST" });

export const resetDevice = (token: string | undefined, device: string) =>
  callApi<SimDevice>(`${devicePath(device)}/reset`, token, { method: "POST" });

export const SIMULATOR_KEY = ["simulator"];

/**
 * Bản cài có bật trang điều khiển không: true khi API trả lời, false khi cổng trả 404 (route tắt) hay người dùng không
 * phải quản trị đơn vị, undefined khi đang hỏi. Lỗi khác (bộ giả lập đang khởi động) coi như có bật, để trang tự báo lỗi.
 */
export function useSimulatorEnabled(token: string | undefined): boolean | undefined {
  const allowed = canControlSimulator(token);
  const probe = useQuery({
    queryKey: SIMULATOR_KEY,
    queryFn: () => fetchSimulator(token),
    enabled: allowed,
    retry: false,
  });
  if (!allowed) return false;
  if (probe.isSuccess) return true;
  if (probe.error) return !(probe.error instanceof ApiError && probe.error.status === 404);
  return undefined;
}

const number = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 3 });

/** Giá trị kèm đơn vị, viết theo kiểu Việt Nam: 0,5 kW, 78%, có, không. */
export function formatReading(value: Reading | undefined, info: MeasurementInfo | undefined): string {
  if (value === undefined) return "chưa có";
  if (typeof value === "boolean") return value ? "có" : "không";
  const unit = info?.unit ?? "";
  return `${number.format(value)}${unit === "%" || unit === "" ? unit : ` ${unit}`}`;
}

/** Nhãn của nút bấm nhanh, ví dụ "Độ ẩm 78%", "Có người: có". */
export function presetLabel(name: string, value: Reading, info: MeasurementInfo | undefined): string {
  const label = info?.label ?? name;
  return typeof value === "boolean"
    ? `${label}: ${formatReading(value, info)}`
    : `${label} ${formatReading(value, info)}`;
}

/** Ô nhập giá trị: số viết dấu phẩy hay dấu chấm; số đo đúng sai nhận "có", "không", true, false. */
export function parseReading(text: string, sample: Reading | undefined): Reading | null {
  const trimmed = text.trim().toLowerCase();
  if (typeof sample === "boolean") {
    if (["có", "true", "1"].includes(trimmed)) return true;
    if (["không", "false", "0"].includes(trimmed)) return false;
    return null;
  }
  if (!/^-?\d+([.,]\d+)?$/.test(trimmed)) return null;
  return Number(trimmed.replace(",", "."));
}

export const STATE_LABELS: Record<SimState, string> = {
  normal: "Đang gửi bình thường",
  override: "Đang gửi giá trị ép",
  silent: "Mất tín hiệu (đã bấm)",
  dropout: "Mất tín hiệu tạm thời",
};

export const STATE_COLORS: Record<SimState, string> = {
  normal: "green",
  override: "orange",
  silent: "red",
  dropout: "gray",
};
