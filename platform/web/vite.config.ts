// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Build giao diện ra tệp tĩnh. Khi phát triển, máy chủ Vite chuyển /v1 sang cổng APISIX để trình duyệt gọi API như
// cùng một địa chỉ; bản cài thật không cần vì giao diện và API cùng đứng sau cổng.

import { existsSync, readdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vitest/config";

const gateway = process.env.MORTISE_PUBLIC_URL ?? "http://localhost:9080";

// OFL-1.1 buộc mỗi bản phân phối phông kèm lời ghi bản quyền và văn bản giấy phép. Tệp phông chỉ mang đường dẫn tới
// giấy phép, nên bản build chép nguyên tệp LICENSE của gói đang ghim ra licenses/, đi cùng các tệp phông trong assets/.
function fontLicense(): Plugin {
  const file = createRequire(import.meta.url).resolve("@fontsource/be-vietnam-pro/LICENSE");
  return {
    name: "mortise-font-license",
    apply: "build",
    generateBundle() {
      this.emitFile({ type: "asset", fileName: "licenses/be-vietnam-pro-OFL-1.1.txt", source: readFileSync(file) });
    },
  };
}

// MIT, BSD, ISC và Apache-2.0 buộc bản phân phối lại giữ lời ghi bản quyền và giấy phép; bộ nén của Vite xóa chú thích
// trong mã, nên bản build gom các lời ghi đó vào licenses/third-party.txt. Lấy mọi gói trong node_modules có mặt trong
// đồ thị module của lần build (thừa gói đã bị lược bỏ hơn là sót), mỗi gói tên, phiên bản, giấy phép theo package.json
// và nguyên văn tệp LICENSE, NOTICE nếu gói có. Gói lồng (a/node_modules/b) tính theo node_modules trong cùng. Kèm cả
// `dependencies` của từng gói, đệ quy: có gói nhập bản dist đã gộp sẵn thư viện khác (jszip gộp pako), thư viện đó
// không hiện trong đồ thị module nhưng mã của nó vẫn nằm trong bản build.
const LICENSE_FILE = /^(licen[sc]e|copying|notice)(\.(md|txt|markdown))?$/i;

function readManifest(root: string) {
  return JSON.parse(readFileSync(join(root, "package.json"), "utf8"));
}

// Tìm gói phụ thuộc như Node: node_modules của chính gói trước, rồi lần ra các node_modules bao ngoài.
function resolveDependency(from: string, name: string): string | undefined {
  let dir = from;
  for (;;) {
    const candidate = join(dir, "node_modules", name);
    if (existsSync(join(candidate, "package.json"))) return candidate;
    const at = dir.lastIndexOf("/node_modules/");
    if (at < 0) return undefined;
    dir = dir.slice(0, at);
  }
}

function withDependencies(roots: Iterable<string>): Set<string> {
  const seen = new Set<string>();
  const queue = [...roots];
  for (let root = queue.pop(); root !== undefined; root = queue.pop()) {
    if (seen.has(root)) continue;
    seen.add(root);
    for (const name of Object.keys(readManifest(root).dependencies ?? {})) {
      const dependency = resolveDependency(root, name);
      if (dependency) queue.push(dependency);
    }
  }
  return seen;
}

function packageRoot(id: string): string | undefined {
  const path = id.replace(/^\0/, "").split("?")[0] ?? "";
  const at = path.lastIndexOf("/node_modules/");
  if (at < 0) return undefined;
  const parts = path.slice(at + "/node_modules/".length).split("/");
  const name = parts[0]?.startsWith("@") ? parts.slice(0, 2).join("/") : parts[0];
  return name ? `${path.slice(0, at)}/node_modules/${name}` : undefined;
}

function thirdPartyLicenses(): Plugin {
  return {
    name: "mortise-third-party-licenses",
    apply: "build",
    generateBundle() {
      const roots = withDependencies([...this.getModuleIds()].map(packageRoot).filter((root) => root !== undefined));
      const entries = new Map<string, string>();
      for (const root of roots) {
        const manifest = readManifest(root);
        const key = `${manifest.name}@${manifest.version}`;
        const files = readdirSync(root)
          .filter((file) => LICENSE_FILE.test(file))
          .sort();
        const texts = files.map((file) => readFileSync(join(root, file), "utf8").trim());
        const license = typeof manifest.license === "string" ? manifest.license : "không ghi trong package.json";
        const body = texts.length
          ? texts.join("\n\n")
          : "Gói không kèm tệp giấy phép; giấy phép theo package.json ở trên.";
        entries.set(key, `${key}\nGiấy phép: ${license}\n\n${body}`);
      }
      const header = "Thư viện bên thứ ba có trong bản build giao diện Mortise DX, kèm lời ghi bản quyền và giấy phép.";
      const sorted = [...entries.keys()].sort().map((key) => entries.get(key));
      const source = `${header}\n\n${"=".repeat(80)}\n\n${sorted.join(`\n\n${"=".repeat(80)}\n\n`)}\n`;
      this.emitFile({ type: "asset", fileName: "licenses/third-party.txt", source });
    },
  };
}

export default defineConfig({
  plugins: [react(), fontLicense(), thirdPartyLicenses()],
  // MapLibre tạo worker kiểu module (MapCanvas.tsx); bản worker do Vite build ra phải là module ES mới chạy được như vậy.
  worker: { format: "es" },
  // CSP chỉ cho phông cùng origin (default-src 'self', không có data:). Tệp phông nhỏ hơn ngưỡng của Vite sẽ bị nhúng
  // thành data: và trình duyệt chặn, nên phông luôn là tệp riêng; tài nguyên khác theo ngưỡng mặc định.
  build: { assetsInlineLimit: (file) => (/\.woff2?$/.test(file) ? false : undefined) },
  // Xem src/noAjv.ts: rjsf nhập bộ kiểm AJV ở một hàm kiểm thử mà giao diện không dùng.
  resolve: { alias: { "@rjsf/validator-ajv8": fileURLToPath(new URL("./src/noAjv.ts", import.meta.url)) } },
  server: {
    port: 5173,
    strictPort: true,
    // ws: chuông thông báo nhận dòng mới qua GraphQL subscription trên websocket (ADR 0073).
    proxy: { "/v1": { target: gateway, ws: true } },
  },
  // Kiểm thử đơn vị (Vitest) chỉ lấy tệp trong src/; e2e/ là của Playwright và cần một bản cài đang chạy. rjsf được
  // biến đổi như mã của giao diện để bí danh @rjsf/validator-ajv8 ở trên cũng áp khi kiểm thử dựng biểu mẫu; để Node
  // nạp thẳng thì nó tìm gói thật và báo không có.
  // theme.test.tsx đọc theme.css (?raw) để kiểm bộ chọn và biến mà nó dùng; Vitest mặc định thay mọi tệp CSS bằng chuỗi
  // rỗng, nên chỉ tệp đó được xử lý thật.
  test: {
    include: ["src/**/*.test.{ts,tsx}"],
    server: { deps: { inline: [/@rjsf\//] } },
    css: { include: [/src\/theme\.css/] },
  },
});
