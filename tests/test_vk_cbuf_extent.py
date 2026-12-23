"""Proven uniform prefixes and collision-safe immutable shadow reuse."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

DM = Path(__file__).resolve().parents[1] / 'nxnative/dm/android'


@unittest.skipUnless(shutil.which('cc'), 'host C compiler required')
class UniformCopies(unittest.TestCase):
    def run_c(self, code, envs=({},)):
        with tempfile.TemporaryDirectory(prefix='uniform-copies-') as name:
            folder = Path(name)
            source, binary = folder/'check.c', folder/'check'
            source.write_text(code)
            subprocess.run(['cc', '-std=c11', '-D_POSIX_C_SOURCE=200809L', '-Wall', '-Wextra', '-Werror',
                            '-fsanitize=address,undefined', '-g', '-I'+str(DM),
                            str(source), '-o', str(binary)], check=True)
            for env in envs:
                subprocess.run([str(binary)], check=True, env={**os.environ, **env})

    def test_spirv_prefix_proof_and_fallback(self):
        self.run_c(r'''
#include <assert.h>
#include <stdio.h>
#include "spv_cbuf_extent.h"
static uint32_t w[1024]; static size_t nw;
static void emit(uint32_t op,const uint32_t *a,size_t n) {
 w[nw++]=((uint32_t)n+1)<<16|op; memcpy(w+nw,a,n*4);nw+=n;
}
#define I(op,...) do { const uint32_t a[]={__VA_ARGS__}; emit(op,a,sizeof a/4); } while(0)
static void base(int stride,int offset,int width,int length,int element,int dynamic,int use,int member) {
 memset(w,0,sizeof w); w[0]=0x07230203;w[1]=0x10000;w[3]=64;nw=5;
 I(71,8,33,7); I(71,5,6,(uint32_t)stride); I(71,6,2); I(72,6,0,35,(uint32_t)offset);
 I(21,1,32,0); I(22,2,(uint32_t)width); I(23,3,2,4);
 I(43,1,4,(uint32_t)length); I(28,5,3,4); I(30,6,5); I(32,7,2,6); I(59,7,8,2);
 I(43,1,9,(uint32_t)member);
 if(dynamic) { I(45,1,10); } else { I(43,1,10,(uint32_t)element); }
 I(32,11,2,3); I(19,12); I(33,13,12); I(54,12,14,0,13); I(248,15);
 if(use==1) { I(65,11,16,8,9,10); I(61,3,17,16); }
 if(use==2) I(61,6,17,8);             // whole block load
 if(use==3) I(83,7,18,8);             // pointer escape
 if(use==4) I(67,11,16,8,9,10);       // pointer arithmetic is not modeled
 I(8,30,8,8);                         // literal line/column equal the UBO ID
 emit(253,NULL,0); emit(56,NULL,0);
}
static uint32_t extent(void) { uint16_t b=7;uint32_t e=99;spv_cbuf_extents(w,nw,&b,1,&e);return e; }
int main(void) {
 base(16,0,32,256,24,0,1,0); assert(extent()==400);
 // All constant indices cover their complete vec4, including the last element.
 for(int i=0;i<256;i++) {base(16,0,32,256,i,0,1,0);assert(extent()==(uint32_t)(i+1)*16);}
 base(16,0,32,256,24,1,1,0); assert(extent()==4096);
 base(16,0,32,256,24,0,0,0); assert(extent()==16);
 base(16,0,32,256,24,0,2,0); assert(!extent());
 base(16,0,32,256,24,0,3,0); assert(!extent());
 base(16,0,32,256,24,0,4,0); assert(!extent());
 base(32,0,32,256,24,0,1,0); assert(!extent());
 base(16,16,32,256,24,0,1,0); assert(!extent());
 base(16,0,64,256,24,0,1,0); assert(!extent());
 base(16,0,32,256,-1,0,1,0); assert(!extent());
 base(16,0,32,256,256,0,1,0); assert(!extent());
 base(16,0,32,0,0,0,1,0); assert(!extent());
 base(16,0,32,4097,0,0,1,0); assert(!extent());
 base(16,0,32,256,24,0,1,1); assert(!extent());
 base(16,0,32,256,24,0,1,0); size_t all=nw;
 for(size_t n=0;n<all;n++) {nw=n;assert(!extent());} nw=all;
 uint32_t saved=w[3];w[3]=1000001;assert(!extent());w[3]=saved;
 w[5]=0;assert(!extent());
 base(16,0,32,256,24,0,1,0); uint16_t other=9;uint32_t out=99;
 spv_cbuf_extents(w,nw,&other,1,&out);assert(!out);
 // Unrecognized groups can affect Binding and layouts; leave the full range.
 I(73,20); assert(!extent());
 puts("SPIR-V uniform extents: static/dynamic reads, layouts, pointer escapes and truncation passed");
}
''')

    def test_descriptor_uses_bounded_range_on_every_path(self):
        src = (DM/'gfx_vk_exec.c').read_text()
        start = src.index('static void cbuf_desc(')
        fn = src[start:src.index('\n}\n', start)+3]
        code = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint64_t VkBuffer,VkDeviceSize;
typedef struct {VkBuffer buffer;VkDeviceSize offset,range;} VkDescriptorBufferInfo;
typedef struct {int reg;} dmsv_bind;
typedef struct {uint32_t cbuf_extent[16];} vkshader_t;
typedef struct {uint64_t addr,size;} p_bind_buf;
typedef struct {VkBuffer buf;uint64_t lo,hi,end,boff;} vkpool_t;
static struct {p_bind_buf ubo[6][16];} S;
static struct {struct {struct {uint64_t minUniformBufferOffsetAlignment;} limits;} props;} V;
static int g_var_now, shadow, scratch;static uint64_t seen;
static uint64_t g_ubd_gen=1,g_set_epoch=1,g_cbuf_bounded,g_cbuf_range_saved;
static vkpool_t pool={9,0x1000,0x11000,0x11000,0};
static vkpool_t *vk_pool_of(uint64_t a,uint64_t n) {(void)n;return a?&pool:NULL;}
static VkBuffer vk_zero_buffer(void) {return 10;}
static uint8_t data[65536];
static uint8_t *vk_scratch(uint64_t n,uint64_t al,VkBuffer *b,VkDeviceSize *o) {(void)al;assert(n<=sizeof data);scratch++;seen=n;*b=11;*o=0;return data;}
static void vk_ubd_read(uint64_t a,uint64_t n,uint8_t *d) {(void)a;(void)d;seen=n;}
static int vk_ubd_shadow(uint64_t a,uint64_t n,VkBuffer *b,VkDeviceSize *o) {(void)a;seen=n;if(shadow){*b=12;*o=0;}return shadow;}
static void vk_cross(int k,uint64_t a,uint64_t n,const vkpool_t *p){(void)k;(void)a;(void)n;(void)p;}
static void ubo_log(const vkshader_t *s,int st,int reg,uint64_t a,uint64_t n){(void)s;(void)st;(void)reg;(void)a;(void)n;}
#define VKRED_ONCE(...) ((void)0)
''' + fn + r'''
int main(void) {
 int on=atoi(getenv("DM_VK_CBUF_EXTENT")); V.props.limits.minUniformBufferOffsetAlignment=16;
 vkshader_t shader={.cbuf_extent={400}};dmsv_bind binding={0};VkDescriptorBufferInfo d;
 S.ubo[0][0]=(p_bind_buf){0x1000,65536};
 shadow=1;cbuf_desc(0,&shader,&binding,&d);assert(d.range==(on?400:65536) && seen==d.range);
 shadow=0;cbuf_desc(0,&shader,&binding,&d);assert(d.range==(on?400:65536) && d.buffer==9);
 shader.cbuf_extent[0]=0;cbuf_desc(0,&shader,&binding,&d);assert(d.range==65536);
 shader.cbuf_extent[0]=400;S.ubo[0][0].size=128;cbuf_desc(0,&shader,&binding,&d);assert(d.range==128);
 S.ubo[0][0]=(p_bind_buf){0x1000,65536};pool.hi=0x1020;
 cbuf_desc(0,&shader,&binding,&d);assert(d.buffer==11 && seen==(on?400:65536));assert(scratch==1);
 // The cross-chunk cache also distinguishes the bounded size.
 cbuf_desc(0,&shader,&binding,&d);assert(scratch==1);
 shader.cbuf_extent[0]=800;cbuf_desc(0,&shader,&binding,&d);assert(scratch==(on?2:1));
 puts("uniform descriptor: shadow, direct pool, cross-chunk, unknown and short binding passed");
}
'''
        self.run_c(code, ({'DM_VK_CBUF_EXTENT': '0'}, {'DM_VK_CBUF_EXTENT': '1'}))

    def test_shadow_collision_and_generation_lifetime(self):
        src=(DM/'gfx_vk_core.c').read_text()
        start=src.index('int vk_ubd_shadow(')
        fn=src[start:src.index('\n}\n',start)+3]
        code=r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint64_t VkBuffer,VkDeviceSize;
static uint64_t g_ubd_gen=1,g_ubd_bytes,g_ubd_shadows,g_ubd_shadow_hits,g_ubd_shadow_second;
static struct {uint64_t lo,hi;} g_ubd[1];static int g_nubd=1,g_x_noshc;
static struct {struct {struct {uint64_t minUniformBufferOffsetAlignment;} limits;} props;} V;
static unsigned char arena[65536];static size_t used;static unsigned reads;
static int ubd_filter_on(void){return 0;}
static int ubd_filter_miss(uint64_t a,uint64_t b){(void)a;(void)b;return 0;}
static uint8_t *vk_scratch(uint64_t n,uint64_t al,VkBuffer *b,VkDeviceSize *o){(void)al;assert(used+n<=sizeof arena);*b=1;*o=used;uint8_t *p=arena+used;used+=n;return p;}
static void vk_ubd_read(uint64_t a,uint64_t n,uint8_t *d){reads++;memset(d,(int)(a+g_ubd_gen),n);}
''' + fn + r'''
int main(void) {
 int two=atoi(getenv("DM_VK_UBO_SHADOW_WAYS"))==2;
 g_ubd[0].hi=UINT64_MAX;uint64_t a=0x1000,b=a+4096;VkBuffer v;VkDeviceSize x,y,z;
 assert(vk_ubd_shadow(a,64,&v,&x));assert(vk_ubd_shadow(b,64,&v,&y));assert(reads==2);
 assert(vk_ubd_shadow(a,64,&v,&z));assert((z==x)==two);assert(reads==(two?2u:3u));
 if(two) {
  assert(vk_ubd_shadow(b,64,&v,&z));assert(z==y && g_ubd_shadow_second>0);
  assert(vk_ubd_shadow(a,64,&v,&z));
  assert(vk_ubd_shadow(a+8192,64,&v,&z));
  unsigned saved_reads=reads;assert(vk_ubd_shadow(a,64,&v,&z));assert(z==x && reads==saved_reads);
 }
 unsigned before=reads;g_ubd_gen++;assert(vk_ubd_shadow(a,64,&v,&z));assert(reads==before+1 && z!=x);
 g_x_noshc=1;before=reads;assert(vk_ubd_shadow(a,64,&v,&z));assert(reads==before+1);
 g_x_noshc=0;before=reads;assert(vk_ubd_shadow(a,64,&v,&z));assert(reads==before);
 // No overlap and invalid spans do not allocate or reuse unrelated bytes.
 g_ubd[0].hi=1;g_ubd_gen++;before=reads;
 assert(!vk_ubd_shadow(a,64,&v,&z));assert(!vk_ubd_shadow(UINT64_MAX,2,&v,&z));assert(!vk_ubd_shadow(a,0,&v,&z));assert(reads==before);
 g_nubd=0;assert(!vk_ubd_shadow(a,64,&v,&z));
 puts("uniform shadow: collisions, generation invalidation, bypass and non-overlap passed");
}
'''
        self.run_c(code, ({'DM_VK_UBO_SHADOW_WAYS': '1'}, {'DM_VK_UBO_SHADOW_WAYS': '2'}))


if __name__ == '__main__':
    unittest.main()
