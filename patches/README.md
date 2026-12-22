# patches

- `munch-7.3.10-v101.patch`：相对上游 Linux v7.3.10 的 13 个 munch 移植提交
  （格式 `git format-patch --binary --full-index v7.3.10..k40s-munch-7.3`），
  对应内核版本 `7.3.10-munch-ubuntu-lean #101`。

GitHub 的 `k40s-munch-7.3` 分支是可直接构建的导出历史：根提交为 v7.3.10 快照
（tree `3885360b34e5b55697408e8e8b7227adde310ed4`，与上游完全相同），
其上依次应用这 13 个提交，最终 commit `7fa3c4055`、tag `v7.3.10-munch-v101`。
由于根提交重建，导出后的提交 SHA 与本地原始历史不同；本文件保留了原始提交和补丁
内容。导出树与原 HEAD 的唯一差别是 `sm8250-xiaomi-munch.dts` 的行尾统一为 LF
（原提交为 CRLF；忽略 CR 内容 diff 为 0）。
