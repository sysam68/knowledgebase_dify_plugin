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


class UpdateToolHarness(UpdateTool):
    def __init__(self) -> None:
        super().__init__()
        self.captured_json = None

    def _prepare_context(self, tool_parameters):  # noqa: ANN001
        return types.SimpleNamespace(
            dataset_base_url="https://example.test/v1/datasets/dataset-1",
            headers={"Authorization": "Bearer secret", "Content-Type": "application/json"},
            dataset_id="dataset-1",
            api_origin="https://example.test",
        )

    def _determine_operation(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return "create", "https://example.test/v1/datasets/dataset-1/document/create-by-text", None

    def _request(self, method, url, *, retry_on_status, **kwargs):  # noqa: ANN001
        self.captured_json = kwargs.get("json")
        return DummyResponse({"document": {"id": "doc-1"}})


class UploadToolHarness(UploadTool):
    def __init__(self) -> None:
        super().__init__()
        self.captured_files = None

    def _prepare_context(self, tool_parameters):  # noqa: ANN001
        return types.SimpleNamespace(
            dataset_base_url="https://example.test/v1/datasets/dataset-1",
            headers={"Authorization": "Bearer secret", "Content-Type": "application/json"},
            dataset_id="dataset-1",
            api_origin="https://example.test",
        )

    def _determine_operation(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return "create", "https://example.test/v1/datasets/dataset-1/document/create-by-file", None

    def _request(self, method, url, *, retry_on_status, **kwargs):  # noqa: ANN001
        self.captured_files = kwargs.get("files")
        return DummyResponse({"document": {"id": "doc-2"}})


class OptionalJsonParameterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = BaseToolHarness()

    def test_accepts_json_string(self) -> None:
        parsed = self.tool._parse_optional_json_parameter(
            '[{"name":"source","value":"portal"}]',
            parameter_name="doc_metadata",
        )

        self.assertEqual(parsed, [{"name": "source", "value": "portal"}])

    def test_accepts_runtime_object(self) -> None:
        parsed = self.tool._parse_optional_json_parameter(
            {"type": "link", "url": "https://example.test/file"},
            parameter_name="attachment",
        )

        self.assertEqual(parsed, {"type": "link", "url": "https://example.test/file"})

    def test_rejects_invalid_json(self) -> None:
        with self.assertRaisesRegex(ValueError, "Invalid JSON format for attachment"):
            self.tool._parse_optional_json_parameter('{"broken"', parameter_name="attachment")

    def test_omits_empty_optional_fields(self) -> None:
        fields = self.tool._build_optional_document_fields({"doc_metadata": "", "attachment": None})

        self.assertEqual(fields, {})


class UpdateToolPayloadTests(unittest.TestCase):
    def test_includes_optional_fields_in_json_payload(self) -> None:
        tool = UpdateToolHarness()

        list(
            tool._invoke(
                {
                    "dataset_id": "dataset-1",
                    "name": "Weekly Report",
                    "text": "hello",
                    "indexing_technique": "high_quality",
                    "process_rule": '{"mode":"automatic"}',
                    "doc_metadata": '[{"name":"category","value":"report"}]',
                    "attachment": '{"type":"link","url":"https://example.test/report"}',
                }
            )
        )

        self.assertIsNotNone(tool.captured_json)
        self.assertEqual(tool.captured_json["doc_metadata"], [{"name": "category", "value": "report"}])
        self.assertEqual(
            tool.captured_json["attachment"],
            {"type": "link", "url": "https://example.test/report"},
        )

    def test_leaves_optional_fields_out_when_absent(self) -> None:
        tool = UpdateToolHarness()

        list(
            tool._invoke(
                {
                    "dataset_id": "dataset-1",
                    "name": "Weekly Report",
                    "text": "hello",
                    "indexing_technique": "high_quality",
                    "process_rule": '{"mode":"automatic"}',
                }
            )
        )

        self.assertNotIn("doc_metadata", tool.captured_json)
        self.assertNotIn("attachment", tool.captured_json)


class UploadToolPayloadTests(unittest.TestCase):
    def test_includes_optional_fields_in_multipart_payload(self) -> None:
        tool = UploadToolHarness()

        list(
            tool._invoke(
                {
                    "dataset_id": "dataset-1",
                    "name": "Customer Policy",
                    "file": {"filename": "policy.pdf", "content": "hello"},
                    "indexing_technique": "high_quality",
                    "process_rule": '{"mode":"automatic"}',
                    "doc_metadata": '[{"name":"source","value":"portal"}]',
                    "attachment": '{"type":"file","id":"att-1"}',
                }
            )
        )

        self.assertIsNotNone(tool.captured_files)
        multipart_data = tool.captured_files["data"][1]
        self.assertIn('"doc_metadata": [{"name": "source", "value": "portal"}]', multipart_data)
        self.assertIn('"attachment": {"type": "file", "id": "att-1"}', multipart_data)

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


if __name__ == "__main__":
    unittest.main()
