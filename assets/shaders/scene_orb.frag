#version 440
// Orbital over the molecule scene while dragging (elucida/core/gpuscene.py). Same ray caster as orb.frag; the search for
// surface crossings reads the filtered half-float copy of the grid (one fetch per step), every hit is then computed from
// the exact values. ORB: one ray per pixel; COMP: edge pixels 2x2, atoms below, background; UP: enlarge to the canvas.
layout(location = 0) out vec4 fragColor;
#ifdef UP
layout(std140, binding = 0) uniform buf { vec4 outsize; };
layout(binding = 1) uniform sampler2D mid;
void main() { fragColor = vec4(texture(mid, gl_FragCoord.xy / outsize.xy).rgb, 1.0); }
#else
layout(std140, binding = 0) uniform buf {
    vec4 I0, Ix, Iy, Iz;       // grid index = I0 + X*Ix + Y*Iy + z*Iz (screen X, Y, depth z in A)
    vec4 M0, M1, M2;           // view normal = -(sign) * (g.x*M0 + g.y*M1 + g.z*M2), g = index-space gradient
    vec4 lim;                  // xlim0, ylim0, px, py
    vec4 size;                 // W, H, tile, yup
    vec4 nstep;                // n0, n1, n2, step
    vec4 iso;                  // iso, alpha+, alpha-, zoff
    vec4 cp;                   // colour +, orbital there
    vec4 cm;                   // colour -, scene samples per pixel edge (1 or 2)
    vec4 L0, L1, L2;           // lights: direction, weight
    vec4 reg;                  // exponent, diffuse, gloss, gloss factor
    vec4 fade;                 // fog start, fog length, max layers, AA edge
    vec4 bg;                   // background colour, output: -1 = RGBA without background, 0 = RGBA, 1 = BGRX
};
layout(binding = 1) uniform sampler3D vol;     // R32F: width n2, height n1, depth n0
layout(binding = 2) uniform sampler3D volh;    // R16F, filtered
layout(binding = 3) uniform sampler2D tiles;   // RGBA32F: lo, hi, active
layout(binding = 4) uniform sampler2D zs;      // scene depth z + 1000 A, 0 = free
#ifdef COMP
layout(binding = 5) uniform sampler2D scol;    // scene colour
layout(binding = 6) uniform sampler2D pre;     // ORB result (premultiplied)
#endif

float V(ivec3 p) { return texelFetch(vol, ivec3(p.z, p.y, p.x), 0).r; }

bool inside(vec3 I) { return !(any(lessThan(I, vec3(0.0))) || any(greaterThan(I, nstep.xyz - 1.0001))); }

float quickV(vec3 I) { return inside(I) ? textureLod(volh, (I.zyx + 0.5) / nstep.zyx, 0.0).r : 0.0; }

float sampleV(vec3 I) {
    if (!inside(I)) return 0.0;
    ivec3 i0 = ivec3(floor(I)); vec3 f = I - floor(I);
    float acc = 0.0;
    for (int c = 0; c < 8; c++) {
        ivec3 o = ivec3((c >> 2) & 1, (c >> 1) & 1, c & 1);
        vec3 w = mix(vec3(1.0) - f, f, vec3(o));
        acc += w.x * w.y * w.z * V(i0 + o);
    }
    return acc;
}

float G(ivec3 p, int a) {                      // np.gradient along index axis a
    ivec3 e = ivec3(a == 0 ? 1 : 0, a == 1 ? 1 : 0, a == 2 ? 1 : 0);
    int q = a == 0 ? p.x : a == 1 ? p.y : p.z;
    int n = int(a == 0 ? nstep.x : a == 1 ? nstep.y : nstep.z);
    if (q == 0) return V(p + e) - V(p);
    if (q == n - 1) return V(p) - V(p - e);
    return (V(p + e) - V(p - e)) * 0.5;
}

vec3 sampleG(vec3 I) {
    if (!inside(I)) return vec3(0.0);
    ivec3 i0 = ivec3(floor(I)); vec3 f = I - floor(I);
    vec3 acc = vec3(0.0);
    for (int c = 0; c < 8; c++) {
        ivec3 o = ivec3((c >> 2) & 1, (c >> 1) & 1, c & 1);
        vec3 w = mix(vec3(1.0) - f, f, vec3(o));
        ivec3 p = i0 + o;
        acc += w.x * w.y * w.z * vec3(G(p, 0), G(p, 1), G(p, 2));
    }
    return acc;
}

