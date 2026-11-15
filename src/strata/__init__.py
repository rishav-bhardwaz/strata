"""strata - a contract-first warehouse toolkit.

The package is split into layers that only depend downwards:

    contracts  ->  storage  ->  sdk  ->  engine  ->  loader  ->  ops  ->  cli/runtime

Producers (for example `trawl`) import only `strata.contracts` and `strata.sdk`;
everything below the SDK is the warehouse's own business.
"""

__version__ = "0.1.0"
