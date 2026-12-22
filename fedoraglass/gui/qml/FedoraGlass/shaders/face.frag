#version 440
// One face of a button or a card, drawn the way GTK and GNOME Shell draw theirs, so the app's
// buttons are the desktop's: a shade from top to bottom, the light on the edges that face it
// (CSS: an inset shadow) and a hairline round it. The numbers come from render/buttons.py.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 1) in vec4 sides;     // on the screen, in whole dots (face.vert)
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 size;         // px
    vec2 reach;        // px the light reaches in from the left and from the top
    float soft;        // px it takes to end
    float radius;
    float hair;        // px, the width of the hairline
    float dpr;         // dots of the screen per px
    vec4 highInk;      // the fill at the top and at the bottom (all four colours are premultiplied)
    vec4 lowInk;
    vec4 lightInk;
    vec4 edgeInk;
};

float box(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + vec2(r);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

void main() {
    vec2 h = size * 0.5;
    vec2 p = qt_TexCoord0 * size - h;
    vec2 way = vec2(dFdx(p.x), dFdy(p.y));       // px per dot of the screen (OpenGL counts y upwards)
    float px = max(abs(way.y), 0.001);           // the edges are smooth at every scale
    float line = hair;
    if (all(lessThan(abs(abs(way) * dpr - 1.0), vec2(0.01)))) {
        // Drawn 1:1. At 125 % a side lies between two dots, and its line came out sharp on one card
        // and as two pale ones on the next: every side goes to the nearest whole dot, and the line is
        // whole dots. (Not while it grows or shrinks, which would make it jump.)
        px = 1.0 / dpr;
        vec2 a = floor(sides.xy + 0.5), b = floor(sides.zw + 0.5);
        p = (gl_FragCoord.xy - (a + b) * 0.5) * sign(way) * px;
        h = (b - a) * 0.5 * px;
        if (hair > 0.75 * px)
            line = max(floor(hair * dpr + 0.5), 1.0) * px;
    }
    float r = min(radius, min(h.x, h.y));
    vec2 hi = h - vec2(line);
    float ri = max(r - line, 0.0);
    float inside = clamp(0.5 - box(p, hi, ri) / px, 0.0, 1.0);      // within the hairline
    vec4 c = mix(highInk, lowInk, qt_TexCoord0.y);
    vec4 l = lightInk * inside * clamp(0.5 + box(p - reach, hi, ri) / (px + soft), 0.0, 1.0);
    c = l + c * (1.0 - l.a);
    vec4 e = edgeInk * (1.0 - inside);
    c = e + c * (1.0 - e.a);
    fragColor = c * clamp(0.5 - box(p, h, r) / px, 0.0, 1.0) * qt_Opacity;
}
