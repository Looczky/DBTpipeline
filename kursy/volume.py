"""Access the NBP landing directory in Unity Catalog."""

import os
from io import BytesIO
from pathlib import PurePosixPath

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import AlreadyExists, ResourceAlreadyExists

VOLUME_DIR = PurePosixPath("/Volumes/kursy/raw/landing/nbp")


def create_client() -> WorkspaceClient:
    host = os.environ["DATABRICKS_HOST"].removeprefix("https://").rstrip("/")

    return WorkspaceClient(host=f"https://{host}", auth_type="external-browser")


def save_to_volume(
    client: WorkspaceClient,
    relative_path: PurePosixPath,
    payload: bytes,
) -> str:
    destination = VOLUME_DIR / relative_path

    client.files.create_directory(str(destination.parent))

    try:
        client.files.upload(str(destination), BytesIO(payload), overwrite=False)
    except (AlreadyExists, ResourceAlreadyExists):
        # A retry may find EUR already uploaded after a failed USD transfer.
        with client.files.download(str(destination)).contents as existing:
            if existing.read() != payload:
                raise

    return str(destination)
