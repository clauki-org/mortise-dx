// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Web app manifest theo thương hiệu của bản cài (ADR 0090). nginx chạy tệp này bằng njs ở mỗi lần xin
// /manifest.webmanifest (nginx.conf), nên đổi branding.json là manifest đổi theo, không dựng lại image. Thương hiệu
// quản trị org chỉnh trên trang "Thương hiệu" (ADR 0108) thắng tệp, như giao diện đọc. Chỉ dùng cú pháp njs chắc chắn
// hiểu: không optional chaining, không spread. build() không đọc tệp hay gọi mạng để Vitest kiểm được
// (src/manifest.test.ts).

// njs chỉ biết tên "fs", không biết "node:fs".
// biome-ignore lint/style/useNodejsImportProtocol: module chạy trong njs của nginx, không phải Node.
import fs from "fs";

const BRAND_DIR = "/usr/share/nginx/html/brand";
// Bản mặc định trong image, chép ra ngoài brand/ (Dockerfile) vì thư mục gắn của bản cài che mất bản trong brand/.
const DEFAULT_BRANDING = "/etc/nginx/njs/default-branding.json";

// Sắc độ 8 của bảng màu Mantine có tên, đúng sắc theme.ts dùng làm màu chính (PRIMARY_SHADE); src/manifest.test.ts so
// với Mantine để hai nơi không lệch.
const NAMED_SHADES = {
  blue: "#1971c2",
  indigo: "#3b5bdb",
  violet: "#6741d9",
  grape: "#9c36b5",
  pink: "#c2255c",
  dark: "#1f1f1f",
};
const PRIMARY_SHADE = 8;

const LOGO = /^\/brand\/[A-Za-z0-9][A-Za-z0-9._-]*\.svg$/;

// Đọc được tên thì dùng; các trường khác sai thì giao diện tự về mặc định, manifest chỉ cần tên, màu, logo.
function parse(text) {
  if (typeof text !== "string") return null;
  try {
    const value = JSON.parse(text);
    if (value && typeof value.name === "string" && value.name.trim() !== "" && typeof value.short_name === "string") {
      return value;
    }
  } catch (_error) {
    return null;
  }
  return null;
}

function themeColor(color) {
  if (Array.isArray(color) && typeof color[PRIMARY_SHADE] === "string") return color[PRIMARY_SHADE].toLowerCase();
  if (typeof color === "string" && NAMED_SHADES[color]) return NAMED_SHADES[color];
  return NAMED_SHADES.blue;
}

// Tiêu chí cài của Chrome đòi biểu tượng 192px và 512px; dùng PNG vì chưa kiểm mọi trình duyệt nhận SVG. Bản cài đặt
// icon-192.png, icon-512.png cạnh logo; logo SVG đi kèm với cỡ "any" cho trình duyệt nào dùng được.
function icons(logo, exists) {
  const list = [];
  const sizes = [192, 512];
  for (let i = 0; i < sizes.length; i++) {
    const name = `icon-${sizes[i]}.png`;
    if (exists(`${BRAND_DIR}/${name}`)) {
      list.push({ src: `/brand/${name}`, sizes: `${sizes[i]}x${sizes[i]}`, type: "image/png" });
    }
  }
  if (typeof logo === "string" && LOGO.test(logo)) list.push({ src: logo, sizes: "any", type: "image/svg+xml" });
  return list;
}

function build(brandingText, defaultText, exists) {
  const branding = parse(brandingText) || parse(defaultText) || { name: "Mortise DX", short_name: "Mortise" };
  return {
    // id cố định để đổi start_url sau này không biến ứng dụng đã cài thành một ứng dụng khác.
    id: "/",
    name: branding.name,
    short_name: branding.short_name || branding.name,
    lang: "vi",
    start_url: "/tasks",
    scope: "/",
    display: "standalone",
    background_color: "#ffffff",
    theme_color: themeColor(branding.color),
    icons: icons(branding.logo, exists),
  };
}

function read(path) {
  try {
    return fs.readFileSync(path, "utf8");
  } catch (_error) {
    return null;
  }
}

function exists(path) {
  try {
    fs.accessSync(path);
    return true;
  } catch (_error) {
    return false;
  }
}

// Bản ghi thương hiệu của org từ workflow-api (địa chỉ ở biến $branding_api của nginx.conf). Không có bản ghi (404),
// API chưa chạy hay trả nội dung hỏng thì null, và manifest dùng tệp như trước.
async function fetchEdited(r) {
  try {
    const reply = await ngx.fetch(r.variables.branding_api, { max_response_body_size: 65536 });
    if (reply.status !== 200) return null;
    const text = await reply.text();
    return parse(text) ? text : null;
  } catch (_error) {
    return null;
  }
}

// Kết quả giữ vài giây trong vùng nhớ chung của nginx (js_shared_dict_zone "branding" trong nginx.conf, timeout tự
// xóa): /manifest.webmanifest không qua giới hạn tần suất của cổng, nên không giữ thì mỗi lần xin là một lần đọc CSDL.
// NONE đánh dấu "không có bản ghi", để lần xin sau cũng không gọi lại.
const NONE = "-";

async function edited(r) {
  const cache = ngx.shared ? ngx.shared.branding : undefined;
  const hit = cache ? cache.get("record") : undefined;
  if (hit !== undefined) return hit === NONE ? null : hit;
  const text = await fetchEdited(r);
  if (cache) cache.set("record", text || NONE);
  return text;
}

// Thiếu hay hỏng tệp vẫn trả 200 với thương hiệu mặc định, như giao diện làm với /branding.json.
async function serve(r) {
  const branding = (await edited(r)) || read(`${BRAND_DIR}/branding.json`);
  const manifest = build(branding, read(DEFAULT_BRANDING), exists);
  r.headersOut["Content-Type"] = "application/manifest+json";
  r.return(200, JSON.stringify(manifest));
}

export default { build, serve };
