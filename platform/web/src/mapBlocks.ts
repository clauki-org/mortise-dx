// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khối 3D của thành phần bản đồ (ADR 0114): chiều cao của một điểm theo khóa extrude của lớp, và hình vuông quanh
// mỗi điểm cao để MapLibre dựng thành khối (lớp fill-extrusion trong MapCanvas.tsx). Khối dựng từ điểm của gói, không
// từ khối nhà của nền OpenStreetMap: điểm của gói là hư cấu, không được chỉ vào công trình có thật. Không có React ở
// đây để kiểm thử được bằng hàm thuần.

import type { Point, Position } from "./mapConfig";

/** Chiều cao lấy từ một cột số: mỗi đơn vị của cột cao `meters` mét trên bản đồ, `label` nói chiều cao là gì. */
export type Extrude = { by: string; meters: number; label: string };

/**
 * Cạnh của khối, tính bằng mét trên mặt đất. Khi xem 3D khung căn theo các điểm, tới mức phóng 15; trên nền demo, ảnh
 * chụp ngày 2026-12-03 ở cỡ 1280 và 390 cho thấy khối 80 m đủ rộng để thấy và bấm trúng mà hai trụ sở cách nhau
 * khoảng 1 km không chồng lên nhau.
 */
export const BLOCK_SIDE_METERS = 80;

// Nghiêng vừa đủ để thấy chiều cao mà mặt đất phía xa chưa thành một dải hẹp; MapLibre cho tối đa 60 độ.
export const BLOCK_PITCH = 55;

// Mét trên một độ vĩ: đủ chính xác cho một hình vuông vài trăm mét, không cần phép chiếu đầy đủ.
const METERS_PER_DEGREE = 111_320;

/**
 * Chiều cao (mét) của một giá trị của cột extrude.by, hoặc undefined khi giá trị trống, không phải số hay không lớn
 * hơn 0. Undefined thì điểm giữ phẳng: dựng khối cao 0 thì trông như dòng có giá trị 0 mà người xem không phân biệt
 * được với dòng chưa có số liệu.
 */
export function heightOf(extrude: Extrude, raw: unknown): number | undefined {
  if (raw === null || raw === undefined || raw === "") return undefined;
  const value = typeof raw === "number" ? raw : Number(raw);
  if (!Number.isFinite(value) || value <= 0) return undefined;
  return value * extrude.meters;
}

/** Điểm nổi lên khi xem 3D: có chiều cao (extrude) hay có thành phần bên trong (parts). */
export const raised = (point: Point) => point.height !== undefined || (point.parts?.length ?? 0) > 0;

/** Vị trí của các điểm nổi lên; không có điểm nào thì trang không có nút chuyển 3D. */
export const raisedPositions = (points: Point[]): Position[] =>
  points.filter(raised).map((point) => [point.longitude, point.latitude]);

/**
 * Hình chữ nhật rộng `width` mét theo hướng đông, sâu `depth` mét theo hướng bắc, tâm lệch khỏi điểm `east`, `north`
 * mét; khép kín (đỉnh đầu lặp ở cuối) như GeoJSON đòi.
 */
export function rectangleAround(
  longitude: number,
  latitude: number,
  east: number,
  north: number,
  width: number,
  depth: number,
): Position[] {
  // Một độ kinh ngắn lại theo cos của vĩ độ; không chia thì khối thành hình chữ nhật dẹt ở xa xích đạo.
  const perLng = METERS_PER_DEGREE * Math.cos((latitude * Math.PI) / 180);
  const lng = (meters: number) => longitude + meters / perLng;
  const lat = (meters: number) => latitude + meters / METERS_PER_DEGREE;
  const [west, eastEdge] = [lng(east - width / 2), lng(east + width / 2)];
  const [south, northEdge] = [lat(north - depth / 2), lat(north + depth / 2)];
  return [
    [west, south],
    [eastEdge, south],
    [eastEdge, northEdge],
    [west, northEdge],
    [west, south],
  ];
}

/** Hình vuông cạnh `side` mét quanh một điểm. */
export const squareAround = (longitude: number, latitude: number, side: number): Position[] =>
  rectangleAround(longitude, latitude, 0, 0, side, side);

export type BlockCollection = {
  type: "FeatureCollection";
  features: {
    type: "Feature";
    properties: { key: string; part: number; base: number; height: number; fill: string };
    geometry: { type: "Polygon"; coordinates: Position[][] };
  }[];
};

/**
 * Khối của các điểm có chiều cao mà không có thành phần bên trong (điểm có thành phần dựng ở mapBuildings.ts). `fill` đổi tên màu của điểm thành màu cụ thể (MapLibre không đọc biến CSS); điểm
 * đang chọn được tô đậm hơn để khớp với viền của nút điểm trong chế độ 2D.
 */
export function blocksOf(
  points: Point[],
  fill: (color: string, selected: boolean) => string,
  selected?: string,
): BlockCollection {
  return {
    type: "FeatureCollection",
    features: points.flatMap((point) =>
      point.height === undefined || (point.parts?.length ?? 0) > 0
        ? []
        : [
            {
              type: "Feature" as const,
              properties: {
                key: point.key,
                part: -1,
                base: 0,
                height: point.height,
                fill: fill(point.color, point.key === selected),
              },
              geometry: {
                type: "Polygon" as const,
                coordinates: [squareAround(point.longitude, point.latitude, BLOCK_SIDE_METERS)],
              },
            },
          ],
    ),
  };
}
