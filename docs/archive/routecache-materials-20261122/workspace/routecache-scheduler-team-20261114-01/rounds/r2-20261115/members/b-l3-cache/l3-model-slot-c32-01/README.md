# M8 model-slot C32 private pair

Reuses the sealed full-M8 C32 720s runner. P0 is root-qualified 3b63; P1 is c346 with only two M8 slot-lifetime runtime files. Both arms use reranker batch_threads4 and fresh r2ls320/r2ls321. Original protocol, quality, analyzer, startup/tails and cleanup remain unchanged.

Offline: frozen Python with `-B -m unittest -v test_e2e.py`, then `-B build_bindings.py`. Full asset rehash and native work require a new root ticket.

Entry after root review/ticket only:

`python -B bounded_c32.py --execute --ticket <NEW_TICKET> --owner-thread <OWNER> --bindings bindings.json`

Action: `R2_L3_MODEL_SLOT_C32_PAIR`. Expected gateway binding is in each arm receipt; actual spawn argv/original-handle identity is linked in the existing owned registry. Data and all failures are retained. Gain remains UNKNOWN.
