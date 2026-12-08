# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-08

### Added

- Photo capture that returns a pattern card and thinking questions before the solution is revealed.
- Step-by-step solution playback with a "why" explanation for every step.
- Problem bank organized by topic and pattern, with rename, merge, move, and delete.
- Exam review mode with pattern-based practice and generated similar problems.
- Practice records and parent sign-off for review sessions.
- Read-aloud through a server-side TTS proxy, with per-step and play-all controls.
- Share bundles that export and import text-only problem sets as JSON.
- LAN mode so tablets and phones can use the app over Wi-Fi.
- Local-first storage: the SQLite database, images, and logs stay on your machine.
- Health check and automatic GLM endpoint detection for setup diagnostics.
