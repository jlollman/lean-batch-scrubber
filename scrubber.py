"""
Lean Batch Scrubber
Author: Joshua Lollman
License: MIT
https://github.com/joshualollman/lean-batch-scrubber

Batch PII removal tool for document sanitization before LLM ingestion.
Processes PDFs, DOCX, ODT, and text files with custom glossary redaction.
"""

import streamlit as st
import pymupdf as fitz 
import re
import io
import zipfile
import time
import csv
import json
from datetime import datetime
from docx import Document
from odf import opendocument, text

MAX_FILE_SIZE_MB = 50  # Per-file upload limit
TOTAL_BATCH_WARN_MB = 500  # Warn above this total batch size (MB)
TOTAL_BATCH_BLOCK_MB = 2048  # Hard stop to avoid memory pressure (MB)

if "loaded_template" not in st.session_state:
    st.session_state.loaded_template = None
    st.session_state.loaded_template_error = None

def scrub_pii_lean(text, glossary=None):
    email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
    phone_pattern = r'\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}'
    
    text = re.sub(email_pattern, "[EMAIL]", text)
    text = re.sub(phone_pattern, "[PHONE]", text)

    lines = text.split('\n')
    header_limit = min(7, len(lines))
    
    for i in range(header_limit):
        if lines[i].strip():
            lines[i] = "[IDENTITY_REDACTED]"
            
    text = "\n".join(lines)

    if glossary:
        for word in glossary:
            if len(word.strip()) > 2:
                pattern = re.compile(re.escape(word.strip()), re.IGNORECASE)
                text = pattern.sub("[INTERNAL_REDACTED]", text)
    
    return text

def extract_text(uploaded_file):
    name = uploaded_file.name
    try:
        if name.endswith('.pdf'):
            doc = fitz.open(stream=uploaded_file.read(), filetype="pdf")
            return True, "".join([page.get_text() for page in doc]), ""
        elif name.endswith('.docx'):
            doc = Document(uploaded_file)
            return True, "\n".join([para.text for para in doc.paragraphs]), ""
        elif name.endswith('.odt'):
            odt_doc = opendocument.load(uploaded_file)
            full_text = []
            for p in odt_doc.getElementsByType(text.P):
                content = "".join(n.data for n in p.childNodes if n.nodeType == n.TEXT_NODE)
                full_text.append(content)
            return True, "\n".join(full_text), ""
        else:
            content = uploaded_file.read()
            try:
                return True, content.decode("utf-8"), ""
            except Exception:
                return True, content.decode("latin-1"), ""
    except MemoryError:
        return False, "", "MemoryError"
    except PermissionError as e:
        message = str(e).strip()
        return False, "", f"PermissionError: {message}" if message else "PermissionError"
    except Exception as e:
        message = str(e).strip()
        error_type = f"{type(e).__name__}: {message}" if message else type(e).__name__
        return False, "", error_type

def sanitize_filename(name):
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", name.strip())
    return cleaned.strip("_")

def format_batch_size_mb(total_mb):
    if total_mb >= 1000:
        return f"{total_mb / 1024:.2f} GB"
    return f"{total_mb:.2f} MB"

def count_glossary_matches(text, glossary):
    match_count = 0
    if glossary:
        for word in glossary:
            cleaned = word.strip()
            if len(cleaned) > 2:
                pattern = re.compile(re.escape(cleaned), re.IGNORECASE)
                match_count += len(pattern.findall(text))
    return match_count

st.set_page_config(page_title="Lean Batch Scrubber", layout="wide", page_icon="🛡️")
st.markdown(
    """
    <style>
    [data-testid="stFileUploader"] {
        border: 2px dashed #4CAF50;
        border-radius: 10px;
        padding: 20px;
        transition: all 0.3s ease;
    }
    [data-testid="stFileUploader"]:hover {
        border-color: #45a049;
    }
    </style>
    """,
    unsafe_allow_html=True,
)
st.title("🛡️ Lean Batch Scrubber")
with st.expander("⚠️ Important: What This Tool Is (and Isn't)", expanded=True):
    st.markdown(
        """
        **This is a personal project built to demonstrate what I'm learning about AI-assisted development.**

        **What it does:**
        - Removes emails, phone numbers, and first 7 lines from documents (typically headers)
        - Redacts custom terms you define in the glossary
        - Uses sequential IDs to prevent PII leakage through filenames

        **What it does NOT do:**
        - Catch all PII (addresses in body text, SSNs, non-standard phone formats, names outside headers)
        - Guarantee comprehensive anonymization
        - Replace professional data anonymization tools

        **Example output:**
        ```
        Before: Jane Doe | jane.doe@email.com | Senior Engineer at Project Apollo
        After: [IDENTITY_REDACTED] | [EMAIL] | Senior Engineer at [INTERNAL_REDACTED]
        ```

        **Built as a learning project.** I haven't stress-tested this in a real business environment.
        It's designed for preprocessing documents before LLM review, not as a complete anonymization solution.

        **Recommendation:** Start with 5-10 files, review the output, verify it meets your needs,
        then scale up. This tool works best for focused use cases where you understand what PII patterns
        you're targeting.
        """
    )

