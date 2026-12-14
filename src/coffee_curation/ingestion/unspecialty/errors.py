from .resource import FailedResource


class CollectionError(Exception):
    """Base error for a failed collection attempt."""

    def __init__(self, message: str, *, resource: FailedResource) -> None:
        super().__init__(message)
        self.resource = resource


class CollectionConnectionError(CollectionError):
    """The HTTP transport failed."""


class CollectionTimeoutError(CollectionError):
    """An HTTP operation timed out."""


class CollectionHTTPError(CollectionError):
    """The server returned a non-success status."""


class InvalidJSONError(CollectionError):
    """The response was not valid UTF-8 JSON."""


class InvalidResourceError(CollectionError):
    """Required resource metadata was missing or invalid."""


class EndpointDiscoveryError(CollectionError):
    """The catalog did not identify one endpoint for the requested category."""


class DisallowedEndpointError(EndpointDiscoveryError):
    """The endpoint is outside the allowed data URLs."""


class RawDataRepositoryError(Exception):
    """Base error for local snapshot operations."""


class InvalidPathError(RawDataRepositoryError):
    """A path is unsafe or outside the allowed resource layout."""


class SnapshotNotFoundError(RawDataRepositoryError):
    """The requested staging or published snapshot does not exist."""


class SnapshotAlreadyExistsError(RawDataRepositoryError):
    """The snapshot ID is in use."""


class ResourceNotFoundError(RawDataRepositoryError):
    """No completed resource is registered for this path."""


class ResourceAlreadyExistsError(RawDataRepositoryError):
    """A file already occupies the requested resource path."""


class ManifestValidationError(RawDataRepositoryError, ValueError):
    """The manifest violates the snapshot schema."""


class ResourceIntegrityError(RawDataRepositoryError):
    """Stored files disagree with the manifest."""


class StorageError(RawDataRepositoryError):
    """A local file operation failed."""


class SnapshotFinalizationError(StorageError):
    """The snapshot could not be published."""
