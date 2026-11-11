from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))


if "dify_plugin" not in sys.modules:
    dify_plugin_module = types.ModuleType("dify_plugin")

    class Tool:
        def __init__(self) -> None:
            self.runtime = types.SimpleNamespace(credentials={})

        def create_text_message(self, text: str) -> dict[str, str]:
            return {"type": "text", "text": text}

        def create_json_message(self, payload):  # noqa: ANN001
            return {"type": "json", "payload": payload}

    dify_plugin_module.Tool = Tool
    dify_plugin_module.Plugin = object
    dify_plugin_module.DifyPluginEnv = object
    sys.modules["dify_plugin"] = dify_plugin_module

    entities_module = types.ModuleType("dify_plugin.entities")
    sys.modules["dify_plugin.entities"] = entities_module

    tool_module = types.ModuleType("dify_plugin.entities.tool")

    class ToolInvokeMessage(dict):
        pass

    tool_module.ToolInvokeMessage = ToolInvokeMessage
    sys.modules["dify_plugin.entities.tool"] = tool_module


from tools._base import BaseKnowledgebaseTool
from tools._process_rules import load_process_rule
from tools.update_tool import UpdateTool
from tools.upload_tool import UploadTool


class DummyResponse:
    def __init__(self, payload: dict) -> None:
        self.status_code = 200
        self._payload = payload
        self.text = ""
        self.content = b""

    def json(self) -> dict:
        return self._payload


class BaseToolHarness(BaseKnowledgebaseTool):
    pass


class MetadataAwareMixin:
    def __init__(self) -> None:
        self.captured_json = None
        self.captured_files = None
        self.metadata_create_payloads: list[dict] = []
        self.metadata_update_payloads: list[dict] = []

    def _prepare_context(self, tool_parameters):  # noqa: ANN001
        return types.SimpleNamespace(
            dataset_base_url="https://example.test/v1/datasets/dataset-1",
            headers={"Authorization": "Bearer secret", "Content-Type": "application/json"},
            dataset_id="dataset-1",
            api_origin="https://example.test",
        )

    def _request(self, method, url, *, retry_on_status, **kwargs):  # noqa: ANN001
        if url.endswith("/metadata") and method == "get":
            return DummyResponse({"doc_metadata": [{"id": "meta-existing", "name": "category", "type": "string"}]})

        if url.endswith("/metadata") and method == "post":
            if kwargs.get("json", {}).get("operation_data"):
                self.metadata_update_payloads.append(kwargs["json"])
                return DummyResponse({"result": "success"})
            self.metadata_create_payloads.append(kwargs["json"])
            return DummyResponse({"id": "meta-created", "name": kwargs["json"]["name"], "type": kwargs["json"]["type"]})

        raise AssertionError(f"Unexpected request: {method} {url}")


