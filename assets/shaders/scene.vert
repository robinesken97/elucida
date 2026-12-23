#version 440
// Molecule scene while dragging (elucida/core/gpuscene.py): one quad per sphere/rod (PRIM) or element symbol (SPRITE).
layout(location = 0) in vec2 corner;           // -1..1
layout(location = 1) in vec4 a0;               // PRIM: start x, y, z, radius       SPRITE: x, y, depth limit, half size
layout(location = 2) in vec4 a1;               // PRIM: end x, y, z, radius         SPRITE: atlas u0, v0, u1, v1
layout(location = 3) in vec4 a2;               // PRIM: colour, fog                 SPRITE: fill colour
layout(location = 4) in vec4 a3;               // PRIM: kind (0 sphere, 1 rod, 2 flat rod), sort depth (1: lift in A from length .w on), 1 = depth only, below: share of white   SPRITE: edge colour
layout(location = 0) out vec2 P;
layout(location = 1) flat out vec4 b0;
layout(location = 2) flat out vec4 b1;
layout(location = 3) flat out vec4 b2;
layout(location = 4) flat out vec4 b3;
layout(std140, binding = 0) uniform buf {
    mat4 corr;                 // clip space of the backend
    vec4 view;                 // xlim0, ylim0, 2/width, 2/height (A)
    vec4 depth;                // nearest z, 1/range, yup, fog colour (1 white, 0 black)
    vec4 L0, L1, L2;           // IboView lights: direction, weight
    vec4 reg;                  // exponent, diffuse, gloss, gloss factor (atoms)
    vec4 phL, phH, phK;        // Phong: light + model flag, highlight + exponent, ka kd ks L.H
};
void main() {
    vec2 q;
#ifdef SPRITE
    q = a0.xy + corner * a0.w;
    P = mix(a1.xy, a1.zw, corner * 0.5 + 0.5);
#else
    if (a3.x < 0.5) q = a0.xy + corner * a0.w;
    else {
        vec2 d = a1.xy - a0.xy;
        float l = length(d);
        vec2 e = l > 1e-6 ? d / l : vec2(1.0, 0.0);
        float r = max(a0.w, a1.w);
        q = mix(a0.xy, a1.xy, corner.x * 0.5 + 0.5) + e * corner.x * r + vec2(-e.y, e.x) * corner.y * r;
    }
    P = q;
#endif
    b0 = a0; b1 = a1; b2 = a2; b3 = a3;
    gl_Position = corr * vec4((q - view.xy) * view.zw - 1.0, 0.0, 1.0);
}