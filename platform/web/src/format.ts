// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Một chỗ định dạng ngày giờ và số cho mọi trang (ADR 0047): danh mục, bảng việc, hồ sơ, bản đồ cùng viết ngày giờ
// và số theo vi-VN một kiểu. Trang nào tự tạo Intl riêng thì ngày giờ của trang đó lệch kiểu với trang khác.

// Năm đủ bốn chữ số: kiểu ngắn của vi-VN viết năm hai chữ số, nên 1820 và 2020 hiện giống nhau.
const day = { day: "2-digit", month: "2-digit", year: "numeric" } as const;

/**
 * Ngày giờ theo giờ Việt Nam, ngày trước giờ, ví dụ "01/11/2026 08:30". Không theo múi giờ của máy: ô ngày giờ của
 * biểu mẫu nhập theo giờ Việt Nam (ADR 0110), hiện theo máy thì người dùng máy đặt múi giờ khác thấy giờ khác với giờ
 * đã nhập. Intl của vi-VN viết giờ trước ngày; ghép hai phần để ngày giờ đọc cùng chiều với cột ngày bên cạnh.
 */
export const TIME_ZONE = "Asia/Ho_Chi_Minh";
const vnDay = new Intl.DateTimeFormat("vi-VN", { ...day, timeZone: TIME_ZONE });
const vnClock = new Intl.DateTimeFormat("vi-VN", {
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
  timeZone: TIME_ZONE,
});
export const dateTime = { format: (time: Date | number) => `${vnDay.format(time)} ${vnClock.format(time)}` };
// Cột ngày không có giờ: đọc theo UTC, nếu không thì ở múi giờ phía tây ngày hiện ra lùi một ngày.
const date = new Intl.DateTimeFormat("vi-VN", { ...day, timeZone: "UTC" });
const number = new Intl.NumberFormat("vi-VN");
const oneDecimal = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 });
const decimal = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 3 });
const vnDayMonth = new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", timeZone: TIME_ZONE });

/** Ngày giờ của một mốc ISO 8601; chuỗi không đọc được thì hiện nguyên để không mất thông tin. */
export function formatDateTime(value: string): string {
  const time = new Date(value);
  return Number.isNaN(time.getTime()) ? value : dateTime.format(time);
}

/** Ngày tháng và giờ theo giờ Việt Nam, không năm, ví dụ "04/12 10:30": cho mốc gần đây như lượt hỏi trợ lý. */
export const formatDayTime = (time: Date | number) => `${vnDayMonth.format(time)} ${vnClock.format(time)}`;

/** Ngày (không giờ) của một chuỗi ngày ISO, ví dụ "17/11/2026". */
export function formatDate(value: string): string {
  const time = new Date(value);
  return Number.isNaN(time.getTime()) ? value : date.format(time);
}

/** Số theo kiểu Việt Nam: dấu chấm ngăn nghìn, dấu phẩy thập phân. */
export const formatNumber = (value: number) => number.format(value);

/** Số đo, số liệu có phần thập phân: giữ tới ba chữ số sau dấu phẩy. */
export const formatDecimal = (value: number) => decimal.format(value);

/** Số làm tròn tới một chữ số thập phân, cho cỡ tệp tính bằng KB, MB. */
export const formatRounded = (value: number) => oneDecimal.format(value);
