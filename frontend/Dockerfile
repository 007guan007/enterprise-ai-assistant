# 第一阶段：Node 环境编译打包 Vue3 + TypeScript 静态资源
FROM node:22-alpine AS builder

WORKDIR /app

# 先拷贝锁文件安装依赖，利用缓存
COPY package*.json ./
RUN npm ci

COPY . .
RUN npm run build

# 第二阶段：轻量 Nginx 镜像仅保留打包产物，体积小且安全
FROM nginx:1.27-alpine

COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80
