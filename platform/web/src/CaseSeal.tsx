// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Khung niêm phong trên màn hình một hồ sơ (ADR 0053, 0089): "Đã niêm phong", lúc niêm phong, mã băm và nút "Kiểm lại".
// Nút hỏi workflow-api dựng lại bản JSON của hồ sơ từ lịch sử Flowable và so với băm đã niêm phong và với dòng nhật ký
// lúc niêm phong, như `make seal-verify` cho riêng hồ sơ này. CaseScreen.tsx đặt khung khi hồ sơ có niêm phong.

import { Alert, Button, Code, Group, Paper, Stack, Text, Title } from "@mantine/core";
import { useMutation } from "@tanstack/react-query";
import { checkSeal } from "./audit";
import type { CaseSeal as Seal } from "./cases";
import { formatDateTime } from "./format";
import { ErrorNotice } from "./States";
import { StatusBadge } from "./StatusBadge";
import { useSession } from "./session";

export function CaseSeal({ id, seal }: { id: string; seal: Seal }) {
  const { getToken } = useSession();
  const check = useMutation({ mutationFn: () => checkSeal(getToken(), id) });
  const result = check.data;
  return (
    <Paper withBorder radius="md" p="md">
      <Stack gap="sm">
        <Group gap="xs">
          <Title order={2} size="h5">
            Niêm phong
          </Title>
          <StatusBadge tone="ok">Đã niêm phong</StatusBadge>
          <Text size="sm" c="gray.7">
            lúc {formatDateTime(seal.sealed_at)}
          </Text>
        </Group>
        <Text size="sm">Mã băm SHA-256 của hồ sơ lúc kết thúc:</Text>
        <Code block style={{ overflowWrap: "anywhere", whiteSpace: "pre-wrap" }}>
          {seal.hash}
        </Code>
        <Group>
          <Button variant="default" onClick={() => check.mutate()} loading={check.isPending}>
            Kiểm lại
          </Button>
        </Group>
        {check.error && <ErrorNotice title="Không kiểm được niêm phong" error={check.error} />}
        {result?.intact && (
          <Alert color="green" title="Khớp niêm phong" role="status">
            Lịch sử của hồ sơ vẫn như lúc niêm phong (kiểm lúc {formatDateTime(result.checked_at)}).
          </Alert>
        )}
        {result && !result.intact && (
          <Alert color="red" title="Không khớp niêm phong" role="alert">
            Hồ sơ không còn như lúc niêm phong. Báo bộ phận kỹ thuật để đối chiếu với bản sao lưu. Chi tiết:{" "}
            {result.problems.join(". ")}.
          </Alert>
        )}
      </Stack>
    </Paper>
  );
}
