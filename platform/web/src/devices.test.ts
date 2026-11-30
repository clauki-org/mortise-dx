// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm cách đổi entity NGSI-LD của context-api thành thiết bị và số đo (devices.ts, ADR 0105): mỗi thuộc tính có
// value là một số đo, thuộc tính khác bị bỏ, thiết bị và số đo xếp theo tên, mã ngắn bỏ tiền tố urn. Thêm cách đọc
// một thiết bị cho khối số đo trên trang chi tiết: 404 của context-api là chưa có số đo, lỗi khác vẫn là lỗi.

import { afterEach, describe, expect, it, vi } from "vitest";
import { DEVICE_LIMIT, DEVICE_PATH, deviceName, devices, fetchDevice, isDeviceCode } from "./devices";

describe("devices", () => {
  it("mỗi thuộc tính có value là một số đo, xếp theo tên; thiết bị xếp theo mã ngắn", () => {
    const found = devices([
      {
        id: "urn:ngsi-ld:Device:room-101",
        type: "Device",
        occupied: { type: "Property", value: false, observedAt: "2026-11-29T05:12:47Z" },
      },
      {
        id: "urn:ngsi-ld:Device:archive-01",
        type: "Device",
        temperature: { type: "Property", value: 24, observedAt: "2026-11-29T05:12:47Z" },
        humidity: { type: "Property", value: 63.6, observedAt: "2026-11-29T05:12:40Z" },
        // Quan hệ và chuỗi không phải số đo: không thành dòng.
        locatedIn: { type: "Relationship", object: "urn:ngsi-ld:Room:101" },
        "@context": "https://uri.etsi.org/ngsi-ld/v1/ngsi-ld-core-context.jsonld",
      },
    ]);
    expect(found).toEqual([
      {
        id: "urn:ngsi-ld:Device:archive-01",
        name: "archive-01",
        readings: [
          { name: "humidity", value: 63.6, observedAt: "2026-11-29T05:12:40Z" },
          { name: "temperature", value: 24, observedAt: "2026-11-29T05:12:47Z" },
        ],
      },
      {
        id: "urn:ngsi-ld:Device:room-101",
        name: "room-101",
        readings: [{ name: "occupied", value: false, observedAt: "2026-11-29T05:12:47Z" }],
      },
    ]);
  });

  it("số đo không có lúc đo thì observedAt là null; thiết bị không có số đo vẫn có, với danh sách rỗng", () => {
    const found = devices([
      { id: "urn:ngsi-ld:Device:a", type: "Device", level: { type: "Property", value: 1 } },
      { id: "urn:ngsi-ld:Device:b", type: "Device" },
    ]);
    expect(found.map((device) => device.readings)).toEqual([[{ name: "level", value: 1, observedAt: null }], []]);
  });

  it("mã không theo dạng urn của iot-bridge thì giữ nguyên", () => {
    expect(deviceName("urn:ngsi-ld:Device:meter-01")).toBe("meter-01");
    expect(deviceName("thiet-bi-khac")).toBe("thiet-bi-khac");
  });

  it("chỉ hỏi entity loại Device, thêm một entity để biết còn thiết bị bị bỏ", () => {
    expect(DEVICE_PATH).toBe(`/v1/context/entities?type=Device&limit=${DEVICE_LIMIT + 1}`);
  });
});

describe("một thiết bị theo mã", () => {
  afterEach(() => vi.unstubAllGlobals());

  const reply = (status: number, body: unknown) => {
    const fetch = vi.fn(async (_path: string) => new Response(JSON.stringify(body), { status }));
    vi.stubGlobal("fetch", fetch);
    return fetch;
  };

  it("mã theo luật tên của tài khoản thiết bị: chữ thường, số, gạch nối, tối đa 64 ký tự", () => {
    expect(["room-101", "archive-01", "a".repeat(64)].filter((code) => !isDeviceCode(code))).toEqual([]);
    expect(["Room-101", "room 101", "-room", "room--101", "", "a".repeat(65)].filter(isDeviceCode)).toEqual([]);
  });

  it("đọc đúng entity của mã, đổi thành thiết bị có số đo", async () => {
    const fetch = reply(200, {
      id: "urn:ngsi-ld:Device:room-101",
      type: "Device",
      occupied: { type: "Property", value: true, observedAt: "2026-11-30T05:00:00Z" },
    });
    expect(await fetchDevice("t", "room-101")).toEqual({
      id: "urn:ngsi-ld:Device:room-101",
      name: "room-101",
      readings: [{ name: "occupied", value: true, observedAt: "2026-11-30T05:00:00Z" }],
    });
    expect(fetch.mock.calls[0]?.[0]).toBe("/v1/context/entities/urn%3Angsi-ld%3ADevice%3Aroom-101");
  });

  it("context-api trả 404 (thiết bị chưa gửi số đo, hay thuộc đơn vị khác) thì không có thiết bị, không lỗi", async () => {
    reply(404, { error: "Không tìm thấy entity." });
    expect(await fetchDevice("t", "room-101")).toBeNull();
  });

  it("lỗi khác của cổng vẫn là lỗi để khối báo và cho thử lại", async () => {
    reply(502, { error: "Không đọc được dữ liệu thiết bị." });
    await expect(fetchDevice("t", "room-101")).rejects.toMatchObject({ status: 502 });
  });
});
