# SR18 Studio 1.6.4 preview

SR18 Studio is my independent hobby project for using the Benewake SR18 on macOS. These notes record changes in my local build.

The repository preview includes setup notes, a playback compatibility matrix, a synthetic seven-frame PCD generator, and an issue form.

## New in 1.6.4

- The file picker now accepts a RAW file, a single PCD, or a PCD sequence folder from **Open RAW / PCD…**. Each path was verified on Apple silicon.

## Language selection from 1.6.3

- The globe **Language** button beside **Diagnostics** opens the 22-language menu and **Follow System**.
- Simplified Chinese, German, and Arabic were tested during RAW replay. The frame position was preserved and the selected language persisted after relaunch.

## File exchange and playback baseline

These checks were run with Studio 1.6.2 and SR18_LIDAR_VIEW 2.2.3.

- PCD exchange was verified in both directions.
- RAW exchange was verified in both directions. The manufacturer Viewer played a 48-frame Studio recording, and Studio played a 26-frame live recording from the manufacturer Viewer.
- Both applications looped the tested sequences. Playback timing and speed differences are documented in [Compatibility](COMPATIBILITY.md).
