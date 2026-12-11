"""Blender buffer adapter; all bpy access stays on the main thread."""
from pathlib import Path
from datetime import datetime
import tempfile
import bpy
import numpy as np
from .exr import Archive
from .core import map_planes


class Snapshot:
    def __init__(self, image, slot, scene):
        if image is None:
            raise ValueError('MISSING: Select an image or open Render Result in the Image Editor')
        if bpy.app.is_job_running('RENDER'):
            raise ValueError('BUSY: Wait for rendering to finish')
        if image.type != 'RENDER_RESULT' and image.source in {'TILED', 'SEQUENCE', 'MOVIE', 'VIEWER'}:
            raise ValueError('UNSUPPORTED: Only still images and Render Result are supported; save this source as an image first')
        self.directory = tempfile.TemporaryDirectory(prefix='slot_slider_')
        self.path = str(Path(self.directory.name) / 'source.exr')
        self.source_name = image.name
        self.captured_at = datetime.now().astimezone().strftime('%H:%M:%S')
        self.slot = slot if image.type == 'RENDER_RESULT' else None
        self.slot_name = ''
        self.archive = None
        self.rgba = None
        self.linear = None
        self.texture = None
        self.signature = None
        self.failed = None
        self.profile = None
        self.revision = 0
        old_slot = image.render_slots.active_index if self.slot is not None else None
        scratch = scene if self.slot is not None else scene.copy()
        fmt = scratch.render.image_settings
        saved_format = {name: getattr(fmt, name) for name in
                        ('media_type', 'file_format', 'color_depth', 'color_mode', 'exr_codec')
                        if hasattr(fmt, name)}
        try:
            settings = scratch.render.image_settings
            if self.slot is not None:
                if not 0 <= slot < len(image.render_slots):
                    raise ValueError('MISSING: Render slot does not exist')
                image.render_slots.active_index = slot
                self.slot_name = image.render_slots[slot].name
            if image.type in {'RENDER_RESULT', 'MULTILAYER'}:
                if hasattr(settings, 'media_type'):
                    settings.media_type = 'MULTI_LAYER_IMAGE'
                settings.file_format = 'OPEN_EXR_MULTILAYER'
            else:
                if not all(image.size):
                    raise ValueError('EMPTY: Image has no available pixels')
                if hasattr(settings, 'media_type'):
                    settings.media_type = 'IMAGE'
                settings.file_format = 'OPEN_EXR'
            settings.exr_codec = 'NONE'
            settings.color_depth = '32'
            settings.color_mode = 'RGBA'
            image.save_render(self.path, scene=scratch)
            self.archive = Archive(self.path)
            # Source RGB/no-alpha must not become a fabricated Alpha option.
            if image.type not in {'RENDER_RESULT', 'MULTILAYER'} and image.channels < 4:
                for group in self.archive.groups.values():
                    group.pop('A', None)
            self.selections = {}
            for key in self.archive.groups:
                candidates = [layer.name for layer in scene.view_layers
                              if key.startswith(layer.name + '.')]
                if image.type == 'RENDER_RESULT' and len(candidates) == 1:
                    layer = candidates[0]
                    render_pass = key[len(layer) + 1:]
                elif key == 'Image.Color':
                    layer, render_pass = 'Image', 'Color'
                else:
                    # EXR names alone do not unambiguously separate a layer
                    # from an AOV containing periods. Preserve the full key.
                    layer, render_pass = 'EXR', key
                self.selections[(layer, render_pass)] = key
        except Exception:
            self.close()
            raise
        finally:
            if old_slot is not None:
                image.render_slots.active_index = old_slot
            if scratch == scene:
                for name, value in saved_format.items():
                    setattr(fmt, name, value)
            else:
                bpy.data.scenes.remove(scratch)

    @property
    def label(self):
        if self.slot is None:
            return f'{self.source_name} @ {self.captured_at}'
        return f'{self.source_name} / Slot {self.slot + 1}: {self.slot_name} @ {self.captured_at}'

    def key_for(self, layer, render_pass):
        try:
            return self.selections[(layer, render_pass)]
        except KeyError:
            raise ValueError('MISSING: Selected layer or pass is absent from this snapshot; select another') from None

    def prepare(self, key, kind, channel, depth_range, scene):
        self.texture = None
        self.rgba = None
        self.linear = None
        self.signature = None
        planes, self.origin = self.archive.read(key)
        mapped = map_planes(planes, kind, channel, depth_range)
        h, w = mapped.shape[:2]
        self.size = (w, h)
        if kind == 'COLOR' and channel != 'ALPHA':
            self.linear = mapped.copy()
        # COLOR RGB passes use Blender's OCIO transform. Data/Alpha are already
        # display values and deliberately bypass the view transform.
        if kind == 'COLOR' and channel != 'ALPHA':
            raw = bpy.data.images.new('.SlotSlider.Color', w, h, alpha=True, float_buffer=True)
            display = None
            scratch = scene.copy()
            try:
                raw.alpha_mode = 'STRAIGHT'
                raw.pixels.foreach_set(mapped.ravel())
                fmt = scratch.render.image_settings
                if hasattr(fmt, 'media_type'):
                    fmt.media_type = 'IMAGE'
                fmt.file_format = 'PNG'; fmt.color_mode = 'RGBA'; fmt.color_depth = '16'
                fmt.color_management = 'FOLLOW_SCENE'
                path = str(Path(self.directory.name) / 'display.png')
                raw.save_render(path, scene=scratch)
                display = bpy.data.images.load(path, check_existing=False)
                display.colorspace_settings.name = 'Non-Color'
                pixels = np.empty(w * h * 4, dtype=np.float32)
                display.pixels.foreach_get(pixels)
                self.rgba = pixels.reshape(h, w, 4)
            finally:
                if display is not None:
                    bpy.data.images.remove(display)
                bpy.data.images.remove(raw)
                bpy.data.scenes.remove(scratch)
        else:
            self.rgba = np.clip(mapped, 0, 1)
        # Preserve diagnostic magenta after the display transform as well.
        invalid = np.zeros(mapped.shape[:2], dtype=bool)
        for plane in planes.values():
            invalid |= ~np.isfinite(plane)
        self.rgba[invalid] = (1, 0, 1, 1)
        self.signature = (key, kind, channel, tuple(depth_range))
        self.revision += 1

    def gpu_texture(self):
        if self.texture is None:
            import gpu
            h, w = self.rgba.shape[:2]
            self.texture = gpu.types.GPUTexture((w, h), format='RGBA32F',
                data=gpu.types.Buffer('FLOAT', self.rgba.size, self.rgba.ravel()))
            self.texture.filter_mode(False)
        return self.texture

    def close(self):
        self.texture = None
        self.rgba = None
        self.linear = None
        self.directory.cleanup()


def native_canvas(pixels, scene, directory):
    """FILE float buffers opt into the Image Editor's native render display.

    GENERATED images use the ordinary image display path on Blender 5.2/5.3,
    even when use_view_as_render is set. Seed a single-layer EXR, then update
    its scene-linear buffer in memory as the divider changes.
    """
    h,w=pixels.shape[:2]
    raw=bpy.data.images.new('.SlotSlider.Buffer',w,h,alpha=True,float_buffer=True)
    scratch=scene.copy()
    try:
        raw.alpha_mode='PREMUL'
        raw.pixels.foreach_set(pixels.ravel())
        fmt=scratch.render.image_settings
        fmt.media_type='IMAGE';fmt.file_format='OPEN_EXR'
        fmt.color_depth='32';fmt.color_mode='RGBA';fmt.exr_codec='NONE'
        path=str(Path(directory)/'canvas.exr')
        raw.save_render(path,scene=scratch)
        canvas=bpy.data.images.load(path,check_existing=False)
        canvas.name='.SlotSlider.Canvas'
        canvas.use_view_as_render=True
        canvas.alpha_mode='PREMUL'
        return canvas
    finally:
        bpy.data.images.remove(raw)
        bpy.data.scenes.remove(scratch)
