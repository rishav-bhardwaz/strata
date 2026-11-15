"""Every exception strata raises on purpose derives from `StrataError`, so a
caller can tell "strata refused this" apart from a bug."""


class StrataError(Exception):
    """Base class for all deliberate strata failures."""


class PluginLoadError(StrataError):
    """An entry-point plugin could not be imported or had the wrong shape."""


class ContractDefinitionError(StrataError):
    """A contract class is malformed (bad name, unknown key field, ...)."""


class UnknownContractError(StrataError, LookupError):
    """No contract is registered under the requested name/version."""


class CompatibilityError(StrataError):
    """A published contract was changed in a backwards-incompatible way."""


class StorageError(StrataError):
    """A storage backend failed or was given an invalid key."""


class SchemaEvolutionError(StrataError):
    """A raw table cannot be evolved to match its contract without data loss."""


class EngineError(StrataError):
    """A warehouse engine is unknown or misconfigured."""
