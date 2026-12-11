from .i18n import tr
import bpy
import blf
import gpu
import numpy as np
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix

_SHADER = None


def shader():
    global _SHADER
    if _SHADER is None:
        interface = gpu.types.GPUStageInterfaceInfo('ss_interface')
        interface.smooth('VEC2', 'uv')
        info = gpu.types.GPUShaderCreateInfo()
        info.vertex_in(0, 'VEC2', 'pos')
        info.vertex_out(interface)
        info.fragment_out(0, 'VEC4', 'fragColor')
        for typ, name in [('VEC4','rect'), ('VEC2','viewport'), ('VEC2','aSize'),
                          ('VEC2','bSize'), ('VEC4','options'), ('INT','preview'),
                          ('VEC4','background')]:
            info.push_constant(typ, name)
        info.sampler(0, 'FLOAT_2D', 'imageA')
        info.sampler(1, 'FLOAT_2D', 'imageB')
        info.vertex_source('''
void main() {
    uv = pos;
    vec2 p = rect.xy + pos * rect.zw;
    gl_Position = vec4(p / viewport * 2.0 - 1.0, 0.0, 1.0);
}''')
        info.fragment_source('''
void main() {
    bool useA = options.y > 0.5 ? uv.y >= 1.0-options.x : uv.x < options.x;
    if (options.z > 0.5) useA = !useA;
    vec2 buv = options.w > 0.5 ? uv : uv * aSize / bSize;
    vec4 c;
    if (useA) c = texture(imageA, uv);
    else if (any(lessThan(buv,vec2(0.0))) || any(greaterThanEqual(buv,vec2(1.0)))) c=vec4(0.0);
    else c = texture(imageB, buv);
    if (preview == 1) {
        float cell = mod(floor(gl_FragCoord.x/12.0)+floor(gl_FragCoord.y/12.0),2.0);
        vec3 bg = mix(vec3(0.16),vec3(0.23),cell);
        c = vec4(mix(bg,c.rgb,clamp(c.a,0.0,1.0)),1.0);
    } else if (background.a > 0.5) {
        c = vec4(mix(background.rgb,c.rgb,clamp(c.a,0.0,1.0)),1.0);
    }
    // Image Editor POST_PIXEL is an overlay buffer. Blender's display
    // shader merges it in gamma-2.2 space and applies the inverse gamma
    // afterwards (OCIO_ProcessColor/do_overlay_merge). Supply that buffer's
    // expected representation; offscreen export already needs encoded RGB.
    if (preview == 1) c.rgb = pow(max(c.rgb, vec3(0.0)), vec3(2.2));
    fragColor = c;
}''')
        _SHADER = gpu.shader.create_from_info(info)
    return _SHADER


def solid_rect(rect, color, viewport):
    # Built-in shader uses the current pixel-coordinate orthographic matrix.
    x,y,w,h=rect
    sh=gpu.shader.from_builtin('UNIFORM_COLOR')
    batch=batch_for_shader(sh,'TRI_FAN',{'pos':[(x,y),(x+w,y),(x+w,y+h),(x,y+h)]})
    with gpu.matrix.push_pop():
        gpu.matrix.load_matrix(Matrix.Identity(4))
        vw,vh=viewport
        gpu.matrix.load_projection_matrix(Matrix(((2/vw,0,0,-1),(0,2/vh,0,-1),(0,0,-1,0),(0,0,0,1))))
        sh.bind();sh.uniform_float('color',color);batch.draw(sh)


def labels(runtime, settings):
    result=[]
    for side in 'ab':
        snap=runtime.sides[side]
        key=snap.key_for(getattr(settings,'layer_'+side),getattr(settings,'pass_'+side))
        kind=getattr(settings,'kind_'+side)
        text=f'{side.upper()} | {snap.label} | {key} | {getattr(settings,"channel_"+side)} | {snap.size[0]}x{snap.size[1]}'
        if kind=='DEPTH': text+=' | '+tr('Depth [{minimum:g}, {maximum:g}]').format(minimum=settings.depth_min,maximum=settings.depth_max)
        elif kind=='NORMAL': text+=' | '+tr('Normal [-1,1] -> [0,1]')
        text+=' | '+tr('B resized to A' if settings.alignment=='FIT' else 'pixel / lower-left')
        result.append(text)
    return result


