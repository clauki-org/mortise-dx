// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Đích của liên kết trong email và thông báo đẩy (ADR 0085): /notices/<mã thông báo>. Liên kết chỉ mang mã, không mang
// mã việc hay hồ sơ; trang đọc dòng thông báo qua Hasura (chỉ dòng của chính người đăng nhập), đánh dấu đã đọc rồi
// chuyển tới nơi chuông sẽ mở (noticeLink): việc trên bảng việc, hay hồ sơ trên mục của gói.

import { useEffect } from "react";
import { Navigate, useParams } from "react-router";
import { useMutation, useQuery } from "urql";
import { MARK_READ, type Notice, noticeLink } from "./notifications";
import { usePackageMenu } from "./PackagePage";
import { Empty, ErrorNotice, Loading } from "./States";

const NOTICE_QUERY =
  "query ($id: uuid!) { core_notifications_by_pk(id: $id) { id kind process case_id task_id title created_at read_at } }";

export function NoticeOpen() {
  const { noticeId = "" } = useParams();
  const packages = usePackageMenu();
  const [{ data, fetching, error }] = useQuery<{ core_notifications_by_pk: Notice | null }>({
    query: NOTICE_QUERY,
    variables: { id: noticeId },
  });
  const [, markRead] = useMutation(MARK_READ);
  const notice = data?.core_notifications_by_pk;
  useEffect(() => {
    if (notice && notice.read_at === null) void markRead({ id: notice.id, at: new Date().toISOString() });
  }, [notice, markRead]);

  if (error) return <ErrorNotice title="Không mở được thông báo" error={error} />;
  if (fetching || !packages.loaded) return <Loading what="thông báo" />;
  // Dòng của người khác hay đơn vị khác trông như không có: Hasura không trả.
  if (!notice)
    return <Empty title="Không tìm thấy thông báo này, hay thông báo không phải của tài khoản đang đăng nhập." />;
  const link = noticeLink(notice, packages.items);
  if (!link) return <Empty title={notice.title} hint="Mở chuông thông báo hay Việc của tôi để xem tiếp." />;
  return <Navigate to={link} replace />;
}
