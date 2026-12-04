// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Giả lập thiết bị" (ADR 0104): công cụ demo cho quản trị đơn vị. Mỗi thiết bị giả lập của đơn vị một thẻ với
// số đo hiện tại và tình trạng; nút bấm nhanh ép một số đo (ví dụ độ ẩm 78%), ô nhập giá trị khác, "Mất tín hiệu" và
// "Bình thường". Bộ giả lập gửi lại giá trị ép mỗi lượt qua MQTT như thiết bị thật, nên luật ngưỡng thấy giá trị kéo
// dài và mở hồ sơ sau thời gian giữ. Chỉ có khi bản cài bật SIMULATOR_CONTROL; phần không có React ở simulator.ts.

import { Alert, Badge, Button, Card, Group, SimpleGrid, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError } from "./api";
import { formatDateTime } from "./format";
import { isTenantAdmin } from "./menu";
import { PageHeader } from "./PageHeader";
import { Empty, ErrorNotice, Loading } from "./States";
import { useSession } from "./session";
import {
  fetchSimulator,
  formatReading,
  type MeasurementInfo,
  parseReading,
  presetLabel,
  type Reading,
  resetDevice,
  SIMULATOR_KEY,
  type SimDevice,
  type SimSnapshot,
  STATE_COLORS,
  STATE_LABELS,
  setOverride,
  silence,
} from "./simulator";

export type DeviceActions = {
  onSet: (measurement: string, value: Reading) => void;
  onSilence: () => void;
  onReset: () => void;
  busy: boolean;
};

function ValueInput({
  name,
  device,
  info,
  onSet,
  busy,
}: { name: string; device: SimDevice; info?: MeasurementInfo } & Pick<DeviceActions, "onSet" | "busy">) {
  const [text, setText] = useState("");
  const value = parseReading(text, device.measurements[name]);
  const label = info?.label ?? name;
  const yesNo = typeof device.measurements[name] === "boolean";
  return (
    <Group gap="xs" align="flex-end" wrap="nowrap">
      <TextInput
        size="xs"
        label={`${label} khác`}
        placeholder={yesNo ? "có hay không" : "ví dụ 80"}
        value={text}
        onChange={(event) => setText(event.currentTarget.value)}
        error={text && value === null ? (yesNo ? "Nhập có hay không" : "Nhập một số") : undefined}
      />
      <Button
        size="xs"
        variant="default"
        disabled={value === null || busy}
        onClick={() => value !== null && onSet(name, value)}
        aria-label={`Gửi ${label.toLowerCase()} của ${device.device}`}
      >
        Gửi
      </Button>
    </Group>
  );
}

