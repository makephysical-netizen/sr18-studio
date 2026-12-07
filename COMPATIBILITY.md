# Playback compatibility

The cross-platform results below cover SR18 Studio 1.6.2 on Apple silicon and the SR18_LIDAR_VIEW 2.2.3 Windows x64 build running in Windows 11 ARM under Parallels.

Studio 1.6.3 added a language selector beside **Diagnostics**. In the macOS UI check, switching to Simplified Chinese, German, and Arabic preserved the RAW playback position. The selected language persisted across relaunch.

On 1.6.3, the README generator was run from a fresh archive extraction. Studio opened the generated folder through `--pcd`, showed 10,800 points, and played all seven frames to the end. The observed time at 1× was 9.72 seconds.

The 1.6.4 file picker change was verified in an isolated build on macOS 27.0.1 on Apple silicon. In the file picker, **Open** was active for a 26-frame manufacturer Viewer RAW recording, a single binary PCD, and a seven-frame PCD folder. All three loaded and displayed their expected frames. Cancel preserved the current capture.

| Check | Result |
| --- | --- |
| Studio PCD → manufacturer Viewer | The Viewer opened and rendered a three-frame sequence. |
| Manufacturer Viewer PCD → Studio | The Viewer recorded a live sequence. Studio opened and rendered three selected frames, with all 32,400 points checked against the original binary fields. |
| Studio RAW → manufacturer Viewer | The Viewer indexed and played all 48 frames of the test recording. |
| Manufacturer Viewer RAW → Studio | Studio opened a live receive-only recording from the Viewer and played to frame 26 of 26. The SDK decoded 24 complete frames of 10,800 points each and two partial frames at the recording boundaries. The transferred file matched the original SHA-256. |
| PCD and RAW looping | Both players returned to the beginning of each test sequence. Studio also stopped at the last frame with Loop turned off. |
| Playback speed parity | The manufacturer Viewer did not scale elapsed playback time proportionally to its selected speeds in this environment. |

## Reproduce the PCD timing check

Generate the seven-frame sequence described in [README](README.md) and open its directory in both applications. Check that all seven frames are listed. Measure elapsed time from **Play** at the first frame to the first observation of the last frame. Studio uses one-based frame numbers, and the manufacturer Viewer uses zero-based indices.

| Setting | Expected | Studio | Manufacturer Viewer |
| --- | ---: | ---: | ---: |
| 1× | 9.60 s | 9.80 s | 9.93 s |
| 4× | 2.40 s | 2.57 s | 8.70 s |

These measurements include application processing and the latency of observing a frame counter. From the second to the seventh frame, the manufacturer Viewer measured about 8.59 seconds at both settings. The 4× setting therefore did not produce the expected speedup on this sample.

The generator emits synthetic points and can be run without the sensor. Its data is intended for software timing and display checks.