class UpdateToolHarness(MetadataAwareMixin, UpdateTool):
    def __init__(self) -> None:
        UpdateTool.__init__(self)
        MetadataAwareMixin.__init__(self)

    def _determine_operation(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return "create", "https://example.test/v1/datasets/dataset-1/document/create-by-text", None

    def _request(self, method, url, *, retry_on_status, **kwargs):  # noqa: ANN001
        if url.endswith("/document/create-by-text"):
            self.captured_json = kwargs.get("json")
            return DummyResponse({"document": {"id": "doc-1"}})
        return MetadataAwareMixin._request(self, method, url, retry_on_status=retry_on_status, **kwargs)


class UploadToolHarness(MetadataAwareMixin, UploadTool):
    def __init__(self) -> None:
        UploadTool.__init__(self)
        MetadataAwareMixin.__init__(self)

    def _determine_operation(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return "create", "https://example.test/v1/datasets/dataset-1/document/create-by-file", None

    def _request(self, method, url, *, retry_on_status, **kwargs):  # noqa: ANN001
        if url.endswith("/document/create-by-file"):
            self.captured_files = kwargs.get("files")
            return DummyResponse({"document": {"id": "doc-2"}})
        return MetadataAwareMixin._request(self, method, url, retry_on_status=retry_on_status, **kwargs)


class DocMetadataParsingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = BaseToolHarness()

    def test_accepts_json_string_array(self) -> None:
        entries = self.tool._parse_doc_metadata_entries(
            {"doc_metadata": '[{"name":"source","type":"string","value":"portal"}]'}
        )

        self.assertEqual(entries, [{"id": None, "name": "source", "type": "string", "value": "portal"}])

    def test_accepts_object_map(self) -> None:
        entries = self.tool._parse_doc_metadata_entries({"doc_metadata": {"author": "Ada", "score": 3}})

        self.assertEqual(
            entries,
            [
                {"id": None, "name": "author", "type": None, "value": "Ada"},
                {"id": None, "name": "score", "type": None, "value": 3},
            ],
        )

    def test_rejects_invalid_json(self) -> None:
        with self.assertRaisesRegex(ValueError, "Invalid JSON format for doc_metadata"):
            self.tool._parse_doc_metadata_entries({"doc_metadata": '{"broken"'})

    def test_rejects_boolean_value(self) -> None:
        with self.assertRaisesRegex(ValueError, "cannot be a boolean"):
            self.tool._parse_doc_metadata_entries({"doc_metadata": '[{"name":"flag","value":true}]'})

    def test_ensures_dataset_metadata_fields_before_document_binding(self) -> None:
        tool = BaseToolHarness()
        created_payloads = []

        def fake_request(method, url, *, retry_on_status, **kwargs):  # noqa: ANN001
            if method == "get" and url.endswith("/metadata"):
                return DummyResponse({"doc_metadata": [{"id": "meta-existing", "name": "category", "type": "string"}]})
            if method == "post" and url.endswith("/metadata"):
                created_payloads.append(kwargs["json"])
                return DummyResponse({"id": "meta-created", "name": kwargs["json"]["name"], "type": kwargs["json"]["type"]})
            raise AssertionError(f"Unexpected request: {method} {url}")

        tool._request = fake_request  # type: ignore[method-assign]

        resolved = tool._ensure_dataset_metadata_fields(
            dataset_base_url="https://example.test/v1/datasets/dataset-1",
            headers={"Authorization": "Bearer secret"},
            metadata_entries=[
                {"id": None, "name": "category", "type": None, "value": "report"},
                {"id": None, "name": "priority", "type": "number", "value": 2},
            ],
        )

        self.assertEqual(created_payloads, [{"name": "priority", "type": "number"}])
        self.assertEqual(
            resolved,
            [
                {"id": "meta-existing", "name": "category", "type": None, "value": "report"},
                {"id": "meta-created", "name": "priority", "type": "number", "value": 2},
            ],
        )


class FilePayloadResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = BaseToolHarness()
        self.context = types.SimpleNamespace(
            headers={"Authorization": "Bearer secret"},
            api_origin="https://example.test",
        )

    def test_keeps_plain_text_content_as_utf8_bytes(self) -> None:
        file_bytes = self.tool._resolve_file_bytes({"content": "hello world"}, self.context)

        self.assertEqual(file_bytes, b"hello world")

    def test_decodes_valid_base64_content(self) -> None:
        file_bytes = self.tool._resolve_file_bytes({"content": "aGVsbG8gd29ybGQ="}, self.context)

        self.assertEqual(file_bytes, b"hello world")

    def test_decodes_data_url_base64_content(self) -> None:
        file_bytes = self.tool._resolve_file_bytes(
            {"content": "data:text/plain;base64,aGVsbG8gd29ybGQ="},
            self.context,
        )

        self.assertEqual(file_bytes, b"hello world")


class ProcessRuleValidationTests(unittest.TestCase):
    def test_accepts_complete_hierarchical_process_rule(self) -> None:
        process_rule = load_process_rule(
            """
            {
              "mode": "hierarchical",
              "rules": {
                "pre_processing_rules": [
                  {"id": "remove_extra_spaces", "enabled": true},
                  {"id": "remove_urls_emails", "enabled": false}
                ],
                "segmentation": {
                  "separator": "\\n\\n",
                  "max_tokens": 1024,
                  "chunk_overlap": 0
                },
                "parent_mode": "paragraph",
                "subchunk_segmentation": {
                  "separator": "\\n",
                  "max_tokens": 256,
                  "chunk_overlap": 0
                }
              }
            }
            """
        )

        self.assertEqual(process_rule["mode"], "hierarchical")
        self.assertEqual(process_rule["rules"]["parent_mode"], "paragraph")
        self.assertEqual(process_rule["rules"]["subchunk_segmentation"]["max_tokens"], 256)

    def test_rejects_hierarchical_process_rule_without_subchunk_segmentation(self) -> None:
        with self.assertRaisesRegex(ValueError, "subchunk_segmentation is required"):
            load_process_rule(
                """
                {
                  "mode": "hierarchical",
                  "rules": {
                    "pre_processing_rules": [
                      {"id": "remove_extra_spaces", "enabled": true}
                    ],
                    "segmentation": {
                      "separator": "\\n\\n",
                      "max_tokens": 1024
                    },
                    "parent_mode": "paragraph"
                  }
                }
                """
            )

    def test_rejects_hierarchical_process_rule_with_invalid_parent_mode(self) -> None:
        with self.assertRaisesRegex(ValueError, "parent_mode must be one of"):
            load_process_rule(
                """
                {
                  "mode": "hierarchical",
                  "rules": {
                    "pre_processing_rules": [
                      {"id": "remove_extra_spaces", "enabled": true}
                    ],
                    "segmentation": {
                      "separator": "\\n\\n",
                      "max_tokens": 1024
                    },
                    "parent_mode": "full_doc",
                    "subchunk_segmentation": {
                      "separator": "\\n",
                      "max_tokens": 256
                    }
                  }
                }
                """
            )


class UpdateToolMetadataFlowTests(unittest.TestCase):
    def test_updates_document_metadata_after_text_upload(self) -> None:
        tool = UpdateToolHarness()

        list(
            tool._invoke(
                {
                    "dataset_id": "dataset-1",
                    "name": "Weekly Report",
                    "text": "hello",
                    "indexing_technique": "high_quality",
                    "process_rule": '{"mode":"automatic"}',
                    "doc_metadata": '[{"name":"category","value":"report"},{"name":"priority","type":"number","value":2}]',
                }
            )
        )

        self.assertNotIn("doc_metadata", tool.captured_json)
        self.assertEqual(tool.metadata_create_payloads, [{"name": "priority", "type": "number"}])
        self.assertEqual(
            tool.metadata_update_payloads,
            [
                {
                    "operation_data": [
                        {
                            "document_id": "doc-1",
                            "metadata_list": [
                                {"id": "meta-existing", "name": "category", "value": "report"},
                                {"id": "meta-created", "name": "priority", "value": 2},
                            ],
                            "partial_update": True,
                        }
                    ]
                }
            ],
        )

    def test_requires_type_for_new_null_field(self) -> None:
        tool = UpdateToolHarness()

        with self.assertRaisesRegex(ValueError, "requires a type"):
            list(
                tool._invoke(
                    {
                        "dataset_id": "dataset-1",
                        "name": "Weekly Report",
                        "text": "hello",
                        "indexing_technique": "high_quality",
                        "process_rule": '{"mode":"automatic"}',
                        "doc_metadata": '[{"name":"owner","value":null}]',
                    }
                )
            )


class UploadToolMetadataFlowTests(unittest.TestCase):
    def test_updates_document_metadata_after_file_upload(self) -> None:
        tool = UploadToolHarness()

        list(
            tool._invoke(
                {
                    "dataset_id": "dataset-1",
                    "name": "Customer Policy",
                    "file": {"filename": "policy.pdf", "content": "hello"},
                    "indexing_technique": "high_quality",
                    "process_rule": '{"mode":"automatic"}',
                    "doc_metadata": '{"source":"portal","priority":2}',
                }
            )
        )

        multipart_data = tool.captured_files["data"][1]
        self.assertNotIn("doc_metadata", multipart_data)
        self.assertEqual(
            tool.metadata_create_payloads,
            [
                {"name": "source", "type": "string"},
                {"name": "priority", "type": "number"},
            ],
        )
        self.assertEqual(tool.metadata_update_payloads[0]["operation_data"][0]["document_id"], "doc-2")

    def test_preserves_filename_fallback_when_name_missing(self) -> None:
        tool = UploadToolHarness()

        list(
            tool._invoke(
                {
                    "dataset_id": "dataset-1",
                    "file": {"filename": "policy.pdf", "content": "hello"},
                    "indexing_technique": "high_quality",
                    "process_rule": '{"mode":"automatic"}',
                }
            )
        )

        self.assertEqual(tool.captured_files["file"][0], "policy.pdf")
        self.assertEqual(tool.metadata_update_payloads, [])


class DocumentSelectionTests(unittest.TestCase):
    def test_ignores_unavailable_document_when_matching_by_name(self) -> None:
        tool = BaseToolHarness()
        responses = [
            DummyResponse(
                {
                    "data": [
                        {
                            "id": "doc-processing",
                            "name": "Customer Policy",
                            "display_status": "indexing",
                            "enabled": True,
                            "archived": False,
                        },
                        {
                            "id": "doc-available",
                            "name": "Customer Policy",
                            "display_status": "available",
                            "enabled": True,
                            "archived": False,
                        },
                    ]
                }
            )
        ]

        def fake_request(method, url, *, retry_on_status, **kwargs):  # noqa: ANN001
            self.assertEqual(method, "get")
            self.assertTrue(url.endswith("/documents"))
            self.assertEqual(kwargs["params"]["keyword"], "Customer Policy")
            return responses.pop(0)

        tool._request = fake_request  # type: ignore[method-assign]

        document_id = tool._find_document_id_by_name(
            "https://example.test/v1/datasets/dataset-1",
            {"Authorization": "Bearer secret"},
            "Customer Policy",
        )

        self.assertEqual(document_id, "doc-available")


if __name__ == "__main__":
    unittest.main()
