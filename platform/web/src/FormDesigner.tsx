// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trình thiết kế biểu mẫu cho quản trị org (ADR 0096), mở ở <đường dẫn của mục>/design từ nút "Thiết kế biểu mẫu"
// (EditMode.tsx). Ba ô: trường có thể thêm, khung biểu mẫu (FormDesignCanvas.tsx), thuộc tính (FormDesignProps.tsx);
// bên dưới là bản xem trước vẽ bằng đúng FormFields và đúng hàm trộn của biểu mẫu thật. "Lưu" ghi phần chỉnh vào
// platform.config_overrides qua cùng câu lệnh của chế độ Chỉnh sửa (editDraft.ts); trigger của CSDL là nơi kiểm cuối.
// Trường tùy chỉnh mới thêm bằng CustomFieldsEditor, ghi ngay như ở danh mục.

import { Alert, Anchor, Button, Grid, Group, List, Paper, Stack, Text } from "@mantine/core";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { useClient } from "urql";
import { useOrgAdmin } from "./AppsPage";
import { refusalText } from "./apps";
import { CustomFieldsEditor } from "./CustomFieldsDialog";
import { checkedConfig } from "./configEffective";
import { type ItemOverride, mergeConfig } from "./configOverrides";
import { type CustomField, withInputs } from "./customFields";
import { EDIT_CONTEXT, mutationOf, saveOrder } from "./editDraft";
import { ownOverrides } from "./editModel";
import { FormDesignCanvas } from "./FormDesignCanvas";
import { FormDesignProps } from "./FormDesignProps";
import { FormFields } from "./FormFields";
import { type FormConfig, formForRoles, formProblems, type Values } from "./formConfig";
import { type Design, designChanges, designOf, designOverrides, fieldOverrides, withDefinitions } from "./formDesign";
import { findItem, itemPath, type MenuItem, rolesOf } from "./menu";
import { usePackageMenu } from "./PackagePage";
import { PageHeader } from "./PageHeader";
import { Loading } from "./States";
import { useSession } from "./session";
import { useCustomFields } from "./useCustomFields";

export function FormDesigner({ app, item }: { app: string; item: string }) {
  const orgAdmin = useOrgAdmin();
  const { baseItems, overrides, loaded } = usePackageMenu();
  const entry = findItem(baseItems, app, item);
  if (orgAdmin === undefined || !loaded) return <Loading />;
  if (!orgAdmin || !entry || entry.component !== "form") {
    return (
      <Alert color="yellow" title="Không mở được trình thiết kế">
        Chỉ quản trị đơn vị gốc thiết kế được biểu mẫu của ứng dụng.
      </Alert>
    );
  }
  const problems = formProblems(entry.config as FormConfig);
  if (problems.length > 0) {
    return (
      <Alert color="red" title="Cấu hình biểu mẫu của ứng dụng sai">
        Báo bộ phận kỹ thuật sửa trước khi thiết kế. Chi tiết: {problems.join("; ")}.
      </Alert>
    );
  }
  return <DesignerBody entry={entry} saved={overrides} />;
}

function DesignerBody({ entry, saved }: { entry: MenuItem; saved: ItemOverride[] }) {
  const base = entry.config as FormConfig;
  const table = base.submit.insert;
  const custom = useCustomFields(table);
  const [design, setDesign] = useState<Design | null>(null);
  const [selected, setSelected] = useState<string>();
  const [adding, setAdding] = useState(false);
  // Bản thiết kế dựng một lần từ phần đã lưu; định nghĩa trường tùy chỉnh đổi về sau (vừa thêm, vừa xóa) thì chỉ bổ
  // sung, không xóa điều quản trị đang sắp.
  // biome-ignore lint/correctness/useExhaustiveDependencies: chỉ dựng lại khi định nghĩa đổi, không khi phần chỉnh đã lưu đọc lại sau "Lưu".
  useEffect(() => {
    if (!custom.settled) return;
    setDesign((now) =>
      now
        ? withDefinitions(now, base, custom.fields)
        : designOf(base, custom.fields, fieldOverrides(ownOverrides(saved, entry))),
    );
  }, [custom.settled, custom.fields, base]);
  if (!design) return <Loading />;
  return (
    <Stack>
      <PageHeader
        title={`Thiết kế biểu mẫu: ${entry.label}`}
        description="Kéo trường vào biểu mẫu, chia phần, đặt hai trường chung một dòng. Thay đổi áp cho đơn vị gốc và mọi đơn vị trực thuộc sau khi lưu."
      />
      <Anchor component={Link} to={itemPath(entry)}>
        Quay lại biểu mẫu
      </Anchor>
      <FormDesignCanvas design={design} selected={selected} onDesign={setDesign} onSelect={setSelected}>
        {(available, canvas) => (
          <Grid>
            <Grid.Col span={{ base: 12, md: 3 }}>
              <Stack gap="sm">
                {available}
                {table ? (
                  <Button variant="default" aria-expanded={adding} onClick={() => setAdding(!adding)}>
                    + Trường tùy chỉnh
                  </Button>
                ) : (
                  <Text size="sm" c="dimmed">
                    Biểu mẫu khởi tạo quy trình không có trường tùy chỉnh: trường tùy chỉnh thuộc một bảng.
                  </Text>
                )}
              </Stack>
            </Grid.Col>
            <Grid.Col span={{ base: 12, md: 5 }}>{canvas}</Grid.Col>
            <Grid.Col span={{ base: 12, md: 4 }}>
              <FormDesignProps design={design} target={selected} onDesign={setDesign} />
            </Grid.Col>
          </Grid>
        )}
      </FormDesignCanvas>
      {adding && table && (
        <Paper withBorder radius="md" p="md" component="section" aria-label="Trường tùy chỉnh">
          <Text size="sm" mb="sm">
            Thêm, sửa, xóa trường ở đây được lưu ngay; trường mới đứng cuối biểu mẫu, kéo vào phần cần đặt rồi bấm
            "Lưu".
          </Text>
          <CustomFieldsEditor app={entry.app} tables={[{ source: table, label: base.title }]} />
        </Paper>
      )}
      <SaveBar
        entry={entry}
        saved={saved}
        design={design}
        onReset={() => setDesign(designOf(base, custom.fields, []))}
      />
      <Preview base={base} design={design} definitions={custom.fields} />
    </Stack>
  );
}

