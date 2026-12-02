// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Đổi giữa mốc thời gian lưu trong CSDL (timestamptz, chuỗi ISO 8601 có độ lệch) và giờ Việt Nam mà ô ngày giờ của
// biểu mẫu hiện và nhận (DateTimeField.tsx, ADR 0110). Việt Nam không đổi giờ theo mùa, nên giờ Việt Nam luôn là UTC
// cộng 7 giờ; phép đổi cộng trừ trên mốc UTC, không qua múi giờ của trình duyệt. Đọc "2026-12-15 08:00" bằng
// new Date ở máy đặt múi giờ khác thì mốc gửi đi lệch đúng bằng độ chênh của hai múi giờ.

export const VN_OFFSET = "+07:00";
const OFFSET_MS = 7 * 60 * 60 * 1000;
const WALL = /^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})(:\d{2})?$/;

/** Giờ Việt Nam của một mốc ISO 8601, dạng "YYYY-MM-DD HH:mm:ss" mà Mantine dùng; chuỗi không đọc được thì null. */
export function vnWall(iso: string): string | null {
  const time = new Date(iso);
  if (Number.isNaN(time.getTime())) return null;
  return new Date(time.getTime() + OFFSET_MS).toISOString().slice(0, 19).replace("T", " ");
}

/** Mốc ISO 8601 có độ lệch +07:00 của một giờ Việt Nam dạng "YYYY-MM-DD HH:mm[:ss]"; sai dạng thì null. */
export function fromVnWall(wall: string): string | null {
  const parts = WALL.exec(wall);
  if (!parts) return null;
  // Giây bỏ về 0: ô chỉ chọn tới phút, giữ giây lẻ thì hai lần chọn cùng một phút thành hai giá trị khác nhau.
  return `${parts[1]}T${parts[2]}:00${VN_OFFSET}`;
}

/**
 * Cùng mốc, viết theo giờ Việt Nam như ô ngày giờ gửi đi. Hasura trả timestamptz theo UTC; biểu mẫu sửa so giá trị
 * lúc mở với lúc gửi bằng chuỗi, nên giá trị điền sẵn phải cùng cách viết, nếu không thì chọn lại đúng giờ cũ cũng
 * thành một thay đổi.
 */
export function toVnIso(iso: string): string {
  const wall = vnWall(iso);
  return (wall && fromVnWall(wall)) ?? iso;
}
