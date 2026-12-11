bl_info = {
    'name': 'Slot Slider · Image Compare', 'author': 'BlenderAI',
    'version': (0, 1, 2), 'blender': (5, 2, 0),
    'location': 'Image Editor > Sidebar > Compare',
    'description': 'Frozen image/render-slot A/B comparison and PNG/JPEG export',
    'category': 'Render',
}

import json
import math
from pathlib import Path
import traceback
import tempfile
import bpy
import numpy as np
from bpy.app.handlers import persistent
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       FloatVectorProperty, IntProperty, PointerProperty, StringProperty)
from bpy_extras.io_utils import ExportHelper
from .backend import Snapshot, native_canvas
from .core import compose
from . import drawing, i18n
from .i18n import tr

_RUNTIMES = {}
_HANDLE = None
_ENUM_CACHE = {}
_ENUM_IDS = {'NONE': 0}


def _key(context):
    return f'{context.window.as_pointer()}:{context.area.as_pointer()}'


class Runtime:
    def __init__(self, context):
        self.key = _key(context)
        self.window = context.window
        self.area = context.area
        self.space = context.space_data
        self.sides = {}
        self.active = False
        self.canvas = None
        self.canvas_key = None
        self.canvas_directory = None
        self.native = False
        self.previous = None
        self.error = ''
        self.notice = ''
        self.drag_origin = None
        self.profile = None
        self.generation = 0

    def stop(self):
        self.generation += 1
        self.active = False
        self.drag_origin = None
        for snapshot in self.sides.values():snapshot.texture=None
        try:
            if self.space.image == self.canvas:
                self.space.image = self.previous
            self.window.cursor_modal_restore()
            self.area.tag_redraw()
        except (ReferenceError, RuntimeError):
            pass
        if self.canvas is not None:
            try: bpy.data.images.remove(self.canvas)
            except (ReferenceError, RuntimeError): pass
            self.canvas = None
        self.canvas_key=None
        self.native=False
        if self.canvas_directory is not None:
            self.canvas_directory.cleanup();self.canvas_directory=None
        _sync_handler()

    def close(self):
        self.stop()
        for snap in self.sides.values(): snap.close()
        self.sides.clear()


def session(context, create=True):
    if not context.area or context.area.type != 'IMAGE_EDITOR': return None, None
    key = _key(context)
    runtime = _RUNTIMES.get(key)
    states = context.window_manager.slot_slider_states
    props = states.get(key)
    if create and runtime is None:
        runtime = Runtime(context); _RUNTIMES[key] = runtime
    if create and props is None:
        props = states.add(); props.name = key
    return runtime, props


def _items_cached(items):
    key = tuple(items)
    if key not in _ENUM_CACHE:
        for value,_,_ in items:
            if value not in _ENUM_IDS: _ENUM_IDS[value] = len(_ENUM_IDS)
        _ENUM_CACHE[key] = [(v,label,desc,_ENUM_IDS[v]) for v,label,desc in items]
    return _ENUM_CACHE[key]


def _groups(props, side):
    r = _RUNTIMES.get(props.name)
    snap = r.sides.get(side) if r else None
    return {selection:snap.archive.groups[key] for selection,key in snap.selections.items()} if snap else {}


def _layer_items(side):
    def items(self, context):
        layers=sorted({k[0] for k in _groups(self,side)})
        return _items_cached([(v,v,tr('Frozen source layer')) for v in layers] or [('NONE',tr('Not captured'),'')])
    return items


def _pass_items(side):
    def items(self, context):
        layer=getattr(self,'layer_'+side)
        passes=sorted(k[1] for k in _groups(self,side) if k[0]==layer)
        return _items_cached([(v,v,tr('Frozen source pass')) for v in passes] or [('NONE',tr('Not captured'),'')])
    return items