st.sidebar.title("Settings")
custom_glossary = st.sidebar.text_area(
    "Custom Redactions (Project Names):",
    value="",
    placeholder="Project Apollo\nClient Codename\nInternal Term\n(one per line)",
    help="Add company names, project codenames, or terms to redact. One per line.",
)
glossary_list = custom_glossary.split('\n')

st.sidebar.subheader("Template Management")
template_name = st.sidebar.text_input(
    "Template name",
    placeholder="Tech_Recruiting",
)
template_name_clean = template_name.strip()
sanitized_name = sanitize_filename(template_name_clean)
if template_name_clean:
    template_payload = {
        "name": template_name_clean,
        "glossary": custom_glossary,
        "max_file_size_mb": MAX_FILE_SIZE_MB,
        "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    template_json = json.dumps(template_payload, indent=2, ensure_ascii=False)
    if sanitized_name:
        template_filename = f"{sanitized_name}.json"
        st.sidebar.download_button(
            label="Download Template (JSON)",
            data=template_json,
            file_name=template_filename,
            mime="application/json",
        )
    else:
        st.sidebar.warning("Template name must include letters or numbers.")
else:
    st.sidebar.caption("Enter a template name to enable download.")

uploaded_template = st.sidebar.file_uploader(
    "Load Template (JSON)",
    type=["json"],
    key="template_uploader",
)
if uploaded_template is not None:
    try:
        template_data = json.loads(uploaded_template.getvalue().decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        st.session_state.loaded_template = None
        st.session_state.loaded_template_error = (
            "Invalid template file. Please upload a valid JSON template."
        )
    else:
        st.session_state.loaded_template = template_data
        st.session_state.loaded_template_error = None

if st.session_state.loaded_template_error:
    st.sidebar.error(st.session_state.loaded_template_error)

st.sidebar.info(
    f"Max file size: {MAX_FILE_SIZE_MB} MB. Supported types: .pdf, .docx, .odt, .txt."
)
st.sidebar.caption("Large batches (100+ files) may take time")

uploaded_files = st.file_uploader(
    "🎯 Drag & Drop Files or Click to Browse",
    accept_multiple_files=True,
    help=f"Drop multiple files here. Max {MAX_FILE_SIZE_MB}MB per file.",
)

st.caption("Drop files into the box above or click to browse from your computer.")
st.caption(f"Enforced max upload size: {MAX_FILE_SIZE_MB} MB per file.")
st.caption(f"Total batch limit: {TOTAL_BATCH_BLOCK_MB / 1024:.0f} GB.")

if st.session_state.loaded_template:
    template_data = st.session_state.loaded_template
    template_name_display = template_data.get("name", "Unnamed")
    template_created = template_data.get("created", "Unknown")
    template_max_size = template_data.get("max_file_size_mb", "Not provided")
    template_glossary = template_data.get("glossary", "")
    with st.expander("Loaded Template Preview"):
        st.markdown(f"**Name:** {template_name_display}")
        st.markdown(f"**Created:** {template_created}")
        st.markdown(f"**Max file size (MB):** {template_max_size}")
        try:
            template_max_size_int = int(template_max_size)
        except (TypeError, ValueError):
            template_max_size_int = None
        if (
            template_max_size_int is not None
            and template_max_size_int != MAX_FILE_SIZE_MB
        ):
            st.warning(
                f"Template max size ({template_max_size_int} MB) differs from current "
                f"limit ({MAX_FILE_SIZE_MB} MB)."
            )
        # Streamlit limitation: text_area values cannot be set programmatically.
        st.markdown("Copy the glossary below into the Custom Redactions field.")
        st.text_area(
            "Template Glossary",
            value=template_glossary,
            height=200,
            key="template_glossary_preview",
        )

if uploaded_files:
    st.caption(f"📎 {len(uploaded_files)} file(s) ready to process")

    total_bytes = sum(item.size for item in uploaded_files)
    total_mb = total_bytes / (1024 * 1024)
    total_display = format_batch_size_mb(total_mb)
    if total_mb > TOTAL_BATCH_BLOCK_MB:
        st.error(
            f"Total batch size {total_display} exceeds the "
            f"{TOTAL_BATCH_BLOCK_MB / 1024:.0f} GB limit. "
            "Large batches can exhaust memory during ZIP creation."
        )
        st.info(
            f"Per-file limit: {MAX_FILE_SIZE_MB} MB. "
            f"Total batch limit: {TOTAL_BATCH_BLOCK_MB / 1024:.0f} GB."
        )
        st.stop()
    elif total_mb > TOTAL_BATCH_WARN_MB:
        st.warning(
            f"Total batch size is {total_display}. Large batches may be slow or "
            "memory-intensive."
        )
        st.info(
            f"Per-file limit: {MAX_FILE_SIZE_MB} MB. "
            f"Total batch limit: {TOTAL_BATCH_BLOCK_MB / 1024:.0f} GB."
        )

    batch_signature = tuple((item.name, item.size) for item in uploaded_files)
    if st.session_state.get("batch_signature") != batch_signature:
        st.session_state.batch_signature = batch_signature
        st.session_state.approved_large_batch = False
        st.session_state.cancel_requested = False
        st.session_state.cancelled = False
        st.session_state.completed = False
        st.session_state.current_index = 0
        st.session_state.failed_files = []
        st.session_state.success_count = 0
        st.session_state.log_entries = []
        st.session_state.zip_bytes = b""
        st.session_state.start_time = None
        st.session_state.processing_active = False
        st.session_state.glossary_match_count = 0

    if len(uploaded_files) > 100 and not st.session_state.approved_large_batch:
        st.warning(
            f"⚠️ Processing {len(uploaded_files)} files. This may take several minutes."
        )
        if st.button("Proceed with batch processing"):
            st.session_state.approved_large_batch = True
            st.session_state.processing_active = True
            st.session_state.start_time = time.time()
            st.rerun()
        st.stop()

    if (
        not st.session_state.processing_active
        and not st.session_state.cancelled
        and not st.session_state.completed
    ):
        # Process one file per rerun for responsive UI and quick cancel.
        st.session_state.processing_active = True
        if st.session_state.start_time is None:
            st.session_state.start_time = time.time()

    cancel_col, progress_col = st.columns([1, 4])
    with cancel_col:
        if st.button(
            "Cancel Processing",
            disabled=not st.session_state.processing_active,
        ):
            st.session_state.cancel_requested = True

    total_files = len(uploaded_files)
    processed_count = st.session_state.current_index
    progress_value = processed_count / total_files if total_files else 0
    with progress_col:
        progress_bar = st.progress(progress_value)

    status_text = st.empty()
    eta_text = st.empty()
    build_status = st.empty()
    cancel_status = st.empty()

    context_header = "--- SANITIZED RESUME PROFILE FOR LLM INGESTION ---\n\n"

    def format_duration(seconds):
        total_seconds = max(0, int(seconds))
        minutes, secs = divmod(total_seconds, 60)
        if minutes:
            return f"{minutes}m {secs}s"
        return f"{secs}s"

    if (
        st.session_state.processing_active
        and not st.session_state.cancel_requested
        and st.session_state.current_index < total_files
    ):
        build_status.info("Building ZIP archive...")
        current_file = uploaded_files[st.session_state.current_index]
        status_text.info(
            f"Processing file {st.session_state.current_index + 1} of {total_files}..."
            f" {current_file.name}"
        )

        file_start = time.time()
        size_bytes = current_file.size
        size_mb = size_bytes / (1024 * 1024)
        file_number = str(st.session_state.current_index + 1).zfill(3)
        sanitized_filename = f"CLEAN_{file_number}.txt"
        error_reason = None
        success = False

        if size_bytes == 0:
            error_reason = "Empty file (0 bytes)"
        elif size_bytes > MAX_FILE_SIZE_MB * 1024 * 1024:
            error_reason = f"File exceeds {MAX_FILE_SIZE_MB} MB limit"
        else:
            with st.spinner(f"Processing {current_file.name}..."):
                success, raw_text, error_type = extract_text(current_file)
            if not success:
                error_reason = error_type
            else:
                st.session_state.glossary_match_count += count_glossary_matches(
                    raw_text,
                    glossary_list,
                )
                clean_text = context_header + scrub_pii_lean(raw_text, glossary_list)
                # ZIP built incrementally in memory; stored in session state across reruns.
                zip_buffer = io.BytesIO(st.session_state.zip_bytes)
                zip_buffer.seek(0)
                zip_mode = "a" if st.session_state.zip_bytes else "w"
                with zipfile.ZipFile(zip_buffer, zip_mode) as zf:
                    zf.writestr(sanitized_filename, clean_text)
                st.session_state.zip_bytes = zip_buffer.getvalue()
                st.session_state.success_count += 1

        if error_reason:
            st.session_state.failed_files.append(
                {"name": current_file.name, "error": error_reason}
            )

        file_duration = time.time() - file_start
        st.session_state.log_entries.append(
            {
                "ID": file_number,
                "Original Filename": current_file.name,
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "Size (bytes)": size_bytes,
                "Size (MB)": f"{size_mb:.2f}",
                "Status": "SUCCESS" if success else "FAILED",
                "Error Message": error_reason or "",
                "Processing Time (s)": f"{file_duration:.2f}",
            }
        )

        st.session_state.current_index += 1
        progress_bar.progress(st.session_state.current_index / total_files)

    processed_count = st.session_state.current_index
    if (
        st.session_state.cancel_requested
        and st.session_state.current_index < total_files
        and not st.session_state.cancelled
    ):
        cancel_status.warning("⏳ Cancelling after current file completes...")
    if processed_count and processed_count < total_files and st.session_state.start_time:
        elapsed = time.time() - st.session_state.start_time
        avg_per_file = elapsed / processed_count
        remaining = (total_files - processed_count) * avg_per_file
        eta_text.info(f"Estimated time remaining: {format_duration(remaining)}")

    if (
        st.session_state.cancel_requested
        and st.session_state.current_index < total_files
    ):
        # Cancel is cooperative: the current file finishes before stopping.
        st.session_state.processing_active = False
        st.session_state.cancelled = True
        st.session_state.cancel_requested = False

    if st.session_state.current_index >= total_files:
        st.session_state.processing_active = False
        st.session_state.completed = True

    if st.session_state.processing_active:
        st.rerun()

    build_status.empty()
    status_text.empty()
    eta_text.empty()

    if st.session_state.cancelled:
        st.warning(
            f"Processing cancelled after {processed_count} of {total_files} files completed."
        )
    elif st.session_state.completed:
        st.success(
            f"Finished processing {st.session_state.success_count} files. "
            f"Your glossary matched {st.session_state.glossary_match_count} instances."
        )

    cols = st.columns(3)
    cols[0].metric("Total", total_files)
    cols[1].metric("Processed", st.session_state.success_count)
    cols[2].metric("Failed", len(st.session_state.failed_files))

    if st.session_state.failed_files:
        failed_list = "\n".join(
            [f"- {item['name']}: {item['error']}" for item in st.session_state.failed_files]
        )
        st.warning(f"Some files could not be processed:\n{failed_list}")

    if st.session_state.success_count > 0:
        st.download_button(
            label=f"📥 Download {st.session_state.success_count} Sanitized Files (ZIP)",
            data=st.session_state.zip_bytes,
            file_name="sanitized_batch.zip",
            mime="application/zip",
            use_container_width=True,
        )

    if st.session_state.log_entries or st.session_state.cancelled:
        log_buffer = io.StringIO()
        log_headers = [
            "ID",
            "Original Filename",
            "Timestamp",
            "Size (bytes)",
            "Size (MB)",
            "Status",
            "Error Message",
            "Processing Time (s)",
        ]
        writer = csv.DictWriter(log_buffer, fieldnames=log_headers)
        writer.writeheader()
        writer.writerows(st.session_state.log_entries)
        if st.session_state.cancelled:
            writer.writerow(
                {
                    "ID": "",
                    "Original Filename": "",
                    "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "Size (bytes)": "",
                    "Size (MB)": "",
                    "Status": "CANCELLED",
                    "Error Message": (
                        f"User cancelled after {processed_count} of {total_files} files"
                    ),
                    "Processing Time (s)": "",
                }
            )

        log_filename = f"mapping_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        st.warning(
            "⚠️ The mapping file contains original filenames (PII). "
            "Store it separately from sanitized files. Do not share it with LLMs or "
            "external systems."
        )
        st.download_button(
            label="📋 Download Mapping File (CSV)",
            data=log_buffer.getvalue(),
            file_name=log_filename,
            mime="text/csv",
            use_container_width=True,
            help=(
                "Maps sanitized IDs to original filenames. Contains PII - store "
                "separately."
            ),
        )
