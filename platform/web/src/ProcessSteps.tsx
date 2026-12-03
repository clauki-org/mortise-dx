// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trình sửa bước dạng danh sách của trang "Thiết kế quy trình" (ADR 0102): mỗi bước một thẻ có nút lên, xuống, xóa;
// bước người làm chọn vai trò hay bảng phân cấp, người lập không tự duyệt, hạn, nút Duyệt và Trả lại; bước chờ có thời
// hạn; nhánh rẽ so một biến với một giá trị và chứa danh sách bước riêng. Mọi thao tác là nút và ô nhập, dùng được bằng
// bàn phím. Bước đã có trong bản đang dùng không bật, tắt được nút quyết định (máy chủ cũng từ chối), vì biểu mẫu của
// bước viết theo trường của nó.

import { Badge, Button, Card, Group, SegmentedControl, Select, Stack, Switch, Text, TextInput } from "@mantine/core";
import {
  append,
  type BranchStep,
  moveAt,
  newBranch,
  newTask,
  newWait,
  OPERATOR_LABEL,
  type Operator,
  type Path,
  type ProcessDesign,
  removeAt,
  replaceAt,
  type Step,
  type TaskStep,
  type WaitStep,
  withDecision,
} from "./processDesign";

type Props = {
  design: ProcessDesign;
  roles: string[];
  /** Mã bước có trong bản đang dùng */
  existing: Set<string>;
  /** Mã bước đã có khai báo ở máy chủ, kể cả bước đã bỏ; bước mới không dùng lại */
  taken: readonly string[];
  disabled: boolean;
  onChange: (design: ProcessDesign) => void;
};

const KIND_LABEL: Record<Step["kind"], string> = { task: "Bước người làm", wait: "Bước chờ", branch: "Nhánh rẽ" };
const DURATION_HINT = "Dạng ISO 8601: P3D là 3 ngày, PT4H là 4 giờ, P1DT12H là 1 ngày 12 giờ";

function TaskFields({ task, props, onChange }: { task: TaskStep; props: Props; onChange: (task: TaskStep) => void }) {
  const locked = props.existing.has(task.id);
  return (
    <>
      <SegmentedControl
        aria-label="Người làm"
        value={task.authority ? "authority" : "role"}
        onChange={(value) => onChange({ ...task, authority: value === "authority" })}
        data={[
          { value: "role", label: "Theo vai trò" },
          { value: "authority", label: "Theo bảng phân cấp" },
        ]}
        disabled={props.disabled}
      />
      <Select
        label={task.authority ? "Vai trò mặc định (cho đơn vị chưa có dòng trong bảng phân cấp)" : "Vai trò"}
        data={props.roles}
        value={task.role}
        onChange={(role) => onChange({ ...task, role })}
        clearable={task.authority}
        disabled={props.disabled}
      />
      <TextInput
        label="Hạn xử lý"
        description={`Bỏ trống là không có hạn. ${DURATION_HINT}`}
        value={task.due ?? ""}
        onChange={(event) => onChange({ ...task, due: event.currentTarget.value.trim() || null })}
        disabled={props.disabled}
      />
      <Switch
        label="Nút Duyệt và Trả lại (trả lại thì hồ sơ kết thúc)"
        description={locked ? "Bước đã có giữ nguyên nút của nó; muốn khác thì thêm bước mới." : undefined}
        checked={task.decision !== null}
        onChange={(event) => onChange(withDecision(task, event.currentTarget.checked, props.design))}
        disabled={props.disabled || locked}
      />
      <Switch
        label="Người lập không tự duyệt"
        description={
          task.decision
            ? "Người lập hồ sơ không tự làm bước này. Bước có nút quyết định luôn bật mục này."
            : "Người lập hồ sơ không tự làm bước này."
        }
        checked={task.four_eyes}
        onChange={(event) => onChange({ ...task, four_eyes: event.currentTarget.checked })}
        disabled={props.disabled || task.decision !== null}
      />
    </>
  );
}

function WaitFields({ wait, props, onChange }: { wait: WaitStep; props: Props; onChange: (wait: WaitStep) => void }) {
  return (
    <TextInput
      label="Thời gian chờ"
      description={`Hết thời gian thì hồ sơ tự sang bước sau. ${DURATION_HINT}`}
      value={wait.duration}
      onChange={(event) => onChange({ ...wait, duration: event.currentTarget.value.trim() })}
      disabled={props.disabled}
    />
  );
}

/** Chữ người gõ thành giá trị so: số thành số, còn lại giữ là chữ. */
const compareValue = (text: string): number | string => (/^-?\d+(\.\d+)?$/.test(text.trim()) ? Number(text) : text);

