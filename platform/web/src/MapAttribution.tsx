// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Dòng ghi nguồn OpenStreetMap ở góc khung bản đồ (MapCanvas.tsx) khi bản cài có nền OSM (ADR 0056).

import { Anchor, Text } from "@mantine/core";

/**
 * Dòng ghi nguồn mà ODbL đòi khi dùng dữ liệu OpenStreetMap. Là chữ của trang chứ không phải nút ghi nguồn của
 * MapLibre: nút đó thu thành một biểu tượng ở màn hình hẹp, nên dòng ghi nguồn không còn luôn hiện.
 */
export function Attribution() {
  return (
    <Text
      size="xs"
      pos="absolute"
      right={0}
      bottom={0}
      px={6}
      py={2}
      bg="var(--mantine-color-body)"
      style={{ borderTopLeftRadius: 4 }}
    >
      ©{" "}
      <Anchor
        href="https://www.openstreetmap.org/copyright"
        target="_blank"
        rel="noreferrer"
        underline="always"
        inherit
      >
        OpenStreetMap
      </Anchor>{" "}
      (ODbL)
    </Text>
  );
}
