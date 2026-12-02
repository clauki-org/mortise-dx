// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Thiết kế quy trình" của quản trị org (ADR 0102): chọn một quy trình của org, sửa danh sách bước (ProcessSteps),
// xem sơ đồ vẽ từ danh sách (ProcessDiagram), lưu là triển khai phiên bản mới cho mọi đơn vị của org đang có quy trình.
// Quy trình viết tay ngoài tập con chỉ xem được, kèm lý do. workflow-api kiểm quyền, sinh BPMN và ghi nhật ký; trang
// chỉ gửi danh sách bước. Shell.tsx chỉ đặt trang lên menu cho quản trị org (useOrgAdmin).

import { Alert, Button, Grid, Group, Select, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useOrgAdmin } from "./AppsPage";
import { errorText } from "./errorText";
import { formatDateTime } from "./format";
import { PageHeader } from "./PageHeader";
import { ProcessDiagram } from "./ProcessDiagram";
import { ProcessSteps } from "./ProcessSteps";
import {
  type DesignDeployed,
  type DesignHistory,
  fetchDesign,
  fetchDesigns,
  type ProcessDesign,
  type ProcessDesignView,
  restoreDesign,
  saveDesign,
  usedIds,
} from "./processDesign";
import { ErrorNotice, Loading } from "./States";
import { useSession } from "./session";

const LIST_KEY = ["process-designs"];

