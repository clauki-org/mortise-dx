// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần "Người làm" trên màn hình một việc (ADR 0111): ai đang giữ việc, nút nhận việc, chọn một người trong đơn vị có
// vai trò của bước để chuyển việc (nhãn khác "Giao cho" mà biểu mẫu bút phê dùng cho vai trò xử lý bước sau), và trả việc về nhóm. Danh sách người và quyền giao do workflow-api quyết định: người không
// được giao việc này nhận 403 và phần này không hiện, việc vẫn làm được như trước. Giao cho người khác thì việc rời
// "Việc của tôi" của người đang xem, nên về lại bảng việc.

import { Button, Group, Paper, Select, Stack, Text, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";
import { ApiError } from "./api";
import { ErrorNotice } from "./States";
import { useSession } from "./session";
import { assignTask, fetchTaskPeople, type Task } from "./workflow";

/** Tên của người đang giữ việc; người đã rời đơn vị hay bị khóa không có trong danh sách thì ghi chung. */
function holderText(assignee: string | null, people: { sub: string; name: string }[], me: string): string {
  if (assignee === null) return "Chưa giao cho ai: mọi người có vai trò của bước đều thấy việc này.";
  if (assignee === me) return "Bạn đang giữ việc này.";
  return `Đang giao cho ${people.find((person) => person.sub === assignee)?.name ?? "một người khác"}.`;
}

export function TaskAssign({ task }: { task: Task }) {
  const { getToken, user } = useSession();
  const me = user.profile.sub;
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [chosen, setChosen] = useState<string | null>(null);
  const people = useQuery({
    queryKey: ["task-people", task.id],
    queryFn: () => fetchTaskPeople(getToken(), task.id),
    retry: false,
  });
  const assign = useMutation({
    mutationFn: (assignee: string | null) => assignTask(getToken(), task.id, assignee),
    onSuccess: async (_, assignee) => {
      // Trả về nhóm thì người xem vẫn có vai trò của bước và thấy việc; giao cho người khác thì việc rời bảng của họ.
      // Rời màn hình trước khi đọc lại bảng việc, để không thoáng hiện "Việc này không còn chờ bạn".
      if (assignee !== null && assignee !== me) navigate("/tasks", { state: { handed: task.name } });
      await queryClient.invalidateQueries({ queryKey: ["tasks"] });
      await queryClient.invalidateQueries({ queryKey: ["task-people", task.id] });
    },
  });
  // 403, 404: người xem không được giao việc này; không có gì để hiện.
  if (people.isPending || (people.error instanceof ApiError && [403, 404].includes(people.error.status))) return null;
  if (people.isError) return <ErrorNotice title="Không tải được danh sách người nhận việc" error={people.error} />;
  const { assignee, people: list } = people.data;
  const others = list
    .filter((person) => person.sub !== assignee)
    .map((person) => ({ value: person.sub, label: person.name }));
  const canTake = assignee !== me && list.some((person) => person.sub === me);
  return (
    <Paper withBorder radius="md" p="md" component="section" aria-labelledby={`assign-${task.id}`}>
      <Stack gap="xs">
        <Title order={2} size="h5" id={`assign-${task.id}`}>
          Người làm
        </Title>
        <Text size="sm">{holderText(assignee, list, me)}</Text>
        <Group align="flex-end" gap="xs">
          <Select
            label="Chuyển việc này cho"
            placeholder={others.length === 0 ? "Không có ai khác nhận được việc này" : "Chọn người trong đơn vị"}
            data={others}
            value={chosen}
            onChange={setChosen}
            searchable
            nothingFoundMessage="Không có ai khớp"
            disabled={others.length === 0 || assign.isPending}
            comboboxProps={{ withinPortal: false }}
            w={260}
          />
          <Button
            variant="default"
            disabled={chosen === null}
            loading={assign.isPending && assign.variables === chosen}
            onClick={() => chosen && assign.mutate(chosen)}
          >
            Chuyển
          </Button>
          {canTake && (
            <Button
              variant="default"
              loading={assign.isPending && assign.variables === me}
              onClick={() => assign.mutate(me)}
            >
              Nhận việc
            </Button>
          )}
          {assignee !== null && (
            <Button
              variant="subtle"
              loading={assign.isPending && assign.variables === null}
              onClick={() => assign.mutate(null)}
            >
              Trả về nhóm
            </Button>
          )}
        </Group>
        {assign.isError && <ErrorNotice title="Không giao được việc" error={assign.error} />}
      </Stack>
    </Paper>
  );
}
