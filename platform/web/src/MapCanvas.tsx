// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khung bản đồ của thành phần bản đồ: MapLibre GL JS vẽ nền của bản cài (tệp PMTiles cùng origin, basemap.ts, ADR
// 0056), không có thì nền trơn (ADR 0024); mỗi điểm là một nút HTML đặt theo tọa độ. Nút HTML thay cho lớp vẽ trên canvas để trình đọc màn hình đọc được tên và
// màu của từng điểm và bấm được bằng bàn phím. MapPanel.tsx nạp tệp này khi cần, để trang khác không tải MapLibre.
// Chế độ 3D (ADR 0114): góc nghiêng đặt khi căn khung ở dưới, khối cho điểm có chiều cao ở useMapBlocks.ts.

import { Box, Text } from "@mantine/core";
import {
  addProtocol,
  LngLatBounds,
  Map as MapLibre,
  Marker,
  NavigationControl,
  type StyleSpecification,
  setWorkerUrl,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { Protocol } from "pmtiles";
import { useEffect, useRef, useState } from "react";
import { inExtent, type LoadedBasemap, loadBasemap } from "./basemap";
import { Attribution } from "./MapAttribution";
import { areaCenter, framePositions, withAreas } from "./mapAreas";
import { BLOCK_PITCH } from "./mapBlocks";
import type { Areas, Point, Position } from "./mapConfig";
import { ErrorNotice, Loading } from "./States";
import { useMapBlocks } from "./useMapBlocks";

// Mặc định MapLibre tìm tệp worker cạnh mã của nó trong node_modules; sau khi build, mã nằm trong assets/ nên phải
// chỉ đường tới bản worker do Vite build ra, cùng origin để Content-Security-Policy (worker-src 'self') cho chạy.
setWorkerUrl(workerUrl);

// Giao thức pmtiles:// đọc tile bằng yêu cầu Range tới tệp cùng origin (connect-src 'self'). Đăng ký một lần cho cả
// trang: đăng ký lại mỗi lần vẽ bản đồ sẽ bỏ phần đầu tệp đã đọc và tải lại.
const protocol = new Protocol();
addProtocol("pmtiles", protocol.tile);

type Props = {
  points: Point[];
  areas?: Areas;
  selected?: string;
  onSelect: (key: string) => void;
  /** Xem 3D: bản đồ nghiêng, điểm có chiều cao thành khối (ADR 0114) */
  threeD?: boolean;
};

// Màu lấy từ theme đang dùng: MapLibre cần một màu cụ thể, không đọc được biến CSS.
const themeColor = (name: string, fallback: string) =>
  getComputedStyle(document.documentElement).getPropertyValue(`--mantine-color-${name}`).trim() || fallback;
const background = () => themeColor("gray-1", "white");
// Khối của điểm đang chọn đậm hơn, thay cho viền của chấm mà khối che mất.
const blockColor = (color: string, selected: boolean) => themeColor(`${color}-${selected ? 9 : 6}`, "gray");

const plainStyle = (): StyleSpecification => ({
  version: 8,
  sources: {},
  layers: [{ id: "background", type: "background", paint: { "background-color": background() } }],
});

/** Nền của bản cài: undefined khi đang đọc, null khi không có và vẽ nền trơn. */
function useBasemap() {
  const [basemap, setBasemap] = useState<LoadedBasemap | null>();
  useEffect(() => {
    let current = true;
    loadBasemap(protocol).then((loaded) => current && setBasemap(loaded));
    return () => {
      current = false;
    };
  }, []);
  return basemap;
}

/**
 * Tên vùng đặt giữa vùng. Là chữ HTML chứ không phải lớp chữ của MapLibre: lớp chữ cần tệp phông dạng glyph mà bản
 * cài không chữ không có. Ẩn với trình đọc màn hình và không bấm được, vì chú giải dưới bản đồ đã đọc tên mọi vùng.
 */
function areaLabel(name: string): HTMLDivElement {
  const element = document.createElement("div");
  element.className = "mortise-map-area";
  element.textContent = name;
  element.setAttribute("aria-hidden", "true");
  Object.assign(element.style, {
    pointerEvents: "none",
    fontSize: "14px",
    fontWeight: "700",
    color: "var(--mantine-color-dark-9)",
    // Viền trắng quanh chữ giữ tương phản trên mọi màu nền bên dưới.
    textShadow: "0 0 3px white, 0 0 3px white, 0 0 2px white",
    whiteSpace: "nowrap",
  });
  return element;
}

/**
 * Nút của một điểm. Điểm thành khối khi xem 3D thì nút trong suốt nhưng vẫn ở chân khối: khối vẽ trên canvas, trình
 * đọc màn hình và bàn phím không với tới; bỏ nút thì người không dùng chuột mất điểm đó.
 */
function markerElement(point: Point, onSelect: (key: string) => void, underBlock: boolean): HTMLButtonElement {
  const element = document.createElement("button");
  element.type = "button";
  element.className = "mortise-map-point";
  element.dataset.color = point.color;
  element.setAttribute("aria-label", `${point.title}: ${point.colorLabel}`);
  element.title = `${point.title}: ${point.colorLabel}`;
  Object.assign(element.style, {
    width: "16px",
    height: "16px",
    padding: "0",
    borderRadius: "50%",
    border: "2px solid white",
    background: `var(--mantine-color-${point.color}-6)`,
    cursor: "pointer",
  });
  if (underBlock) Object.assign(element.style, { background: "transparent", borderColor: "transparent" });
  element.addEventListener("click", () => onSelect(point.key));
  return element;
}

export default function MapCanvas({ points, areas, selected, onSelect, threeD = false }: Props) {
  const container = useRef<HTMLElement>(null);
  const [map, setMap] = useState<MapLibre>();
  const [failure, setFailure] = useState<unknown>();
  const basemap = useBasemap();
  useMapBlocks({ map, points, selected, threeD, onSelect, colorOf: blockColor });

  useEffect(() => {
    if (!container.current || basemap === undefined) return;
    let created: MapLibre;
    try {
      created = new MapLibre({
        container: container.current,
        style: withAreas(basemap?.style ?? plainStyle(), areas, (swatch, shade) =>
          themeColor(`${swatch}-${shade}`, "gray"),
        ),
        center: basemap?.center ?? [0, 0],
        // Không cho thu nhỏ quá mức thấp nhất có trong tệp nền: thu nhỏ hơn thì nền trống, và người xem không còn
        // thấy vùng nào quanh các điểm.
        minZoom: basemap?.minZoom ?? 0,
        zoom: basemap?.minZoom ?? 1,
        attributionControl: false,
        // Nút phóng to, thu nhỏ cho người không dùng chuột; nhãn mặc định của MapLibre là tiếng Anh.
        locale: { "NavigationControl.ZoomIn": "Phóng to", "NavigationControl.ZoomOut": "Thu nhỏ" },
      });
      created.addControl(new NavigationControl({ showCompass: false }));
    } catch (error) {
      // MapLibre cần WebGL; trình duyệt tắt WebGL thì báo lý do, danh sách điểm bên dưới vẫn dùng được.
      setFailure(error);
      return;
    }
    // MapLibre đo khung một lần khi tạo và chỉ đo lại khi cửa sổ đổi cỡ; khung đổi cỡ vì bố cục trang (CSS nạp sau,
    // thanh menu đóng mở) mà không đo lại thì bản đồ chỉ vẽ một phần khung và điểm nằm ngoài phần đó.
    const observer = new ResizeObserver(() => created.resize());
    observer.observe(container.current);
    setMap(created);
    return () => {
      observer.disconnect();
      created.remove();
    };
  }, [basemap, areas]);

  useEffect(() => {
    if (!map || !areas) return;
    const labels = areas.items.map((area) =>
      new Marker({ element: areaLabel(area.name) }).setLngLat(areaCenter(area.outline)).addTo(map),
    );
    return () => {
      for (const label of labels) label.remove();
    };
  }, [map, areas]);

  useEffect(() => {
    if (!map) return;
    const markers = points.map((point) => {
      const element = markerElement(point, onSelect, threeD && point.height !== undefined);
      if (point.key === selected) element.style.outline = "3px solid var(--mantine-color-dark-6)";
      return new Marker({ element }).setLngLat([point.longitude, point.latitude]).addTo(map);
    });
    return () => {
      for (const marker of markers) marker.remove();
    };
  }, [map, points, selected, onSelect, threeD]);

  // Chỉ căn khung khi tập điểm hay chế độ xem đổi, không căn lại khi người xem chọn một điểm sau khi đã kéo, phóng bản
  // đồ. Có nền thì chỉ căn theo điểm trong vùng đã cắt: bản đồ không thu nhỏ được dưới mức thấp nhất của nền, nên căn cả
  // một điểm ở xa sẽ đặt khung vào chỗ trống, không thấy điểm nào. Điểm ngoài vùng vẫn có trong danh sách điểm.
  useEffect(() => {
    if (!map) return;
    const extent = basemap?.extent;
    const inside = extent ? points.filter((point) => inExtent(extent, point.longitude, point.latitude)) : points;
    const shown = inside.length > 0 ? inside : points;
    // 3D căn theo các điểm, không theo cả vùng: ở mức phóng thấy trọn một đơn vị, khối chỉ còn vài điểm ảnh (ADR 0114).
    // Căn cả điểm phẳng, không riêng điểm thành khối, để chấm chưa có số liệu không rơi ra ngoài khung.
    const positions = threeD
      ? shown.map((point): Position => [point.longitude, point.latitude])
      : framePositions(shown, areas);
    if (positions.length === 0) return;
    const bounds = new LngLatBounds();
    for (const position of positions) bounds.extend(position);
    // Về 2D thì trả cả hướng về bắc: bản đồ không có la bàn, xoay rồi không có nút nào đưa về.
    const camera = threeD ? { pitch: BLOCK_PITCH, maxZoom: 15 } : { pitch: 0, maxZoom: 14 };
    map.fitBounds(bounds, { padding: 48, bearing: 0, animate: false, ...camera });
  }, [map, points, areas, basemap, threeD]);

  if (failure !== undefined) {
    return (
      <ErrorNotice title="Không vẽ được bản đồ" error={failure}>
        <Text size="sm">Trình duyệt cần bật WebGL để vẽ bản đồ. Danh sách điểm bên dưới vẫn đủ.</Text>
      </ErrorNotice>
    );
  }
  if (basemap === undefined) return <Loading what="nền bản đồ" />;
  return (
    <Box pos="relative">
      <section ref={container} aria-label="Bản đồ" style={{ height: 420, borderRadius: 8 }} />
      {basemap && <Attribution />}
    </Box>
  );
}
