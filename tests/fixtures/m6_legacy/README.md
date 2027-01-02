# M6 legacy document fixtures

These deliberately small offline fixtures are synthetic examples of complete user-owned documents in the old v1 and v2 formats. They have identical graph semantics:

- n2 Client, n5 Store, n7 client: a deliberate case-folded voice-name collision.
- e3 n2 → n5, blank legacy visible label.
- e6 n5 → n2, literal old edge label "data: return". Do not infer that this single old field supplies a separate semantic caption/handle pair.
- e9 n5 → n7, label "Arrow 8".
- Both retain n/e high-water marks 31/40. V1 seeds voice allocators from existing names; v2 reserves explicit higher label sequences, including Arrow 15.

The independent [topology schematic](expected-topology.svg) shows intended direction and exact legacy visible labels, **not** a Manim or SVG pixel baseline. Both native files and the schematic are frozen by SHA256SUMS. The migration audit clones these files: never rewrite the original source on open or refusal. Duplicate names and coincident reverse-edge normalization are not safely actionable. An explicit one-edge blank-caption remediation is exercised on a separate clone with only unique endpoints. An explicitly new semantic edge should receive its own caption and generated handle and save in a new v3 file. The test validates real stock persistence/SVG output, not native optical acceptance.
