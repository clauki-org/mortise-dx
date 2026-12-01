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

FROM nginx:1.30.6-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY security-headers.conf /etc/nginx/security-headers.conf
# Module njs có sẵn trong image nginx:*-alpine nhưng chưa nạp; load_module chỉ hợp lệ ở đầu nginx.conf chính, không ở
# conf.d/ (ADR 0090). manifest.js đọc thương hiệu mặc định ở ngoài brand/ vì thư mục gắn của bản cài che brand/.
RUN { echo 'load_module modules/ngx_http_js_module.so;'; cat /etc/nginx/nginx.conf; } > /tmp/nginx.conf \
    && mv /tmp/nginx.conf /etc/nginx/nginx.conf
COPY manifest.js /etc/nginx/njs/manifest.js
COPY brand/branding.json /etc/nginx/njs/default-branding.json
COPY --from=build /app/dist /usr/share/nginx/html
# Thương hiệu mặc định; compose gắn thư mục của bản cài đè lên đường này (ADR 0043).
COPY brand/ /usr/share/nginx/html/brand/
EXPOSE 8080
