// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần vẽ của trang "Thương hiệu" (BrandingPage.tsx, ADR 0108): bản xem trước bìa trang chào và một thẻ trên nền
// trang với màu của bản nháp, kết quả kiểm tương phản, lời báo sau khi lưu. Màu xem trước lấy bằng cùng cách đo tương
// phản (brandingAdmin.previewColors), nên thấy gì thì đo đúng cái đó.

import { Alert, Box, Group, List, Paper, Stack, Text } from "@mantine/core";
import { parseTokens } from "./branding";
import { type BrandingAdmin, type BrandingJson, previewColors, taglineOf } from "./brandingAdmin";

type PreviewProps = { draft: BrandingJson; logoSrc: string | null };

export function BrandPreview({ draft, logoSrc }: PreviewProps) {
  const tokens = parseTokens(draft);
  if (!tokens) return null;
  const colors = previewColors(tokens);
  const name = typeof draft.name === "string" ? draft.name : "";
  const shortName = typeof draft.short_name === "string" ? draft.short_name : "";
  const tagline = taglineOf(draft);
  return (
    <Paper withBorder radius="md" style={{ overflow: "hidden" }} aria-label="Xem trước thương hiệu">
      <Box p="lg" style={{ background: colors.cover }}>
        <Group gap="sm" wrap="nowrap">
          {logoSrc && <img src={logoSrc} alt="Logo" height={40} style={{ maxWidth: 120, objectFit: "contain" }} />}
          <Stack gap={2} miw={0}>
            <Text fw={800} c="white" style={{ overflowWrap: "anywhere" }}>
              {name}
            </Text>
            {tagline && (
              <Text size="sm" style={{ color: colors.coverText, overflowWrap: "anywhere" }}>
                {tagline}
              </Text>
            )}
          </Stack>
        </Group>
      </Box>
      <Box p="lg" style={{ background: colors.page }}>
        <Paper withBorder radius="md" p="md">
          <Stack gap="sm" align="flex-start">
            <Text fw={600}>{shortName}</Text>
            <Text size="sm" style={{ color: colors.link }}>
              Liên kết trong trang
            </Text>
            <Group gap="xs">
              <Box
                px="md"
                py={6}
                style={{ background: colors.button, color: colors.buttonText, borderRadius: 6, fontWeight: 600 }}
              >
                Nút chính
              </Box>
              <Box
                px="md"
                py={6}
                style={{ background: colors.buttonHover, color: colors.buttonText, borderRadius: 6, fontWeight: 600 }}
              >
                Khi di chuột
              </Box>
            </Group>
          </Stack>
        </Paper>
      </Box>
    </Paper>
  );
}

export function DraftCheck({ problems }: { problems: string[] }) {
  if (problems.length === 0) {
    return (
      <Alert color="green" title="Đạt độ tương phản AA">
        Chữ trên nút, liên kết và trang chào đều đọc rõ.
      </Alert>
    );
  }
  return (
    <Alert color="yellow" title="Chưa lưu được">
      <List size="sm">
        {problems.map((problem) => (
          <List.Item key={problem}>{problem}</List.Item>
        ))}
      </List>
    </Alert>
  );
}

const LOGIN_NAME: Record<BrandingAdmin["login_name"], string> = {
  ok: "Trang đăng nhập cũng đã mang tên mới.",
  not_configured:
    "Trang đăng nhập chưa đổi tên vì bản cài chưa cấu hình; báo người vận hành chạy make env rồi make seed.",
  failed: "Chưa đổi được tên trên trang đăng nhập; bấm Lưu lại sau ít phút.",
};

export function SavedNotice({ result, reset }: { result: BrandingAdmin; reset: boolean }) {
  return (
    <Alert color={result.login_name === "ok" ? "green" : "yellow"} title={reset ? "Đã dùng lại tệp" : "Đã lưu"}>
      {reset ? "Giao diện dùng lại thương hiệu trong branding.json của bản cài." : "Thương hiệu mới đã lưu."} Tải lại
      trang để thấy thay đổi. {LOGIN_NAME[result.login_name]}
    </Alert>
  );
}
