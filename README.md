
# Slot Slider · Image Compare 

<img width="1187" height="938" alt="image" src="https://github.com/user-attachments/assets/52cea284-b23b-4602-ab7f-ae32cfd49385" />


[English](README.md) |  [中文](README_zh-CN.md)

A local A/B image and render-slot comparison extension for Blender 5.2 / 5.3.

## Install

In Blender Preferences, choose **Install from Disk**, select `slot_slider-0.1.2.zip`, and enable the extension. Open the Image Editor, press **N**, and select **Compare**.

## Compare

1. Select a loaded source image for A and B. For Render Result, specify the slot number (starting at 1).
2. Click **Capture / Update** on each side. Choose a captured layer, pass, and display channel as needed.
3. Click **Start Comparison** and drag the divider. Use normal Image Editor zoom and pan, or **Fit / 100%**. Esc cancels the current drag.
4. Use **Swap A/B**, **Reverse Regions**, vertical/horizontal split, or size alignment as needed.
5. **Export Comparison** saves the full A canvas as PNG or JPEG, with optional labels and divider. **Stop Comparison** returns to the previous image. **Release Snapshots** removes temporary captures.

Color comparisons use frozen scene-linear pixels displayed by Blender's native Image Editor with the current scene Display / View settings. The extension does not change scene color settings. New renders do not change frozen snapshots; capture again to update them.

## Language

The UI follows **Preferences → Interface → Translation → Language**. Simplified Chinese uses Chinese; English and other languages use English. Turning off Blender's **Interface** translation uses English. Language changes apply during an active comparison without recapturing. Image, layer, pass and actual color-configuration names remain unchanged.

## Data and limits

Depth uses a shared manual range. Normal maps [-1,1] to [0,1]. Alpha is shown as grayscale without a color view transform. Unknown data passes require an explicit appropriate mapping.

Original-pixel alignment places B at A's lower-left origin, cropping excess pixels and leaving gaps transparent. **Resize B to A** uses nearest-neighbor resampling and may change aspect ratio.

Still images and readable Render Result slots are supported. UDIM, sequences, movies, Viewer Node, nonzero EXR data windows and persistent snapshots across restarts are unsupported. Slot selection currently uses manual numbers. 4K interactive performance, Windows/Linux, HDR physical displays and all third-party render engines have not been verified. Current tests cover Blender 5.2.3 LTS and 5.3.1 on macOS / Apple M1 Max / Metal.

Requires only Blender's bundled NumPy. GPL-3.0-or-later; see LICENSE. Detailed behavior and test boundaries are documented in `README_zh-CN.md` and the workspace test report.