def _channel_items(side):
    def items(self, context):
        group=_groups(self,side).get((getattr(self,'layer_'+side),getattr(self,'pass_'+side)),{})
        result=[('RGB',tr('RGB / Data Mapping'),'')]
        result += [(v,v,tr('Single-channel grayscale')) for v in 'RGB' if v in group]
        if 'A' in group: result.append(('ALPHA','Alpha',tr('Alpha grayscale, without view transform')))
        return _items_cached(result)
    return items


def _redraw(self, context):
    r=_RUNTIMES.get(self.name)
    if r:
        try:
            if r.active:_update_canvas(r,self,r.window.scene)
            r.area.tag_redraw()
        except (ReferenceError,RuntimeError):pass


def _source_changed(side):
    def update(self, context):
        r=_RUNTIMES.get(self.name)
        if r:
            r.stop()
            old=r.sides.pop(side,None)
            if old: old.close()
            r.error='Source changed; capture again'
    return update


class SS_Settings(bpy.types.PropertyGroup):
    bl_translation_context='SlotSlider'
    ratio: FloatProperty(translation_context='SlotSlider',name='Split Position',default=.5,min=0,max=1,subtype='FACTOR',update=_redraw)
    orientation: EnumProperty(translation_context='SlotSlider',name='Divider',items=[('VERTICAL','Vertical · Left / Right','A on the left / B on the right'),('HORIZONTAL','Horizontal · Top / Bottom','A on top / B on the bottom')],update=_redraw)
    reverse: BoolProperty(translation_context='SlotSlider',name='Reverse Regions',update=_redraw)
    alignment: EnumProperty(translation_context='SlotSlider',name='Size Alignment',items=[('PIXEL','Original Pixels · Lower Left','Use A as canvas; crop excess B pixels and leave missing pixels transparent'),('FIT','Resize B to A','Resample B with nearest neighbor; aspect ratio may change')],update=_redraw)
    show_labels: BoolProperty(translation_context='SlotSlider',name='Source Labels',default=True,update=_redraw)
    show_line: BoolProperty(translation_context='SlotSlider',name='Divider',default=True,update=_redraw)
    depth_min: FloatProperty(translation_context='SlotSlider',name='Depth Minimum',default=0)
    depth_max: FloatProperty(translation_context='SlotSlider',name='Depth Maximum',default=10)
    for _side in 'ab':
        __annotations__['image_'+_side]=PointerProperty(translation_context='SlotSlider',name='Source Image',type=bpy.types.Image,update=_source_changed(_side))
        __annotations__['slot_'+_side]=IntProperty(translation_context='SlotSlider',name='Slot',default=1,min=1,max=256,update=_source_changed(_side))
        __annotations__['layer_'+_side]=EnumProperty(translation_context='SlotSliderSource',name='View Layer',items=_layer_items(_side))
        __annotations__['pass_'+_side]=EnumProperty(translation_context='SlotSliderSource',name='Pass',items=_pass_items(_side))
        __annotations__['channel_'+_side]=EnumProperty(translation_context='SlotSlider',name='Display Channel',items=_channel_items(_side))
        __annotations__['kind_'+_side]=EnumProperty(translation_context='SlotSlider',name='Mapping',items=[('COLOR','Color · Current Display Settings','Apply the current scene color management to RGB'),('DEPTH','Depth · Shared Manual Range','Requires a scalar pass'),('NORMAL','Normal · [-1,1] → [0,1]','Use this mapping only for known normal data')])
    del _side


def _profile(scene):
    def values(rna):
        result=[]
        for prop in rna.bl_rna.properties:
            if prop.type not in {'ENUM','BOOLEAN','FLOAT','INT'}:
                continue
            value=getattr(rna,prop.identifier)
            if getattr(prop,'is_array',False):value=tuple(value)
            result.append((prop.identifier,value))
        return tuple(result)
    v=scene.view_settings
    curves=()
    if v.use_curve_mapping:
        mapping=v.curve_mapping
        curves=(values(mapping),tuple((values(curve),tuple(
            (tuple(pt.location),pt.handle_type) for pt in curve.points))
            for curve in mapping.curves))
    return (scene.display_settings.display_device,values(v),curves)


