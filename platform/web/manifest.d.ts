// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểu của manifest.js (module njs) để src/manifest.test.ts gọi được build() mà không bật allowJs cho cả giao diện.

type Icon = { src: string; sizes: string; type: string };

export type WebManifest = {
  id: string;
  name: string;
  short_name: string;
  lang: string;
  start_url: string;
  scope: string;
  display: string;
  background_color: string;
  theme_color: string;
  icons: Icon[];
};

declare const manifest: {
  build(brandingText: string | null, defaultText: string | null, exists: (path: string) => boolean): WebManifest;
  serve(request: unknown): Promise<void>;
};

export default manifest;
