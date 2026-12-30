from goa_runtime.limits import WriteThrottle


class AccountCreateThrottle(WriteThrottle):
    scope = "account_create"


class AccountUpdateThrottle(WriteThrottle):
    scope = "account_update"