def _prepare(r,p,scene):
    profile=_profile(scene)
    changed=False
    for side,snap in r.sides.items():
        try:
            key=snap.key_for(getattr(p,'layer_'+side),getattr(p,'pass_'+side))
        except ValueError:
            snap.rgba=None;snap.linear=None;snap.texture=None;snap.signature=None
            _invalidate_canvas(r)
            raise
        sig=(key,getattr(p,'kind_'+side),getattr(p,'channel_'+side),(p.depth_min,p.depth_max))
        if snap.signature!=sig or snap.profile!=profile:
            attempt=(sig,profile)
            if snap.failed and snap.failed[0]==attempt:
                raise ValueError(snap.failed[1])
            try:snap.prepare(*sig,scene)
            except Exception as exc:
                snap.failed=(attempt,str(exc))
                _invalidate_canvas(r)
                raise
            snap.failed=None
            snap.profile=profile
            changed=True
    r.profile=profile
    if changed:r.error=''
    if r.active and _ready(r):_update_canvas(r,p,scene)


def _ready(r):
    return all(side in r.sides and r.sides[side].rgba is not None for side in 'ab')


def _invalidate_canvas(r):
    # A native image remains visible without a draw callback. Clear its pixels
    # on a failed pass selection so it cannot masquerade as the new selection.
    if r.active and r.canvas is not None and r.canvas_key is not None:
        r.canvas.pixels.foreach_set(np.zeros(r.canvas.size[0]*r.canvas.size[1]*4,np.float32))
        r.canvas.update()
        r.canvas_key=None
        r.area.tag_redraw()


def _update_canvas(r,p,scene):
    if not _ready(r):return
    native=all(s.linear is not None for s in r.sides.values())
    key=(native,tuple((id(r.sides[k]),r.sides[k].revision) for k in 'ab'),p.ratio,
         p.orientation,p.reverse,p.alignment)
    if r.canvas_key==key:return
    if native:
        pixels=compose(r.sides['a'].linear,r.sides['b'].linear,p.ratio,
                       p.orientation=='HORIZONTAL',p.reverse,p.alignment=='FIT')
        if r.canvas is None or not r.native:
            if r.canvas_directory is None:
                r.canvas_directory=tempfile.TemporaryDirectory(prefix='slot_slider_canvas_')
            old=r.canvas
            r.canvas=native_canvas(pixels,scene,r.canvas_directory.name)
            r.space.image=r.canvas
            if old is not None:bpy.data.images.remove(old)
        else:
            h,w=pixels.shape[:2]
            if tuple(r.canvas.size)!=(w,h):r.canvas.scale(w,h)
            r.canvas.pixels.foreach_set(pixels.ravel())
            r.canvas.update()
    elif r.canvas is None or r.native:
        old=r.canvas
        r.canvas=bpy.data.images.new('.SlotSlider.Canvas',*r.sides['a'].size,alpha=True)
        r.space.image=r.canvas
        if old is not None:bpy.data.images.remove(old)
    r.native=native
    r.canvas_key=key
    r.area.tag_redraw()


def _rect(context,r):
    region=context.region
    x,y=region.view2d.view_to_region(0,0,clip=False)
    x1,y1=region.view2d.view_to_region(1,1,clip=False)
    return (x,y,x1-x,y1-y)


def _draw():
    c=bpy.context
    if not c.area or c.area.type!='IMAGE_EDITOR' or c.region.type!='WINDOW': return
    r,p=session(c,False)
    if not r or not r.active or c.space_data!=r.space or c.space_data.image!=r.canvas: return
    if not _ready(r): return
    try:
        drawing.draw(r,p,_rect(c,r),(c.region.width,c.region.height),image_flag=not r.native)
    except Exception as exc:
        r.error='GPU: '+str(exc);r.stop()
        print('Slot Slider draw error:',traceback.format_exc())


