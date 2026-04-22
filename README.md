# knowledgebase_update

**Author:** r3-yamauchi  
**Version:** 0.0.7  
**Type:** tool

English | [Japanese](https://github.com/r3-yamauchi/dify-knowledgebase-update-plugin/blob/main/readme/README_ja_JP.md)

## Description

`knowledgebase_update` adds two focused tools to your Dify workspace: `Upload Text as KB Document` (`update`) and `Upload File as KB Document` (`upload`). They let you register documents in a knowledge base dataset without writing HTTP requests. Both tools wrap Dify's knowledge APIs, handling validation, UPSERT behaviour, optional document metadata management, and chunking configuration for you.

The source code of this plugin is available in the [GitHub repository](https://github.com/r3-yamauchi/dify-knowledgebase-update-plugin).

[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/r3-yamauchi/dify-knowledgebase-update-plugin)

## Features

- Maintain a text-first `Upload Text as KB Document` tool (`update`) that automatically chooses between `create-by-text` and `update-by-text`.
- Provide an `Upload File as KB Document` tool (`upload`) that accepts Dify File objects, base64 strings, or downloadable URLs and invokes the file-based APIs.
- Target documents by ID with the optional `document_id` parameter, ensuring updates land on the intended record.
- Perform document UPSERTs by searching for matching names before issuing updates.
- Share validation of indexing options and `process_rule` JSON across both tools for consistent behaviour.
- Manage optional document metadata after upload by calling Dify's metadata APIs to create missing fields and assign values to the uploaded document.
- Enforce compatible chunking and language combinations so that Q&A mode always includes a language hint.
- Surface clear error hints for common HTTP responses and log each operation outcome for auditability.
- Honour document names: when `name` is provided it is stored and used (case-insensitively) to find existing documents even when `document_id` is omitted.
- Centralise credential handling via provider settings (`api_uri`, `api_secret`) so workflows stay tidy.
- Emit both a human-readable summary and a JSON payload that surfaces the resulting `document_id` for downstream steps.

## Prerequisites

- Dify SaaS or self-hosted instance with plugin support enabled
- API Secret with permission to manage the target knowledge base dataset
- Dataset ID for the destination knowledge base

## Installation & Setup

1. Install the plugin from the Dify Marketplace or upload this package manually.  
2. In the provider settings, supply:
   - **API URI** – e.g. `https://api.dify.ai/v1` for SaaS  
   - **API Secret** – knowledge-base API key created in the target dataset  
   - *(Optional)* **Timeout (seconds)** – overrides the default 30-second HTTP timeout  
   - *(Optional)* **Retry Attempts** – number of retries for network errors or 5xx responses (default 0)
3. Add either the `update` or `upload` tool node to a workflow and configure the parameters described below.

## Tool Parameters

The plugin ships two tools that share the same validation and UPSERT logic:

- `Upload Text as KB Document` (`update`): accepts raw text and calls Dify's `/document/create-by-text` or `/documents/{id}/update-by-text`.  
- `Upload File as KB Document` (`upload`): accepts file inputs and calls `/document/create-by-file` or `/documents/{id}/update-by-file`.

### `Upload Text as KB Document` (`update`)

| Parameter | Required | Default | Description |
| --- | --- | --- | --- |
| `dataset_id` | ✅ | – | Target dataset ID in the knowledge base. |
| `document_id` | ❌ | – | Existing document identifier used to update directly; validated before the request is sent. |
| `name` | ✅ (unless `document_id` is provided) | – | Document name applied to the record and used to resolve UPSERTs when no `document_id` is given (case-insensitive). |
| `text` | ✅ | – | Raw text content that will be indexed. |
| `indexing_technique` | ✅ | `high_quality` | Indexing quality mode (`high_quality` or `economy`). |
| `doc_form` | ❌ | – | Chunking strategy (`text_model`, `hierarchical_model`, or `qa_model`). |
| `doc_language` | ❌ | – | Document language hint. Required when `doc_form` is `qa_model`; otherwise must be omitted. |
| `process_rule` | ✅ | `{"mode": "automatic"}` | JSON string describing preprocessing and segmentation. In `hierarchical` mode, include `rules.parent_mode` and `rules.subchunk_segmentation`. |
| `doc_metadata` | ❌ | – | Optional JSON string describing metadata entries. The plugin ensures fields exist via Dify's metadata API, then assigns values to the created/updated document. |
| `timeout_seconds` | ❌ | – | Per-tool timeout in seconds; falls back to the provider value when omitted. |
| `retry_attempts` | ❌ | – | Per-tool retry count for network errors and 5xx responses; defaults to the provider setting. |

If `name` is omitted for the file tool and no filename can be derived from the file payload, the tool raises an error.

### `Upload File as KB Document` (`upload`)

| Parameter | Required | Default | Description |
| --- | --- | --- | --- |
| `dataset_id` | ✅ | – | Target dataset ID in the knowledge base. |
| `document_id` | ❌ | – | Existing document identifier used to update directly; validated before the request is sent. |
| `name` | ❌ | – | Document name applied when creating or updating; also used to locate existing records when `document_id` is omitted (case-insensitive). The uploaded multipart filename mirrors this value—if the name has no extension, the original file extension is appended. Falls back to the uploaded filename when blank. |
| `file` | ✅ | – | Dify file object or compatible file payload. The original file name is reused when `name` is empty. |
| `indexing_technique` | ✅ | `high_quality` | Indexing quality mode (`high_quality` or `economy`). |
| `doc_form` | ❌ | – | Chunking strategy (`text_model`, `hierarchical_model`, or `qa_model`). |
| `doc_language` | ❌ | – | Document language hint. Required when `doc_form` is `qa_model`; otherwise must be omitted. |
| `process_rule` | ✅ | `{"mode": "automatic"}` | JSON string describing preprocessing and segmentation. In `hierarchical` mode, include `rules.parent_mode` and `rules.subchunk_segmentation`. |
| `doc_metadata` | ❌ | – | Optional JSON string describing metadata entries. The plugin ensures fields exist via Dify's metadata API, then assigns values to the created/updated document. |
| `timeout_seconds` | ❌ | – | Per-tool timeout in seconds; falls back to the provider value when omitted. |
| `retry_attempts` | ❌ | – | Per-tool retry count for network errors and 5xx responses; defaults to the provider setting. |


## Processing Flow

1. Read `api_uri` / `api_secret` from provider credentials and assert `dataset_id` is present in tool parameters.  
2. Validate required content inputs (`text` for `update`, `file` for `upload`).  
3. Parse `process_rule` and `doc_metadata` JSON inputs; verify mode-specific requirements for chunking.  
4. If `document_id` is provided, update the document directly; otherwise look up by `name` (case-insensitive) to decide whether to update or create. When `name` has no extension, the source file extension is appended before uploading so Dify receives a valid filename.  
5. Call the corresponding Dify endpoint (`create-by-text` / `update-by-text` or `create-by-file` / `update-by-file`) with the prepared payload.  
6. If `doc_metadata` is present, call Dify metadata APIs to create missing metadata fields and assign values to the created/updated document.  
7. Return the JSON response with helpful defaults (`operation`, fallback `document.id` when absent).

## Parent-Child Chunking

For `doc_form: "hierarchical_model"`, Dify expects a full hierarchical `process_rule`. A payload that only defines `segmentation` is not sufficient: `parent_mode` and `subchunk_segmentation` are also required for child chunks to be generated.

```json
{
  "mode": "hierarchical",
  "rules": {
    "pre_processing_rules": [
      { "id": "remove_extra_spaces", "enabled": true },
      { "id": "remove_urls_emails", "enabled": false }
    ],
    "segmentation": {
      "separator": "\n\n",
      "max_tokens": 1024,
      "chunk_overlap": 0
    },
    "parent_mode": "paragraph",
    "subchunk_segmentation": {
      "separator": "\n",
      "max_tokens": 256,
      "chunk_overlap": 0
    }
  }
}
```

Supported `parent_mode` values are `paragraph` and `full-doc`, matching Dify's backend contract.

## Usage Example

```yaml
nodes:
  - type: file_input
    name: pdf_input
    config:
      file_type: pdf

  - type: tool
    name: upload_to_kb
    tool: upload
    parameters:
      dataset_id: "550e8400-e29b-41d4-a716-446655440000"
      file: "{{pdf_input}}"
      name: "Customer Policy"
      indexing_technique: "high_quality"
      process_rule: '{"mode": "automatic"}'
      doc_metadata: '[{"name":"source","type":"string","value":"portal"},{"name":"priority","type":"number","value":2}]'
```

```yaml
nodes:
  - type: tool
    name: update_summary
    tool: update
    parameters:
      dataset_id: "550e8400-e29b-41d4-a716-446655440000"
      name: "Weekly Report"
      text: "{{workflow.outputs.summary}}"
      indexing_technique: "economy"
      process_rule: '{"mode": "automatic"}'
      doc_metadata: '[{"name":"category","type":"string","value":"report"},{"name":"period","type":"string","value":"weekly"}]'
```

The tool returns the JSON payload produced by Dify, including the detected `operation` and `document.id`.

## Troubleshooting

- **Missing credentials** – Ensure both `api_uri` and `api_secret` are configured on the provider before running workflows.  
- **Required content missing** – `update` needs `text`, while `upload` needs `file`.  
- **Document name is required** – The `update` tool always needs `name`; the `upload` tool can infer it from the file metadata when omitted.  
- **Document ID not found** – When `document_id` is provided but the dataset does not contain it, the tool raises an error before sending the update.  
- **Invalid JSON format for process_rule** – Check quoting/escaping; the plugin expects a valid JSON string.  
- **Invalid process_rule: Process rule subchunk_segmentation ...** – In Parent-Child mode, provide both `parent_mode` and `subchunk_segmentation`; otherwise Dify can create the document without producing child chunks.  
- **Invalid JSON format for doc_metadata** – This parameter must contain valid JSON when passed as a string.  
- **Missing metadata type for a new field** – If a metadata field does not already exist in the dataset and its type cannot be inferred from the provided value, include `"type": "string"`, `"number"`, or `"time"` in the entry.  
- **Failed to create/update document: ...** – Review the Dify response for details (e.g. dataset ID mismatch, file too large, permission error).
- **Failed to list/create/update metadata** – Ensure the API key can manage knowledge base metadata and that the metadata payload matches Dify's field types.  
- **doc_language can only be provided when doc_form is set to qa_model** – Adjust the chunking mode or remove the language hint.  
- **HTTP 401/403/404** – The plugin now adds hints to these errors; verify credentials, permissions, or dataset IDs according to the message.
- **Request rejected: Verify payload fields and formats** – Ensure the uploaded filename includes a valid extension. The tool appends the original file's extension when `name` omits it; double-check that the provided name or the source file includes one.  

`doc_metadata` accepts either:
- an array of entries like `[{"name":"author","type":"string","value":"Ada"}]`
- an object map like `{"author":"Ada","score":3}` when the corresponding metadata fields already exist, or when the plugin can infer the type from the value (`string` or `number`)

## Privacy Policy

### Data Handling

This plugin processes the following data:

1. **PDF Files**: various file types uploaded by users are sent to the knowledge base via the Dify API
2. **API Credentials**: API URI stored in plugin settings and API Secret supplied per tool invocation are used for authenticating requests to the Dify API
3. **Knowledge Base ID**: Dataset ID specified as a tool parameter is used to identify the upload destination

### Data Storage

- The plugin does not store data locally
- All data is sent to the specified knowledge base via the Dify API
- API URI is managed by Dify's plugin system. API secrets should be injected at runtime through Dify workflows or environment secrets so they are not persisted with the provider configuration.

### Security

- API communications are encrypted via HTTPS
- API secrets are not stored by the provider; inject them via secure workflow variables or environment secrets at execution time.

### Third-Party Disclosure

This plugin does not send data to any third parties other than the Dify API endpoint specified by the user.

## License

This project is released under the [MIT License](LICENSE).
