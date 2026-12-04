// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thành phần bên trong của điểm (mapBuildings.ts): đọc và xếp thành phần, dòng con, dựng cụm khối, và cách khóa
// parts đi vào câu truy vấn của lớp (mapConfig.ts).

import { describe, expect, it } from "vitest";
import { blocksOf, raised } from "./mapBlocks";
import { buildingsOf, LEVEL_METERS, MAX_LEVELS, type Parts, partsOf, slotOf } from "./mapBuildings";
import { type Layer, layerQuery, pointsOf } from "./mapConfig";

const parts: Parts = {
  path: "buildings",
  name: "name",
  levels: "floors",
  label: "Khối",
  level_label: "Bậc",
  children: { path: "rooms", name: "name", level: "floor", label: "Ô", fields: [{ name: "code", label: "Mã" }] },
};

const row = {
  name: "Điểm A",
  lat: 20.44,
  lon: 106.39,
  buildings: [
    { name: "Phụ", floors: 1, rooms: [{ name: "Kho", floor: 1, code: "K1" }] },
    {
      name: "Chính",
      floors: "2",
      rooms: [
        { name: "Ô 10", floor: 2, code: "P10" },
        { name: "Ô 2", floor: 1, code: "P2" },
        { name: "Chưa xếp", floor: null, code: "X" },
        { name: "Ô 9", floor: 1, code: "P9" },
      ],
    },
  ],
};

const layer: Layer = {
  id: "sites",
  label: "Điểm",
  source: "app_example_sites",
  latitude: "lat",
  longitude: "lon",
  title: "name",
  color: { fixed: "teal" },
  parts,
};

describe("partsOf", () => {
  it("nhiều bậc trước; dòng con theo bậc rồi tên có số, dòng chưa có bậc ở cuối", () => {
    const [main, side] = partsOf(parts, row);
    expect([main?.name, main?.levels, side?.name, side?.levels]).toEqual(["Chính", 2, "Phụ", 1]);
    expect(main?.children.map((child) => [child.level, child.name])).toEqual([
      [1, "Ô 2"],
      [1, "Ô 9"],
      [2, "Ô 10"],
      [undefined, "Chưa xếp"],
    ]);
  });

  it("quan hệ không phải mảng thì không có thành phần; số bậc trống, âm hay quá trần được giới hạn", () => {
    expect(partsOf(parts, { buildings: null })).toEqual([]);
    const odd = partsOf(parts, {
      buildings: [
        { name: "a", floors: null },
        { name: "b", floors: 900 },
      ],
    });
    expect(odd.map((part) => part.levels)).toEqual([MAX_LEVELS, 0]);
  });
});

describe("câu truy vấn của lớp có parts", () => {
  it("đọc thành phần và dòng con qua hai quan hệ mảng, không đưa chúng vào order_by", () => {
    const { query, variables } = layerQuery(layer);
    expect(query).toContain("buildings { name floors rooms { name floor code } }");
    expect(JSON.stringify(variables.order_by)).not.toContain("buildings");
  });

  it("điểm mang thành phần thì nổi lên khi xem 3D dù lớp không khai extrude", () => {
    const [point] = pointsOf(layer, [row]).points;
    expect(point && raised(point)).toBe(true);
    expect(point && raised({ ...point, parts: [] })).toBe(false);
  });
});

describe("buildingsOf", () => {
  const [point] = pointsOf(layer, [row]).points;
  const paint = (color: string, tone: string, selected: boolean) => `${color}/${tone}/${selected}`;

  it("một nền chung, mỗi bậc ba lớp (tường, dải, tường), một mái mỗi thành phần", () => {
    const features = point ? buildingsOf([point], paint) : [];
    const tones = features.map((feature) => feature.properties.fill.split("/")[1]);
    // Nền, rồi khối chính 2 bậc (6 lớp + mái), rồi khối phụ 1 bậc (3 lớp + mái).
    expect(tones.filter((tone) => tone === "plot")).toHaveLength(1);
    expect(tones.filter((tone) => tone === "roof")).toHaveLength(2);
    expect(features).toHaveLength(1 + 7 + 4);
    const roof = features.find(
      (feature) => feature.properties.part === 0 && feature.properties.fill.endsWith("roof/false"),
    );
    expect(roof?.properties.base).toBeCloseTo(0.8 + 2 * LEVEL_METERS);
  });

  it("chọn một thành phần thì chỉ thành phần đó được tô; khối vuông của extrude bỏ qua điểm có thành phần", () => {
    const features = point ? buildingsOf([point], paint, point.key, 1) : [];
    const lit = new Set(
      features.filter((feature) => feature.properties.fill.endsWith("true")).map((f) => f.properties.part),
    );
    expect([...lit].sort()).toEqual([-1, 1]);
    const withHeight = point ? { ...point, height: 120 } : undefined;
    expect(withHeight ? blocksOf([withHeight], () => "x").features : []).toEqual([]);
  });

  it("vị trí cố định cho bốn khối đầu, các khối sau xếp hàng phía sau không trùng nhau", () => {
    const extra = [4, 5, 6, 7, 8].map(slotOf);
    expect(new Set(extra.map((slot) => `${slot.x},${slot.y}`)).size).toBe(5);
    expect(Math.min(...extra.map((slot) => slot.y))).toBeGreaterThan(slotOf(0).y);
  });
});
