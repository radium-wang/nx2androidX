// Conservative UBO read extents for translated vec4 arrays. Zero means unknown/full.
// No SPIR-V or bundle bytes change. Used once when a shader is loaded.
#pragma once
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>

// Only operands that cannot be a uniform variable in valid SPIR-V are skipped.
// Unknown opcodes treat every word as an ID, which can only force a full range.
static int spv_cbuf_literal(uint32_t op, uint32_t q) {
    switch (op) {
        case 8: case 317: return 1;
        case 12: return q == 4;
        case 54: case 59: return q == 3;
        case 61: return q >= 4;
        case 62: case 63: return q >= 3;
        case 64: return q >= 4;
        case 79: case 82: return q >= 5;
        case 81: return q >= 4;
        case 246: return q >= 3;
        case 247: case 256: case 257: return q == 2;
        case 250: return q >= 4;
        case 251: return q >= 3;
        case 87: case 88: case 91: case 92: case 95: case 98:
        case 305: case 306: case 309: case 310: case 313: case 320: return q == 5;
        case 89: case 90: case 93: case 94: case 96: case 97:
        case 307: case 308: case 311: case 312: case 314: case 315: return q == 6;
        case 99: case 342: return q == 4;
        default: return op >= 349 && op <= 364 && q == 4;
    }
}
typedef struct {
    uint32_t op, a, b, stride, length, slot;
    int32_t binding;
    uint8_t block, offset_zero;
} spv_cbuf_id;
static int spv_cbuf_constant(const spv_cbuf_id *t, uint32_t bound, uint32_t id, uint32_t *v) {
    if (id >= bound || t[id].op != 43 || t[id].a >= bound) return 0;
    const spv_cbuf_id *type = &t[t[id].a];
    if (type->op != 21 || type->a != 32) return 0;
    *v = t[id].b; return 1;
}
static void spv_cbuf_extents(const uint32_t *w, size_t nw, const uint16_t *bindings, size_t count, uint32_t *out) {
    if (!count || count > 96) return;
    memset(out, 0, count * sizeof *out);
    if (nw < 5 || w[0] != 0x07230203 || !w[3] || w[3] > 1000000) return;
    uint32_t bound = w[3]; spv_cbuf_id *t = calloc(bound, sizeof *t);
    if (!t) return;
    uint8_t found[96] = {0}, full[96] = {0};
    uint32_t used[96] = {0}; int function_open = 0, function_seen = 0;
    for (uint32_t i = 0; i < bound; i++) t[i].binding = -1;
    for (size_t i = 5; i < nw;) {
        uint32_t n = w[i] >> 16, op = w[i] & 0xffff;
        if (!n || n > nw - i) goto unknown;
        if (op == 54) { if (function_open || n != 5) goto unknown; function_open = function_seen = 1; }
        else if (op == 56) { if (!function_open || n != 1) goto unknown; function_open = 0; }
        uint32_t id = n > 1 ? w[i + 1] : 0;
        if (op == 71 && n >= 4 && id < bound) {
            if (w[i + 2] == 33) t[id].binding = (int32_t)w[i + 3];
            else if (w[i + 2] == 6) t[id].stride = w[i + 3];
        } else if (op == 71 && n == 3 && id < bound && w[i + 2] == 2) t[id].block = 1;
        else if (op == 72 && n >= 5 && id < bound && !w[i + 2] && w[i + 3] == 35) t[id].offset_zero = !w[i + 4];
        else if ((op == 21 || op == 22) && n >= 3 && id < bound) { t[id].op = op; t[id].a = w[i + 2]; }
        else if ((op == 23 || op == 28 || op == 32) && n == 4 && id < bound) { t[id].op = op; t[id].a = w[i + 2]; t[id].b = w[i + 3]; }
        else if (op == 30 && n >= 3 && id < bound) { t[id].op = op; t[id].a = w[i + 2]; }
        else if (op == 43 && n == 4 && w[i + 2] < bound) { t[w[i + 2]].op = op; t[w[i + 2]].a = id; t[w[i + 2]].b = w[i + 3]; }
        else if (op == 59 && n >= 4 && w[i + 2] < bound) { t[w[i + 2]].op = op; t[w[i + 2]].a = id; t[w[i + 2]].b = w[i + 3]; }
        else if ((op >= 73 && op <= 75) || op == 67 || op == 70) goto unknown;
        i += n;
    }
    if (function_open || !function_seen) goto unknown;
    for (uint32_t v = 0; v < bound; v++) {
        if (t[v].op != 59 || t[v].binding < 0) continue;
        size_t k = 0; while (k < count && bindings[k] != t[v].binding) k++;
        if (k == count) continue;
        found[k] = 1; t[v].slot = (uint32_t)k + 1;
        uint32_t p = t[v].a, s = p < bound && t[p].op == 32 && t[p].a == 2 ? t[p].b : 0;
        uint32_t a = s < bound && t[s].op == 30 && t[s].block && t[s].offset_zero ? t[s].a : 0;
        uint32_t e = a < bound && t[a].op == 28 && t[a].stride == 16 ? t[a].a : 0;
        uint32_t scalar = e < bound && t[e].op == 23 && t[e].b == 4 ? t[e].a : 0, length = 0;
        if (t[v].b != 2 || !a || !e || !scalar || scalar >= bound ||
            (t[scalar].op != 21 && t[scalar].op != 22) || t[scalar].a != 32 ||
            !spv_cbuf_constant(t, bound, t[a].b, &length) || !length || length > 4096) full[k] = 1;
        else t[v].length = length;
    }
    for (size_t i = 5, function = 0; i < nw;) {
        uint32_t n = w[i] >> 16, op = w[i] & 0xffff;
        if (op == 54) function = 1;
        // A global initializer can take a pointer too; declarations/annotations otherwise do not read it.
        uint32_t first = function ? 1 : op == 59 && n >= 5 ? 4 : n;
        for (uint32_t q = first; q < n; q++) {
            uint32_t id = w[i + q];
            if (id >= bound || !t[id].slot || spv_cbuf_literal(op, q)) continue;
            size_t k = t[id].slot - 1; uint32_t member, element, bytes;
            if ((op == 65 || op == 66) && q == 3 && n >= 6 && t[id].length &&
                spv_cbuf_constant(t, bound, w[i + 4], &member) && member == 0) {
                if (spv_cbuf_constant(t, bound, w[i + 5], &element)) {
                    if (element >= t[id].length) { full[k] = 1; continue; }
                    bytes = (element + 1) * 16;
                } else bytes = t[id].length * 16;
                if (bytes > used[k]) used[k] = bytes;
            } else full[k] = 1;
        }
        i += n;
    }
    for (size_t k = 0; k < count; k++) if (found[k] && !full[k]) out[k] = used[k] ? used[k] : 16;
unknown:
    free(t);
}
