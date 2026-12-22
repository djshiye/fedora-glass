#version 440
// One face of a button or a card, drawn the way GTK and GNOME Shell draw theirs, so the app's
// buttons are the desktop's: a shade from top to bottom, the light on the edges that face it
// (CSS: an inset shadow) and a hairline round it. The numbers come from render/buttons.py.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 size;         // px
    vec2 reach;        // px the light reaches in from the left and from the top
    float soft;        // px it takes to end
    float radius;
    float hair;        // px, the width of the hairline
    vec4 high;         // the fill at the top and at the bottom (colours arrive premultiplied)
    vec4 low;
    vec4 light;
    vec4 edge;
};

float box(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + vec2(r);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

void main() {
    vec2 h = size * 0.5;
    vec2 p = qt_TexCoord0 * size - h;
    float r = min(radius, min(h.x, h.y));
    float px = max(fwidth(p.y), 0.001);      // one dot of the screen: the edges are smooth at every scale
    vec2 hi = h - vec2(hair);
    float ri = max(r - hair, 0.0);
    float inside = clamp(0.5 - box(p, hi, ri) / px, 0.0, 1.0);      // within the hairline
    vec4 c = mix(high, low, qt_TexCoord0.y);
    vec4 l = light * inside * clamp(0.5 + box(p - reach, hi, ri) / (px + soft), 0.0, 1.0);
    c = l + c * (1.0 - l.a);
    vec4 e = edge * (1.0 - inside);
    c = e + c * (1.0 - e.a);
    fragColor = c * clamp(0.5 - box(p, h, r) / px, 0.0, 1.0) * qt_Opacity;
}
