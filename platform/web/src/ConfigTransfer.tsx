// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Hai nút "Xuất cấu hình", "Nhập cấu hình" trên trang "Ứng dụng" (ADR 0075). Xuất đọc ba bảng của org qua GraphQL
// và tải về ba khóa của preset.yaml (configTransfer.ts). Nhập đọc tệp, kiểm từng dòng (configTransferCheck.ts), so
// với bản cài (configTransferPlan.ts), hiện phần xem trước, rồi "Áp dụng" ghi từng dòng (configTransferWrite.ts).
// AppsPage.tsx chỉ đặt hai nút cho quản trị org; quyền thật do Hasura kiểm.

import { Alert, Button, FileButton, Group, Modal, Stack } from "@mantine/core";
import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useClient } from "urql";
import { download } from "./CatalogExport";
import { OutcomeView, PlanView, ProblemList } from "./ConfigTransferPreview";
import {
  EXPORT_QUERY,
  type ExportData,
  exportName,
  exportText,
  rowsOf,
  sectionsOf,
  TRANSFER_CONTEXT,
  uninstalled,
} from "./configTransfer";
import { type ConfigFile, FileError, readConfigFile } from "./configTransferCheck";
import { type Plan, planImport } from "./configTransferPlan";
import { applySteps } from "./configTransferWrite";
import { ReadableError } from "./errorText";
import { ErrorNotice, Loading } from "./States";

type Client = ReturnType<typeof useClient>;

/** Ba bảng của org và gói đã cài, đọc mới mỗi lần: phần xem trước phải đúng với lúc bấm. */
async function readCurrent(client: Client): Promise<ExportData> {
  const result = await client.query<ExportData>(EXPORT_QUERY, {}, TRANSFER_CONTEXT).toPromise();
  if (result.error || !result.data) {
    throw new ReadableError("Không đọc được cấu hình hiện tại của org. Tải lại trang rồi thử lại.");
  }
  return result.data;
}

function ExportButton({ tenant }: { tenant: string }) {
  const client = useClient();
  const run = useMutation({
    mutationFn: async () => {
      const data = await readCurrent(client);
      const rows = rowsOf(data);
      const text = exportText(sectionsOf(rows, tenant, data.platform_apps_by_tenant));
      download(new Blob([text], { type: "application/yaml;charset=utf-8" }), exportName(tenant));
      return uninstalled(rows, data.platform_apps_by_tenant);
    },
  });
  return (
    <Stack gap={4} align="flex-end">
      <Button variant="default" onClick={() => run.mutate()} loading={run.isPending}>
        Xuất cấu hình
      </Button>
      {run.error && <ErrorNotice title="Chưa xuất được cấu hình" error={run.error} />}
      {run.data && run.data.length > 0 && (
        <Alert color="yellow" maw={420} title="Bỏ dòng của gói không còn cài">
          Tệp không có phần chỉnh của: {run.data.join(", ")}.
        </Alert>
      )}
    </Stack>
  );
}

type Checked = { file: ConfigFile; plan: Plan | null };

async function checkFile(client: Client, chosen: File, tenant: string): Promise<Checked> {
  let text: string;
  try {
    text = await chosen.text();
  } catch {
    throw new ReadableError("Không đọc được tệp đã chọn. Chọn lại tệp.");
  }
  let file: ConfigFile;
  try {
    file = readConfigFile(text, tenant);
  } catch (error) {
    if (error instanceof FileError) throw new ReadableError(error.message);
    throw error;
  }
  if (file.problems.length > 0) return { file, plan: null };
  const data = await readCurrent(client);
  return { file, plan: planImport(file, rowsOf(data), data.platform_apps_by_tenant) };
}

function ImportBody({ tenant, checked }: { tenant: string; checked: Checked }) {
  const client = useClient();
  // Gửi một lần: nút khóa theo trạng thái chỉ đổi ở lần vẽ sau, lần bấm thứ hai đến sớm thì gửi lại từ đầu.
  const sending = useRef(false);
  const apply = useMutation({
    mutationFn: (plan: Plan) =>
      applySteps(plan.steps, (query, variables) =>
        client.mutation<{ result: unknown }>(query, variables, TRANSFER_CONTEXT).toPromise(),
      ),
    onSettled: () => {
      sending.current = false;
    },
  });
  const { file, plan } = checked;
  if (!plan) return <ProblemList problems={file.problems} />;
  if (apply.data) return <OutcomeView outcome={apply.data} />;
  const send = () => {
    if (sending.current) return;
    sending.current = true;
    apply.mutate(plan);
  };
  return (
    <Stack gap="sm">
      <PlanView file={file} plan={plan} current={tenant} />
      {apply.error && <ErrorNotice title="Chưa áp dụng được" error={apply.error} />}
      <Group justify="flex-end">
        <Button onClick={send} disabled={plan.steps.length === 0} loading={apply.isPending}>
          Áp dụng
        </Button>
      </Group>
    </Stack>
  );
}

function ImportButton({ tenant }: { tenant: string }) {
  const client = useClient();
  const [open, setOpen] = useState(false);
  // Chọn lại đúng tệp vừa sửa thì ô chọn tệp không báo đổi; xóa lựa chọn sau mỗi lần để lần sau vẫn đọc lại tệp.
  const reset = useRef<() => void>(null);
  const check = useMutation({ mutationFn: (chosen: File) => checkFile(client, chosen, tenant) });
  const choose = (chosen: File | null) => {
    if (!chosen) return;
    setOpen(true);
    check.mutate(chosen);
    reset.current?.();
  };
  return (
    <>
      <FileButton resetRef={reset} onChange={choose} accept=".yaml,.yml,application/yaml,text/yaml">
        {(props) => (
          <Button variant="default" {...props}>
            Nhập cấu hình
          </Button>
        )}
      </FileButton>
      <Modal
        opened={open}
        onClose={() => setOpen(false)}
        title="Nhập cấu hình"
        size="xl"
        closeButtonProps={{ "aria-label": "Đóng hộp nhập cấu hình" }}
      >
        {check.isPending && <Loading what="tệp cấu hình" />}
        {check.error && <ErrorNotice title="Không đọc được tệp cấu hình" error={check.error} />}
        {check.data && <ImportBody key={check.submittedAt} tenant={tenant} checked={check.data} />}
      </Modal>
    </>
  );
}

/** Hai nút đặt ở đầu trang "Ứng dụng"; `tenant` là tenant gốc của quản trị org đang đăng nhập. */
export function ConfigTransfer({ tenant }: { tenant: string }) {
  return (
    <Group gap="xs" align="flex-start">
      <ImportButton tenant={tenant} />
      <ExportButton tenant={tenant} />
    </Group>
  );
}
