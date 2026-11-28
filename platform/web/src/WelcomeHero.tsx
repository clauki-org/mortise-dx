// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Đầu trang chào (Welcome.tsx, ADR 0077): lời chào, giới thiệu của org, lối tới danh sách ứng dụng và phần liên hệ,
// cạnh một hình trang trí vẽ bằng SVG theo màu chính của bản cài. Tiêu đề cấp 1 duy nhất của trang nằm ở đây.

import { Anchor, Box, Button, Container, Group, Stack, Text, Title } from "@mantine/core";
import { IconArrowRight } from "@tabler/icons-react";
import { useBranding } from "./branding";

// Hình gợi một màn hình ứng dụng (thanh bên, thẻ) sau ô logo. Chỉ để trang trí nên aria-hidden; màu là màu chính ở độ
// trong suốt thấp, không mang chữ nên không cần đạt tương phản.
function HeroArt({ logo }: { logo?: string }) {
  const soft = "color-mix(in srgb, var(--mantine-primary-color-filled) 16%, white)";
  const faint = "color-mix(in srgb, var(--mantine-primary-color-filled) 8%, white)";
  return (
    <Box visibleFrom="md" pos="relative" aria-hidden="true">
      <svg viewBox="0 0 420 300" width="100%" role="presentation" style={{ display: "block" }}>
        <rect x="40" y="30" width="360" height="240" rx="16" fill="white" stroke={soft} strokeWidth="2" />
        <rect x="40" y="30" width="96" height="240" rx="16" fill={faint} />
        {[70, 100, 130, 160].map((y) => (
          <rect key={y} x="58" y={y} width="60" height="10" rx="5" fill={soft} />
        ))}
        {[0, 1, 2, 3].map((i) => (
          <rect
            key={i}
            x={156 + (i % 2) * 118}
            y={56 + Math.floor(i / 2) * 104}
            width="104"
            height="88"
            rx="10"
            fill={faint}
            stroke={soft}
          />
        ))}
        <rect x="0" y="180" width="112" height="112" rx="24" fill="white" stroke={soft} strokeWidth="2" />
      </svg>
      {logo && (
        <img
          src={logo}
          alt=""
          style={{ position: "absolute", left: "3.2%", top: "64.5%", width: "20%", height: "auto" }}
        />
      )}
    </Box>
  );
}

export function WelcomeHero({ hasApps, hasContacts }: { hasApps: boolean; hasContacts: boolean }) {
  const { name, shortName, logo, welcome } = useBranding();
  return (
    <Box component="section" className="welcome-hero" aria-labelledby="welcome-title">
      <Container size="lg" className="welcome-hero-grid">
        <Stack gap="md">
          {name !== shortName && <Text className="welcome-eyebrow">{name}</Text>}
          <Title order={1} id="welcome-title" fz={{ base: "1.875rem", sm: "2.5rem" }} lh={1.2}>
            Chào mừng đến với {shortName}
          </Title>
          {welcome?.intro && (
            <Text size="lg" className="welcome-intro">
              {welcome.intro}
            </Text>
          )}
          <Text c="dimmed" className="welcome-intro">
            Cán bộ đăng nhập bằng tài khoản do đơn vị cấp để xem và xử lý việc.
          </Text>
          {(hasApps || hasContacts) && (
            <Group gap="lg" mt="xs">
              {/* Thẻ <a>, không phải nút: trang chỉ có một nút, là nút Đăng nhập ở đầu trang (ADR 0077). */}
              {hasApps && (
                <Button component="a" href="#ung-dung" variant="default" size="md">
                  Xem các ứng dụng
                </Button>
              )}
              {hasContacts && (
                <Anchor href="#lien-he" fw={600}>
                  <Group component="span" gap={6} wrap="nowrap">
                    Liên hệ và giờ làm việc <IconArrowRight size={16} aria-hidden="true" />
                  </Group>
                </Anchor>
              )}
            </Group>
          )}
        </Stack>
        <HeroArt logo={logo} />
      </Container>
    </Box>
  );
}
