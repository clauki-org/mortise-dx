// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Tay kéo ở mép phải thanh bên (ADR 0078): kéo chuột hay cảm ứng để đổi bề rộng, phím mũi tên trái, phải đổi từng bước,
// Home, End về hẹp nhất, rộng nhất, bấm đúp về mặc định. Là `separator` có giá trị để trình đọc màn hình đọc được bề
// rộng hiện tại. Chỉ có từ cỡ `sm`: dưới cỡ đó thanh bên là menu gập phủ cả màn hình. Giới hạn và cách lưu ở
// sidebarWidth.ts.

import { Box } from "@mantine/core";
import { type KeyboardEvent, type PointerEvent, useState } from "react";
import classes from "./SidebarHandle.module.css";
import { clampWidth, SIDEBAR_WIDTH, widthForKey } from "./sidebarWidth";

type Props = {
  width: number;
  onChange: (width: number) => void;
  onDragging: (dragging: boolean) => void;
};

export function SidebarHandle({ width, onChange, onDragging }: Props) {
  const [dragging, setDragging] = useState(false);
  const drag = (on: boolean) => {
    setDragging(on);
    onDragging(on);
    // Kéo qua chữ thì trình duyệt bôi đen chữ dọc đường; tắt chọn chữ trong lúc kéo.
    document.body.style.userSelect = on ? "none" : "";
  };
  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    if (event.button !== 0) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    drag(true);
  };
  // Thanh bên của AppShell ghim ở mép trái màn hình, nên vị trí con trỏ chính là bề rộng mới.
  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    if (dragging) onChange(clampWidth(event.clientX));
  };
  const onPointerUp = (event: PointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    event.currentTarget.releasePointerCapture(event.pointerId);
    drag(false);
  };
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const next = widthForKey(event.key, width);
    if (next === null) return;
    event.preventDefault();
    onChange(next);
  };
  return (
    <Box
      visibleFrom="sm"
      className={classes.handle}
      role="separator"
      aria-orientation="vertical"
      aria-label="Bề rộng thanh bên"
      aria-valuemin={SIDEBAR_WIDTH.min}
      aria-valuemax={SIDEBAR_WIDTH.max}
      aria-valuenow={width}
      tabIndex={0}
      title="Kéo để đổi bề rộng, bấm đúp để về mặc định"
      data-dragging={dragging || undefined}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      onDoubleClick={() => onChange(SIDEBAR_WIDTH.initial)}
      onKeyDown={onKeyDown}
    />
  );
}
