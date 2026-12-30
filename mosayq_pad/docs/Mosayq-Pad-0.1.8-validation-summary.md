# Mosayq Pad 0.1.8 — validation summary

Corrective release from exact 0.1.7: backup engine and Backup Manager only, plus version, new tests, documentation and source manifest. The previously reported exact error is reproduced by simulated exhausted-directory-cursor semantics; the fault-model regression is covered with real files and fd operations. See the sibling backup audit for attribution and limitations.

Local stage qualification: 297 inherited + 11 new = 308 tests, all passed under Linux Qt 6 and Qt 5 offscreen. Qualification includes:
- strict two-file structure with missing/extra diagnostics in stage, published verification and catalogue;
- independent fd enumeration for default and custom, repeated verification, automatic/manual and recover-to-separate-profile;
- directory replacement refusal, descriptor cleanup including failure, prior-point preservation and injected retention behavior;
- immediate Apply Policy, repeated failure remaining visible, verified successful retry clearing warning, healthy due check avoiding duplicate points, Off access check without point creation, manual backup while Off;
- verified-with-warning distinguished from actual failure, content-only recheck retains durability warning, manual backup retains automatic retention warning, successful automatic retry resolves it.

Current schema, checksum, historical schema and legacy converter behavior remain as in 0.1.7. All inherited audit records, AppMenu, theming, launcher, assets, storage, requirements, prior tests, and application UI are frozen. README and identity files changed only by the version number.

No native Fedora/KDE/Wayland/Windows or real target filesystem acceptance. The injected cursor model demonstrates a real code-level weakness but is not a confirmed diagnosis of the user's machine. Exact final archive qualification and hash are reported separately with the delivery.