vec4 tracePx(float X, float Y, float top, float floorz) {
    float step = nstep.w;
    vec3 base = I0.xyz + X * Ix.xyz + Y * Iy.xyz;
    vec3 colL[4]; float aL[4];
    int m = 0;
    int maxl = int(fade.z);
    float vp = 0.0; vec3 Ip = base + top * Iz.xyz; float zp = top;
    for (int j = 0; j < 4096; j++) {
        float z = top - step * float(j);
        bool live = z >= floorz - step;
        vec3 I = base + z * Iz.xyz;
        float v = live ? quickV(I) : 0.0;
        if (j > 0 && !(abs(vp) > iso.x) && abs(v) > iso.x) {
            float a0 = abs(sampleV(Ip)), v1 = sampleV(I), a1 = abs(v1);
            float t = clamp((iso.x - a0) / max(a1 - a0, 1e-12), 0.0, 1.0);
            float zc = zp - t * step;
            if (zc > floorz) {
                vec3 g = sampleG(Ip + t * (I - Ip));
                float sg = sign(v1);
                vec3 nv = -sg * (g.x * M0.xyz + g.y * M1.xyz + g.z * M2.xyz);
                nv /= max(length(nv), 1e-12);
                float D = 0.0, S = 0.0;
                vec4 Ls[3] = vec4[3](L0, L1, L2);
                for (int k = 0; k < 3; k++) {
                    float c = clamp(dot(nv, Ls[k].xyz), 0.0, 1.0);
                    D += Ls[k].w * reg.y * pow(c, reg.x);
                    S += Ls[k].w * reg.z * (reg.w * pow(c, 16.0) + 1.2 * pow(c, 64.0));
                }
                vec3 bc = sg > 0.0 ? cp.rgb : cm.rgb;
                vec3 col = clamp(bc * D + S, 0.0, 1.0);
                float fog = clamp((-(zc + iso.w) - fade.x) / fade.y, 0.0, 1.0);
                col = mix(col, vec3(I0.w), fog);     // I0.w: fog colour, 1 white, 0 black
                float al = sg > 0.0 ? iso.y : iso.z;
                colL[m % 4] = col; aL[m % 4] = clamp(al * D / clamp(abs(nv.z), 0.1, 1.0), 0.0, 1.0);   // hindmost layers (ring)
                m++;
            }
        }
        if (!live) break;
        vp = v; Ip = I; zp = z;
    }
    vec3 Cb = vec3(0.0); float Ab = 0.0;
    int L = min(m, maxl);
    for (int r = 0; r < L; r++) {               // hindmost first
        int k = (m - 1 - r) % 4;
        Cb = colL[k] * aL[k] + Cb * (1.0 - aL[k]);
        Ab = aL[k] + Ab * (1.0 - aL[k]);
    }
    return vec4(Cb, Ab);
}

ivec2 sceneTexel(int x, int y, int ss) { return ivec2(x, size.w > 0.5 ? y : int(size.y) * ss - 1 - y); }   // y from the bottom

float floorAt(int x, int y, int ss, float lo) { return max(texelFetch(zs, sceneTexel(x, y, ss), 0).r - 1000.0 - iso.w, lo); }

vec4 finish(vec4 p) {                          // p: premultiplied
    if (bg.w < -0.5) return p.a > 0.0 ? vec4(p.rgb / p.a, p.a) : vec4(0.0);
    vec3 c = p.rgb + bg.rgb * (1.0 - p.a);
    return bg.w > 0.5 ? vec4(c.bgr, 1.0) : vec4(c, 1.0);
}

void main() {
    ivec2 t = ivec2(gl_FragCoord.xy);
    int W = int(size.x), H = int(size.y), TL = int(size.z), ss = int(cm.w);
    int ix = t.x;
    int iy = size.w > 0.5 ? t.y : H - 1 - t.y;   // image row, 0 = bottom
    vec4 tl = cp.w > 0.5 ? texelFetch(tiles, ivec2(ix / TL, iy / TL), 0) : vec4(0.0);
#ifndef COMP
    if (tl.z < 0.5) { fragColor = vec4(0.0); return; }
    float fl = floorAt(ss * ix, ss * iy, ss, tl.x);
    if (ss == 2) fl = min(min(fl, floorAt(ss * ix + 1, ss * iy, ss, tl.x)),
                          min(floorAt(ss * ix, ss * iy + 1, ss, tl.x), floorAt(ss * ix + 1, ss * iy + 1, ss, tl.x)));
    fragColor = tracePx((float(ix) + 0.5) * lim.z + lim.x, (float(iy) + 0.5) * lim.w + lim.y, tl.y, fl);
#else
    vec4 a = vec4(0.0);
    float zlo = 1e9, zhi = -1e9;
    for (int s = 0; s < ss * ss; s++) {
        ivec2 q = sceneTexel(ss * ix + s % ss, ss * iy + s / ss, ss);
        a += texelFetch(scol, q, 0);
        float z = texelFetch(zs, q, 0).r;
        zlo = min(zlo, z); zhi = max(zhi, z);
    }
    a /= float(ss * ss);
    vec4 o = texelFetch(pre, t, 0);
    if (tl.z > 0.5) {
        bool edge = zhi - zlo > 0.2;             // rim of an atom inside this pixel
        ivec2 nb[4] = ivec2[4](ivec2(1, 0), ivec2(-1, 0), ivec2(0, 1), ivec2(0, -1));
        for (int k = 0; k < 4; k++) {
            ivec2 q = t + nb[k];
            if (q.x < 0 || q.y < 0 || q.x >= W || q.y >= H) continue;
            vec4 d = abs(texelFetch(pre, q, 0) - o);
            if (max(max(d.x, d.y), max(d.z, d.w)) > fade.w) edge = true;
        }
        if (edge) {                              // each sample over its own atom colour
            vec4 sum = vec4(0.0);
            for (int s = 0; s < 4; s++) {
                int sx = s % 2, sy = s / 2;
                int x = ss == 2 ? 2 * ix + sx : ix, y = ss == 2 ? 2 * iy + sy : iy;
                vec4 q = tracePx((float(ix) + 0.25 + 0.5 * float(sx)) * lim.z + lim.x,
                                 (float(iy) + 0.25 + 0.5 * float(sy)) * lim.w + lim.y, tl.y, floorAt(x, y, ss, tl.x));
                sum += q + texelFetch(scol, sceneTexel(x, y, ss), 0) * (1.0 - q.a);
            }
            sum *= 0.25;
            fragColor = finish(sum);
            return;
        }
    }
    vec4 r = o + a * (1.0 - o.a);
    fragColor = finish(r);
#endif
}
#endif