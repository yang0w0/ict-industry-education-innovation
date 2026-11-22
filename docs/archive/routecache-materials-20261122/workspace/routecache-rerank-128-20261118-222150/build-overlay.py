
import hashlib
import json
import sys
from pathlib import Path

root = Path.cwd()
prev, base = map(Path, sys.argv[1:])
overlay = json.loads((prev/"overlay.json").read_text(encoding="utf-8"))
target = root/"source"
target.mkdir()
def edit(name, transforms):
    dest = base/"internal/cache"/name
    effective = Path(overlay["Replace"].get(str(dest),str(dest)))
    text = effective.read_text(encoding="utf-8")
    for previous,new in transforms:
        assert text.count(previous)==1,(name,previous)
        text = text.replace(previous,new)
    changed=target/name
    changed.write_text(text,encoding="utf-8",newline="\n")
    overlay["Replace"][str(dest)]=str(changed)

edit("semantic_rerank_slots.go",[
    ("turn   chan struct{}\n\tactive chan struct{}", "turn        chan struct{}\n\tactive      chan struct{}\n\tindependent bool"),
    ('if os.Getenv("ROUTECACHE_RERANK_AUTO_SLOTS") != "1" || maxConcurrency <= 0 {',
     'mode := os.Getenv("ROUTECACHE_RERANK_AUTO_SLOTS")\n\tif (mode != "1" && mode != "native") || maxConcurrency <= 0 {'),
    ('limit := min(count, maxConcurrency)\n\tslog.Info("semantic_rerank_slots_selected", "native_slots", count, "selected_slots", limit)\n'
     '\treturn &semanticRerankSlots{turn: make(chan struct{}, 1), active: make(chan struct{}, limit)}',
     '''limit := min(count, maxConcurrency)
	independent := mode == "native"
	if independent {
		limit = count
	}
	slog.Info("semantic_rerank_slots_selected", "native_slots", count, "selected_slots", limit, "independent", independent)
	return &semanticRerankSlots{
		turn: make(chan struct{}, 1), active: make(chan struct{}, limit), independent: independent,
	}'''),
    ("if fallback == nil {\n\t\t\treturn release, nil\n\t\t}",
     '''if pool.independent {
			s.recordStage2Activity()
			return func() { release(); s.recordStage2Activity() }, nil
		}
		if fallback == nil {
			return release, nil
		}'''),
])
edit("semantic_profile_priority.go",[
    ("if len(s.sem) > 0 {", "if len(s.sem) > 0 || (s.rerankSlots != nil && s.rerankSlots.independent && len(s.rerankSlots.active) > 0) {"),
])
edit("semantic_rerank_slots_test.go",[
    ("func TestSemanticRerankSlotsShutdown",'''func TestSemanticRerankSlotsNativeBudget(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte("["))
		for i := range 256 {
			if i > 0 {
				w.Write([]byte(","))
			}
			fmt.Fprintf(w, "{\\"id\\":%d}", i)
		}
		w.Write([]byte("]"))
	}))
	defer server.Close()
	t.Setenv("ROUTECACHE_RERANK_AUTO_SLOTS", "native")
	pool := newSemanticRerankSlots(SemanticServiceOptions{Endpoint: server.URL + "/rerank", Timeout: time.Second}, 16)
	if pool == nil || cap(pool.active) != 256 || !pool.independent {
		t.Fatal("expected the dedicated native pool to use all 256 slots")
	}
	s := &semanticCache{rerankSlots: pool, sem: make(chan struct{}, 16), opts: SemanticOptions{QueryBudget: time.Second}}
	admit := s.rerankCandidateAdmission(2, false, func(context.Context) (func(), error) {
		t.Fatal("native rerank admission used the shared model gate")
		return nil, errSemanticDependencyBusy
	})
	releases := make([]func(), 0, 128)
	for range 128 {
		release, err := admit(t.Context())
		if err != nil {
			t.Fatal(err)
		}
		releases = append(releases, release)
	}
	if len(pool.active) != 256 || len(s.sem) != 0 || s.profileIdleDelay() != s.opts.QueryBudget {
		t.Fatal("native work was not counted independently")
	}
	for _, release := range releases {
		release()
	}
	if len(pool.active) != 0 {
		t.Fatal("reservation leaked")
	}
}

func TestSemanticRerankSlotsShutdown''')
])
(root/"overlay.json").write_text(json.dumps(overlay,indent=2)+"\n",encoding="utf-8")
(root/"parent-overlay-sha256.txt").write_text(hashlib.sha256((prev/"overlay.json").read_bytes()).hexdigest()+"\n",encoding="utf-8")

screen=json.loads((root/"screen.json").read_text())
for name in ("n16-b512","n128-b1024","n256-b1024"):
    i=root/name/"C128.json"
    a=json.loads((root/"n16-b512"/"C128.json").read_text())["rows"]
    b=json.loads(i.read_text())["rows"]
    diff=[(idx,x["scores"],y["scores"]) for idx,(x,y) in enumerate(zip(a,b)) if x["winner"]!=y["winner"]]
    print(name,"winner_changes",diff)
