# Windows Mock 演示

2026-10-28；来源：本地提交包的演示附件。仅验证基本功能，不代表真实性能。
需要 Go 1.27 和 Windows PowerShell。从仓库根构建：

```powershell
go build -o deploy/demo/gateway.exe ./cmd/gateway
go build -o deploy/demo/mock-backend.exe ./services/mock-backend
powershell.exe -NoProfile -ExecutionPolicy Bypass -File deploy/demo/start-demo.ps1 -Smoke
```

去掉 `-Smoke` 可保持服务运行，Ctrl+C 清理本次进程。使用 18080、19001、19002 端口；L3 关闭，内存缓存，无需模型、Redis、Qdrant。预期 MISS → HIT，健康和指标检查通过。二进制需自行构建，不入 Git。
