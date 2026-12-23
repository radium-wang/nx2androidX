#ifndef DM_KGSL_BUSY_H
#define DM_KGSL_BUSY_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    const volatile uint32_t *rings;
    void *mapping;
    size_t size;
    int fd;
} dm_kgsl_monitor;

int dm_kgsl_monitor_open(dm_kgsl_monitor *monitor);
void dm_kgsl_monitor_close(dm_kgsl_monitor *monitor);
int dm_kgsl_monitor_read(const dm_kgsl_monitor *monitor, uint32_t starts[5]);

// Called by the app HUD's once-a-second poll. The renderer only reads the result.
void dm_gpu_hud_poll(void);
void dm_gpu_hud_active(int active);
int dm_gpu_hud_visible(void);
int dm_gpu_hud_percent(void);
int dm_gpu_hud_inline_sample(int enabled);

#endif