def _sync_handler():
    global _HANDLE
    running=any(r.active for r in _RUNTIMES.values())
    if running and _HANDLE is None:
        _HANDLE=bpy.types.SpaceImageEditor.draw_handler_add(_draw,(),'WINDOW','POST_PIXEL')
    elif not running and _HANDLE is not None:
        bpy.types.SpaceImageEditor.draw_handler_remove(_HANDLE,'WINDOW');_HANDLE=None


class SS_OT_capture(bpy.types.Operator):
    bl_translation_context='SlotSlider'
    bl_idname='slot_slider.capture';bl_label='Capture Snapshot';bl_description='Freeze source pixels; capture all accessible passes of the selected render slot'
    side: EnumProperty(translation_context='SlotSlider',items=[('a','A',''),('b','B','')])
    @classmethod
    def poll(cls,context): return context.area and context.area.type=='IMAGE_EDITOR'
    def execute(self,context):
        r,p=session(context);side=self.side
        r.stop()
        image=getattr(p,'image_'+side) or context.space_data.image
        if image is None or image.name.startswith('.SlotSlider.'):
            self.report({'ERROR'},tr('Select a source image first'));return {'CANCELLED'}
        snap=None
        old=r.sides.pop(side,None)
        if old: old.close()
        try:
            snap=Snapshot(image,getattr(p,'slot_'+side)-1,context.scene)
            groups=snap.selections
            layer=getattr(p,'layer_'+side)
            old_pass=getattr(p,'pass_'+side)
            r.sides[side]=snap
            layers=sorted({k[0] for k in groups})
            if layer not in layers: setattr(p,'layer_'+side,layers[0])
            passes=[k[1] for k in groups if k[0]==getattr(p,'layer_'+side)]
            if old_pass not in passes:
                setattr(p,'pass_'+side,'Combined' if 'Combined' in passes else passes[0])
            else:
                setattr(p,'pass_'+side,old_pass)
            setattr(p,'channel_'+side,'RGB')
            _prepare(r,p,context.scene)
            r.notice=''
            self.report({'INFO'},tr('{side} frozen: {source}').format(side=side.upper(),source=snap.label))
            return {'FINISHED'}
        except Exception as exc:
            # An invalid replacement never leaves a previous ready texture on screen.
            if r.sides.get(side) is snap:
                r.sides.pop(side,None)
            if snap: snap.close()
            r.error=str(exc);self.report({'ERROR'},tr(r.error))
            return {'CANCELLED'}


