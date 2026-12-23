"""Release shader inputs only after blocking prewarm has joined its workers."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DM = ROOT / 'nxnative/dm'


class PrewarmRelease(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'a host C compiler is required')
    def test_module_aliases_and_reuse(self):
        source = (DM / 'android/gfx_vk_shader.c').read_text()
        start = source.index('void vk_shaders_end_prewarm(void)')
        release = source[start:source.index('\n}\n', start) + 3]
        code = r'''
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "nvn_hmap.h"
typedef uintptr_t VkShaderModule;
#define VK_NULL_HANDLE 0
#define VKLOG(...) ((void)printf(__VA_ARGS__))
typedef struct {
    VkShaderModule mod;
    struct { VkShaderModule mod; } var[8];
    int nvar;
    uint32_t *spv, nspv;
} vkshader_t;
static struct { int dev; } V;
static nvn_hmap g_shaders = {.klen = 16};
static pthread_mutex_t g_sh_mu = PTHREAD_MUTEX_INITIALIZER;
static unsigned destroyed[8];
static void vkDestroyShaderModule(int device, VkShaderModule module, void *alloc) {
    (void)device; (void)alloc;
    assert(module > 0 && module < 8);
    assert(++destroyed[module] == 1);
}
''' + release + r'''
int main(void) {
    uint64_t keys[3][2] = {{1, 0}, {2, 1}, {3, 5}};
    vkshader_t *shader = calloc(1, sizeof *shader);
    shader->mod = 1;
    shader->nvar = 5;
    shader->var[0].mod = 1;
    shader->var[1].mod = 2;
    shader->var[2].mod = 2;
    shader->var[3].mod = 0;
    shader->var[4].mod = 3;
    shader->nspv = 128;
    shader->spv = calloc(shader->nspv, sizeof(uint32_t));
    nvn_hm_put(&g_shaders, keys[0], shader);
    nvn_hm_put(&g_shaders, keys[1], (void *)1);
    vk_shaders_end_prewarm();
    assert(g_shaders.n == 0);
    for (unsigned i = 1; i <= 3; i++) assert(destroyed[i] == 1);
    assert(nvn_hm_get(&g_shaders, keys[0]) == NULL);
    vk_shaders_end_prewarm();
    shader = calloc(1, sizeof *shader);
    shader->mod = 4;
    nvn_hm_put(&g_shaders, keys[2], shader);
    assert(nvn_hm_get(&g_shaders, keys[2]) == shader);
    vk_shaders_end_prewarm();
    assert(g_shaders.n == 0 && destroyed[4] == 1);
    free(g_shaders.keys);
    free(g_shaders.vals);
    return 0;
}
'''
        with tempfile.TemporaryDirectory(prefix='vk-prewarm-release-') as temp:
            source_file = Path(temp) / 'release.c'
            executable = Path(temp) / 'release'
            source_file.write_text(code)
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-fsanitize=address,undefined', '-g', '-pthread',
                            '-I' + str(DM / 'gfx/nvn'), str(source_file),
                            '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)


if __name__ == '__main__':
    unittest.main()
