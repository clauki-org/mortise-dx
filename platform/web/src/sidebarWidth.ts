// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Bề rộng thanh bên do người dùng kéo (SidebarHandle.tsx, ADR 0078): giới hạn, bước của phím mũi tên và cách lưu.
// Lưu trong localStorage của trình duyệt, theo máy chứ không theo tài khoản: bề rộng hợp lý tùy màn hình, cùng người
// dùng trên máy khác có thể cần bề rộng khác. Không có React, để kiểm bằng vitest không cần trình duyệt.

export const SIDEBAR_WIDTH = { min: 200, max: 480, initial: 260, step: 16 } as const;

const KEY = "mortise.sidebar-width";

/** Bề rộng trong giới hạn, làm tròn tới điểm ảnh; giá trị không phải số thì về mặc định. */
export function clampWidth(value: number): number {
  if (!Number.isFinite(value)) return SIDEBAR_WIDTH.initial;
  return Math.round(Math.min(SIDEBAR_WIDTH.max, Math.max(SIDEBAR_WIDTH.min, value)));
}

/** Bề rộng đã lưu; chưa lưu, chặn localStorage hay giá trị hỏng thì là mặc định. */
export function readWidth(): number {
  try {
    const saved = localStorage.getItem(KEY);
    return saved === null ? SIDEBAR_WIDTH.initial : clampWidth(Number(saved));
  } catch {
    return SIDEBAR_WIDTH.initial;
  }
}

export function writeWidth(width: number): void {
  try {
    localStorage.setItem(KEY, String(clampWidth(width)));
  } catch {
    // Trình duyệt chặn localStorage (chế độ riêng tư chặt): bề rộng chỉ giữ tới khi tải lại trang.
  }
}

/** Bề rộng sau một phím trên tay kéo; phím khác trả null để trình duyệt xử lý như thường. */
export function widthForKey(key: string, width: number): number | null {
  switch (key) {
    case "ArrowLeft":
      return clampWidth(width - SIDEBAR_WIDTH.step);
    case "ArrowRight":
      return clampWidth(width + SIDEBAR_WIDTH.step);
    case "Home":
      return SIDEBAR_WIDTH.min;
    case "End":
      return SIDEBAR_WIDTH.max;
    default:
      return null;
  }
}
