# Infer historical symbol metadata from archive names

The archive retains directories for delisted symbols that a current exchangeInfo response
can omit. Datatool therefore classifies the names returned by the archive locally, without
a second request or a dependency on a live trading API. The original directory name stays
on the record so callers can use it for file discovery.

Names can be ambiguous. Spot and USDⓈ-M inference try the longest quote suffix first
(`XRPRLUSD` has quote `RLUSD`). An exchangeInfo-backed exception handles cases such as
`ADAEUR`, whose base is `ADA` and quote is `EUR`. Unknown names remain visible as inference
failures. The price of historical coverage is maintaining these rules and checking them
against both the archive and current exchange metadata. See the [live checks](../testing.md#live-checks).
