/*
 * Local workaround for vulkaninfo --summary on munch (Mesa Turnip 26.2.4).
 *
 * Turnip exposes VK_KHR_display but its vkGetPhysicalDeviceDisplayPlanePropertiesKHR
 * returns VK_ERROR_OUT_OF_HOST_MEMORY, which aborts vulkaninfo.  Hide the
 * display-related instance extensions from vulkaninfo only; Vulkan rendering
 * itself (vkcube, Wayland and Xwayland) already works with Turnip Adreno 650.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <string.h>
#include <vulkan/vulkan.h>

static VkResult (*real_enum)(const char *, uint32_t *, VkExtensionProperties *);

VKAPI_ATTR VkResult VKAPI_CALL
vkEnumerateInstanceExtensionProperties(const char *pLayerName,
                                       uint32_t *pPropertyCount,
                                       VkExtensionProperties *pProperties)
{
    VkResult res;

    if (!real_enum)
        real_enum = (VkResult (*)(const char *, uint32_t *, VkExtensionProperties *))
                    dlsym(RTLD_NEXT, "vkEnumerateInstanceExtensionProperties");
    if (!real_enum)
        return VK_ERROR_INITIALIZATION_FAILED;

    res = real_enum(pLayerName, pPropertyCount, pProperties);
    if (res != VK_SUCCESS || !pProperties || pLayerName)
        return res;

    uint32_t out = 0;
    for (uint32_t i = 0; i < *pPropertyCount; i++) {
        const char *n = pProperties[i].extensionName;
        if (!strcmp(n, VK_KHR_DISPLAY_EXTENSION_NAME) ||
            !strcmp(n, VK_EXT_DIRECT_MODE_DISPLAY_EXTENSION_NAME) ||
            !strcmp(n, VK_EXT_DISPLAY_SURFACE_COUNTER_EXTENSION_NAME) ||
            !strcmp(n, VK_KHR_GET_DISPLAY_PROPERTIES_2_EXTENSION_NAME))
            continue;
        if (out != i)
            pProperties[out] = pProperties[i];
        out++;
    }
    *pPropertyCount = out;
    return VK_SUCCESS;
}