function History({ rows }: { rows: DesignHistory[] }) {
  if (rows.length === 0) return <Text c="dimmed">Chưa lưu lần nào trên trang này.</Text>;
  return (
    <Table.ScrollContainer minWidth={560}>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Lúc</Table.Th>
            <Table.Th>Người</Table.Th>
            <Table.Th>Việc</Table.Th>
            <Table.Th>Đơn vị đã nhận</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row) => (
            <Table.Tr key={`${row.at}-${row.deployment}`}>
              <Table.Td>{formatDateTime(row.at)}</Table.Td>
              <Table.Td>{row.actor}</Table.Td>
              <Table.Td>
                {row.action === "deploy" ? "Triển khai bản mới" : "Về bản gốc"} (từ phiên bản {row.from_version})
                {row.failed && (
                  <Text c="red" size="sm">
                    Hỏng giữa chừng: {row.failed}
                  </Text>
                )}
              </Table.Td>
              <Table.Td>{row.tenants.join(", ") || "chưa đơn vị nào"}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

function ReadOnly({ view }: { view: ProcessDesignView }) {
  return (
    <Stack gap="md">
      <Alert color="yellow" title="Chỉ xem được">
        {view.reason}
      </Alert>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Nút</Table.Th>
            <Table.Th>Loại</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {view.nodes.map((node) => (
            <Table.Tr key={node.id}>
              <Table.Td>{node.name}</Table.Td>
              <Table.Td>{{ task: "Bước người làm", wait: "Bước chờ", end: "Kết thúc" }[node.kind]}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Stack>
  );
}

type EditorProps = { view: ProcessDesignView & { design: ProcessDesign }; onDone: (text: string) => void };

function Editor({ view, onDone }: EditorProps) {
  const { getToken } = useSession();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<ProcessDesign>(view.design);
  const [existing] = useState(() => usedIds(view.design));
  const after = async (result: DesignDeployed, what: string) => {
    onDone(
      result.changed
        ? `${what} phiên bản ${result.version} cho ${result.tenants.join(", ")}. Hồ sơ đang chạy giữ phiên bản cũ.`
        : "Không có gì thay đổi.",
    );
    await queryClient.invalidateQueries({ queryKey: LIST_KEY });
  };
  const save = useMutation({
    mutationFn: () => saveDesign(getToken(), view.key, view.version, draft),
    onSuccess: (result) => after(result, "Đã triển khai"),
  });
  const restore = useMutation({
    mutationFn: () => restoreDesign(getToken(), view.key, view.version),
    onSuccess: (result) => after(result, "Đã trả về bản gốc,"),
  });
  const pending = save.isPending || restore.isPending;
  const failure = save.error ?? restore.error;
  return (
    <Stack gap="md">
      {failure && (
        <Alert color="red" title="Chưa lưu được" role="alert">
          {errorText(failure).text}
        </Alert>
      )}
      <Grid gap="lg">
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Stack gap="sm">
            <TextInput
              label="Tên quy trình"
              value={draft.name}
              onChange={(event) => setDraft({ ...draft, name: event.currentTarget.value })}
              disabled={pending}
            />
            <ProcessSteps
              design={draft}
              roles={view.roles}
              existing={existing}
              taken={view.taken}
              disabled={pending}
              onChange={setDraft}
            />
            <TextInput
              label="Tên điểm kết thúc khi hồ sơ đi hết các bước"
              value={draft.end_name}
              onChange={(event) => setDraft({ ...draft, end_name: event.currentTarget.value })}
              disabled={pending}
            />
          </Stack>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <ProcessDiagram design={draft} />
        </Grid.Col>
      </Grid>
      <Text size="sm" c="dimmed">
        Lưu là triển khai phiên bản mới cho mọi đơn vị đang có quy trình này. Hồ sơ mới đi theo phiên bản mới; hồ sơ
        đang chạy giữ phiên bản cũ. Bước mới nhận biểu mẫu mặc định (ô ý kiến và nút).
      </Text>
      <Group>
        <Button onClick={() => save.mutate()} loading={save.isPending} disabled={pending}>
          Lưu và triển khai
        </Button>
        <Button variant="default" onClick={() => setDraft(view.design)} disabled={pending}>
          Bỏ thay đổi
        </Button>
        {view.designed && (
          <Button
            variant="default"
            color="red"
            onClick={() => restore.mutate()}
            loading={restore.isPending}
            disabled={pending}
          >
            Về bản gốc
          </Button>
        )}
      </Group>
    </Stack>
  );
}

function Designer({ processKey }: { processKey: string }) {
  const { getToken } = useSession();
  const view = useQuery({ queryKey: [...LIST_KEY, processKey], queryFn: () => fetchDesign(getToken(), processKey) });
  // Lời báo đã lưu nằm ngoài Editor: lưu xong thì phiên bản đổi và Editor dựng lại từ đầu.
  const [done, setDone] = useState<string | null>(null);
  if (view.isPending) return <Loading what="quy trình" />;
  if (view.error) {
    return <ErrorNotice title="Không đọc được quy trình" error={view.error} onRetry={() => view.refetch()} />;
  }
  const data = view.data;
  return (
    <Stack gap="xl">
      {done && (
        <Alert color="green" title="Đã lưu" role="status" withCloseButton onClose={() => setDone(null)}>
          {done}
        </Alert>
      )}
      {/* key theo phiên bản: lưu xong thì bản nháp đặt lại theo phiên bản mới. */}
      {data.design ? (
        <Editor key={`${data.key}-${data.version}`} view={{ ...data, design: data.design }} onDone={setDone} />
      ) : (
        <ReadOnly view={data} />
      )}
      <Stack gap="sm">
        <Title order={2} size="h4">
          Lịch sử triển khai
        </Title>
        <History rows={data.history} />
      </Stack>
    </Stack>
  );
}

export function ProcessDesignerPage() {
  const orgAdmin = useOrgAdmin();
  const { getToken } = useSession();
  const [selected, setSelected] = useState<string | null>(null);
  const list = useQuery({ queryKey: LIST_KEY, queryFn: () => fetchDesigns(getToken()), enabled: orgAdmin === true });
  const header = (
    <PageHeader
      title="Thiết kế quy trình"
      description="Thêm, bớt, sắp lại các bước của quy trình, chọn người làm, nút duyệt, nhánh rẽ, bước chờ. Sơ đồ vẽ từ danh sách bước."
    />
  );
  if (orgAdmin === undefined) return <Loading what="danh sách quy trình" />;
  if (orgAdmin === false) {
    return (
      <>
        {header}
        <Alert color="yellow" title="Chỉ quản trị đơn vị gốc mở được trang này">
          Trang này dành cho quản trị của đơn vị gốc (đơn vị trên cùng), vì thay đổi ở đây áp cho mọi đơn vị.
        </Alert>
      </>
    );
  }
  if (list.isPending) return <Loading what="danh sách quy trình" />;
  if (list.error) {
    return (
      <>
        {header}
        <ErrorNotice title="Không đọc được quy trình" error={list.error} onRetry={() => list.refetch()} />
      </>
    );
  }
  return (
    <Stack gap="lg">
      {header}
      <Select
        label="Quy trình"
        placeholder="Chọn quy trình"
        maw={480}
        data={list.data.map((row) => ({
          value: row.key,
          label: `${row.name}${row.editable ? "" : " (chỉ xem)"}${row.designed ? " (bản đã chỉnh)" : ""}`,
        }))}
        value={selected}
        onChange={setSelected}
        searchable
      />
      {selected && <Designer key={selected} processKey={selected} />}
    </Stack>
  );
}
