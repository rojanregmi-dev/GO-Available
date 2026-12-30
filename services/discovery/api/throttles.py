from goa_runtime.limits import WriteThrottle


class ListingWriteThrottle(WriteThrottle):
    scope = "discovery_write"
