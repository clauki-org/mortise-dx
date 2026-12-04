// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khối của chế độ xem 3D trên khung bản đồ (ADR 0114): dựng khối cho điểm có chiều cao hay có thành phần bên trong
// bằng một lớp fill-extrusion của MapLibre. Hình khối tính ở mapBlocks.ts và mapBuildings.ts; góc nghiêng đặt khi
// MapCanvas.tsx căn khung. MapCanvas.tsx gọi hook này với bản đồ đã tạo, nên chuyển 2D, 3D không tạo lại bản đồ.

import type { MapLayerMouseEvent, Map as MapLibre } from "maplibre-gl";
import { useEffect, useState } from "react";
import { blocksOf } from "./mapBlocks";
import { buildingsOf, type Tone } from "./mapBuildings";
import type { Point } from "./mapConfig";

const BLOCKS = "mortise-blocks";

/** Đúng khi kiểu vẽ của bản đồ đã nạp xong; trước đó MapLibre từ chối thêm nguồn hay lớp. */
function useStyleReady(map: MapLibre | undefined) {
  const [ready, setReady] = useState<MapLibre>();
  useEffect(() => {
    if (!map) return;
    if (map.isStyleLoaded()) setReady(map);
    const loaded = () => setReady(map);
    map.on("load", loaded);
    return () => {
      map.off("load", loaded);
    };
  }, [map]);
  return ready !== undefined && ready === map;
}

type Options = {
  map?: MapLibre;
  points: Point[];
  selected?: string;
  /** Thành phần đang chọn của điểm đang chọn (thứ tự trong point.parts) */
  focus?: number;
  threeD: boolean;
  onSelect: (key: string, part?: number) => void;
  /** Màu cụ thể của một tên màu: MapLibre không đọc biến CSS của theme */
  colorOf: (color: string, selected: boolean) => string;
  /** Màu cụ thể theo mảng của mô hình nhiều khối */
  toneOf: (color: string, tone: Tone, selected: boolean) => string;
};

export function useMapBlocks({ map, points, selected, focus, threeD, onSelect, colorOf, toneOf }: Options) {
  const ready = useStyleReady(map);

  useEffect(() => {
    if (!map || !ready || !threeD) return;
    const blocks = blocksOf(points, colorOf, selected);
    const data = { ...blocks, features: [...blocks.features, ...buildingsOf(points, toneOf, selected, focus)] };
    map.addSource(BLOCKS, { type: "geojson", data });
    map.addLayer({
      id: BLOCKS,
      type: "fill-extrusion",
      source: BLOCKS,
      paint: {
        "fill-extrusion-color": ["get", "fill"],
        "fill-extrusion-height": ["get", "height"],
        "fill-extrusion-base": ["get", "base"],
        // Đục hẳn: khối trong suốt một phần thì lớp trên nhìn xuyên xuống lớp dưới và các bậc nhòe vào nhau.
        "fill-extrusion-opacity": 1,
        "fill-extrusion-vertical-gradient": true,
      },
    });
    // Bấm khối chọn điểm như bấm chấm, bấm một thành phần thì chọn luôn thành phần đó; nền chung của điểm có part -1.
    const click = (event: MapLayerMouseEvent) => {
      const properties = event.features?.[0]?.properties;
      const part = Number(properties?.part);
      if (typeof properties?.key === "string") onSelect(properties.key, part >= 0 ? part : undefined);
    };
    const pointer = () => {
      map.getCanvas().style.cursor = "pointer";
    };
    const plain = () => {
      map.getCanvas().style.cursor = "";
    };
    map.on("click", BLOCKS, click);
    map.on("mouseenter", BLOCKS, pointer);
    map.on("mouseleave", BLOCKS, plain);
    return () => {
      map.off("click", BLOCKS, click);
      map.off("mouseenter", BLOCKS, pointer);
      map.off("mouseleave", BLOCKS, plain);
      // Bản đồ đã bị gỡ (trang đổi, nền đổi) thì không còn kiểu vẽ, getLayer trả undefined và không có gì để gỡ.
      if (map.getLayer(BLOCKS)) map.removeLayer(BLOCKS);
      if (map.getSource(BLOCKS)) map.removeSource(BLOCKS);
      plain();
    };
  }, [map, ready, threeD, points, selected, focus, onSelect, colorOf, toneOf]);
}
