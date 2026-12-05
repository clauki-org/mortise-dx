// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần mở đầu trong luồng tin của khung chat soạn bản nháp ứng dụng (ADR 0071, ADR 0115) khi chưa có tin nào: câu hỏi và bốn
// thẻ gợi ý, kèm dòng ba bước. PackageDraftPage.tsx ghép; có tin đầu tiên thì phần này mất.

import { SimpleGrid, Stack, Text, ThemeIcon, Title, UnstyledButton } from "@mantine/core";
import { IconArrowRight, IconCar, IconChartBar, IconChecklist, IconListDetails } from "@tabler/icons-react";
import { useBranding } from "./branding";
import classes from "./PackageDraft.module.css";

// Tên, một dòng ngắn nói thẻ giúp được gì, và câu khung điền vào ô; "..." là chỗ người dùng tự điền
// (PackageDraftPage.tsx bôi đen chỗ đầu tiên). Không có từ của ngành nào vì màn hình thuộc Tầng 2. Đổi câu thì gửi thử
// lại cả khi đã điền lẫn khi để nguyên "...". Ngày 2026-11-29 cả ba câu đã điền đều ra bản nháp qua bước kiểm, khi bản
// nháp còn là app.yaml và cấu hình thành phần (ADR 0071); với bản nháp model.yaml (ADR 0115) chưa thử lại. Phần duyệt
// của câu đầu nằm ngoài model.yaml: bản nháp có trường trạng thái, quy trình duyệt vào danh sách phần còn thiếu.
// Thẻ cuối là một ví dụ đã điền đủ, gửi được ngay để xem một bản nháp trọn vẹn; ngày 2026-12-05 câu này ra bản nháp
// model.yaml qua bước kiểm, phần duyệt phiếu nhiều bước vào danh sách phần còn thiếu.
const STARTERS = [
  {
    icon: IconListDetails,
    title: "Danh sách cần duyệt",
    hint: "Thêm mới, có người duyệt",
    text: "Tôi cần một danh sách ... có mã, tên, trạng thái và ...; nhân viên thêm mới, trưởng nhóm duyệt trước khi dùng",
  },
  {
    icon: IconChecklist,
    title: "Theo dõi yêu cầu",
    hint: "Biết đang ở bước nào, trễ hạn chưa",
    text: "Tôi muốn theo dõi các ... đã gửi: đang ở bước nào, hạn xử lý, cái nào đã quá hạn",
  },
  {
    icon: IconChartBar,
    title: "Đếm theo trạng thái",
    hint: "Xem số liệu, bấm để xem chi tiết",
    text:
      "Tôi cần một danh sách ... có trạng thái, và một bảng điều hành đếm số ... theo từng trạng thái; bấm vào một số " +
      "thì mở đúng các dòng đó",
  },
  {
    icon: IconCar,
    title: "Quản lý xe công",
    hint: "Ví dụ đầy đủ, gửi được ngay",
    text:
      "Quản lý xe công của đơn vị: danh sách xe có biển số, loại xe, số chỗ, trạng thái (sẵn sàng, đang dùng, đang " +
      "sửa). Cán bộ lập phiếu đề nghị sử dụng xe ghi xe, ngày đi, ngày về, nơi đến, mục đích; người duyệt duyệt hay " +
      "từ chối phiếu. Bảng điều hành đếm số xe theo trạng thái và số phiếu theo tháng.",
  },
];

type WelcomeProps = { current: string; onPick: (text: string) => void };

export function Welcome({ current, onPick }: WelcomeProps) {
  return (
    <Stack gap="lg" py="md">
      <Stack gap={8} align="center">
        <Title order={2} fz={{ base: 26, sm: 32 }} lh={1.2} ta="center">
          Bạn muốn ứng dụng làm gì?
        </Title>
        <Text c="dimmed" ta="center" size="lg">
          Mô tả <b>dữ liệu</b> cần lưu, <b>vai trò</b> nào được làm gì, <b>quy trình duyệt</b> và <b>báo cáo</b> cần
          xem.
        </Text>
        <Steps />
      </Stack>
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }} spacing="sm">
        {STARTERS.map((starter) => (
          <UnstyledButton
            key={starter.title}
            className={classes.starter}
            aria-pressed={current === starter.text}
            onClick={() => onPick(starter.text)}
          >
            <ThemeIcon variant="light" size="md" radius="sm" aria-hidden>
              <starter.icon size={16} stroke={1.8} />
            </ThemeIcon>
            <div>
              <Text fw={600} size="sm">
                {starter.title}
              </Text>
              <Text c="dimmed" size="xs">
                {starter.hint}
              </Text>
            </div>
          </UnstyledButton>
        ))}
      </SimpleGrid>
    </Stack>
  );
}

/** Ba bước, chỉ là lời giới thiệu lúc chưa có tin nào; có tin đầu tiên thì mất cùng phần mở đầu. */
function Steps() {
  const { assistantName } = useBranding();
  const steps = ["Bạn mô tả", `${assistantName} soạn bản nháp`, "Bạn xem lại, bộ phận kỹ thuật cài"];
  return (
    <ol className={classes.steps} aria-label="Các bước">
      {steps.map((step, index) => (
        <li key={step} style={{ display: "flex", alignItems: "center", gap: 8, whiteSpace: "nowrap" }}>
          {index > 0 && <IconArrowRight size={14} aria-hidden />}
          <span>
            {index + 1}. {step}
          </span>
        </li>
      ))}
    </ol>
  );
}