function BranchFields({ branch, path, props }: { branch: BranchStep; path: Path; props: Props }) {
  const set = (next: BranchStep) => props.onChange(replaceAt(props.design, path, next));
  return (
    <>
      <Text size="sm" c="dimmed">
        Đặt trước mọi bước người làm. Biến do người lập gửi khi lập hồ sơ; thiếu biến thì bỏ qua các bước trong nhánh.
      </Text>
      <Group grow align="flex-start">
        <TextInput
          label="Biến"
          value={branch.variable}
          onChange={(event) => set({ ...branch, variable: event.currentTarget.value.trim() })}
          disabled={props.disabled}
        />
        <Select
          label="So sánh"
          data={Object.entries(OPERATOR_LABEL).map(([value, label]) => ({ value, label }))}
          value={branch.op}
          onChange={(op) => op && set({ ...branch, op: op as Operator })}
          allowDeselect={false}
          disabled={props.disabled}
        />
        <TextInput
          label="Giá trị"
          value={String(branch.value)}
          onChange={(event) => set({ ...branch, value: compareValue(event.currentTarget.value) })}
          disabled={props.disabled}
        />
      </Group>
      <Text size="sm" fw={600}>
        Khi điều kiện đúng thì làm:
      </Text>
      <Stack gap="sm" pl="md" style={{ borderLeft: "3px solid var(--mantine-color-default-border)" }}>
        {branch.steps.map((step, j) => (
          <StepCard key={step.id} step={step} path={[path[0], j]} count={branch.steps.length} props={props} />
        ))}
        <AddButtons props={props} branch={path[0]} />
      </Stack>
    </>
  );
}

function StepCard({ step, path, count, props }: { step: Step; path: Path; count: number; props: Props }) {
  const index = path[path.length - 1];
  const update = (next: Step) => props.onChange(replaceAt(props.design, path, next));
  const title = step.kind === "branch" ? "Nhánh rẽ" : step.name;
  return (
    <Card withBorder padding="sm" component="section" aria-label={`${KIND_LABEL[step.kind]}: ${title}`}>
      <Stack gap="xs">
        <Group justify="space-between" wrap="nowrap">
          <Group gap="xs">
            <Badge variant="light">{KIND_LABEL[step.kind]}</Badge>
            {props.existing.has(step.id) && <Badge variant="outline">Đã có</Badge>}
          </Group>
          <Group gap={4} wrap="nowrap">
            <Button
              size="compact-sm"
              variant="subtle"
              aria-label={`Đưa ${title} lên`}
              onClick={() => props.onChange(moveAt(props.design, path, -1))}
              disabled={props.disabled || index === 0}
            >
              Lên
            </Button>
            <Button
              size="compact-sm"
              variant="subtle"
              aria-label={`Đưa ${title} xuống`}
              onClick={() => props.onChange(moveAt(props.design, path, 1))}
              disabled={props.disabled || index === count - 1}
            >
              Xuống
            </Button>
            <Button
              size="compact-sm"
              variant="subtle"
              color="red"
              aria-label={`Xóa ${title}`}
              onClick={() => props.onChange(removeAt(props.design, path))}
              disabled={props.disabled || count === 1}
            >
              Xóa
            </Button>
          </Group>
        </Group>
        {step.kind !== "branch" && (
          <TextInput
            label="Tên bước"
            value={step.name}
            disabled={props.disabled}
            onChange={(event) => update({ ...step, name: event.currentTarget.value })}
          />
        )}
        {step.kind === "task" && <TaskFields task={step} props={props} onChange={update} />}
        {step.kind === "wait" && <WaitFields wait={step} props={props} onChange={update} />}
        {step.kind === "branch" && <BranchFields branch={step} path={path} props={props} />}
      </Stack>
    </Card>
  );
}

function AddButtons({ props, branch }: { props: Props; branch?: number }) {
  const hasBranch = props.design.steps.some((step) => step.kind === "branch");
  const add = (step: Step) => props.onChange(append(props.design, step, branch));
  return (
    <Group gap="xs">
      <Button
        variant="light"
        size="xs"
        onClick={() => add(newTask(props.design, props.taken))}
        disabled={props.disabled}
      >
        Thêm bước người làm
      </Button>
      <Button
        variant="light"
        size="xs"
        onClick={() => add(newWait(props.design, props.taken))}
        disabled={props.disabled}
      >
        Thêm bước chờ
      </Button>
      {/* Nhánh rẽ mới đặt ở đầu danh sách, vì nó phải đứng trước mọi bước người làm. */}
      {branch === undefined && !hasBranch && (
        <Button
          variant="light"
          size="xs"
          disabled={props.disabled}
          onClick={() =>
            props.onChange({ ...props.design, steps: [newBranch(props.design, props.taken), ...props.design.steps] })
          }
        >
          Thêm nhánh rẽ
        </Button>
      )}
    </Group>
  );
}

export function ProcessSteps(props: Props) {
  return (
    <Stack gap="sm">
      {props.design.steps.map((step, i) => (
        <StepCard key={step.id} step={step} path={[i]} count={props.design.steps.length} props={props} />
      ))}
      <AddButtons props={props} />
    </Stack>
  );
}