def draw(runtime, settings, rect, viewport, preview=True, background=(0,0,0,0), label_flag=None, line_flag=None, image_flag=True):
    a,b=runtime.sides['a'],runtime.sides['b']
    if image_flag:
        sh=shader()
        batch=batch_for_shader(sh,'TRI_FAN',{'pos':[(0,0),(1,0),(1,1),(0,1)]})
        sh.bind()
        sh.uniform_float('rect',rect);sh.uniform_float('viewport',viewport)
        sh.uniform_float('aSize',a.size);sh.uniform_float('bSize',b.size)
        sh.uniform_float('options',(settings.ratio,settings.orientation=='HORIZONTAL',settings.reverse,settings.alignment=='FIT'))
        sh.uniform_int('preview',int(preview));sh.uniform_float('background',background)
        sh.uniform_sampler('imageA',a.gpu_texture());sh.uniform_sampler('imageB',b.gpu_texture())
    old_blend=gpu.state.blend_get()
    try:
        gpu.state.blend_set('NONE')
        if image_flag:batch.draw(sh)
        gpu.state.blend_set('ALPHA')
        x,y,w,h=rect
        show_line=settings.show_line if line_flag is None else line_flag
        if show_line:
            if settings.orientation=='VERTICAL':
                line=(x+w*settings.ratio-1,y,2,h)
            else: line=(x,y+h*(1-settings.ratio)-1,w,2)
            solid_rect(line,(1,.65,.12,1),viewport)
        show_labels=settings.show_labels if label_flag is None else label_flag
        if show_labels:
            texts=labels(runtime,settings)
            # Keep source identity legible at viewport scale and full export size.
            size=max(11,min(30,int(viewport[0]/65))) if not preview else 13
            pad=8
            left,right,top=x,x+w,y+h
            if preview:
                left=max(left,0);right=min(right,viewport[0]);top=min(top,viewport[1])
                # The image WINDOW includes overlapping toolbar/sidebar pixels.
                # Anchor identities in the visible canvas so A/B are not hidden.
                region=bpy.context.region
                for overlay in runtime.area.regions:
                    if overlay.type=='TOOLS' and runtime.space.show_region_toolbar and overlay.width>1:
                        left=max(left,overlay.x-region.x+overlay.width)
                    elif overlay.type=='UI' and runtime.space.show_region_ui and overlay.width>1:
                        right=min(right,overlay.x-region.x)
            for i,text in enumerate(texts):
                ty=top-pad-(i+1)*(size+10)
                if ty<max(y,0) or right-left<80: continue
                blf.size(0,size)
                tw,_=blf.dimensions(0,text)
                solid_rect((left+pad-3,ty-4,min(tw+10,max(right-left-pad*2,0)),size+8),(0.025,.025,.025,.88),viewport)
                blf.enable(0,blf.CLIPPING);blf.clipping(0,left+pad,max(y,0),right-pad,top)
                blf.position(0,left+pad,ty,0);blf.color(0,1,1,1,1);blf.draw(0,text)
                blf.disable(0,blf.CLIPPING)
    finally:
        gpu.state.blend_set(old_blend)


def export_pixels(runtime, settings, background, label_flag, line_flag):
    w,h=runtime.sides['a'].size
    offscreen=gpu.types.GPUOffScreen(w,h,format='RGBA32F')
    try:
        with offscreen.bind():
            fb=gpu.state.active_framebuffer_get()
            fb.clear(color=(0,0,0,0))
            draw(runtime,settings,(0,0,w,h),(w,h),False,background,label_flag,line_flag)
            buf=fb.read_color(0,0,w,h,4,0,'FLOAT')
            buf.dimensions=w*h*4
            return np.array(buf,dtype=np.float32).reshape(h,w,4)
    finally:
        offscreen.free()
