# Offline gold-preservation selection amendment

Original Recall-only technical PASS EF64 is preserved byte-for-byte. Native search observations are unchanged and no HTTP was sent.

The Recall>=0.99 threshold remains unchanged. The final rule additionally requires no extra gold-intent loss against the same exact oracle. EF64 covers58/64 and EF128 covers59/64 versus exact60/64, so both are excluded. The smallest measured positive EF satisfying both conditions is EF256: mean Recall@20=0.9984375 and gold60/64, with zero additional ANN gold losses.

Four gold intents remain outside exact Top20 in this enlarged bank; choosing EF256 does not resolve that bank competition. This decision uses only the64 exposed old calibration vectors and makes no global-optimum, heldout, or final pipeline-quality claim.
