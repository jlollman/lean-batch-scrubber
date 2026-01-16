# Lean Batch Scrubber

Batch PII removal tool for document sanitization before LLM ingestion.

## Quick Start

```bash
git clone https://github.com/joshualollman/lean-batch-scrubber.git
cd lean-batch-scrubber
pip install -r requirements.txt
streamlit run scrubber.py
```

## Overview
Lean Batch Scrubber is a Streamlit app that removes common PII patterns and
project-specific terms from documents before they are used for LLM ingestion.
It is built for batch processing, produces sanitized text files, and provides
clear operational feedback so users can trust the output.

Key features:
- Batch uploads with per-file size limits and total batch safeguards.
- Streaming ZIP creation so partial results are still available after cancel.
- Cancel button with immediate feedback.
- Processing log export (CSV) with per-file status and timing.
- Template save and load for glossary reuse.

Typical use cases:
- Recruiting: scrub resumes for different industry pipelines.
- Internal document review: redact email/phone plus project code names.
- Data prep: sanitize files before downstream analysis or LLM training.

## Architecture Explanation

### Why the rerun pattern
Streamlit reruns the script on every interaction. This app intentionally
processes **one file per rerun** so the UI stays responsive and a cancel request
can be honored quickly. It is a deliberate trade-off: it favors interactivity
over raw throughput.

### Session state controls the flow
`st.session_state` acts as the state machine. It persists counters, outputs,
and flags between reruns:
- The index of the current file
- Whether processing is active, cancelled, or completed
- Accumulated ZIP data
- A per-file log

State machine (text diagram):

```
IDLE -> PROCESSING -> [CANCELLED | COMPLETED]
```

### Incremental ZIP building
The ZIP is built in memory and updated after each successful file. This keeps
partial results available even if the user cancels. It also makes it possible
to download a partial ZIP without writing to disk.

## Key Technical Decisions

1. One file per rerun
   - Keeps the interface responsive
   - Allows cancel to take effect within 1-2 seconds
2. Session state as the persistence layer
   - Avoids external services or a database
   - Keeps logic visible and testable in a single script
3. Batch signature for reset detection
   - If the upload list changes, processing state resets cleanly
4. Template design
   - Templates are JSON files downloaded locally
   - Manual copy/paste avoids Streamlit widget write limitations

## Limitations and Scale Boundaries

- Recommended batch size: under 200 files.
- Per-file limit: 50 MB (configured in `.streamlit/config.toml`).
- Total batch warning: 500 MB.
- Total batch hard stop: 2 GB.
- Cancel behavior: the current file completes first, then processing stops.

These limits exist because ZIP data and logs are stored in memory. A 2 GB batch
can push browser or server memory beyond safe limits.

## Usage Guide

### Run locally
```bash
streamlit run scrubber.py
```

### Dependencies
- streamlit
- pymupdf
- python-docx
- odfpy

### Basic workflow
1. Enter glossary terms in the sidebar.
2. Upload files via drag and drop.
3. Review file count and batch size warnings.
4. Wait for processing to finish or click Cancel.
5. Download the ZIP and/or CSV log.

### Template workflow
Save a template:
- Enter a template name in the sidebar.
- Download the JSON file.

Load a template:
- Upload a JSON template file.
- Review the preview panel.
- Copy the glossary into the sidebar field manually.

Example template JSON:
```json
{
  "name": "Tech_Recruiting",
  "glossary": "Project Apollo\nProject Beta\nStealth Initiative",
  "max_file_size_mb": 50,
  "created": "2026-01-16 14:30:45"
}
```

Processing log (CSV):
Each processed file writes a row with timestamps, sizes, status, and duration.
This makes it easy to audit failures or verify throughput in a spreadsheet.

Example row:
```
2026-01-16 14:31:02,Resume_Jane_Doe.pdf,524288,0.50,SUCCESS,,0.34
```

## Code Organization

High-level flow in `scrubber.py`:
- Core scrubber: `scrub_pii_lean` applies regex and glossary redactions.
- Extractor: `extract_text` supports PDF, DOCX, ODT, and text files.
- UI setup: uploader styling, sidebar settings, captions.
- Template management: download JSON or preview a loaded template.
- Batch processor: one file per rerun, progress and ETA, cancel handling.
- Outputs: ZIP download + CSV log export.

Key session state variables:
```
batch_signature       Tuple of (filename, size) to detect batch changes
processing_active     Whether processing should continue
current_index         Next file index to process
success_count         Number of sanitized files written to ZIP
failed_files          List of failed files with error messages
log_entries           Per-file processing log records
zip_bytes             Current ZIP data (bytes)
cancel_requested      User clicked Cancel
cancelled             Processing stopped early
completed             Processing finished normally
approved_large_batch  User accepted 100+ file warning
loaded_template       Parsed JSON for template preview
```

## Troubleshooting

- Uploader still shows a 200 MB limit
  - Ensure `.streamlit/config.toml` exists and restart the app.
- Processing seems stuck
  - Large files can take time. Watch the ETA and per-file status line.
  - Try canceling and reducing batch size.
- Memory errors
  - Reduce batch size or file sizes. The total batch limit is 2 GB.
- Template upload fails
  - Ensure the file is valid JSON and encoded as UTF-8.
- Cancel feels delayed
  - The current file completes first by design, then cancellation takes effect.

## Future Enhancements

Potential improvements if more complexity is acceptable:
- Disk-backed ZIP creation to reduce memory usage.
- Automatic glossary application when templates are loaded.
- Chunked processing with background workers.
- Progress persistence across browser reloads.

## License

MIT License - see LICENSE file for details.

## Author

Joshua Lollman - [joshualollman.com](https://joshualollman.com)
