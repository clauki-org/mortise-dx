// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình "Thiết bị" ở nhóm Chung của menu (ADR 0105): mọi thiết bị của đơn vị người xem với số đo mới nhất của
// từng loại và lúc đo, đọc qua devices.ts. Màn hình của lõi như "Việc của tôi", không do gói khai: thiết bị gửi số đo
// qua MQTT không thuộc gói nào. Tên số đo hiện bằng nhãn tiếng Việt kèm đơn vị của đại lượng đo (quantities.ts); tên
// lạ hiện nguyên như thiết bị gửi, tên gốc luôn nằm ở title để đối chiếu với API.

import { Alert, Button, Paper, Stack, Table, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { DEVICE_LIMIT, type Device, devices, fetchDevices, type Reading } from "./devices";
import { formatDateTime, formatNumber } from "./format";
import { PageHeader } from "./PageHeader";
import { quantityLabel, quantityOf } from "./quantities";
import { Empty, ErrorNotice, Loading } from "./States";
import { useSession } from "./session";
import { TableScroll } from "./TableScroll";

// Bộ giả lập gửi mỗi 5 giây; tải lại mỗi 30 giây đủ để số trên màn hình không cũ quá nửa phút mà không gọi cổng
// liên tục khi màn hình để mở.
const REFRESH_MS = 30_000;

/**
 * Giá trị số đo viết cho người đọc: số theo kiểu Việt Nam kèm đơn vị của đại lượng nếu biết (`%` viết liền, đơn vị khác
 * cách một dấu cách), đúng sai thành Có, Không, giá trị khác ở dạng JSON.
 */
export function readingText(value: unknown, name?: string): string {
  if (typeof value === "number") {
    const unit = name === undefined ? "" : (quantityOf(name)?.unit ?? "");
    return `${formatNumber(value)}${unit === "" || unit === "%" ? unit : ` ${unit}`}`;
  }
  if (typeof value === "boolean") return value ? "Có" : "Không";
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

export function DevicesPage() {
  const { getToken } = useSession();
  const query = useQuery({
    queryKey: ["devices"],
    queryFn: () => fetchDevices(getToken()),
    refetchInterval: REFRESH_MS,
  });

  if (query.isPending) return <Loading what="danh sách thiết bị" />;
  if (query.isError) {
    return (
      <ErrorNotice title="Không tải được danh sách thiết bị" error={query.error} onRetry={() => query.refetch()} />
    );
  }
  const all = devices(query.data);
  return (
    <Stack>
      <PageHeader
        title="Số đo thiết bị"
        description="Mỗi dòng là số đo gần nhất của một cảm biến thuộc đơn vị. Số vượt ngưỡng do ứng dụng đặt sẽ tự khởi tạo hồ sơ xử lý. Trang tự tải lại mỗi 30 giây."
        action={
          <Button variant="default" loading={query.isFetching} onClick={() => query.refetch()}>
            Tải lại
          </Button>
        }
      />
      {all.length > DEVICE_LIMIT && (
        <Alert color="yellow" title={`Chỉ hiện ${DEVICE_LIMIT} thiết bị đầu`}>
          Đơn vị có nhiều thiết bị hơn số màn hình này hiện. Báo bộ phận kỹ thuật nếu cần xem đủ danh sách.
        </Alert>
      )}
      <Paper withBorder radius="md">
        {/* Mục menu có ở mọi bản cài, kể cả org không có thiết bị nào, nên lời báo trống viết cho người dùng
            thường, chỉ dùng từ "thiết bị" của lõi, không nhắc MQTT hay tài khoản thiết bị. */}
        {all.length === 0 ? (
          <Empty
            title="Bạn chưa có thiết bị nào trong hệ thống."
            hint="Khi thiết bị của đơn vị được kết nối vào hệ thống, số đo mới nhất sẽ hiện ở đây."
          />
        ) : (
          <DeviceTable devices={all.slice(0, DEVICE_LIMIT)} />
        )}
      </Paper>
    </Stack>
  );
}

/** Mỗi số đo một dòng, có mã thiết bị ở đầu dòng; thiết bị chưa có số đo nào thì một dòng báo chưa có. */
export function DeviceTable({ devices: shown }: { devices: Device[] }) {
  return (
    <TableScroll label="Thiết bị" minWidth={560}>
      <Table verticalSpacing="sm" horizontalSpacing="md">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Thiết bị</Table.Th>
            <Table.Th>Số đo</Table.Th>
            <Table.Th>Giá trị</Table.Th>
            <Table.Th>Lúc đo</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {shown.flatMap((device) =>
            device.readings.length === 0
              ? [<NoReadingRow key={device.id} device={device} />]
              : device.readings.map((reading) => (
                  <ReadingRow key={`${device.id}/${reading.name}`} device={device} reading={reading} />
                )),
          )}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}

function NoReadingRow({ device }: { device: Device }) {
  return (
    <Table.Tr>
      <Table.Td>{device.name}</Table.Td>
      <Table.Td colSpan={3}>
        <Text size="sm" c="dimmed">
          Chưa có số đo.
        </Text>
      </Table.Td>
    </Table.Tr>
  );
}

function ReadingRow({ device, reading }: { device: Device; reading: Reading }) {
  return (
    <Table.Tr>
      <Table.Td>{device.name}</Table.Td>
      <Table.Td title={reading.name}>{quantityLabel(reading.name)}</Table.Td>
      <Table.Td>{readingText(reading.value, reading.name)}</Table.Td>
      <Table.Td>
        {/* Giờ theo múi giờ của trình duyệt; mốc gốc (UTC) như context-api trả nằm ở title để đối chiếu. */}
        <Text size="sm" c="dimmed" title={reading.observedAt ?? undefined}>
          {reading.observedAt === null ? "Không rõ" : formatDateTime(reading.observedAt)}
        </Text>
      </Table.Td>
    </Table.Tr>
  );
}
