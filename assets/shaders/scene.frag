#version 440
// Molecule scene while dragging, see scene.vert. PRIM: colour + depth of spheres and rods with the lighting of
// elucida.core.orbitals.ibo_light (or the Phong model of the ball-and-stick style); SPRITE: element symbols on their atoms.
layout(location = 0) in vec2 P;
layout(location = 1) flat in vec4 b0;
layout(location = 2) flat in vec4 b1;
layout(location = 3) flat in vec4 b2;
layout(location = 4) flat in vec4 b3;
layout(location = 0) out vec4 colour;
#ifndef SPRITE
layout(location = 1) out float zout;           // z + 1000 A (0 = nothing here)
#endif
layout(std140, binding = 0) uniform buf {
    mat4 corr;
    vec4 view;
    vec4 depth;
    vec4 L0, L1, L2;
    vec4 reg;
    vec4 phL, phH, phK;
};
#ifdef SPRITE
layout(binding = 1) uniform sampler2D zs;      // zout of PRIM, same size
layout(binding = 2) uniform sampler2D atlas;   // r = glyph, g = glyph with its edge
#endif

vec3 shade(vec3 base, vec3 n) {
    if (phL.w > 0.5) {
        float s = pow(max(dot(n, phH.xyz), 0.0), phH.w);
        vec3 c = s >= 0.04 ? base * (phK.x + phK.y * phK.w) + phK.z * s
                           : base * (phK.x + phK.y * max(dot(n, phL.xyz), 0.0));
        return clamp(c, 0.0, 1.0);
    }
    float D = 0.0, S = 0.0;
    vec4 Ls[3] = vec4[3](L0, L1, L2);
    for (int k = 0; k < 3; k++) {
        float c = clamp(dot(n, Ls[k].xyz), 0.0, 1.0);
        D += Ls[k].w * reg.y * pow(c, reg.x);
        S += Ls[k].w * reg.z * (reg.w * pow(c, 16.0) + 1.2 * pow(c, 64.0));
    }
    return clamp(base * D + S, 0.0, 1.0);
}

void main() {
#ifdef SPRITE
    if (texelFetch(zs, ivec2(gl_FragCoord.xy), 0).r - 1000.0 > b0.z) discard;
    vec2 m = texture(atlas, P).rg;
    m.g = max(m.g, m.r);
    colour = vec4(b2.rgb * m.r + b3.rgb * (m.g - m.r), m.g);
#else
    vec3 n; float z, lift = 0.0;
    if (b3.x < 0.5) {
        vec2 d = (P - b0.xy) / b0.w;
        float d2 = 1.0 - dot(d, d);
        if (d2 < 0.0) discard;
        n = vec3(d, sqrt(d2));
        z = b0.z + b0.w * n.z;
    } else {
        vec3 D = b1.xyz - b0.xyz;
        float len = length(D);
        vec3 a = D / max(len, 1e-9);
        float dxy = length(a.xy);
        if (dxy < 1e-3) discard;
        vec2 e = a.xy / dxy;
        vec2 q = P - b0.xy;
        float along = dot(q, e), v = q.x * e.y - q.y * e.x;
        float s = along / dxy, r = b0.w, w = 0.0;
        bool flat_ = b3.x > 1.5;
        for (int i = 0; i < 5; i++) {
            r = b0.w + (b1.w - b0.w) * clamp(s / len, 0.0, 1.0);
            float u = v / r;
            w = sqrt(max(1.0 - u * u, 0.0));
            if (!flat_) s = (along + r * w * a.z) / dxy;
        }
        if (abs(v) >= r || s < 0.0 || s > len) discard;
        vec3 wp = vec3(e.y, -e.x, 0.0);
        n = flat_ ? vec3(wp.xy * (v / r), w) : wp * (v / r) + vec3(-a.z * e, dxy) * w;
        z = b0.z + s * a.z + r * n.z;
        // Parallel rods of one bond: the later one on top as in the vector image, but only outside its own atom
        if (!flat_) lift = b3.y * clamp((s - b3.w) * 10.0, 0.0, 1.0);
    }
    vec3 c = shade(b2.rgb, n);
    c += (1.0 - c) * b3.z;                     // very dark element colours lifted on the dark canvas
    c = mix(c, vec3(depth.w), b2.a);           // fog: to the paper, white or black
    colour = b3.z > 0.5 ? vec4(0.0) : vec4(c, 1.0);   // depth only: hides the orbital, shows nothing
    zout = z + 1000.0;
    float sortz = b3.x > 1.5 ? b3.y : z + lift;
    gl_FragDepth = clamp((depth.x - sortz) * depth.y, 0.0, 1.0);
#endif
}