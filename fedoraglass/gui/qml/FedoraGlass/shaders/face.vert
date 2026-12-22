#version 440
// Where a face lies, and the whole dots of the screen nearest to its four sides. Worked out here from
// the matrix, so that all its dots agree: each dot on its own, from its interpolated place, put a side
// near the middle of a dot now here and now there, and the line along it was dashed.
layout(location = 0) in vec4 qt_Vertex;
layout(location = 1) in vec2 qt_MultiTexCoord0;
layout(location = 0) out vec2 qt_TexCoord0;
layout(location = 1) out vec4 sides;    // the two sides where the dots begin to count, then the other two
out gl_PerVertex { vec4 gl_Position; };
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

void main() {
    qt_TexCoord0 = qt_MultiTexCoord0;
    gl_Position = qt_Matrix * qt_Vertex;
    vec2 target = floor(2.0 * dpr / abs(vec2(qt_Matrix[0][0], qt_Matrix[1][1])) + 0.5);     // dots
    vec2 mid = ((qt_Matrix * vec4(size * 0.5, 0.0, 1.0)).xy * 0.5 + 0.5) * target;
    vec2 half_size = size * 0.5 * dpr;
    sides = vec4(floor(mid - half_size + 0.51), ceil(mid + half_size - 0.51));
}
