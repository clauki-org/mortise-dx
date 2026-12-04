// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm khối 3D của thành phần bản đồ (mapBlocks.ts) và cách cấu hình extrude đi vào câu truy vấn, điểm (mapConfig.ts).

import { describe, expect, it } from "vitest";
import { BLOCK_SIDE_METERS, blocksOf, heightOf, raisedPositions, squareAround } from "./mapBlocks";
import { type Layer, layerQuery, mapProblems, pointsOf } from "./mapConfig";

const extrude = { by: "buildings_aggregate.aggregate.max.floors", meters: 60, label: "Số tầng cao nhất" };

const sites: Layer = {
  id: "sites",
  label: "Điểm",
  source: "app_example_sites",
  latitude: "lat",
  longitude: "lon",
  title: "name",
  color: { by: "score", label: "Điểm số", steps: [{ color: "teal", label: "Thấp" }] },
  extrude,
};

describe("heightOf", () => {
  it("nhân giá trị số với số mét của mỗi đơn vị, nhận cả chuỗi thập phân", () => {
    expect([heightOf(extrude, 2), heightOf(extrude, "1.5")]).toEqual([120, 90]);
  });

  it("giá trị trống, không phải số hay không lớn hơn 0 thì không có chiều cao, điểm giữ phẳng", () => {
    expect([null, undefined, "", "nhiều", 0, -1].map((raw) => heightOf(extrude, raw))).toEqual([
      undefined,
      undefined,
      undefined,
      undefined,
      undefined,
      undefined,
    ]);
  });
});

describe("cấu hình extrude", () => {
  it("cột chiều cao được đọc qua quan hệ tổng hợp nhưng không nằm trong order_by", () => {
    const { query, variables } = layerQuery(sites);
    expect(query).toContain("{ lat lon name score buildings_aggregate { aggregate { max { floors } } } }");
    expect(JSON.stringify(variables.order_by)).not.toContain("buildings_aggregate");
  });

  it("tên cột chiều cao sai luật thì báo lỗi cấu hình", () => {
    const broken = { ...sites, extrude: { ...extrude, by: "floors }" } };
    expect(mapProblems({ title: "x", layers: [broken] })).toEqual([
      'Điểm: "floors }" không phải tên hợp lệ (chỉ chữ không dấu, số, gạch dưới)',
    ]);
  });

  it("điểm mang chiều cao khi có giá trị, không có khi tòa chưa khai", () => {
    const rows = [
      { lat: 1, lon: 2, name: "A", score: 1, buildings_aggregate: { aggregate: { max: { floors: 2 } } } },
      { lat: 1, lon: 2, name: "B", score: 1, buildings_aggregate: { aggregate: { max: { floors: null } } } },
    ];
    expect(pointsOf(sites, rows).points.map((point) => point.height)).toEqual([120, undefined]);
    const { extrude: _, ...flat } = sites;
    expect(pointsOf(flat, rows).points.map((point) => point.height)).toEqual([undefined, undefined]);
  });
});

describe("blocksOf", () => {
  it("hình vuông khép kín, cạnh đúng số mét theo cả hai chiều ở vĩ độ khác 0", () => {
    const ring = squareAround(106.4, 20.44, BLOCK_SIDE_METERS);
    expect(ring).toHaveLength(5);
    expect(ring[4]).toEqual(ring[0]);
    const [west, south] = ring[0] ?? [0, 0];
    const [east, north] = ring[2] ?? [0, 0];
    const meters = (degrees: number) => degrees * 111_320;
    expect(meters(north - south)).toBeCloseTo(BLOCK_SIDE_METERS, 3);
    expect(meters((east - west) * Math.cos((20.44 * Math.PI) / 180))).toBeCloseTo(BLOCK_SIDE_METERS, 3);
  });

  it("chỉ dựng khối cho điểm có chiều cao, màu theo điểm, điểm đang chọn tô đậm hơn", () => {
    const rows = [
      { lat: 1, lon: 2, name: "A", score: 1, buildings_aggregate: { aggregate: { max: { floors: 1 } } } },
      { lat: 1, lon: 2, name: "B", score: 1 },
    ];
    const { points } = pointsOf(sites, rows);
    const fill = (color: string, selected: boolean) => `${color}-${selected ? 8 : 6}`;
    const blocks = blocksOf(points, fill, "sites/0");
    expect(blocks.features.map((feature) => feature.properties)).toEqual([
      { key: "sites/0", part: -1, base: 0, height: 60, fill: "teal-8" },
    ]);
  });

  it("khung 3D chỉ căn theo điểm thành khối", () => {
    const rows = [
      { lat: 1, lon: 2, name: "A", score: 1, buildings_aggregate: { aggregate: { max: { floors: 1 } } } },
      { lat: 3, lon: 4, name: "B", score: 1 },
    ];
    expect(raisedPositions(pointsOf(sites, rows).points)).toEqual([[2, 1]]);
  });
});
