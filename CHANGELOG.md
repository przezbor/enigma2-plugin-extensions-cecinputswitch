# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2027-01-01

### Added

- Normal standby when CEC routing leaves the receiver's own physical address, using the native Enigma2 standby path without sending CEC standby messages to the TV or switch (never deep standby).
- Optional wake on return from normal standby (`wake_on_return`).
- Generic routing handling for any sender, configurable switch parameters (`switch_la`, `switch_pa`), and opt-in stale-routing handling (`switch_stale_routing`).
- Optional `setsam_fallback` workaround with broadcast routing query in standby, routing information evaluation and configurable guard/query windows.
- Configuration reload on evaluated CEC frames, logging with rotation, and no changes to Enigma2 or TV settings.
- Offline unit test suite with Enigma2 stubs.

[Unreleased]: https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/przezbor/enigma2-plugin-extensions-cecinputswitch/releases/tag/v0.1.0
