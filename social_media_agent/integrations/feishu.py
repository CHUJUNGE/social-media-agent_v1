from __future__ import annotations

import json
import mimetypes
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class FeishuApiError(RuntimeError):
    pass


@dataclass(frozen=True)
class FeishuAuthClient:
    app_id: str
    app_secret: str
    api_base_url: str = "https://open.feishu.cn/open-apis"

    def get_tenant_access_token(self) -> str:
        payload = {"app_id": self.app_id, "app_secret": self.app_secret}
        data = self._request_json(
            "POST",
            "/auth/v3/tenant_access_token/internal",
            payload=payload,
        )
        token = data.get("tenant_access_token")
        if not token:
            raise FeishuApiError("Feishu auth response did not include tenant_access_token.")
        return token

    def _request_json(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        url = f"{self.api_base_url}{path}"
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            url,
            data=body,
            method=method,
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
        return _send_json_request(request)


@dataclass(frozen=True)
class FeishuBaseClient:
    app_token: str
    tenant_access_token: str
    api_base_url: str = "https://open.feishu.cn/open-apis"

    def list_tables(self) -> list[dict[str, Any]]:
        return self._get_all_pages(
            f"/bitable/v1/apps/{self.app_token}/tables",
            item_key="items",
            page_size=100,
        )

    def create_table(
        self,
        name: str,
        fields: list[dict[str, Any]] | None = None,
        default_view_name: str = "总表",
    ) -> dict[str, Any]:
        table: dict[str, Any] = {
            "name": name,
            "default_view_name": default_view_name,
        }
        if fields:
            table["fields"] = fields
        data = self._request_json(
            "POST",
            f"/bitable/v1/apps/{self.app_token}/tables",
            payload={"table": table},
        )
        table_id = data.get("data", {}).get("table_id")
        if not table_id:
            raise FeishuApiError(f"Create table returned no table_id: name={name}")
        return data.get("data", {})

    def list_fields(self, table_id: str) -> list[dict[str, Any]]:
        return self._get_all_pages(
            f"/bitable/v1/apps/{self.app_token}/tables/{table_id}/fields",
            item_key="items",
            page_size=100,
        )

    def create_field(
        self,
        table_id: str,
        field_name: str,
        field_type: int = 1,
        property_: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "field_name": field_name,
            "type": field_type,
        }
        if property_ is not None:
            payload["property"] = property_
        data = self._request_json(
            "POST",
            f"/bitable/v1/apps/{self.app_token}/tables/{table_id}/fields",
            payload=payload,
        )
        field = data.get("data", {}).get("field")
        if not field:
            raise FeishuApiError(f"Create field returned no field: table_id={table_id}")
        return field

    def list_views(self, table_id: str) -> list[dict[str, Any]]:
        return self._get_all_pages(
            f"/bitable/v1/apps/{self.app_token}/tables/{table_id}/views",
            item_key="items",
            page_size=100,
        )

    def list_records(self, table_id: str, page_size: int = 100) -> list[dict[str, Any]]:
        return self._get_all_pages(
            f"/bitable/v1/apps/{self.app_token}/tables/{table_id}/records",
            item_key="items",
            page_size=page_size,
        )

    def get_record(self, table_id: str, record_id: str) -> dict[str, Any]:
        data = self._request_json(
            "GET",
            f"/bitable/v1/apps/{self.app_token}/tables/{table_id}/records/{record_id}",
        )
        record = data.get("data", {}).get("record")
        if not record:
            raise FeishuApiError(
                f"Record not found or empty: table_id={table_id}, record_id={record_id}"
            )
        return record

    def create_record(self, table_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        data = self._request_json(
            "POST",
            f"/bitable/v1/apps/{self.app_token}/tables/{table_id}/records",
            payload={"fields": fields},
        )
        record = data.get("data", {}).get("record")
        if not record:
            raise FeishuApiError(f"Create record returned no record: table_id={table_id}")
        return record

    def update_record(
        self, table_id: str, record_id: str, fields: dict[str, Any]
    ) -> dict[str, Any]:
        data = self._request_json(
            "PUT",
            f"/bitable/v1/apps/{self.app_token}/tables/{table_id}/records/{record_id}",
            payload={"fields": fields},
        )
        record = data.get("data", {}).get("record")
        if not record:
            raise FeishuApiError(
                f"Update record returned no record: table_id={table_id}, record_id={record_id}"
            )
        return record

    def download_url(self, url: str, output_path: str | Path) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(
            url,
            method="GET",
            headers={"Authorization": f"Bearer {self.tenant_access_token}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                path.write_bytes(response.read())
        except urllib.error.HTTPError as exc:
            error_body = exc.read().decode("utf-8", errors="replace")
            raise FeishuApiError(f"HTTP {exc.code} while downloading attachment: {error_body}") from exc
        except urllib.error.URLError as exc:
            raise FeishuApiError(f"Could not download attachment: {exc.reason}") from exc
        return path

    def upload_bitable_file(self, file_path: str | Path, file_name: str | None = None) -> str:
        path = Path(file_path)
        if not path.exists():
            raise FeishuApiError(f"File does not exist: {path}")
        data = self._request_multipart(
            "POST",
            "/drive/v1/medias/upload_all",
            fields={
                "file_name": file_name or path.name,
                "parent_type": "bitable_file",
                "parent_node": self.app_token,
                "size": str(path.stat().st_size),
            },
            files={"file": path},
        )
        file_token = data.get("data", {}).get("file_token")
        if not file_token:
            raise FeishuApiError(f"Upload returned no file_token: {data}")
        return str(file_token)

    def inspect_schema(self, include_views: bool = True) -> dict[str, Any]:
        tables = []
        for table in self.list_tables():
            table_id = table.get("table_id")
            if not table_id:
                continue
            entry = {
                "table_id": table_id,
                "name": table.get("name"),
                "revision": table.get("revision"),
                "fields": self.list_fields(table_id),
            }
            if include_views:
                entry["views"] = self.list_views(table_id)
            tables.append(entry)

        return {"app_token": self.app_token, "tables": tables}

    def _get_all_pages(
        self, path: str, item_key: str, page_size: int
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page_token = ""
        while True:
            query = {"page_size": str(page_size)}
            if page_token:
                query["page_token"] = page_token
            data = self._request_json("GET", path, query=query)
            page_data = data.get("data", {})
            items.extend(page_data.get(item_key, []))
            if not page_data.get("has_more"):
                break
            page_token = page_data.get("page_token", "")
            if not page_token:
                break
        return items

    def _request_json(
        self,
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.api_base_url}{path}"
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            url,
            data=body,
            method=method,
            headers={
                "Authorization": f"Bearer {self.tenant_access_token}",
                "Content-Type": "application/json; charset=utf-8",
            },
        )
        return _send_json_request(request)

    def _request_multipart(
        self,
        method: str,
        path: str,
        fields: dict[str, str],
        files: dict[str, Path],
    ) -> dict[str, Any]:
        boundary = "----codex-feishu-boundary"
        chunks: list[bytes] = []
        for key, value in fields.items():
            chunks.append(f"--{boundary}\r\n".encode("utf-8"))
            chunks.append(
                f'Content-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode(
                    "utf-8"
                )
            )
        for key, file_path in files.items():
            mime_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
            chunks.append(f"--{boundary}\r\n".encode("utf-8"))
            chunks.append(
                (
                    f'Content-Disposition: form-data; name="{key}"; '
                    f'filename="{file_path.name}"\r\n'
                    f"Content-Type: {mime_type}\r\n\r\n"
                ).encode("utf-8")
            )
            chunks.append(file_path.read_bytes())
            chunks.append(b"\r\n")
        chunks.append(f"--{boundary}--\r\n".encode("utf-8"))

        request = urllib.request.Request(
            f"{self.api_base_url}{path}",
            data=b"".join(chunks),
            method=method,
            headers={
                "Authorization": f"Bearer {self.tenant_access_token}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
        )
        return _send_json_request(request)


def _send_json_request(request: urllib.request.Request) -> dict[str, Any]:
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        raise FeishuApiError(f"HTTP {exc.code} from Feishu: {error_body}") from exc
    except urllib.error.URLError as exc:
        raise FeishuApiError(f"Could not reach Feishu API: {exc.reason}") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise FeishuApiError(f"Feishu returned non-JSON response: {raw[:500]}") from exc

    if data.get("code") not in (0, None):
        raise FeishuApiError(f"Feishu API error {data.get('code')}: {data.get('msg')}")
    return data
