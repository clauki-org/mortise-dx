// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm phần vẽ của trang "Giả lập thiết bị" (SimulatorPage.tsx, ADR 0104): thẻ thiết bị hiện số đo, tình trạng, nút bấm
// nhanh do bộ giả lập trả về, "Mất tín hiệu" và "Bình thường". Dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DeviceCard } from "./SimulatorPage";
import type { SimDevice } from "./simulator";

const html = (node: ReactNode) =>
  renderToStaticMarkup(<MantineProvider>{node}</MantineProvider>).replace(/<style[^>]*>[^<]*<\/style>/g, "");
const noop = () => {};
const actions = { onSet: noop, onSilence: noop, onReset: noop, busy: false };
const measurements = {
  temperature: { label: "Nhiệt độ", unit: "°C", presets: [35] },
  humidity: { label: "Độ ẩm", unit: "%", presets: [78] },
};
const device: SimDevice = {
  device: "archive-01",
  measurements: { temperature: 24.5, humidity: 78 },
  overrides: { humidity: 78 },
  state: "override",
  lastSentAt: "2026-12-02T03:00:00Z",
};

describe("trang Giả lập thiết bị", () => {
  it("thẻ hiện số đo, giá trị ép và tình trạng", () => {
    const page = html(<DeviceCard device={device} measurements={measurements} actions={actions} />);
    expect(page).toContain("archive-01");
    expect(page).toContain("24,5 °C");
    expect(page).toContain("78% (ép)");
    expect(page).toContain("Đang gửi giá trị ép");
  });

  it("có nút bấm nhanh của từng số đo, ô nhập và hai nút tình trạng", () => {
    const page = html(<DeviceCard device={device} measurements={measurements} actions={actions} />);
    expect(page).toContain("Độ ẩm 78%");
    expect(page).toContain("Nhiệt độ 35 °C");
    expect(page).toContain("Độ ẩm khác");
    expect(page).toContain("Mất tín hiệu");
    expect(page).toContain("Bình thường");
  });

  it("thiết bị chưa gửi lần nào và đang mất tín hiệu", () => {
    const silent = { ...device, overrides: {}, state: "silent" as const, lastSentAt: null };
    const page = html(<DeviceCard device={silent} measurements={measurements} actions={actions} />);
    expect(page).toContain("Chưa gửi lần nào");
    expect(page).toContain("Mất tín hiệu (đã bấm)");
    expect(page).not.toContain("(ép)");
  });
});
