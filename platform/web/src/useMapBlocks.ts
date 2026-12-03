// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khối của chế độ xem 3D trên khung bản đồ (ADR 0114): dựng khối cho điểm có chiều cao bằng lớp fill-extrusion
// của MapLibre. Hình khối tính ở mapBlocks.ts; góc nghiêng đặt khi MapCanvas.tsx căn khung. MapCanvas.tsx gọi hook này
// với bản đồ đã tạo, nên chuyển 2D, 3D không tạo lại bản đồ.

import type { MapLayerMouseEvent, Map as MapLibre } from "maplibre-gl";
import { useEffect, useState } from "react";
import { blocksOf } from "./mapBlocks";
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
  threeD: boolean;
  onSelect: (key: string) => void;
  /** Màu cụ thể của một tên màu: MapLibre không đọc biến CSS của theme */
  colorOf: (color: string, selected: boolean) => string;
};

export function useMapBlocks({ map, points, selected, threeD, onSelect, colorOf }: Options) {
  const ready = useStyleReady(map);

  useEffect(() => {
    if (!map || !ready || !threeD) return;
    map.addSource(BLOCKS, { type: "geojson", data: blocksOf(points, colorOf, selected) });
    map.addLayer({
      id: BLOCKS,
      type: "fill-extrusion",
      source: BLOCKS,
      paint: {
        "fill-extrusion-color": ["get", "fill"],
        "fill-extrusion-height": ["get", "height"],
        "fill-extrusion-base": 0,
        "fill-extrusion-opacity": 0.9,
      },
    });
    // Bấm khối chọn điểm như bấm chấm: dòng của điểm được tô trong danh sách, liên kết hiện dưới khung.
    const click = (event: MapLayerMouseEvent) => {
      const key = event.features?.[0]?.properties?.key;
      if (typeof key === "string") onSelect(key);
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
  }, [map, ready, threeD, points, selected, onSelect, colorOf]);
}
