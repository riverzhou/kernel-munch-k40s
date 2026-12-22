# artifacts 目录说明

本目录保存实机调试期间的镜像、固件、日志、波形、照片和构建输出，体积约 28 GB，
**不纳入 Git**。`.gitignore` 仅放行最终配置与验证文本：

- `enhancement-round/final-rootfs-config/`：最终 logind、qbootctl 服务配置与状态；
- `enhancement-round/final-101-runtime-proof.txt`、`final-101-sleep-proof.txt`：最终实机证据；
- `enhancement-round/final-lean-runtime-proof.txt`、`final-initramfs-manifest.txt`：副本。

最终启动镜像位于本地
`artifacts/enhancement-round/slot-a-lean-wrapped/`，可用仓库中的脚本重建。
所有文档里提到的历史 `artifacts/...` 路径均指本机工作区的这份大目录，不在 GitHub 仓库中。
