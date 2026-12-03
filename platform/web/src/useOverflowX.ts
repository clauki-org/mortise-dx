// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Biết một khung cuộn ngang có đang tràn không, để trang ghi lời nhắc cuộn (bảng Kanban ở CatalogKanban.tsx). Thanh
// cuộn của trình duyệt nằm ở đáy khung, thường ngoài màn hình khi cột dài, nên người xem không biết còn cột bên phải.

import { useEffect, useState } from "react";

/** Ref gắn vào khung và cờ tràn; cờ đổi khi khung hay nội dung đổi cỡ. Ref là hàm để khung vẽ muộn vẫn được theo dõi. */
export function useOverflowX(): [(element: HTMLElement | null) => void, boolean] {
  const [element, setElement] = useState<HTMLElement | null>(null);
  const [overflow, setOverflow] = useState(false);
  useEffect(() => {
    if (!element) return;
    // Lệch 1px do làm tròn cỡ cột không tính là tràn.
    const check = () => setOverflow(element.scrollWidth > element.clientWidth + 1);
    check();
    const observer = new ResizeObserver(check);
    observer.observe(element);
    for (const child of Array.from(element.children)) observer.observe(child);
    return () => observer.disconnect();
  }, [element]);
  return [setElement, overflow];
}
