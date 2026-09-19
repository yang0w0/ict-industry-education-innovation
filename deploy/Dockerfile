# 多阶段构建：产物为静态二进制，运行镜像不含 Go 工具链。
#
# 构建：
#   docker build -f deploy/Dockerfile -t routecache-gateway:latest .
# 运行：
#   docker run --rm -p 8080:8080 -v "$PWD/configs:/app/configs:ro" \
#     routecache-gateway:latest -config /app/configs/config.dev.yaml

# ---------- 构建阶段 ----------
FROM golang:1.27-alpine AS builder

# 国内网络访问 proxy.golang.org 会超时；构建时可通过 --build-arg 覆盖。
ARG GOPROXY=https://goproxy.cn,direct
ENV GOPROXY=${GOPROXY} CGO_ENABLED=0 GOOS=linux

WORKDIR /src

# 先只拷贝依赖描述文件，让依赖层可以被缓存。
COPY go.mod go.sum ./
RUN go mod download

COPY . .

# -trimpath 去掉本机绝对路径（对应 NFR-06：不依赖参赛者本机路径）
# -s -w 去掉符号表与调试信息，缩小镜像体积
#
# 同时构建压测工具与轮询基线：把它们放进同一个镜像，评审才能用
# **一条 compose 命令**既起服务、又跑出对照数据（见 compose 的 demo profile）。
# 若只打网关，评审还得自己准备压测工具，"一键演示"就无从谈起。
RUN go build -trimpath -ldflags "-s -w" -o /out/gateway      ./cmd/gateway && \
    go build -trimpath -ldflags "-s -w" -o /out/mock-backend ./cmd/mock-backend && \
    go build -trimpath -ldflags "-s -w" -o /out/loadgen      ./tools/loadgen && \
    go build -trimpath -ldflags "-s -w" -o /out/baseline     ./tools/baseline

# ---------- 运行阶段 ----------
FROM alpine:3.20

# 补根证书以支持 HTTPS 上游；wget 用于容器健康检查。
RUN apk add --no-cache ca-certificates wget tzdata && \
    adduser -D -u 10001 gateway

WORKDIR /app

COPY --from=builder /out/gateway      /app/gateway
COPY --from=builder /out/mock-backend /app/mock-backend
COPY --from=builder /out/loadgen      /app/loadgen
COPY --from=builder /out/baseline     /app/baseline

# 只拷贝脱敏后的配置样例与容器配置，绝不把开发配置或密钥打进镜像。
# 注意：config.docker.yaml 含 ${VAR:-default} 占位符，由程序在启动时展开，
# 因此它本身不含任何真实密钥，可以安全入镜像。
COPY configs/config.example.yaml configs/config.docker.yaml /app/configs/

USER gateway

# 网关 8080；mock 后端默认 9001（供同一镜像的另一个容器使用）
EXPOSE 8080 9001

# 存活检查：命中 /healthz，不依赖任何外部服务。
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1

ENTRYPOINT ["/app/gateway"]
CMD ["-config", "/app/configs/config.example.yaml", "-listen", "0.0.0.0:8080"]
