// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Thông báo việc mới hay việc sắp đến hạn (ADR 0073) mà việc đã xong, đã có người khác nhận, hay đã hủy thì tự đánh
// dấu đã đọc. Không có bước này thì chuông còn báo "Việc mới" trong khi "Việc của tôi" không còn việc nào: thông báo
// chỉ được ghi, không ai cập nhật khi việc đóng. NotificationBell.tsx gọi useSettleNotices với các thông báo việc chưa
// đọc mà subscription PENDING_SUBSCRIPTION trả về.

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { useMutation } from "urql";
import { useSession } from "./session";
import { fetchTasks } from "./workflow";

/** Thông báo việc chưa đọc: chỉ việc mới và việc sắp đến hạn mang mã việc của chính người nhận. */
export type PendingNotice = { id: string; task_id: string | null };

// Mọi dòng chưa đọc, không cắt như danh sách của chuông: số trên chuông đếm cả bảng.
export const PENDING_SUBSCRIPTION =
  'subscription { core_notifications(where: { read_at: { _is_null: true }, kind: { _in: ["task", "due"] } }) { id task_id } }';
// Giá trị gửi lên bị bỏ qua: trigger của bảng đặt read_at bằng giờ máy chủ (ADR 0073).
export const MARK_SETTLED =
  "mutation ($ids: [uuid!]!, $at: timestamptz!) { update_core_notifications(where: { id: { _in: $ids }, read_at: { _is_null: true } }, _set: { read_at: $at }) { affected_rows } }";

/** Thông báo mà việc của nó không còn trong danh sách việc đang chờ người xem. */
export function settledIds(pending: PendingNotice[], openTasks: string[]): string[] {
  const open = new Set(openTasks);
  return pending.filter((notice) => notice.task_id !== null && !open.has(notice.task_id)).map((notice) => notice.id);
}

export function useSettleNotices(pending: PendingNotice[]) {
  const { getToken } = useSession();
  const [, markSettled] = useMutation(MARK_SETTLED);
  const sent = useRef(new Set<string>());
  const ids = pending.map((notice) => notice.id).sort();
  // Khóa mang mã các thông báo: thông báo mới tới thì danh sách việc được đọc lại sau lúc đó. Dùng danh sách đọc trước
  // khi việc tồn tại thì thông báo của việc vừa giao bị đánh dấu đã đọc. Khóa bắt đầu bằng "tasks" nên xong một việc
  // (TaskScreen.tsx làm mới "tasks") cũng đọc lại.
  const tasks = useQuery({
    queryKey: ["tasks", "notices", ...ids],
    queryFn: () => fetchTasks(getToken()),
    enabled: ids.length > 0,
  });
  const data = tasks.data;
  useEffect(() => {
    // Đọc danh sách việc lỗi thì không đánh dấu gì: không biết việc nào còn mở.
    if (!data) return;
    const settled = settledIds(
      pending,
      data.map((task) => task.id),
    ).filter((id) => !sent.current.has(id));
    if (settled.length === 0) return;
    for (const id of settled) sent.current.add(id);
    // urql trả lỗi trong kết quả, không ném: bỏ mã khỏi `sent` để lần đọc danh sách việc sau thử đánh dấu lại.
    void markSettled({ ids: settled, at: new Date().toISOString() }).then((result) => {
      if (!result.error) return;
      for (const id of settled) sent.current.delete(id);
      console.warn("Chưa đánh dấu được thông báo của việc đã xong; sẽ thử lại lần đọc sau.", result.error);
    });
  }, [data, pending, markSettled]);
}
