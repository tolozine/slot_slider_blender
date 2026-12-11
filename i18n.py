"""Blender-native localization; source/layer/pass identifiers stay untouched."""
import bpy

CONTEXT = 'SlotSlider'
ZH = {'A on the left / B on the right': '左 A / 右 B',
 'A on top / B on the bottom': '上 A / 下 B',
 'Alpha grayscale, without view transform': 'Alpha 灰度，不应用视图变换',
 'Apply the current scene color management to RGB': '对 RGB 使用当前场景色彩管理',
 'B resized to A': 'B 缩放到 A',
 'BUSY: Wait for rendering to finish': 'BUSY: 请等待渲染完成',
 'Capture / Update': '捕获 / 更新',
 'Capture Snapshot': '捕获快照',
 'Capture snapshots A and B first': '先分别捕获 A 和 B 快照',
 'Capture two valid snapshots before swapping': '先捕获两份有效快照再交换',
 'Capture two valid snapshots first': '先捕获两份有效快照',
 'Center': '居中线',
 'Center Divider': '居中分割线',
 'Color · Current Display Settings': '颜色 · 当前显示配置',
 'Compare': '对比',
 'Comparison Actions': '对比操作',
 'Copy Diagnostics': '复制诊断',
 'Depth Maximum': 'Depth 最大',
 'Depth Minimum': 'Depth 最小',
 'Depth [{minimum:g}, {maximum:g}]': '深度 [{minimum:g}, {maximum:g}]',
 'Depth mapping requires a scalar pass': '深度映射需要单分量通道',
 'Depth maximum must exceed minimum': '深度最大值必须大于最小值',
 'Depth · Shared Manual Range': 'Depth · 共享手动范围',
 'Different sizes: crop B / leave gaps transparent, or resize B': '尺寸不同：B 裁切 / 空缺透明或显式缩放',
 'Different sizes: use A as canvas and align B with the selected method': '尺寸不同：以 A 为画布，B '
                                                                          '按当前对齐策略处理',
 'Display Channel': '显示通道',
 'Display: ': '显示设备：',
 'Divider': '分割线',
 'Drag the divider; Esc cancels dragging; pan and zoom elsewhere as usual': '拖动分割线；Esc '
                                                                            '取消拖动；其他位置保留原生缩放平移',
 'EMPTY: Image has no available pixels': 'EMPTY: 图片无可用像素',
 'EMPTY: No readable image channels': 'EMPTY: 没有可读取的图片通道',
 'EXR header too large': 'EXR 文件头过大',
 'Export Comparison': '导出比较',
 'Export failed: ': '导出失败：',
 'Export the full A canvas, independent of viewport pan and zoom, using the same GPU pixel rules': '导出 '
                                                                                                   'A '
                                                                                                   '的完整画布，与视口平移缩放无关；同一 '
                                                                                                   'GPU '
                                                                                                   '像素规则',
 'Exported: ': '已导出：',
 'File extension does not match the format; choose another export path': '文件后缀与格式不符，请重新选择导出路径',
 'Fit': '适应',
 'Fit Canvas': '适应画布',
 'Format': '格式',
 'Freeze source pixels; capture all accessible passes of the selected render slot': '冻结来源像素；Render '
                                                                                    'Result 读取所选 '
                                                                                    'Slot 的全部可访问 '
                                                                                    'Pass',
 'Frozen source layer': '冻结来源的图层',
 'Frozen source pass': '冻结来源的 Pass',
 'Horizontal · Top / Bottom': '横线 · 上下',
 'Image': '图片',
 'Image dimensions exceed the 128 megapixel limit': '图片尺寸超过 1.28 亿像素限制',
 'Include Divider': '包含分割线',
 'Include Source Labels': '包含来源标签',
 'Incomplete EXR image': 'EXR 图像不完整',
 'Invalid EXR part offset': '无效的 EXR 部分偏移',
 'Invalid EXR scanline': '无效的 EXR 扫描线',
 'Invalid EXR string': '无效的 EXR 字符串',
 'JPEG Quality': 'JPEG 质量',
 'Keep PNG Transparency': 'PNG 保留透明',
 'Layer': '层',
 'MISSING: Color channel unavailable': 'MISSING: 颜色通道不可用',
 'MISSING: Pass no longer available': 'MISSING: 通道已不可用',
 'MISSING: Render slot does not exist': 'MISSING: Render Slot 不存在',
 'MISSING: Select an image or open Render Result in the Image Editor': 'MISSING: 请先选择图片或在图像编辑器打开 '
                                                                       'Render Result',
 'MISSING: Selected layer or pass is absent from this snapshot; select another': 'MISSING: 所选图层或 '
                                                                                 'Pass '
                                                                                 '不在这份快照中，请重新选择',
 'Mapping': '映射',
 'Normal [-1,1] -> [0,1]': '法线 [-1,1] → [0,1]',
 'Normal mapping requires XYZ or RGB': '法线映射需要 XYZ 或 RGB 通道',
 'Normal · [-1,1] → [0,1]': 'Normal · [-1,1] → [0,1]',
 'Not captured': '未捕获',
 'Only scanline EXR is supported': '仅支持扫描线式 EXR',
 'Only scanline, non-deep EXR is supported': '仅支持扫描线式非深度 EXR',
 'Original Pixels · Lower Left': '原像素 · 左下对齐',
 'PNG Compression': 'PNG 压缩',
 'Pass': '通道',
 'RGB / Data Mapping': 'RGB / 数据映射',
 'Release Snapshots': '释放快照',
 'Render complete; snapshots remain frozen. Update when needed': '渲染已完成，快照仍冻结；可按需更新',
 'Requires a scalar pass': '只接受单分量数据',
 'Resample B with nearest neighbor; aspect ratio may change': 'B 将进行最近邻重采样，允许改变宽高比',
 'Resize B to A': '缩放 B 到 A',
 'Reverse Regions': '反转区域',
 'Select a source image first': '请先选择来源图片',
 'Single-channel grayscale': '单通道灰度',
 'Size Alignment': '尺寸对齐',
 'Slot': '插槽',
 'Slot Slider · Image Compare': 'Slot Slider · 图像对比',
 'Snapshot must use uncompressed EXR': '快照必须使用无压缩 EXR',
 'Snapshots released': '快照已释放',
 'Solid Background (Display RGB)': '实色背景（显示 RGB）',
 'Source Image': '来源图片',
 'Source Labels': '来源标签',
 'Source changed; capture again': '来源已更改，请重新捕获',
 'Split Position': '分割位置',
 'Start Comparison': '开始对比',
 'Stop Comparison': '结束对比',
 'Swap A/B': '交换 A/B',
 'Truncated EXR': 'EXR 文件不完整',
 'Truncated EXR header': 'EXR 文件头不完整',
 'Truncated EXR scanline': 'EXR 扫描线不完整',
 'Two frozen snapshots from the same image / slot': '同一图片 / Slot 的两份冻结快照',
 'UNSUPPORTED: Channels span multiple EXR parts': 'UNSUPPORTED: 通道跨越多个 EXR 部分',
 'UNSUPPORTED: Choose Depth mapping for scalar or Normal for vector data': 'UNSUPPORTED: '
                                                                           '标量数据请选择深度映射，向量数据请选择法线映射',
 'UNSUPPORTED: Nonzero EXR data window; cropped pixel alignment is not supported': 'UNSUPPORTED: '
                                                                                   '检测到非零 EXR '
                                                                                   '数据窗口，暂不承诺裁剪结果像素对齐',
 'UNSUPPORTED: Only still images and Render Result are supported; save this source as an image first': 'UNSUPPORTED: '
                                                                                                       '首版支持静态图片与 '
                                                                                                       'Render '
                                                                                                       'Result；请先保存此来源为图片',
 'UNSUPPORTED: Source has no Alpha channel': 'UNSUPPORTED: 来源没有 Alpha 通道',
 'Unexpected scanline size': '扫描线尺寸异常',
 'Unsupported channel type or subsampling': '不支持此通道类型或子采样',
 'Use A as canvas; crop excess B pixels and leave missing pixels transparent': '以 A 为画布，B '
                                                                               '超出裁切、缺失透明',
 'Use this mapping only for known normal data': '仅对已知法线使用此映射',
 'Vertical · Left / Right': '竖线 · 左右',
 'View Layer': '视图层',
 'View: ': '视图：',
 'pixel / lower-left': '原像素 / 左下对齐',
 '{side} frozen: {source}': '{side} 已冻结：{source}',
 '{side} source changed; capture again': '{side} 来源已更改，请重新捕获',
 '{side} · Frozen Source': '{side} · 冻结来源',
 '{width} × {height} · Snapshot frozen': '{width} × {height} · 快照已冻结'}
TRANSLATIONS = {locale: {(CONTEXT, key): value for key, value in ZH.items()}
                for locale in ('zh_HANS', 'zh_CN')}


def tr(message):
    return bpy.app.translations.pgettext_iface(message, CONTEXT)


def register():
    bpy.app.translations.register(__name__, TRANSLATIONS)


def unregister():
    bpy.app.translations.unregister(__name__)
