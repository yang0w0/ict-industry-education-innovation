"""Apply only explicit M8 diagnostic edits to the new canonical891 private tree."""
from pathlib import Path
import hashlib,json

ROOT=Path(__file__).resolve().parent
SRC=ROOT/'source'
def edit(path,changes):
 raw=path.read_bytes();nl='\r\n' if b'\r\n' in raw else '\n';text=raw.decode().replace('\r\n','\n')
 for before,after in changes:
  assert text.count(before)==1,(str(path),before[:100],text.count(before))
  text=text.replace(before,after,1)
 path.write_bytes(text.replace('\n',nl).encode())

go=SRC/'internal/cache/semantic.go'
edit(go,[
 ('event := map[string]any{"stage": stage}\n\tfor k, v := range fields {',
  'if len(t.Stages) >= semanticDiagnosticWireLimit {\n\t\tif len(t.Stages) > 0 { t.Stages[len(t.Stages)-1]["truncated"] = true }; return\n\t}\n\tevent := map[string]any{"stage": stage, "diagnostic_version": 2}\n\tfor k, v := range semanticDiagnosticFields(fields) {'),
 ('taskContextFree bool\n','taskContextFree bool\n\tdiagnostic *SemanticTrace\n\tdiagnosticPath string\n'),
 ('trace := in.Diagnostic\n','trace := in.Diagnostic\n\tif trace != nil { defer func() { trace.Add("lookup_return", map[string]any{"observed": true, "hit": result.Hit, "reason": result.Reason, "failed": result.Failed, "timed_out": result.TimedOut}) }() }\n'),
 ('targets := semanticTargetMemo{query: q}',
  'q.diagnostic = trace\n\tif trace != nil { trace.Add("query_scopes", map[string]any{"query_scope_values": semanticEvidenceScopes(q), "slots_sha256": semanticDiagnosticDigest(q.Slots), "session_sha256": semanticDiagnosticDigest(q.Session), "evidence_sha256": semanticDiagnosticDigest(q.Evidence), "session_empty": q.Session == "", "evidence_empty": q.Evidence == "", "task_context_free": q.taskContextFree}) }\n\ttargets := semanticTargetMemo{query: q}'),
 ('if reuseEnforce {\n\t\tresult = s.evaluateReuse',
  'q.diagnosticPath = "normal"\n\tif reuseEnforce { q.diagnosticPath = "reuse_enforce" }\n\tif trace != nil { trace.Add("lookup_branch", map[string]any{"path": q.diagnosticPath, "observed": true}) }\n\tif reuseEnforce {\n\t\tresult = s.evaluateReuse'),
 ('for _, p := range out.Result.Points {\n\t\te, ok := qdrantEntry(p.Payload)\n',
  'var diagnosticRows []map[string]any\n\tfor rank, p := range out.Result.Points {\n\t\te, ok := qdrantEntry(p.Payload)\n\t\tif q.diagnostic != nil { diagnosticRows = append(diagnosticRows, semanticDiagnosticCandidate(q, e, p.ID, rank+1, ok, now)) }\n'),
 ('\t\tresult.Items = append(result.Items, e)\n\t}\n\treturn result, nil\n',
  '\t\tresult.Items = append(result.Items, e)\n\t}\n\tsemanticDiagnosticSearch(q, diagnosticRows, "server_response_order", now)\n\treturn result, nil\n'),
 ('out := semanticSearchOutcome{Items: make([]semanticEntry, 0, limit)}\n\tfor id, e := range s.items {',
  'out := semanticSearchOutcome{Items: make([]semanticEntry, 0, limit)}\n\tvar diagnosticRows []map[string]any\n\tfor id, e := range s.items {\n\t\tif q.diagnostic != nil && (allow == nil || func() bool { _, ok := allow[id]; return ok }()) { diagnosticRows = append(diagnosticRows, semanticDiagnosticCandidate(q, e, id, 0, true, now)) }'),
 ('out.Items = append(out.Items, cloneSemanticEntry(e))\n\t}\n\treturn out, nil',
  'out.Items = append(out.Items, cloneSemanticEntry(e))\n\t}\n\tsemanticDiagnosticSearch(q, diagnosticRows, "memory_iteration_not_ANN_rank", now)\n\treturn out, nil'),
])
reuse=SRC/'internal/cache/semantic_reuse_shadow.go'
edit(reuse,[
 ('if r == nil || q.Question == "" {\n\t\treturn miss','if r == nil || q.Question == "" {\n\t\tsemanticDiagnosticReject(trace, "missing_reuse_or_question")\n\t\treturn miss'),
 ('if _, proved := semanticClosedTaskProjection(q); proved {\n\t\treturn miss','if _, proved := semanticClosedTaskProjection(q); proved {\n\t\tsemanticDiagnosticReject(trace, "known_closed_task")\n\t\treturn miss'),
 ('if q.Slots[string(slotTaskRelation)] != "?" {\n\t\treturn miss','if q.Slots[string(slotTaskRelation)] != "?" {\n\t\tsemanticDiagnosticReject(trace, "known_task_relation")\n\t\treturn miss'),
 ('if !q.taskContextFree || q.Evidence != "" || q.Session != "" {\n','if !q.taskContextFree || q.Evidence != "" || q.Session != "" {\n\t\tsemanticDiagnosticReject(trace, "context_or_NoContext_proof")\n'),
 ('if !semanticSplitTaskOutput(q.Question).Valid {\n','if !semanticSplitTaskOutput(q.Question).Valid {\n\t\tsemanticDiagnosticReject(trace, "output_contract")\n'),
 ('ctx, finish, ok := r.begin(queryParent)\n\tif !ok {\n\t\treturn miss','ctx, finish, ok := r.begin(queryParent)\n\tif !ok {\n\t\tsemanticDiagnosticReject(trace, "reuse_begin_subgate_UNKNOWN")\n\t\treturn miss'),
 ('release, ok := s.admitStage2(ctx)\n','var diagnosticAdmission *SemanticAdmissionObservation\n\t\tif trace != nil { diagnosticAdmission = &SemanticAdmissionObservation{} }\n\t\trelease, ok := s.admitStage2Observed(ctx, diagnosticAdmission)\n\t\tif trace != nil { trace.Add("reuse_admission", map[string]any{"site": "admitStage2", "accepted": ok, "observation": diagnosticAdmission}) }\n'),
 ('if len(candidates) == 0 {\n\t\tr.update','if trace != nil { trace.Add("reuse_candidate_validation", map[string]any{"returned": len(items), "accepted": len(candidates), "unranked": len(unranked)}) }\n\tif len(candidates) == 0 {\n\t\tsemanticDiagnosticReject(trace, "no_compatible_candidate")\n\t\tr.update'),
 ('if !r.reserve(ctx) {\n\t\t\treturn miss','if !r.reserve(ctx) {\n\t\t\tsemanticDiagnosticReject(trace, "verifier_reserve_subgate_UNKNOWN")\n\t\t\treturn miss'),
])
print(json.dumps({'private_M8_edits':'PREPARED_NOT_GO_TESTED','native':0}))