class SS_OT_compare(bpy.types.Operator):
    bl_translation_context='SlotSlider'
    bl_idname='slot_slider.compare';bl_label='Start Comparison';bl_description='Drag the divider; Esc cancels dragging; pan and zoom elsewhere as usual'
    @classmethod
    def poll(cls,context):
        return context.area is not None and context.area.type=='IMAGE_EDITOR'
    def execute(self,context):
        return self.invoke(context,None)
    def invoke(self,context,event):
        r,p=session(context)
        if r.active:
            r.stop();return {'FINISHED'}
        try:
            _prepare(r,p,context.scene)
            if not _ready(r): raise ValueError('Capture snapshots A and B first')
            if r.sides['a'].origin!=(0,0) or r.sides['b'].origin!=(0,0):
                raise ValueError('UNSUPPORTED: Nonzero EXR data window; cropped pixel alignment is not supported')
            w,h=r.sides['a'].size
            r.previous=r.space.image
            r.active=True;r.error=''
            _update_canvas(r,p,context.scene)
            _sync_handler()
            self.runtime_key=r.key
            self.generation=r.generation
            context.window_manager.modal_handler_add(self)
            r.area.tag_redraw()
            return {'RUNNING_MODAL'}
        except Exception as exc:
            r.stop();r.error=str(exc);self.report({'ERROR'},tr(r.error));return {'CANCELLED'}

    def modal(self,context,event):
        r=_RUNTIMES.get(self.runtime_key)
        if not r or not r.active or self.generation!=r.generation: return {'FINISHED'}
        p=context.window_manager.slot_slider_states.get(self.runtime_key)
        if r.area.type!='IMAGE_EDITOR' or r.area.spaces.active!=r.space:
            r.stop();return {'FINISHED'}
        if context.window!=r.window or context.area!=r.area:
            if r.drag_origin is None or context.window!=r.window:
                r.window.cursor_modal_restore()
                return {'PASS_THROUGH'}
        # Events can reach a modal handler in another region/window. Only WINDOW
        # coordinates from the bound editor are allowed to move its divider.
        region=next((x for x in r.area.regions if x.type=='WINDOW'),None)
        if region is None: r.stop();return {'FINISHED'}
        mx,my=event.mouse_x-region.x,event.mouse_y-region.y
        inside=0<=mx<region.width and 0<=my<region.height
        for overlay in r.area.regions:
            shown = ((overlay.type=='UI' and r.space.show_region_ui) or
                     (overlay.type=='TOOLS' and r.space.show_region_toolbar))
            if shown and overlay.width>1 and overlay.height>1:
                if (overlay.x<=event.mouse_x<overlay.x+overlay.width and
                        overlay.y<=event.mouse_y<overlay.y+overlay.height):
                    inside=False
        with context.temp_override(window=r.window,area=r.area,region=region):
            x,y,w,h=_rect(bpy.context,r)
        if w<=0 or h<=0: return {'PASS_THROUGH'}
        horizontal=p.orientation=='HORIZONTAL'
        line=y+h*(1-p.ratio) if horizontal else x+w*p.ratio
        hit=inside and abs((my if horizontal else mx)-line)<=8*context.preferences.system.ui_scale
        if r.drag_origin is not None:
            if event.type in {'ESC','RIGHTMOUSE'} and event.value=='PRESS':
                p.ratio=r.drag_origin;r.drag_origin=None;return {'RUNNING_MODAL'}
            if event.type=='MOUSEMOVE':
                p.ratio=max(0,min(1,1-(my-y)/h if horizontal else (mx-x)/w))
                return {'RUNNING_MODAL'}
            if event.type=='LEFTMOUSE' and event.value=='RELEASE':
                r.drag_origin=None;return {'RUNNING_MODAL'}
        elif hit and event.type=='LEFTMOUSE' and event.value=='PRESS':
            r.drag_origin=p.ratio;return {'RUNNING_MODAL'}
        if event.type=='MOUSEMOVE':
            if hit: r.window.cursor_modal_set('SCROLL_Y' if horizontal else 'SCROLL_X')
            else: r.window.cursor_modal_restore()
        return {'PASS_THROUGH'}


class SS_OT_action(bpy.types.Operator):
    bl_translation_context='SlotSlider'
    bl_idname='slot_slider.action';bl_label='Comparison Actions'
    action: EnumProperty(translation_context='SlotSlider',items=[('SWAP','Swap A/B',''),('CENTER','Center Divider',''),('FIT','Fit Canvas',''),('ONE','100%',''),('CLEAR','Release Snapshots',''),('DIAGNOSTIC','Copy Diagnostics','')])
    @classmethod
    def poll(cls,context):return context.area and context.area.type=='IMAGE_EDITOR'
    def execute(self,context):
        r,p=session(context)
        if self.action=='CENTER':p.ratio=.5
        elif self.action=='SWAP':
            if not _ready(r):
                self.report({'ERROR'},tr('Capture two valid snapshots before swapping'))
                return {'CANCELLED'}
            fields=['image','slot','layer','pass','channel','kind']
            values={s:{f:getattr(p,f+'_'+s) for f in fields} for s in 'ab'}
            # Temporarily detach runtime to avoid treating an atomic swap as
            # source invalidation. Keep the canvas and native view unchanged.
            _RUNTIMES.pop(r.key)
            sa,sb=r.sides.pop('a',None),r.sides.pop('b',None)
            for s in 'ab':
                for f in ('image','slot'):setattr(p,f+'_'+s,values['b' if s=='a' else 'a'][f])
            if sb:r.sides['a']=sb
            if sa:r.sides['b']=sa
            _RUNTIMES[r.key]=r
            for s in 'ab':
                for f in ('layer','pass','channel','kind'):setattr(p,f+'_'+s,values['b' if s=='a' else 'a'][f])
            r.profile=None
            try:
                _prepare(r,p,context.scene)
                if r.active and _ready(r):_update_canvas(r,p,context.scene)
            except Exception as exc:r.error=str(exc)
        elif self.action=='CLEAR':r.close();r.error='Snapshots released'
        elif self.action=='DIAGNOSTIC':
            code=r.error.split(':',1)[0]
            code=code if code in {'EMPTY','MISSING','BUSY','STALE','UNSUPPORTED','GPU'} else ('ERROR' if r.error else 'READY')
            context.window_manager.clipboard=json.dumps({'addon':'0.1.2','blender':bpy.app.version_string,'active':r.active,'status':code,'snapshots':len(r.sides)},ensure_ascii=False)
        else:
            region=next(x for x in context.area.regions if x.type=='WINDOW')
            with context.temp_override(region=region):
                if self.action=='FIT':bpy.ops.image.view_all(fit_view=True)
                else:bpy.ops.image.view_zoom_ratio(ratio=1.0)
        context.area.tag_redraw();return {'FINISHED'}


