// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phông Be Vietnam Pro cho PDF của báo cáo (ADR 0103). @fontsource chỉ có tệp theo từng tập chữ (Latin, Latin mở
// rộng, tiếng Việt), mỗi tệp thiếu chữ của tập khác, mà pdfmake vẽ mỗi đoạn chữ bằng đúng một phông. Nên mỗi tập chữ là
// một họ phông riêng trong pdfmake và chữ được chia thành từng đoạn theo tập chứa nó, đúng như trình duyệt chọn tệp
// theo unicode-range của @fontsource. Khoảng mã dưới đây chép từ unicode-range trong 400.css của @fontsource 5.3.0;
// nâng phiên bản thì so lại, kiểm thử reportPdf.test.ts bắt chữ của mẫu rơi ra ngoài mọi tập.

import latinItalic from "@fontsource/be-vietnam-pro/files/be-vietnam-pro-latin-400-italic.woff?url";
import latinNormal from "@fontsource/be-vietnam-pro/files/be-vietnam-pro-latin-400-normal.woff?url";
import latinBoldItalic from "@fontsource/be-vietnam-pro/files/be-vietnam-pro-latin-700-italic.woff?url";
import latinBold from "@fontsource/be-vietnam-pro/files/be-vietnam-pro-latin-700-normal.woff?url";
import extItalic from "@fontsource/be-vietnam-pro/files/be-vietnam-pro-latin-ext-400-italic.woff?url";
import extNormal from "@fontsource/be-vietnam-pro/files/be-vietnam-pro-latin-ext-400-normal.woff?url";
import extBoldItalic from "@fontsource/be-vietnam-pro/files/be-vietnam-pro-latin-ext-700-italic.woff?url";
import extBold from "@fontsource/be-vietnam-pro/files/be-vietnam-pro-latin-ext-700-normal.woff?url";
import viItalic from "@fontsource/be-vietnam-pro/files/be-vietnam-pro-vietnamese-400-italic.woff?url";
import viNormal from "@fontsource/be-vietnam-pro/files/be-vietnam-pro-vietnamese-400-normal.woff?url";
import viBoldItalic from "@fontsource/be-vietnam-pro/files/be-vietnam-pro-vietnamese-700-italic.woff?url";
import viBold from "@fontsource/be-vietnam-pro/files/be-vietnam-pro-vietnamese-700-normal.woff?url";

type Range = [number, number];
const ranges = (text: string): Range[] =>
  text.split(",").map((part) => {
    const [from, to = from] = part.replace("U+", "").split("-") as [string, string?];
    return [Number.parseInt(from, 16), Number.parseInt(to, 16)];
  });

// Tiếng Việt xét trước: chữ như "ộ" chỉ có ở tập tiếng Việt, còn dấu kết hợp U+0300 có ở cả ba tập.
const SUBSETS: { family: string; ranges: Range[]; files: [string, string, string, string] }[] = [
  {
    family: "BeVietnamProVi",
    ranges: ranges(
      "U+0102-0103,U+0110-0111,U+0128-0129,U+0168-0169,U+01A0-01A1,U+01AF-01B0,U+0300-0301,U+0303-0304," +
        "U+0308-0309,U+0323,U+0329,U+1EA0-1EF9,U+20AB",
    ),
    files: [viNormal, viBold, viItalic, viBoldItalic],
  },
  {
    family: "BeVietnamPro",
    ranges: ranges(
      "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F," +
        "U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD",
    ),
    files: [latinNormal, latinBold, latinItalic, latinBoldItalic],
  },
  {
    family: "BeVietnamProExt",
    ranges: ranges(
      "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F," +
        "U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF",
    ),
    files: [extNormal, extBold, extItalic, extBoldItalic],
  },
];

/** Họ phông mặc định của tài liệu: tập Latin, chứa chữ số, dấu câu và khoảng trắng. */
export const BASE_FAMILY = "BeVietnamPro";

/** Họ phông có chữ này, hoặc undefined khi không tập nào có (pdfmake sẽ vẽ ô trống). */
export function familyOf(char: string): string | undefined {
  const code = char.codePointAt(0) ?? 0;
  return SUBSETS.find((subset) => subset.ranges.some(([from, to]) => code >= from && code <= to))?.family;
}

/**
 * Chia chữ thành các đoạn liền nhau cùng họ phông. Chuẩn hóa NFC trước: chữ gõ dạng tách dấu ("o" + dấu) sẽ rơi vào hai
 * họ phông và dấu đứng lệch khỏi chữ.
 */
export function fontRuns(text: string): { text: string; font: string }[] {
  const runs: { text: string; font: string }[] = [];
  for (const char of text.normalize("NFC")) {
    const font = familyOf(char) ?? BASE_FAMILY;
    const last = runs.at(-1);
    if (last?.font === font) last.text += char;
    else runs.push({ text: char, font });
  }
  return runs;
}

type Faces = { normal: string; bold: string; italics: string; bolditalics: string };

function base64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  // Từng khúc: String.fromCharCode với cả tệp làm tràn ngăn xếp ở tệp lớn.
  for (let start = 0; start < bytes.length; start += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(start, start + 0x8000));
  }
  return btoa(binary);
}

/**
 * Tệp phông cho hệ tệp ảo của pdfmake và khai báo họ phông. Tải tệp cùng origin khi bấm "Tải PDF" (CSP không cho
 * data:, và tệp không nằm trong phần tải trang ban đầu); tải hỏng thì ném lỗi để trang báo, không ra PDF thiếu chữ.
 */
export async function loadFonts() {
  const vfs: Record<string, string> = {};
  const fonts: Record<string, Faces> = {};
  await Promise.all(
    SUBSETS.map(async ({ family, files }) => {
      const styles = ["normal", "bold", "italics", "bolditalics"] as const;
      const data = await Promise.all(
        files.map(async (url) => {
          const response = await fetch(url);
          if (!response.ok) throw new Error(`Không tải được phông ${url} (HTTP ${response.status})`);
          return base64(await response.arrayBuffer());
        }),
      );
      styles.forEach((style, index) => {
        vfs[`${family}-${style}.woff`] = data[index] as string;
      });
      fonts[family] = Object.fromEntries(styles.map((style) => [style, `${family}-${style}.woff`])) as Faces;
    }),
  );
  return { vfs, fonts };
}
