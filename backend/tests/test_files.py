from backend.api.routes.files import safe_filename
from backend.api.storage import S3Storage


def test_upload_and_list(client, settings):
    response = client.post("/files", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert response.status_code == 201
    body = response.json()
    assert body["filename"] == "notes.txt"
    assert body["size_bytes"] == 5

    listed = client.get("/files").json()
    assert [f["id"] for f in listed] == [body["id"]]


def test_upload_too_large_is_rejected(client):
    big = b"x" * 2000  # the test settings allow 1024 bytes
    response = client.post("/files", files={"file": ("big.bin", big, "application/octet-stream")})
    assert response.status_code == 413


def test_path_traversal_in_filename_is_neutralised(client, settings):
    response = client.post("/files", files={"file": ("../../etc/passwd", b"data", "text/plain")})
    assert response.status_code == 201
    assert response.json()["filename"] == "passwd"
    assert ".." not in response.json()["storage_key"]


def test_safe_filename_cases():
    assert safe_filename("a b/c d.txt") == "c_d.txt"
    assert safe_filename("..\\..\\evil.sh") == "evil.sh"
    assert safe_filename("...") == "upload"
    assert safe_filename("") == "upload"


def test_s3_storage_writes_with_prefix_and_content_type():
    calls = []

    class StubClient:
        def put_object(self, **kwargs):
            calls.append(kwargs)

    storage = S3Storage("bucket", "uploads/", client=StubClient())
    key = storage.save("abc-file.txt", b"data", "text/plain")

    assert key == "uploads/abc-file.txt"
    assert calls == [
        {
            "Bucket": "bucket",
            "Key": "uploads/abc-file.txt",
            "Body": b"data",
            "ContentType": "text/plain",
        }
    ]
