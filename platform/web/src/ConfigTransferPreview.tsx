// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần xem trước và kết quả của "Nhập cấu hình" (ConfigTransfer.tsx): dòng sai kèm lý do, thay đổi sẽ ghi, dòng đã có
// giữ nguyên, mục bỏ qua vì gói chưa cài; sau khi áp thì dòng đã ghi và dòng CSDL từ chối. Mỗi dòng ghi vị trí trong
// tệp và số dòng, để quản trị sửa đúng chỗ. Trạng thái nói bằng chữ, không chỉ bằng màu.

import { Alert, List, Stack, Text, Title } from "@mantine/core";
import type { ConfigFile, Problem } from "./configTransferCheck";
import type { Entry, Plan } from "./configTransferPlan";
import type { Outcome } from "./configTransferWrite";

const place = (entry: { where: string; line: number }) =>
  entry.line > 0 ? `Dòng ${entry.line} (${entry.where})` : entry.where;

function Entries({ title, entries }: { title: string; entries: Entry[] }) {
  if (entries.length === 0) return null;
  return (
    <Stack gap={4}>
      <Title order={3} size="h5">
        {title} ({entries.length})
      </Title>
      <List size="sm" spacing={2}>
        {entries.map((entry) => (
          <List.Item key={entry.where}>
            {entry.text}{" "}
            <Text span size="xs" c="gray.7">
              {place(entry)}
            </Text>
          </List.Item>
        ))}
      </List>
    </Stack>
  );
}

export function ProblemList({ problems }: { problems: Problem[] }) {
  return (
    <Alert color="red" title={`${problems.length} dòng sai trong tệp`} role="alert">
      <Stack gap={4}>
        <Text size="sm">Sửa các dòng dưới đây rồi chọn lại tệp. Tệp còn dòng sai thì không dòng nào được ghi.</Text>
        <List size="sm" spacing={2}>
          {problems.map((problem) => (
            <List.Item key={`${problem.where}:${problem.reason}`}>
              {place(problem)}: {problem.reason}.{" "}
              <Text span size="xs" ff="monospace">
                {problem.shown}
              </Text>
            </List.Item>
          ))}
        </List>
      </Stack>
    </Alert>
  );
}

export function PlanView({ file, plan, current }: { file: ConfigFile; plan: Plan; current: string }) {
  return (
    <Stack gap="sm">
      {file.tenant !== current && (
        <Alert color="blue" title={`Tệp của ${file.tenant}`}>
          Cấu hình trong tệp sẽ áp cho đơn vị gốc đang đăng nhập ({current}) và mọi đơn vị con.
        </Alert>
      )}
      {file.ignored.length > 0 && (
        <Text size="sm">Bỏ qua các khóa không phải cấu hình giao diện: {file.ignored.join(", ")}.</Text>
      )}
      {plan.steps.length === 0 ? (
        <Alert color="gray" title="Không có thay đổi">
          Mọi dòng trong tệp đã có trên bản cài này{plan.skipped.length > 0 ? " hay bị bỏ qua" : ""}.
        </Alert>
      ) : (
        <Entries title="Sẽ ghi" entries={plan.steps} />
      )}
      <Entries title="Đã có, giữ nguyên giá trị đang dùng" entries={plan.kept} />
      <Entries title="Bỏ qua vì ứng dụng chưa cài ở đây" entries={plan.skipped} />
      {plan.kept.length > 0 && (
        <Text size="sm" c="gray.7">
          Nhập không ghi đè phần đã chỉnh. Muốn lấy giá trị của tệp thì bấm "Về mặc định" trên mục đó rồi nhập lại.
        </Text>
      )}
      {plan.same > 0 && <Text size="sm">{plan.same} dòng giống hệt bản cài này.</Text>}
    </Stack>
  );
}

export function OutcomeView({ outcome }: { outcome: Outcome }) {
  const written = outcome.written.length;
  return (
    <Stack gap="sm">
      {outcome.failed ? (
        <Alert color="red" title="Dừng ở một dòng bị từ chối" role="alert">
          <Text size="sm">
            {place(outcome.failed.step)}: {outcome.failed.step.text}
          </Text>
          <Text size="sm" fw={600}>
            {outcome.failed.message}
          </Text>
          <Text size="sm">
            Đã ghi {written} dòng trước dòng này và giữ nguyên chúng; không dòng nào sau nó được ghi. Sửa dòng này trong
            tệp rồi nhập lại.
          </Text>
        </Alert>
      ) : (
        <Alert color="green" title={`Đã ghi ${written} dòng`} role="status">
          Thay đổi có hiệu lực ngay cho đơn vị gốc và mọi đơn vị trực thuộc.
        </Alert>
      )}
      <Entries title="Đã ghi" entries={outcome.written} />
      <Entries title="Đã có từ trước, giữ nguyên" entries={outcome.kept} />
    </Stack>
  );
}
