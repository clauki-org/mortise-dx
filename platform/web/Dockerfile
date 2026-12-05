# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Build giao diện bằng Node rồi chỉ giữ tệp tĩnh trong image nginx: khi chạy không có Node, không có mã nguồn.

FROM node:26.13.1-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:1.30.8-alpine
# Bản dựng hiện có của image gốc còn busybox, openssl, libxml2 có lỗ hổng HIGH đã có bản vá Alpine; release.yml dừng
# khi Trivy thấy lỗ hổng như vậy (ADR 0098), nên nâng đúng các gói đó, không nâng cả image để nginx giữ bản đã ghim.
RUN apk upgrade --no-cache busybox ssl_client libcrypto3 libssl3 libxml2
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY security-headers.conf /etc/nginx/security-headers.conf
# Module njs có sẵn trong image nginx:*-alpine nhưng chưa nạp; load_module chỉ hợp lệ ở đầu nginx.conf chính, không ở
# conf.d/ (ADR 0090). nginx chạy bằng người dùng nginx có sẵn trong image (ADR 0098), nên nginx.conf chính bỏ lệnh
# user (chỉ có nghĩa khi master chạy bằng root) và để tệp pid ở /tmp: /run thuộc root, master không tạo được tệp pid
# thì không khởi động. grep dừng bản dựng nếu image gốc đổi dạng tệp, thay vì để container chết lúc chạy.
RUN { echo 'load_module modules/ngx_http_js_module.so;'; \
      sed -e '/^user[[:space:]]/d' -e 's|^pid[[:space:]].*|pid /tmp/nginx.pid;|' /etc/nginx/nginx.conf; } \
    > /tmp/nginx.conf \
    && grep -q '^pid /tmp/nginx.pid;$' /tmp/nginx.conf && ! grep -q '^user[[:space:]]' /tmp/nginx.conf \
    && mv /tmp/nginx.conf /etc/nginx/nginx.conf
COPY manifest.js /etc/nginx/njs/manifest.js
COPY brand/branding.json /etc/nginx/njs/default-branding.json
COPY --from=build /app/dist /usr/share/nginx/html
# Thương hiệu mặc định; compose gắn thư mục của bản cài đè lên đường này (ADR 0043).
COPY brand/ /usr/share/nginx/html/brand/
EXPOSE 8080
# Tệp do COPY ở trên thuộc root, quyền đọc cho mọi người; worker vốn đã chạy bằng nginx nên thư mục gắn chỉ đọc
# (brand, basemap, welcome) không cần quyền mới. Đặt cuối để mọi bước dựng ở trên vẫn chạy bằng root.
USER nginx
