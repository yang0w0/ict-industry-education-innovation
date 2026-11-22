# V7 mathematical grammar draft

Four bounded AST domains reuse the existing facts and renderer contract.

- length_conversion: exactly one physical length entity; a given quantity binds value/source_unit, a representation request binds target_unit. Representation changes preserve the physical quantity. Conditional `若改用 unit` is accepted only as the complete representation-request construction, never as a free conditional filler.
- rectangle: exactly one ideal rectangle entity; labeled length/width or an explicitly adjacent pair binds two positive physical dimensions; an unlabeled two-side pair requires provably different physical lengths. Requested area/perimeter/diagonal_squared operators form a set of size one. One complete traversal of the boundary denotes perimeter; any other count remains semantic and unsupported.
- inventory: current stock and desired after-replenishment stock are distinct temporal roles. A bare total/current total is not a desired goal. Only a goal/request/need predicate or explicitly future replenishment outcome can introduce target. The request is the target deficit, not arrival accumulation.
- volume_ratio: two explicit color entities, exact ratio equation, one known quantity and one different requested role. A multiplier implies coefficient one only for the unscaled side of an explicit equality. Bare >=/达到 is not equality. Every additional color mention must be a given/rule/request argument; unique-entity reference cannot resolve two pigments.

All accepted clauses must consume their tokens through grammar productions. No familiar-word residue allowance. Unknown conditions, extra entities/targets, untyped numerals/units, unbound role terms, and changed output contracts remain rejected. Repeated requests for the same typed target are idempotent; different typed targets conflict. Pure syntax is owned only where the production permits it.
