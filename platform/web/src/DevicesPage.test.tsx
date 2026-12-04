// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm phần vẽ của màn hình "Thiết bị" (DevicesPage.tsx, ADR 0105): mỗi số đo một dòng có mã thiết bị, giá trị viết
// kiểu Việt Nam, thiết bị chưa có số đo thì một dòng báo chưa có. Dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DeviceTable, readingText } from "./DevicesPage";

/** Chữ của từng ô, theo dòng của phần thân bảng. */
function cells(html: string): string[][] {
  const body = html.slice(html.indexOf("<tbody"));
  return [...body.matchAll(/<tr[^>]*>(.*?)<\/tr>/g)].map((row) =>
    [...(row[1] ?? "").matchAll(/<td[^>]*>(.*?)<\/td>/g)].map((cell) => (cell[1] ?? "").replace(/<[^>]+>/g, "")),
  );
}

describe("readingText", () => {
  it("số theo kiểu Việt Nam, đúng sai thành Có, Không, chữ giữ nguyên, giá trị khác ở dạng JSON", () => {
    expect(readingText(1316.25)).toBe("1.316,25");
    expect(readingText(true)).toBe("Có");
    expect(readingText(false)).toBe("Không");
    expect(readingText("mở")).toBe("mở");
    expect(readingText({ lat: 1 })).toBe('{"lat":1}');
  });

  it("thêm đơn vị của đại lượng đã biết; % viết liền, tên lạ không có đơn vị", () => {
    expect(readingText(28.6, "temperature")).toBe("28,6 °C");
    expect(readingText(52.8, "humidity")).toBe("52,8%");
    expect(readingText(471.808, "energy")).toBe("471,808 kWh");
    expect(readingText(true, "occupied")).toBe("Có");
    expect(readingText(3, "pressure")).toBe("3");
  });
});

describe("DeviceTable", () => {
  it("mỗi số đo một dòng mang mã thiết bị; thiết bị chưa có số đo một dòng báo chưa có", () => {
    const html = renderToStaticMarkup(
      <MantineProvider>
        <DeviceTable
          devices={[
            {
              id: "urn:ngsi-ld:Device:archive-01",
              name: "archive-01",
              readings: [
                { name: "humidity", value: 63.6, observedAt: null },
                { name: "temperature", value: 24, observedAt: null },
              ],
            },
            { id: "urn:ngsi-ld:Device:idle", name: "idle", readings: [] },
          ]}
        />
      </MantineProvider>,
    );
    expect(cells(html)).toEqual([
      ["archive-01", "Độ ẩm", "63,6%", "Không rõ"],
      ["archive-01", "Nhiệt độ", "24 °C", "Không rõ"],
      ["idle", "Chưa có số đo."],
    ]);
  });
});
