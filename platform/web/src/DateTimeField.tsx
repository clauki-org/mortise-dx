// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Ô ngày giờ của thành phần biểu mẫu (trường type: datetime, ADR 0110): chọn ngày trên lịch rồi giờ, phút, theo giờ
// Việt Nam bất kể múi giờ của máy. FormFields.tsx đăng ký ô này cho rjsf với tên vnDateTime. Giá trị trong biểu mẫu là
// mốc ISO 8601 có độ lệch +07:00 (vnTime.ts), gửi thẳng vào cột timestamptz. Nhãn tháng, thứ viết bằng Intl vi-VN
// thay vì nạp gói ngôn ngữ của dayjs, để giao diện không phụ thuộc thêm thư viện nào.

import { DateTimePicker } from "@mantine/dates";
import type { WidgetProps } from "@rjsf/utils";
import { fromVnWall, vnWall } from "./vnTime";

// Ngày Mantine đưa vào là chuỗi "YYYY-MM-DD" không múi giờ; đọc theo UTC để tháng không lệch ở máy múi giờ phía tây.
const at = (day: string) => new Date(`${day.slice(0, 10)}T00:00:00Z`);
const month = new Intl.DateTimeFormat("vi-VN", { month: "long", year: "numeric", timeZone: "UTC" });
const monthShort = new Intl.DateTimeFormat("vi-VN", { month: "short", timeZone: "UTC" });
const weekday = new Intl.DateTimeFormat("vi-VN", { weekday: "narrow", timeZone: "UTC" });

export function DateTimeField(props: WidgetProps) {
  const { id, value, required, disabled, readonly, label, rawErrors, onChange, onBlur, onFocus, options } = props;
  const wall = typeof value === "string" ? vnWall(value) : null;
  return (
    <DateTimePicker
      id={id}
      label={label}
      // Dòng gợi ý của gói (help, ADR 0050), như các ô khác.
      description={typeof options.description === "string" ? options.description : undefined}
      required={required}
      disabled={disabled || readonly}
      value={wall}
      onChange={(next) => onChange((next && fromVnWall(next)) ?? undefined)}
      onBlur={() => onBlur(id, value)}
      onFocus={() => onFocus(id, value)}
      error={rawErrors?.length ? rawErrors.join("; ") : undefined}
      valueFormat="HH:mm DD/MM/YYYY"
      placeholder="Chọn ngày và giờ"
      clearable
      monthLabelFormat={(day) => month.format(at(day))}
      monthsListFormat={(day) => monthShort.format(at(day))}
      weekdayFormat={(day) => weekday.format(at(day))}
      nextLabel="Tháng sau"
      previousLabel="Tháng trước"
      timePickerProps={{ hoursInputLabel: "Giờ", minutesInputLabel: "Phút" }}
      submitButtonProps={{ "aria-label": "Xong" }}
      popoverProps={{ withinPortal: false }}
    />
  );
}
