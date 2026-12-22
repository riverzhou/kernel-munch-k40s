# 中文输入法安装（2026-12-22）

- 在 munch（Ubuntu 26.04.1 / GNOME Wayland / munch uid1000）安装：
  - `ibus` 1.5.34~rc2-1ubuntu0.1
  - `ibus-libpinyin` 1.16.5-2（Intelligent Pinyin / 拼音）
  - `im-config` 0.62
  - `ibus-gtk3`、`ibus-gtk4`、`ibus-wayland`
  - 依赖 `libpinyin-data`、`libpinyin15`、`libopencc1.1` 等。
- `im-config -n ibus` 已写入 `/home/munch/.xinputrc`（`run_im ibus`）。
- munch 的 `org.gnome.desktop.input-sources sources`：
  `[('xkb', 'us'), ('ibus', 'libpinyin')]`；`current=1`。
- `org.freedesktop.IBus.session.GNOME.service`（systemd --user）已 enabled；重启 GDM 后 `ibus-daemon --panel disable` 自动运行，并成功加载 `libpinyin - Intelligent Pinyin`。
- 已实际执行 `ibus engine libpinyin`，`ibus engine` 返回 `libpinyin`；`ibus list-engine` 可见 `libpinyin - Intelligent Pinyin`。
- 切换快捷键：`Super+Space`（`org.gnome.desktop.wm.keybindings switch-input-source = ['<Super>space','XF86Keyboard']`），反向为 `Shift+Super+Space`。在文本框中切换到“拼”后输入拼音，空格/数字选词。
- 证据：`artifacts/enhancement-round/chinese-input-ibus-proof.txt`。
- 备注：安装后需要重启/重新登录 GNOME 会话才能让 GNOME Shell 完整接管新 IBus 会话；本次已重启 GDM 并验证 IBus 引擎。