/** Thẻ một thiết bị; tách khỏi phần đọc dữ liệu để kiểm thử dựng thẳng được. */
export function DeviceCard({
  device,
  measurements,
  actions,
}: {
  device: SimDevice;
  measurements: Record<string, MeasurementInfo>;
  actions: DeviceActions;
}) {
  const names = Object.keys(device.measurements);
  return (
    <Card withBorder radius="md" padding="md">
      <Stack gap="sm">
        <Group justify="space-between" wrap="nowrap">
          <Title order={2} size="h4">
            {device.device}
          </Title>
          <Badge color={STATE_COLORS[device.state]} variant="light">
            {STATE_LABELS[device.state]}
          </Badge>
        </Group>
        <Table withRowBorders={false} verticalSpacing={2}>
          <Table.Tbody>
            {names.map((name) => (
              <Table.Tr key={name}>
                <Table.Td>{measurements[name]?.label ?? name}</Table.Td>
                <Table.Td fw={600}>
                  {formatReading(device.measurements[name], measurements[name])}
                  {name in device.overrides && " (ép)"}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
        <Text size="xs" c="dimmed">
          {device.lastSentAt ? `Gửi lần cuối: ${formatDateTime(device.lastSentAt)}` : "Chưa gửi lần nào"}
        </Text>
        <Group gap="xs">
          {names.flatMap((name) =>
            (measurements[name]?.presets ?? []).map((value) => (
              <Button
                key={`${name}-${String(value)}`}
                size="xs"
                variant="light"
                disabled={actions.busy}
                onClick={() => actions.onSet(name, value)}
              >
                {presetLabel(name, value, measurements[name])}
              </Button>
            )),
          )}
        </Group>
        {names.map((name) => (
          <ValueInput
            key={name}
            name={name}
            device={device}
            info={measurements[name]}
            onSet={actions.onSet}
            busy={actions.busy}
          />
        ))}
        <Group gap="xs">
          <Button
            size="xs"
            color="red"
            variant="light"
            disabled={actions.busy || device.state === "silent"}
            onClick={actions.onSilence}
          >
            Mất tín hiệu
          </Button>
          <Button size="xs" variant="default" disabled={actions.busy} onClick={actions.onReset}>
            Bình thường
          </Button>
        </Group>
      </Stack>
    </Card>
  );
}

function Devices({ snapshot }: { snapshot: SimSnapshot }) {
  const { getToken } = useSession();
  const client = useQueryClient();
  const change = useMutation({
    mutationFn: (run: () => Promise<SimDevice>) => run(),
    onSuccess: () => client.invalidateQueries({ queryKey: SIMULATOR_KEY }),
  });
  if (snapshot.devices.length === 0) return <Empty title="Đơn vị chưa có thiết bị giả lập nào" />;
  return (
    <Stack gap="sm">
      {change.error && <ErrorNotice title="Không đổi được thiết bị" error={change.error} />}
      <SimpleGrid cols={{ base: 1, md: 2 }}>
        {snapshot.devices.map((device) => (
          <DeviceCard
            key={device.device}
            device={device}
            measurements={snapshot.measurements}
            actions={{
              busy: change.isPending,
              onSet: (name, value) => change.mutate(() => setOverride(getToken(), device.device, name, value)),
              onSilence: () => change.mutate(() => silence(getToken(), device.device)),
              onReset: () => change.mutate(() => resetDevice(getToken(), device.device)),
            }}
          />
        ))}
      </SimpleGrid>
    </Stack>
  );
}

export function SimulatorPage() {
  const { getToken } = useSession();
  const allowed = isTenantAdmin(getToken());
  // Đọc lại mỗi 5 giây, bằng nhịp gửi của bộ giả lập, để số đo và tình trạng trên thẻ đi cùng thiết bị.
  const found = useQuery({
    queryKey: SIMULATOR_KEY,
    queryFn: () => fetchSimulator(getToken()),
    enabled: allowed,
    refetchInterval: 5000,
  });
  const header = (
    <PageHeader
      title="Giả lập thiết bị"
      description="Số đo của các thiết bị giả lập thuộc đơn vị. Bấm một nút để thiết bị gửi giá trị đó liên tục, hay ngừng gửi."
    />
  );
  const note = (
    <Alert color="blue" title="Công cụ cho bản demo">
      Các thiết bị ở đây là thiết bị giả lập, không phải thiết bị thật. Giá trị ép được gửi lại mỗi 5 giây cho tới khi
      bấm "Bình thường"; luật ngưỡng mở hồ sơ sau thời gian giữ của bản cài.
    </Alert>
  );
  if (!allowed) {
    return (
      <Stack>
        {header}
        <Alert color="yellow" title="Chỉ quản trị đơn vị mở được trang này">
          Trang này dành cho tài khoản có vai trò quản trị đơn vị.
        </Alert>
      </Stack>
    );
  }
  const off = found.error instanceof ApiError && found.error.status === 404;
  return (
    <Stack>
      {header}
      {note}
      {found.isPending && <Loading what="thiết bị giả lập" />}
      {off && (
        <Empty
          title="Bản cài này không bật bộ giả lập thiết bị"
          hint="Báo bộ phận kỹ thuật nếu cần bật. Chi tiết: SIMULATOR_CONTROL=on."
        />
      )}
      {found.error && !off && <ErrorNotice title="Không đọc được bộ giả lập" error={found.error} />}
      {found.data && <Devices snapshot={found.data} />}
    </Stack>
  );
}
