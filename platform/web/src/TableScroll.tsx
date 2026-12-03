// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khung cuộn ngang cho bảng nhiều cột (ADR 0047). Trên điện thoại bảng rộng hơn màn hình; khung cuộn của Mantine giấu
// thanh cuộn nên cột bên phải trông như mất. Khung này là một vùng có nhãn, nhận được tiêu điểm bàn phím (WCAG:
// vùng cuộn phải tới được bằng bàn phím), cuộn bằng phím mũi tên, và giữ mọi cột gói đã khai. Khi bảng rộng hơn khung,
// một dòng gợi ý và bóng mờ ở mép (TableScroll.module.css) báo còn cột chưa thấy.

import { Box, Text } from "@mantine/core";
import { type ReactNode, type RefObject, useId, useLayoutEffect, useRef, useState } from "react";
import classes from "./TableScroll.module.css";

type Props = { label: string; minWidth: number; children: ReactNode };

export type Edges = { overflow: boolean; left: boolean; right: boolean };

/** Bảng có rộng hơn khung không, và còn phần chưa thấy ở bên trái, bên phải không; lệch dưới 1px là làm tròn. */
export function edgesOf(scrollLeft: number, scrollWidth: number, clientWidth: number): Edges {
  const hidden = scrollWidth - clientWidth;
  return { overflow: hidden > 1, left: scrollLeft > 1, right: hidden - scrollLeft > 1 };
}

const NO_EDGES: Edges = { overflow: false, left: false, right: false };
const same = (a: Edges, b: Edges) => a.overflow === b.overflow && a.left === b.left && a.right === b.right;

/** Theo dõi phần bị khuất khi cuộn, khi khung đổi cỡ (xoay máy) và khi bảng đổi cỡ (tải thêm dòng). */
function useEdges(ref: RefObject<HTMLDivElement | null>): Edges {
  const [edges, setEdges] = useState(NO_EDGES);
  useLayoutEffect(() => {
    const box = ref.current;
    if (!box) return;
    const update = () => {
      const next = edgesOf(box.scrollLeft, box.scrollWidth, box.clientWidth);
      setEdges((current) => (same(current, next) ? current : next));
    };
    update();
    box.addEventListener("scroll", update, { passive: true });
    const observer = new ResizeObserver(update);
    observer.observe(box);
    if (box.firstElementChild) observer.observe(box.firstElementChild);
    return () => {
      box.removeEventListener("scroll", update);
      observer.disconnect();
    };
  }, [ref]);
  return edges;
}

export function TableScroll({ label, minWidth, children }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const hint = useId();
  const edges = useEdges(ref);
  return (
    <div>
      {edges.overflow && (
        <Text id={hint} size="xs" c="gray.7" mb={4}>
          Bảng rộng hơn khung: kéo ngang trong bảng để xem các cột còn lại.
        </Text>
      )}
      <div
        className={classes.frame}
        data-more-left={edges.left || undefined}
        data-more-right={edges.right || undefined}
      >
        <Box
          ref={ref}
          role="region"
          aria-label={label}
          aria-describedby={edges.overflow ? hint : undefined}
          tabIndex={0}
          style={{ overflowX: "auto" }}
        >
          <Box miw={minWidth}>{children}</Box>
        </Box>
      </div>
    </div>
  );
}

/** Ô của giá trị ngắn không có khoảng trắng (mã, số hiệu) không xuống dòng giữa chừng như "TS-" / "A1". */
export const keepTogether = (text: string) => text.length <= 16 && !/\s/.test(text);

/** Giá trị trống hiện chữ "Chưa có" mờ, người nhìn và trình đọc màn hình cùng một câu; mọi bảng cùng một kiểu. */
export function Blank() {
  return (
    <Box component="span" c="dimmed">
      Chưa có
    </Box>
  );
}
