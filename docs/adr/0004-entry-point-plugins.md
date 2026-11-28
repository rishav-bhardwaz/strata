# 4. One plugin mechanism for contracts, engines and storage

Status: accepted

## Context

The toolkit has three axes of variation: which datasets exist, which engine
stores them, and where batches land. Hard-coding built-ins and offering a
separate plugin hook would leave plugins second-class.

## Decision

All three are Python entry-point groups (`strata.contracts`, `strata.engines`,
`strata.storage`). strata registers its own built-ins through them.

## Consequences

- Adding Snowflake, GCS or a new domain is a separate package; strata does not
  change.
- Discovery depends on the package being installed (editable installs count),
  which is the normal Python workflow.
- Plugin import failures are surfaced loudly as `PluginLoadError`.
