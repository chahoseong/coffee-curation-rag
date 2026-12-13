class CollectionError(Exception):
    """Base error for a failed collection attempt."""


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
