// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Các phần dưới bìa của trang chào (Welcome.tsx, ADR 0077): ba điểm nổi bật, danh mục ứng dụng đang mở, chân trang
// đậm mang liên hệ, giờ làm việc, liên kết. Kiểu ở welcome.css. Điểm nổi bật và ứng dụng nằm trên nền trắng hay nền
// trang; chữ của chân trang nằm trên nền đậm mà themeContrast.ts đo.

import { AppIconShape } from "./appIcons";
import { useBranding } from "./branding";
import { roleLabel } from "./roleLabels";
import type { PublicApp, WelcomeHighlight } from "./welcome";

// Tính chất của chính nền tảng (một lần đăng nhập Keycloak cho mọi gói, quyền theo vai trò, bản cài trên máy chủ của
// org), không phải số chưa đo; dùng khi bản cài không khai welcome.highlights.
const PLATFORM_HIGHLIGHTS: WelcomeHighlight[] = [
  { title: "Một tài khoản", text: "Một lần đăng nhập cho mọi ứng dụng của đơn vị." },
  { title: "Đúng phần việc", text: "Mỗi người chỉ thấy phần được giao." },
  { title: "Dữ liệu của đơn vị", text: "Hệ thống chạy trên máy chủ của đơn vị." },
];

/** Logo trên nền trắng bo góc; ảnh trang trí vì tên đứng ngay cạnh, nên trình đọc màn hình không đọc hai lần. */
export function WelcomeLogo({ logo }: { logo?: string }) {
  if (!logo) return null;
  return (
    <span className="w-logo" aria-hidden="true">
      <img src={logo} alt="" />
    </span>
  );
}

export function Highlights() {
  const { welcome } = useBranding();
  const items = welcome?.highlights.length ? welcome.highlights : PLATFORM_HIGHLIGHTS;
  return (
    <section className="wa-points" aria-label="Về hệ thống">
      <div className="w-container">
        <ul>
          {items.map((item, index) => (
            <li key={item.title}>
              {/* Số thứ tự chỉ để nhìn; danh sách đã cho trình đọc màn hình biết thứ tự. */}
              <span className="wa-num" aria-hidden="true">
                {String(index + 1).padStart(2, "0")}
              </span>
              <h2>{item.title}</h2>
              <p>{item.text}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

// Chỉ hình và tên: mô tả của gói dài ngắn khác nhau, cắt giữa chừng trên thẻ thì khó đọc hơn không có.
export function AppList({ apps }: { apps: PublicApp[] }) {
  if (apps.length === 0) return null;
  return (
    <section className="wa-apps" id="ung-dung" aria-labelledby="welcome-apps">
      <div className="w-container wa-apps-grid">
        <div>
          <h2 id="welcome-apps">Ứng dụng đang mở</h2>
          <p>{roleLabel("user")} đăng nhập để dùng. Mỗi người chỉ thấy phần được giao.</p>
        </div>
        <ul>
          {apps.map((app) => (
            <li key={app.name}>
              <AppIconShape icon={app.icon} />
              <span>{app.name}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function FooterContacts() {
  const { welcome } = useBranding();
  if (!welcome) return null;
  const { contacts, hours, links } = welcome;
  return (
    <>
      {contacts.length > 0 && (
        <div className="wa-footer-contacts">
          <h2>Liên hệ</h2>
          <dl>
            {contacts.map((entry) => (
              <div key={`${entry.label}-${entry.value}`}>
                <dt>{entry.label}</dt>
                {/* Chữ thường, không thành liên kết tel: hay mailto: (schema ghi rõ), để nội dung tệp không mở được
                    ứng dụng nào trên máy khách. */}
                <dd>{entry.value}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      {hours.length > 0 && (
        <div>
          <h2>Giờ làm việc</h2>
          <ul>
            {hours.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>
      )}
      {links.length > 0 && (
        <div>
          <h2>Liên kết</h2>
          <ul>
            {links.map((entry) => (
              <li key={entry.url}>
                {/* noreferrer: trang ngoài không biết địa chỉ của bản cài, noopener: không điều khiển được tab này. */}
                <a className="wa-footer-link" href={entry.url} target="_blank" rel="noopener noreferrer">
                  {entry.label}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

// Dòng cuối: "Vận hành trên Mortise DX" và welcome.note là hai phần tử cách nhau bằng khoảng trống, không nối bằng
// dấu chấm giữa. Bản cài không khai note thì chỉ có dòng đầu.
export function WelcomeFooter() {
  const { name, logo, welcome } = useBranding();
  return (
    <footer className="wa-footer" id="lien-he">
      <div className="w-container">
        <div className="wa-footer-grid">
          <div className="wa-footer-brand">
            <span className="w-brand">
              <WelcomeLogo logo={logo} />
              <span className="w-brand-name">{name}</span>
            </span>
          </div>
          <FooterContacts />
        </div>
        <div className="wa-footer-base">
          <span>
            © {new Date().getFullYear()} {name}
          </span>
          <span className="wa-footer-notes">
            <span>Vận hành trên Mortise DX</span>
            {welcome?.note && <span>{welcome.note}</span>}
          </span>
        </div>
      </div>
    </footer>
  );
}
