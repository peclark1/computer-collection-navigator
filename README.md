# Computer Collection Navigator

A lightweight HTML catalog and browser for a historical computer collection, with an optional local metadata editor.

The navigator scans configured collection directories, generates browsable folder and item pages, supports previews/search, and keeps hand-edited catalog metadata separate from the historical archive.

## Current version

The current working version is **v1.3.0**.

### Indexed IBM manuals

The navigator automatically enables a dedicated Manuals section when
`Manuals/IBM/Browse/index.csv` exists under the collection root. The generated
CSV comes from the separate browse-tree builder; it lists publication metadata
and JSON arrays of original and converted PDF paths relative to the IBM
manuals directory.

The manuals page searches publication number, title, description, year, and
series, filters by product family and PDF availability, and displays 50 results per page. Series, product-family, year and PDF-availability filters show publication counts and support multiple selections through checkbox lists. Long option lists include search. Choices within one filter are ORed; different active filters are ANDed. Clear filters resets the selections without clearing the text search. It
prefers an original PDF when available but exposes both versions. The
collection-wide search includes a link to run the same query against the
manuals index. No per-manual HTML pages or thumbnails are generated.

To point at a different index, set `manuals_index` (collection-relative) in
`collection_catalog.json`. Set it to `false` to disable the section. The
expected index location is a subdirectory of the IBM manuals root, with
`Original/` and `Converted/pdf/` in that root. Rebuild the navigator after
refreshing the CSV. Existing collection metadata and configuration are
preserved.

The server serves only the indexed manual PDFs through this dedicated section,
and streams file contents rather than loading whole PDFs into memory. As
with the rest of the navigator, use the server only on a trusted LAN.
Search covers catalog metadata, not the entire text of every PDF.

On the first manual build the navigator creates `Manuals/IBM/manual_categories.json` beside the source directories. Edit `series_labels` to customize the descriptive series names; edit `product_families` to customize the label, optional series codes and case-insensitive regex patterns matched against titles/descriptions. The defaults are collection-oriented descriptions, not official IBM categories. Publications may match multiple families; unmatched publications are shown as Unclassified. Unknown series keep their codes. Rebuild to apply edits; existing category customization is preserved.

Run regression tests with:

```bash
python3 -m unittest -v test_manuals
# Optional client-side regression (requires Node.js):
node test_manual_filters.js
```

### Download Butler provenance integration

v1.2 understands metadata sidecars produced by [Download Butler](https://github.com/peclark1/download-butler):

```text
KIMVol0001.pdf
KIMVol0001.pdf.download-info.md
Download Butler Index.md
```

The navigator treats `*.download-info.md` files and `Download Butler Index.md` as metadata rather than collection content. It associates each sidecar with its sibling file, displays source/provenance information on the Details page, and includes provenance in search. Hand-edited navigator metadata remains authoritative over automatically captured Download Butler descriptions.

## Typical collection layout

```text
Computer Collection/
├── collection_catalog.py
├── collection_catalog.json
├── rebuild_catalog_server.sh
├── Netronics/
├── Imsai 8080/
├── ...
└── Collection_Catalog/
    ├── index.html
    ├── browse/
    ├── items/
    ├── thumbnails/
    ├── assets/
    └── metadata/
        └── catalog_metadata.json
```

Everything under `Collection_Catalog/` is rebuildable except `metadata/`, which contains catalog edits.

## Requirements

Python 3.10+.

Optional:

- Pillow for cached image thumbnails
- `pdftoppm` from Poppler for PDF page-one previews

## Build

```bash
python3 collection_catalog.py build "/mnt/Pool1/Hobby/Computer Collection"
```

## Editor/server mode

```bash
python3 collection_catalog.py serve \
  "/mnt/Pool1/Hobby/Computer Collection" \
  --host 0.0.0.0 \
  --port 8080
```

The editor has no authentication, so binding to `0.0.0.0` should only be used on a trusted LAN.

## Rebuild and restart helper

For the TrueNAS collection server, `rebuild_catalog_server.sh` performs the normal maintenance cycle in one command:

```bash
./rebuild_catalog_server.sh
```

It rebuilds the catalog once, stops the existing matching navigator server if one is running, then starts a fresh server on port 8080 using `serve --no-build`. The helper polls HTTP readiness instead of assuming a running Python process is ready. For a server-only restart after a completed compatible build, pass `--no-build` to `serve`; omit it when the catalog needs rebuilding. Server output is appended to:

```text
/mnt/Pool1/Hobby/Computer Collection/Collection_Catalog/server.log
```

The helper currently assumes the collection root is:

```text
/mnt/Pool1/Hobby/Computer Collection
```

## Browsing behavior

- Image thumbnail/title opens an in-page lightbox gallery.
- PDF/document thumbnail/title opens the original artifact in a new tab.
- Each item has a dedicated **ⓘ Details** page.
- Collection-wide search includes title, path, descriptions, tags, and Download Butler provenance.
- Metadata edits are stored separately in `Collection_Catalog/metadata/catalog_metadata.json`.
