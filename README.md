# Lean Batch Scrubber

Batch PII removal tool for document sanitization before LLM ingestion.

## Quick Start

```bash
git clone https://github.com/joshualollman/lean-batch-scrubber.git
cd lean-batch-scrubber
pip install -r requirements.txt  # Use pip3 on macOS/Linux if pip doesn't work
streamlit run scrubber.py
```

## Prerequisites

This is a technical demonstration project. To run it, you'll need:

- **Python 3.8 or higher** installed on your system
- **Basic terminal/command line comfort** (running commands, navigating directories)
- **Git** (to clone the repository) or download the ZIP from GitHub

If you're not comfortable with Python installation and terminal commands, this tool is best viewed as a code showcase rather than end-user software. The README and code demonstrate the architecture and approach.

**New to Python?** Start here: [python.org/downloads](https://www.python.org/downloads/)

**Not technical but interested?** Feel free to explore the code and reach out if you have questions about the approach.

## Overview
Lean Batch Scrubber is a Streamlit app that removes common PII patterns and
project-specific terms from documents before they are used for LLM ingestion.
It is built for batch processing, produces sanitized text files, and provides
clear operational feedback so users can trust the output.

Key features:
- Batch uploads with per-file size limits and total batch safeguards.
- Streaming ZIP creation so partial results are still available after cancel.
- Cancel button with immediate feedback.
- Mapping CSV export with IDs linked to original filenames.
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

## How PII Scrubbing Works

### Header Redaction Strategy
The tool checks the **first 7 lines** of each document and redacts any that contain text (blank lines are preserved). This covers typical resume and document headers that contain:
- Names
- Physical addresses
- Email addresses (also caught by pattern matching)
- Phone numbers (also caught by pattern matching)
- LinkedIn URLs or other personal identifiers

**Why 7 lines?** Testing showed that most resume headers fit within this range. Documents with longer headers may leak PII beyond this point.

**What if my documents have longer headers?** You have two options:
1. Increase the `header_limit` value in `scrub_pii_lean()` function (line 39)
2. Add specific patterns to your custom glossary

### Pattern-Based Redaction
Beyond header redaction, the tool uses regex patterns to find and replace:
- Email addresses: replaced with `[EMAIL]`
- Phone numbers: US format `(XXX) XXX-XXXX` and variants, replaced with `[PHONE]`

### Custom Glossary
Any terms you add to the glossary are redacted throughout the entire document (case-insensitive). Examples:
- Company names: "Acme Corp"
- Project codenames: "Project Apollo"
- Client identifiers: "Client-2024-A"

**Important:** This is pattern-based redaction. It will NOT catch:
- SSNs, passport numbers, or other ID formats
- Addresses in the document body (only first 7 lines)
- Names appearing outside the header
- Non-standard phone number formats
- PII embedded in tables or images

## Key Technical Decisions

1. One file per rerun
   - Keeps the interface responsive
   - Allows cancel to take effect within 1-2 seconds
2. Session state as the persistence layer
   - Avoids external services or a database
   - Keeps logic visible and testable in a single script
3. Batch signature for reset detection
   - If the upload list changes, processing state resets cleanly
4. Sequential ID-based output naming
   - Prevents PII leakage through filenames
   - Maintains traceability via a separate mapping CSV
5. Template design
   - Templates are JSON files downloaded locally
   - Manual copy/paste avoids Streamlit widget write limitations

## Limitations and Scale Boundaries

- **Pattern-based scrubbing:** This tool uses regex and header redaction, not ML-based entity recognition.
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

## Working with Sanitized Files

### File naming
Sanitized files use sequential IDs (`CLEAN_001.txt`, `CLEAN_002.txt`) to prevent
PII leakage through filenames.

### Mapping file
The mapping CSV links each ID to the original filename. This file contains PII
and must be stored separately from your sanitized files.

Example workflow:
1. Upload 50 resumes -> download `sanitized_batch.zip` + `mapping_20260116.csv`.
2. Store the mapping CSV in a secure location (do not include with sanitized files).
3. Upload sanitized files to the LLM for analysis.
4. The LLM identifies candidates (e.g., `CLEAN_007`, `CLEAN_023`).
5. Check `mapping_20260116.csv`: `007 = Jane_Doe`, `023 = John_Smith`.
6. Pull original resumes from your source folder.

Security note:
Never include the mapping file when sharing sanitized content with LLMs,
external reviewers, or cloud systems. It is for internal reference only.

Example mapping CSV:
```csv
ID,Original Filename,Timestamp,Status,Size (MB)
001,Resume_Jane_Doe.pdf,2026-01-16 19:45:23,SUCCESS,0.52
002,Resume_John_Smith.docx,2026-01-16 19:45:24,SUCCESS,0.41
003,Resume_Alice_Wong.pdf,2026-01-16 19:45:25,FAILED,0.00
```

## Code Organization

High-level flow in `scrubber.py`:
- Core scrubber: `scrub_pii_lean` applies regex and glossary redactions.
- Extractor: `extract_text` supports PDF, DOCX, ODT, and text files.
- UI setup: uploader styling, sidebar settings, captions.
- Template management: download JSON or preview a loaded template.
- Batch processor: one file per rerun, progress and ETA, cancel handling.
- Outputs: ZIP download + mapping CSV export.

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
