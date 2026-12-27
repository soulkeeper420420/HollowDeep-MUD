# Content Workbench

An administrator-only browser spreadsheet editor for the private HollowDeep workbook.

- The baseline XLSX and JSON are uploaded through a one-time authenticated setup and stored outside the web root. Never commit either to the public repository.
- Search, paginate, and edit the catalogs and draft tabs. Source/ID and formula cells are protected; the New tabs allow draft IDs. Spell Locations exposes review and proposed-location fields; raw placement and drop-reference tables remain read-only.
- Each save makes a numbered revision with a note; restoring an older revision creates another revision. Compare-and-save prevents overwriting another administrator's edits.
- Download the original workbook or export an edited worksheet as CSV. CSV doesn't carry the XLSX formulas or formatting. Drafts are not automatically imported into the native game.
- Initial setup accepts the exact workbook privately through the administrator page after installation. The server validates the XLSX with a bounded parser, rejects macros/external links, and never replaces an initialized workbook.

On the authorized server, from a clean reviewed checkout:

```sh
sudo python3 deploy/content-workbench/install.py <reviewed-commit-sha>
```

The script provisions private directories, lints the PHP, installs the dashboard link, ensures private file ownership, checks unauthenticated access to each route, and rolls back changed files on failure. It does not restart the MUD. Initial authenticated save/restore smoke tests must be performed with a disposable test copy or explicitly approved draft.