class SS_OT_export(bpy.types.Operator,ExportHelper):
    bl_translation_context='SlotSlider'
    bl_idname='slot_slider.export';bl_label='Export Comparison';bl_description='Export the full A canvas, independent of viewport pan and zoom, using the same GPU pixel rules'
    filename_ext='.png'
    filter_glob:StringProperty(translation_context='SlotSlider',default='*.png;*.jpg;*.jpeg',options={'HIDDEN'})
    format:EnumProperty(translation_context='SlotSlider',name='Format',items=[('PNG','PNG',''),('JPEG','JPEG','')])
    labels:BoolProperty(translation_context='SlotSlider',name='Include Source Labels',default=True)
    divider:BoolProperty(translation_context='SlotSlider',name='Include Divider',default=True)
    transparent:BoolProperty(translation_context='SlotSlider',name='Keep PNG Transparency',default=True)
    background:FloatVectorProperty(translation_context='SlotSlider',name='Solid Background (Display RGB)',subtype='COLOR',size=3,min=0,max=1,default=(1,1,1))
    quality:IntProperty(translation_context='SlotSlider',name='JPEG Quality',min=1,max=100,default=95)
    compression:IntProperty(translation_context='SlotSlider',name='PNG Compression',min=0,max=100,default=15)
    @classmethod
    def poll(cls,context):return context.area and context.area.type=='IMAGE_EDITOR'
    def invoke(self,context,event):
        self.runtime_key=_key(context)
        return ExportHelper.invoke(self,context,event)
    def check(self,context):
        path=str(Path(self.filepath).with_suffix('.png' if self.format=='PNG' else '.jpg'))
        changed=path!=self.filepath;self.filepath=path;return changed
    def draw(self,context):
        l=self.layout
        for prop in ('format','labels','divider'):l.prop(self,prop)
        if self.format=='PNG':l.prop(self,'transparent');l.prop(self,'compression')
        else:l.prop(self,'quality')
        if self.format=='JPEG' or not self.transparent:l.prop(self,'background')
        if hasattr(self,'runtime_key'):
            r=_RUNTIMES.get(self.runtime_key)
            p=context.window_manager.slot_slider_states.get(self.runtime_key)
        else:r,p=session(context,False)
        if r and _ready(r) and r.sides['a'].size!=r.sides['b'].size:
            l.label(text=tr('Different sizes: use A as canvas and align B with the selected method'),icon='ERROR')
    def execute(self,context):
        r,p=session(context,False);image=None
        try:
            if not r or not _ready(r):raise ValueError('Capture two valid snapshots first')
            _prepare(r,p,context.scene)
            suffix='.png' if self.format=='PNG' else '.jpg'
            if Path(self.filepath).suffix.lower() not in ({'.png'} if self.format=='PNG' else {'.jpg','.jpeg'}):
                raise ValueError('File extension does not match the format; choose another export path')
            bg=(*self.background,float(self.format=='JPEG' or not self.transparent))
            pixels=drawing.export_pixels(r,p,bg,self.labels,self.divider)
            h,w=pixels.shape[:2]
            image=bpy.data.images.new('.SlotSlider.Export',w,h,alpha=True,float_buffer=True)
            image.colorspace_settings.name='Non-Color';image.alpha_mode='PREMUL'
            # Blender float ImBuf expects associated RGB for save_render;
            # the comparison shader works with straight display RGBA.
            associated=pixels.copy()
            associated[...,:3]*=np.where(pixels[...,3:4]>0,pixels[...,3:4],1)
            image.pixels.foreach_set(associated.ravel())
            # Save encoded pixels without a second view transform. A temporary
            # scene selects encoding/quality, never changes user render settings.
            scratch=bpy.data.scenes.new('.SlotSlider.ExportSettings')
            try:
                scratch.view_settings.view_transform='Raw'
                fmt=scratch.render.image_settings
                fmt.file_format=self.format;fmt.color_mode='RGBA' if self.format=='PNG' else 'RGB'
                fmt.color_depth='8';fmt.quality=self.quality;fmt.compression=self.compression
                image.save_render(self.filepath,scene=scratch)
            finally:bpy.data.scenes.remove(scratch)
            self.report({'INFO'},tr('Exported: ')+self.filepath);return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'},tr('Export failed: ')+tr(str(exc)));return {'CANCELLED'}
        finally:
            if image is not None:bpy.data.images.remove(image)


