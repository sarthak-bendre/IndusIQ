# Builds the page. Only the finished files go into the second image.
FROM node:24.24.0-alpine AS build
WORKDIR /page
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:1.30.9-alpine-slim
COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY nginx/health.conf /etc/nginx/conf.d/health.conf
COPY nginx/site.conf /etc/nginx/site.conf
COPY --from=build /page/dist /usr/share/nginx/html
USER nginx
