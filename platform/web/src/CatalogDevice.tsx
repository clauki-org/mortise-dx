// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khối số đo của thiết bị trên màn hình chi tiết của danh mục (detail.device, ADR 0105): một trường của dòng mang mã
// thiết bị, khối đọc thiết bị đó qua devices.ts bằng token người xem và vẽ bằng bảng của màn hình "Thiết bị"
// (DevicesPage.tsx). CatalogRecord.tsx gọi khối này với giá trị của trường; trường trống là dòng không gắn thiết bị
// nào, và khi đó không có khối. Chữ riêng của gói (tiêu đề, câu khi chưa có số đo) đến từ cấu hình; chữ còn lại chỉ
// dùng từ "thiết bị" của lõi, vì gói có thể gọi thiết bị của mình là cảm biến, đồng hồ hay tên khác.

import { Paper, Stack, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import type { DeviceBlock } from "./catalog";
import { DeviceTable } from "./DevicesPage";
import { fetchDevice, isDeviceCode } from "./devices";
import { ErrorNotice, Loading } from "./States";
import { useSession } from "./session";

// Cùng nhịp với màn hình "Thiết bị", để hai nơi không hiện hai số đo khác nhau quá nửa phút.
const REFRESH_MS = 30_000;

export function CatalogDevice({ block, value }: { block: DeviceBlock; value: unknown }) {
  const code = typeof value === "string" ? value.trim() : "";
  if (!code) return null;
  return (
    <Paper withBorder radius="md" p="md" component="section" aria-label={block.title}>
      <Stack gap="xs">
        <Title order={2} size="h4">
          {block.title}
        </Title>
        {isDeviceCode(code) ? (
          <Readings code={code} empty={block.empty} />
        ) : (
          <Text c="dimmed">Mã thiết bị "{code}" không đúng dạng nên không có số đo.</Text>
        )}
      </Stack>
    </Paper>
  );
}

function Readings({ code, empty }: { code: string; empty?: string }) {
  const { getToken } = useSession();
  const query = useQuery({
    queryKey: ["device", code],
    queryFn: () => fetchDevice(getToken(), code),
    refetchInterval: REFRESH_MS,
  });
  if (query.isPending) return <Loading what="số đo của thiết bị" />;
  if (query.isError) {
    return (
      <ErrorNotice title="Không tải được số đo của thiết bị" error={query.error} onRetry={() => query.refetch()} />
    );
  }
  if (query.data === null || query.data.readings.length === 0) {
    return <Text c="dimmed">{empty ?? `Thiết bị ${code} chưa gửi số đo nào về hệ thống.`}</Text>;
  }
  return <DeviceTable devices={[query.data]} />;
}
