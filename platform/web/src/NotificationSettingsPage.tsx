// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Cài đặt thông báo" (ADR 0085), mở từ chuông hay từ phần tài khoản trên thanh trên: mỗi người bật, tắt email
// cho mình và thông báo đẩy cho trình duyệt đang dùng. Chuông trong ứng dụng luôn bật. workflow-api lưu lựa chọn theo
// tenant và người dùng trong token; trang chỉ gửi bật hay tắt (notificationSettings.ts, pushClient.ts).

import { Paper, Stack, Switch, Text } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  chooseEmail,
  emailHint,
  fetchChannelSettings,
  pushBlocker,
  removePushSubscription,
  savePushSubscription,
} from "./notificationSettings";
import { PageHeader } from "./PageHeader";
import { currentSubscription, pushSupport, subscribePush, unsubscribePush } from "./pushClient";
import { ErrorNotice, Loading } from "./States";
import { useSession } from "./session";

const QUERY_KEY = ["notification-settings"];

export function NotificationSettingsPage() {
  const { getToken } = useSession();
  const queryClient = useQueryClient();
  const support = pushSupport();
  const settings = useQuery({
    queryKey: QUERY_KEY,
    queryFn: async () => {
      // Không đọc được đăng ký của trình duyệt (bị chặn) thì coi như chưa bật đẩy ở đây.
      const subscription = await currentSubscription().catch(() => null);
      return fetchChannelSettings(getToken(), subscription?.endpoint);
    },
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: QUERY_KEY });
  const email = useMutation({ mutationFn: (on: boolean) => chooseEmail(getToken(), on), onSettled: refresh });
  const push = useMutation({
    mutationFn: async ({ on, key }: { on: boolean; key: string | null }) => {
      if (on && key) {
        await savePushSubscription(getToken(), await subscribePush(key));
        return;
      }
      const endpoint = await unsubscribePush();
      if (endpoint) await removePushSubscription(getToken(), endpoint);
    },
    onSettled: refresh,
  });

  const header = (
    <PageHeader
      title="Cài đặt thông báo"
      description="Chuông trong ứng dụng luôn bật. Chọn thêm cách nhận khi không mở ứng dụng."
    />
  );
  if (settings.isPending) return <Loading what="cài đặt thông báo" />;
  if (settings.isError) {
    return (
      <>
        {header}
        <ErrorNotice
          title="Không đọc được cài đặt thông báo"
          error={settings.error}
          onRetry={() => settings.refetch()}
        />
      </>
    );
  }
  const { email: mail, push: pushState } = settings.data;
  const blocker = pushBlocker(support, pushState.key);
  return (
    <Stack>
      {header}
      <Paper withBorder p="md">
        <Stack>
          <Switch
            label="Nhận email"
            description={emailHint(mail)}
            checked={mail.enabled && mail.available}
            disabled={!mail.available || !mail.address || email.isPending}
            onChange={(event) => email.mutate(event.currentTarget.checked)}
          />
          <Switch
            label="Thông báo đẩy trên trình duyệt này"
            description={
              blocker ??
              "Hiện trên máy này cả khi không mở ứng dụng; mỗi trình duyệt bật riêng. Thông báo chỉ có tên việc."
            }
            checked={pushState.subscribed}
            disabled={blocker !== null || push.isPending}
            onChange={(event) => push.mutate({ on: event.currentTarget.checked, key: pushState.key })}
          />
        </Stack>
      </Paper>
      {email.isError && <ErrorNotice title="Không đổi được cài đặt email" error={email.error} />}
      {push.isError && <ErrorNotice title="Không đổi được thông báo đẩy" error={push.error} />}
      <Text size="sm" c="dimmed">
        Email và thông báo đẩy rời máy chủ của đơn vị qua máy chủ thư và dịch vụ đẩy của hãng trình duyệt, nên chỉ mang
        tên việc và liên kết; nội dung hồ sơ chỉ xem được trong ứng dụng.
      </Text>
    </Stack>
  );
}
