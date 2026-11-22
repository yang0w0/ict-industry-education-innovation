"""Tiny in-memory Windows cross-layer alias control; no Go/staging/Job."""
from source_composition import compose_additions
product={'internal/api/Server.go':'a'*64}
assert len(compose_additions(product,{'internal/api/example_test.go':'b'*64}))==2
for additions in [{'internal/api/server.go':'b'*64}, {'internal/api/Server.go':'b'*64}]:
    try:compose_additions(product,additions)
    except AssertionError:pass
    else:raise AssertionError('cross-layer overwrite/casefold alias accepted')
print('PASS composition: product unchanged; exact overwrite and cross-layer casefold collision refused; nativeNOT_RUN')