class SS_PT_compare(bpy.types.Panel):
    bl_translation_context='SlotSlider'
    bl_label='Slot Slider · Image Compare';bl_space_type='IMAGE_EDITOR';bl_region_type='UI';bl_category='Compare'
    def draw(self,context):
        r,p=session(context);l=self.layout
        row=l.row();row.enabled=r.active or _ready(r)
        row.operator('slot_slider.compare',text=tr('Stop Comparison' if r.active else 'Start Comparison'),icon='PAUSE' if r.active else 'PLAY')
        sub=row.row();sub.enabled=_ready(r);sub.operator('slot_slider.export',text=tr(''),icon='EXPORT')
        if r.error:
            box=l.box();box.alert=True
            message=tr(r.error)
            for start in range(0,len(message),38):box.label(text=message[start:start+38],translate=False)
        if r.notice:
            l.label(text=tr(r.notice),icon='INFO')
        for side in 'ab':
            box=l.box();row=box.row(align=True);row.label(text=tr('{side} · Frozen Source').format(side=side.upper()))
            op=row.operator('slot_slider.capture',text=tr('Capture / Update'),icon='RENDER_STILL');op.side=side
            box.prop(p,'image_'+side,text=tr('Image'))
            im=getattr(p,'image_'+side)
            if (im or context.space_data.image) and (im or context.space_data.image).type=='RENDER_RESULT':
                box.prop(p,'slot_'+side)
            snap=r.sides.get(side)
            if snap:
                box.label(text=snap.label,translate=False,icon='IMAGE_DATA')
                row=box.row(align=True);row.prop(p,'layer_'+side,text=tr('Layer'),translate=False);row.prop(p,'pass_'+side,text=tr('Pass'),translate=False)
                box.prop(p,'kind_'+side);box.prop(p,'channel_'+side)
                if snap.rgba is not None:box.label(text=tr('{width} × {height} · Snapshot frozen').format(width=snap.size[0],height=snap.size[1]))
        if p.kind_a=='DEPTH' or p.kind_b=='DEPTH':
            row=l.row(align=True);row.prop(p,'depth_min');row.prop(p,'depth_max')
        l.prop(p,'orientation');l.prop(p,'ratio');l.prop(p,'alignment')
        row=l.row(align=True);row.operator('slot_slider.action',text=tr('Swap A/B')).action='SWAP';row.prop(p,'reverse',toggle=True)
        row=l.row(align=True)
        for action,text in [('FIT','Fit'),('ONE','100%'),('CENTER','Center')]:row.operator('slot_slider.action',text=tr(text)).action=action
        row=l.row(align=True);row.prop(p,'show_labels');row.prop(p,'show_line')
        l.label(text=tr('Display: ')+context.scene.display_settings.display_device,icon='COLOR')
        l.label(text=tr('View: ')+context.scene.view_settings.view_transform+' / '+context.scene.view_settings.look)
        if _ready(r):
            a,b=r.sides['a'],r.sides['b']
            if a.source_name==b.source_name and a.slot==b.slot:l.label(text=tr('Two frozen snapshots from the same image / slot'),icon='INFO')
            if a.size!=b.size:l.label(text=tr('Different sizes: crop B / leave gaps transparent, or resize B'),icon='ERROR')
        row=l.row();row.enabled=_ready(r);row.operator('slot_slider.export',icon='EXPORT')
        row=l.row(align=True);row.operator('slot_slider.action',text=tr('Release Snapshots')).action='CLEAR';row.operator('slot_slider.action',text=tr('Copy Diagnostics')).action='DIAGNOSTIC'


