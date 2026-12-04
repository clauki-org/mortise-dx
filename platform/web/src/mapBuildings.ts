// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Mô hình 3D của một điểm có thành phần bên trong (khóa parts của lớp, ADR 0114): đọc các thành phần và dòng con từ
// dòng của điểm, rồi dựng mỗi thành phần thành một khối gồm các lớp chồng lên nhau, một lớp cho mỗi bậc, trên một nền
// chung. Hình là sơ đồ dựng từ số đếm của gói (số thành phần, số bậc), không phải hình dáng hay kích thước thật.
// useMapBlocks.ts đưa các khối này vào lớp fill-extrusion; danh sách đọc được ở MapParts.tsx. Không có React ở đây.

import { rectangleAround } from "./mapBlocks";
import type { MapField, Position, Row } from "./mapConfig";

/** Thành phần bên trong mỗi điểm: quan hệ mảng của dòng, tên, số bậc và dòng con (contracts/map.schema.json). */
export type Parts = {
  path: string;
  name: string;
  levels: string;
  label: string;
  level_label: string;
  children?: { path: string; name: string; level: string; label: string; fields?: MapField[] };
};

export type Child = { name: string; level?: number; row: Row };
export type Part = { name: string; levels: number; children: Child[] };

// Trần số bậc vẽ ra: một giá trị nhập nhầm (ví dụ 300) không dựng một cột cao vượt khung nhìn.
export const MAX_LEVELS = 40;

const field = (row: unknown, name: string): unknown =>
  row !== null && typeof row === "object" ? (row as Row)[name] : undefined;

const integer = (raw: unknown): number | undefined => {
  const value = typeof raw === "number" ? raw : Number(raw);
  return raw === null || raw === undefined || raw === "" || !Number.isFinite(value) ? undefined : Math.trunc(value);
};

const byName = (a: string, b: string) => a.localeCompare(b, "vi", { numeric: true });

/**
 * Thành phần của một dòng, nhiều bậc trước, cùng số bậc thì theo tên; dòng con xếp theo bậc rồi tên, dòng chưa có bậc
 * ở cuối. Thứ tự này dùng chung cho khối trên bản đồ và danh sách, để thành phần thứ i ở hai nơi là một.
 */
export function partsOf(parts: Parts, row: Row): Part[] {
  const items = field(row, parts.path);
  if (!Array.isArray(items)) return [];
  const children = parts.children;
  return items
    .map((item): Part => {
      const levels = Math.min(Math.max(integer(field(item, parts.levels)) ?? 0, 0), MAX_LEVELS);
      const rows = children ? field(item, children.path) : undefined;
      const list = (Array.isArray(rows) ? rows : [])
        .map(
          (child: Row): Child => ({
            name: String(field(child, children?.name ?? "") ?? ""),
            level: integer(field(child, children?.level ?? "")),
            row: child,
          }),
        )
        .sort(
          (a, b) =>
            (a.level ?? Number.POSITIVE_INFINITY) - (b.level ?? Number.POSITIVE_INFINITY) || byName(a.name, b.name),
        );
      return { name: String(field(item, parts.name) ?? ""), levels, children: list };
    })
    .sort((a, b) => b.levels - a.levels || byName(a.name, b.name));
}

/**
 * Kích thước của mô hình, tính bằng mét trên bản đồ. Phóng đại so với công trình thật: khung 3D căn theo mọi điểm ở
 * mức phóng 15 (khoảng 4,5 m mỗi điểm ảnh ở vĩ độ 20), và bấm một điểm thì phóng tới khoảng 16,8. Ảnh chụp trên bản
 * cài demo ngày 2026-12-04 (cỡ 1280) cho thấy ở 16,8 nền rộng 260 m chiếm gần nửa khung, mỗi bậc 24 m vẫn tách thành
 * dải rõ; ở 15 cả cụm còn vài chục điểm ảnh, đủ để thấy và bấm, và hai điểm cách nhau 1 km không chồng nhau.
 */
export const LEVEL_METERS = 24;
const PARAPET_METERS = 4;
const PLOT_MARGIN = 22;
const PLOT_HEIGHT = 0.8;

/** Chỗ đặt khối thứ i quanh điểm: x sang đông, y lên bắc, w rộng theo x, d sâu theo y. */
type Slot = { x: number; y: number; w: number; d: number };

