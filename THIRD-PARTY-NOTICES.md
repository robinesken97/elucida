# Third-party notices

Elucida itself is licensed under the AGPL-3.0 (`LICENSE`). The app contains the following components of others under
their own licenses.

## Bundled components

- **ReShiki** (drawing editor), © Ameyanagi and contributors, MIT or Apache-2.0, unmodified, with parts from RDKit
  (BSD-3-Clause), OPSIN (MIT), InChI, the NMR database nmrshiftdb2 (its own database license) and others listed in
  `assets/reshiki/licenses/` of the app. <https://github.com/Ameyanagi/ReShiki>. It runs in Qt WebEngine/Chromium
  (LGPL-3.0 and others).
- **openNMR** (parts, evaluation page of the NMR tab), MIT or Apache-2.0, <https://github.com/jonathandip/openNMR>;
  with Svelte (MIT), clsx (MIT) and Lucide icons (ISC). License texts in `frontend/opennmr/` and in `assets/opennmr/`
  of the app.
- **Inter** (interface typeface), SIL Open Font License 1.1, `assets/licenses/Inter.txt`.
- **parseuv** 1.0.4 (reader for .DSW/.BSW in `parseuv_lite/`), © 2026 Ricardo J. Fernández-Terán, BSD-3-Clause,
  `elucida/formats/parseuv_lite/LICENSE`.

## Libraries

PySide6/Qt (LGPL-3.0), PyMuPDF (AGPL-3.0), RDKit (BSD-3-Clause), matplotlib (Matplotlib License),
NumPy (BSD-3-Clause), Pillow (MIT-CMU), pillow-heif (BSD-3-Clause, contains libheif, LGPL-3.0), OpenCV (Apache-2.0),
ONNX Runtime (MIT), PyYAML (MIT), olefile (BSD-2-Clause), openpyxl (MIT), PyObjC on macOS (MIT), RapidOCR
(Apache-2.0; text recognition models from PaddleOCR, Apache-2.0) with Shapely (BSD-3-Clause), pyclipper (MIT),
OmegaConf (BSD-3-Clause, contains the ANTLR runtime, BSD-3-Clause), colorlog (MIT), Requests (Apache-2.0),
tqdm (MPL-2.0 and MIT) and six (MIT).

## Downloaded on first use

The ISNet model for background removal (Apache-2.0).
