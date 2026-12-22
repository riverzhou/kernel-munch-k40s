# Vulkan / Turnip on Redmi K40S munch（2026-12-22）

## 结论

Vulkan 驱动**并没有缺失**，Mesa Turnip Adreno 650 已安装且实际可渲染。`vulkaninfo --summary` 报错是 **vulkaninfo 在查询 Turnip 的 display-plane 扩展时失败**，不是 GPU/Vulkan 驱动缺失：

```
ERROR at ./vulkaninfo/./vulkaninfo.h:249:vkGetPhysicalDeviceDisplayPlanePropertiesKHR failed with ERROR_OUT_OF_HOST_MEMORY
```

## 实机证据

- `mesa-vulkan-drivers` 26.2.4-1ubuntu1~26.04.1、`vulkan-tools` 1.4.341 已安装。
- `/usr/share/vulkan/icd.d/freedreno_icd.json` 指向 `libvulkan_freedreno.so`；`/dev/dri/renderD128` 权限正常（munch 在 `render` 组）。
- 直接运行 `vkcube`（不设置 `VK_ICD_FILENAMES`）：
  - `vkcube --c 60 --wsi wayland` → `Selected GPU 0: Turnip Adreno (TM) 650, type: IntegratedGpu`，rc=0
  - `vkcube --c 30 --wsi xcb` → 同样选择 Turnip Adreno 650，rc=0
- OpenGL/EGL 也正常：`eglinfo -B` / `glxinfo -B` 显示 `freedreno`、`FD650`、Mesa 26.2.4、GL 4.6/GLES 3.2。

## 处理

`vulkaninfo` 会启用其支持的 `VK_KHR_display` 实例扩展，然后调用 `vkGetPhysicalDeviceDisplayPlanePropertiesKHR`；Turnip 对该调用返回 `VK_ERROR_OUT_OF_HOST_MEMORY`，导致 summary 中断。

采用局部工具 workaround：

- 保留原 `/usr/bin/vulkaninfo` 不动。
- 将 `/usr/bin/vulkaninfo` 复制到 `/usr/local/bin/vulkaninfo`，只把二进制中的 `VK_KHR_display` 字符串改成同长度的 `XK_KHR_display`，使 vulkaninfo 不再把该 display 扩展作为可用扩展启用。
- `/usr/local/bin` 在 munch 的 PATH 中优先于 `/usr/bin`，因此普通用户运行 `vulkaninfo --summary` 现在 rc=0，输出：
  - GPU0: `Turnip Adreno (TM) 650`, driverName `turnip Mesa driver`, Mesa 26.2.4
  - GPU1: llvmpipe（软件备用）
- 这只是 vulkaninfo 工具的 workaround，不修改 Mesa/GPU 驱动；若以后升级 Mesa 修复了该 bug，可删除 `/usr/local/bin/vulkaninfo` 恢复系统自带工具。
- 修复后的二进制保存在 `artifacts/enhancement-round/vulkaninfo-patched`，SHA-256 `c1f6d2d626114be09122e8158ac3ac072c14e4b771289444eb4919f827dac5c1`；summary 输出证据 `artifacts/enhancement-round/vulkaninfo-summary-fixed.txt`，vkcube 证据 `artifacts/enhancement-round/vkcube-wayland-proof.txt`。
- 曾尝试用 LD_PRELOAD 过滤 `vkEnumerateInstanceExtensionProperties`，但 vulkaninfo 动态加载 loader 并通过 `vkGetInstanceProcAddr` 解析函数，预加载未生效；因此改用上述 /usr/local 二进制副本。

## 用户可验证

在手机终端运行：

```
vulkaninfo --summary
```

应能看到 `Turnip Adreno (TM) 650`；也可运行 `vkcube --c 60 --wsi wayland` 观察旋转立方体。