// Khối nhiều bậc nhất nằm sau, hai khối kế là hai cánh hai bên, khối thứ tư ở trước; khối còn lại xếp hàng phía sau.
// Bố cục cố định để cùng số thành phần luôn ra cùng một hình, người xem so được các điểm với nhau.
const SLOTS: Slot[] = [
  { x: 0, y: 34, w: 120, d: 48 },
  { x: -86, y: -16, w: 40, d: 84 },
  { x: 86, y: -16, w: 40, d: 84 },
  { x: 0, y: -78, w: 84, d: 30 },
];

export function slotOf(index: number): Slot {
  const fixed = SLOTS[index];
  if (fixed) return fixed;
  const extra = index - SLOTS.length;
  return { x: -84 + (extra % 4) * 56, y: 100 + Math.floor(extra / 4) * 46, w: 44, d: 32 };
}

/** Mảng màu của một khối: tường, dải giữa các bậc, mái, nền. */
export type Tone = "wall" | "band" | "roof" | "plot";

export type BuildingFeature = {
  type: "Feature";
  properties: { key: string; part: number; base: number; height: number; fill: string };
  geometry: { type: "Polygon"; coordinates: Position[][] };
};

type PartPoint = { key: string; longitude: number; latitude: number; color: string; parts?: Part[] };

/**
 * Khối của các điểm có thành phần. Mỗi bậc là ba lớp chồng nhau: tường, một dải sẫm (đọc như hàng cửa) rồi tường,
 * để người xem đếm được số bậc; trên cùng là mái. Nền chung của điểm có `part` -1: bấm nền là chọn cả điểm.
 * `paint` đổi tên màu của điểm thành màu cụ thể theo mảng; `selected` tô đậm cả điểm, `focus` chỉ một thành phần.
 */
export function buildingsOf(
  points: PartPoint[],
  paint: (color: string, tone: Tone, selected: boolean) => string,
  selected?: string,
  focus?: number,
): BuildingFeature[] {
  const features: BuildingFeature[] = [];
  for (const point of points) {
    const parts = point.parts ?? [];
    if (parts.length === 0) continue;
    const at = (slot: Slot, base: number, height: number, fill: string, part: number, inset = 0) =>
      features.push({
        type: "Feature",
        properties: { key: point.key, part, base, height, fill },
        geometry: {
          type: "Polygon",
          coordinates: [
            rectangleAround(point.longitude, point.latitude, slot.x, slot.y, slot.w - inset, slot.d - inset),
          ],
        },
      });
    const slots = parts.map((_, index) => slotOf(index));
    const west = Math.min(...slots.map((slot) => slot.x - slot.w / 2)) - PLOT_MARGIN;
    const east = Math.max(...slots.map((slot) => slot.x + slot.w / 2)) + PLOT_MARGIN;
    const south = Math.min(...slots.map((slot) => slot.y - slot.d / 2)) - PLOT_MARGIN;
    const north = Math.max(...slots.map((slot) => slot.y + slot.d / 2)) + PLOT_MARGIN;
    const plot = { x: (west + east) / 2, y: (south + north) / 2, w: east - west, d: north - south };
    const chosen = point.key === selected;
    at(plot, 0, PLOT_HEIGHT, paint(point.color, "plot", chosen), -1);
    parts.forEach((part, index) => {
      const slot = slots[index] as Slot;
      const lit = chosen && (focus === undefined || focus === index);
      // Thành phần chưa khai số bậc vẫn là một khối thấp: bỏ đi thì người xem tưởng điểm có ít thành phần hơn.
      const levels = Math.max(part.levels, 1);
      for (let level = 0; level < levels; level += 1) {
        const floor = PLOT_HEIGHT + level * LEVEL_METERS;
        at(slot, floor, floor + LEVEL_METERS * 0.4, paint(point.color, "wall", lit), index);
        // Dải lùi vào một chút so với tường, để cạnh khối thấy được bậc như hàng cửa chứ không như một vạch sơn.
        at(slot, floor + LEVEL_METERS * 0.4, floor + LEVEL_METERS * 0.8, paint(point.color, "band", lit), index, 3);
        at(slot, floor + LEVEL_METERS * 0.8, floor + LEVEL_METERS, paint(point.color, "wall", lit), index);
      }
      const top = PLOT_HEIGHT + levels * LEVEL_METERS;
      at(slot, top, top + PARAPET_METERS, paint(point.color, "roof", lit), index);
    });
  }
  return features;
}