def _tick():
    for key,r in list(_RUNTIMES.items()):
        try:
            valid=(any(w==r.window for w in bpy.context.window_manager.windows) and
                   any(a==r.area for a in r.window.screen.areas) and
                   r.area.type=='IMAGE_EDITOR' and r.area.spaces.active==r.space)
            if not valid:
                r.close();del _RUNTIMES[key]
                states=bpy.context.window_manager.slot_slider_states
                index=states.find(key)
                if index>=0:states.remove(index)
                continue
            p=bpy.context.window_manager.slot_slider_states.get(key)
            if p and r.sides:
                try:
                    _prepare(r,p,r.window.scene)
                    if r.active and _ready(r) and tuple(r.canvas.size)!=r.sides['a'].size:
                        r.canvas.scale(*r.sides['a'].size)
                except Exception as exc:r.error=str(exc)
            if r.active and r.space.image!=r.canvas:r.stop()
            if r.active:r.area.tag_redraw()
        except (ReferenceError,RuntimeError):
            r.close();_RUNTIMES.pop(key,None)
    return .25


@persistent
def _load_pre(_):
    for r in list(_RUNTIMES.values()):r.close()
    _RUNTIMES.clear()
    if hasattr(bpy.context.window_manager,'slot_slider_states'):
        bpy.context.window_manager.slot_slider_states.clear()


@persistent
def _render_complete(_):
    for r in _RUNTIMES.values():
        if any(snap.slot is not None for snap in r.sides.values()):
            r.notice='Render complete; snapshots remain frozen. Update when needed'
            try:r.area.tag_redraw()
            except ReferenceError:pass


_CLASSES=(SS_Settings,SS_OT_capture,SS_OT_compare,SS_OT_action,SS_OT_export,SS_PT_compare)


def register():
    i18n.register()
    for cls in _CLASSES:bpy.utils.register_class(cls)
    bpy.types.WindowManager.slot_slider_states=CollectionProperty(type=SS_Settings)
    bpy.app.handlers.load_pre.append(_load_pre)
    bpy.app.handlers.render_complete.append(_render_complete)
    bpy.app.timers.register(_tick,persistent=True)


def unregister():
    _load_pre(None)
    if bpy.app.timers.is_registered(_tick):bpy.app.timers.unregister(_tick)
    if _load_pre in bpy.app.handlers.load_pre:bpy.app.handlers.load_pre.remove(_load_pre)
    if _render_complete in bpy.app.handlers.render_complete:bpy.app.handlers.render_complete.remove(_render_complete)
    if hasattr(bpy.types.WindowManager,'slot_slider_states'):del bpy.types.WindowManager.slot_slider_states
    for cls in reversed(_CLASSES):bpy.utils.unregister_class(cls)
    i18n.unregister()
    drawing._SHADER=None;_ENUM_CACHE.clear();_ENUM_IDS.clear();_ENUM_IDS['NONE']=0