type SaveProps = { entry: MenuItem; saved: ItemOverride[]; design: Design; onReset: () => void };

/** Danh sách thay đổi chờ lưu, lời từ chối của CSDL, và các nút Lưu, Về mặc định. */
function SaveBar({ entry, saved, design, onReset }: SaveProps) {
  const client = useClient();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [refusals, setRefusals] = useState<string[]>([]);
  const wanted = designOverrides(design);
  const labelOf = (target: string) => design.fields[target]?.look.label ?? target;
  const changes = designChanges(entry, saved, wanted, labelOf);
  // Kiểm như lúc biểu mẫu đọc (formProblems): phần chỉnh qua được CSDL mà làm cấu hình hỏng thì biểu mẫu âm thầm dùng
  // bản gốc, nên không cho lưu.
  const { problems } = checkedConfig("form", entry.config, wanted);

  const save = async () => {
    setBusy(true);
    setNotice("");
    const failed: string[] = [];
    // Từng thay đổi một, xóa trước ghi: một dòng bị từ chối không kéo theo dòng khác, lý do gắn đúng dòng.
    for (const change of saveOrder(changes)) {
      const { query, variables } = mutationOf(change);
      const result = await client.mutation(query, variables, EDIT_CONTEXT).toPromise();
      if (result.error) failed.push(`${change.note}: ${refusalText(result.error) ?? "không gửi được, thử lại sau."}`);
    }
    setRefusals(failed);
    setNotice(failed.length === 0 ? `Đã lưu ${changes.length} thay đổi.` : `${failed.length} thay đổi bị từ chối.`);
    setBusy(false);
  };
  return (
    <Paper withBorder radius="md" p="md" component="section" aria-label="Lưu thiết kế">
      <Stack gap="sm">
        {problems.length > 0 && (
          <Alert color="red" title="Thiết kế này làm biểu mẫu sai hợp đồng, chưa lưu được">
            {problems.join("; ")}. Sửa lại trên bản thiết kế rồi lưu.
          </Alert>
        )}
        <Text fw={700}>
          {changes.length === 0 ? "Chưa có thay đổi chờ lưu." : `${changes.length} thay đổi chờ lưu:`}
        </Text>
        {changes.length > 0 && (
          <List size="sm">
            {changes.map((change) => (
              <List.Item key={change.note}>{change.note}</List.Item>
            ))}
          </List>
        )}
        {refusals.length > 0 && (
          <Alert color="red" title="Bị từ chối">
            <List size="sm">
              {refusals.map((refusal) => (
                <List.Item key={refusal}>{refusal}</List.Item>
              ))}
            </List>
          </Alert>
        )}
        <Group gap="sm">
          <Button onClick={save} loading={busy} disabled={changes.length === 0 || problems.length > 0}>
            Lưu
          </Button>
          <Button variant="default" onClick={onReset} disabled={busy}>
            Về mặc định
          </Button>
        </Group>
        <Text role="status" size="sm">
          {notice}
        </Text>
      </Stack>
    </Paper>
  );
}

type PreviewProps = { base: FormConfig; design: Design; definitions: CustomField[] };

/** Bản xem trước: cùng hàm trộn, cùng withInputs, cùng FormFields như biểu mẫu thật; bấm nút chỉ kiểm, không gửi. */
function Preview({ base, design, definitions }: PreviewProps) {
  const [values, setValues] = useState<Values>({});
  const [checked, setChecked] = useState(false);
  const { getToken } = useSession();
  const merged = withInputs(mergeConfig("form", base, designOverrides(design)).config as FormConfig, definitions);
  // Danh sách chọn của bản xem trước đọc bằng vai trò token có trong role của biểu mẫu, như biểu mẫu thật; token
  // không có vai trò nào thì giữ vai trò đầu tiên và danh sách chọn báo lỗi như trước.
  const config = formForRoles(merged, rolesOf(getToken())) ?? merged;
  return (
    <Paper withBorder radius="md" p="md" component="section" aria-label="Xem trước">
      <Stack maw={640}>
        <PageHeader title={config.title} description={config.description} />
        <FormFields config={config} values={values} onValues={setValues} onSubmit={() => setChecked(true)}>
          <Group mt="md">
            <Button type="submit" variant="light">
              {config.submit.label}
            </Button>
            <Text size="sm" role="status">
              {checked
                ? "Đủ dữ liệu. Đây là bản xem trước, không gửi đi."
                : "Bản xem trước: bấm nút chỉ kiểm, không gửi."}
            </Text>
          </Group>
        </FormFields>
      </Stack>
    </Paper>
  );
}
