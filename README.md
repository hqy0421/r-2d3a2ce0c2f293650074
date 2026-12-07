# GlyphSplice

GlyphSplice is a desktop workbench for proofreading a two-master variable type design. Relay Sans is a synthetic specimen drawn from cubic outlines included in this repository. The specimen is laid out from those outlines, advances and kerning values in font units.

## Start

Use Python 3.10 or newer with Tk 8.6. There are no pip packages. On Debian-based environments, install the distribution's `python3-tk` alongside its Python. Run from the repository root.

```sh
python3 -B -m glyphsplice
python3 -B -m glyphsplice /path/to/project.json
python3 -B -m unittest discover -s tests -v
```

## Make a proof

1. Choose **A** and **Light**. Drag a square to move the node. Click a node to show its two control handles. Drag either handle to reshape the adjacent segment. The filled specimen updates when the edit is committed on release.
2. Edit **Advance** or the **A / V** pair in **Metrics**. Move the weight slider to see their interpolated effects. Click a letter in the specimen for its actual origin, advance and pair adjustment.
3. Choose **Aacute** and switch to **Anchors**. Move the `top` diamond or enter its coordinates and apply them. The attached accent follows. The **Components** tab edits named references with one anchor on the owner and one on the source.
4. Double-click the `NODE_ORDER` issue for **Q**. On **Heavy**, select the north node of the outside ring, then choose **Set contour start**. Q now renders between the masters. The **circumflex** source lacks an `origin` in Heavy. Add it at (0, 0) in **Anchors** to restore **Â** in the instance.
5. With a re-traced bold glyph selected, choose **Match nodes** to find a correspondence automatically. The tool only rotates a closed ring's start point, never a point or handle, so both endpoint shapes and their counters stay exactly as drawn. When rotating either master gives the same node pairing, a dialog asks which endpoint to change; when no same-direction correspondence fits (for example the ring was reversed, changing its winding), the glyph is left untouched and the status bar says so. A matched glyph renders at every intermediate weight and exports normally.
6. Use **Save** to save your copy and **Export SVG** to write the displayed specimen. SVG contains outline paths, actual glyph origins and markers for unavailable slots. Project saves retain both editable masters and the specimen text.

The editor supports one linear weight axis, Unicode scalar-to-glyph lookup, explicit hard line breaks and directed glyph-pair kerning. Contour and node identities govern interior correspondence. Endpoints can be proofed independently. The issue list covers contour compatibility, degenerate signed area, missing attachment references and component cycles. GlyphSplice exports vector proofs for inspection.

## Press room

Open **Press room** in the main toolbar to set a specimen at several weights on one physical sheet. The page and exported SVG share the same glyph outlines, positions and fit calculation. The tile list reports its actual point size and unresolved slots, and the SVG includes a 20 mm check line. Print at 100% before measuring.

Outline metrics reports the actual cubic bounds at several positions on the weight axis. Characters and pairs lists occurrences in the current editor text and the directed pairs it exercises. Component paths shows which source masters supply an attachment. Ink bands approximates outline coverage using the proof's even–odd fill and can compare resolutions before exporting a reading.

The readiness check evaluates required characters, usable print size, and overhang limits against current specimen settings or a saved press case. Use **Use settings in case** to bind the composed settings to a case. A case saves its settings and observations in a separate local file. It can export a printable handoff. The font masters, original project format and original studio export remain available throughout.
