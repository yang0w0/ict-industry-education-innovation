package cache

// M8 opt-in, offline corpus check. Labels are test assertions, never production
// retrieval inputs. No HTTP, model, service or load-generator work is performed.

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

type questionFactCorpusFile struct {
	Phase  string `json:"phase,omitempty"`
	Path   string `json:"path"`
	SHA256 string `json:"sha256"`
	Rows   int    `json:"rows,omitempty"`
}

type questionFactCorpusTruth struct {
	Intent   string `json:"intent"`
	Subject  string `json:"subject"`
	Property string `json:"property"`
	Layer    string `json:"layer,omitempty"`
}

type questionFactCorpusFixture struct {
	Schema   string                    `json:"schema"`
	Traces   []questionFactCorpusFile  `json:"traces"`
	Labels   questionFactCorpusFile    `json:"labels"`
	Bindings []questionFactCorpusFile  `json:"bindings"`
	Truth    []questionFactCorpusTruth `json:"ground_truth"`
}

type questionFactCorpusTrace struct {
	I             int    `json:"i"`
	Intent        string `json:"intent_id"`
	Kind          string `json:"kind"`
	Prompt        string `json:"prompt"`
	ExpectedL3Hit bool   `json:"expected_l3_hit"`
}

type questionFactCorpusLabel struct {
	I        int    `json:"global_i"`
	Phase    string `json:"phase"`
	PhaseI   int    `json:"phase_i"`
	Category string `json:"category"`
	Original struct {
		ID           string `json:"id"`
		Intent       string `json:"intent_id"`
		Label        string `json:"label"`
		LabelOrigin  string `json:"label_origin"`
		HardNegative bool   `json:"hard_negative"`
		Ambiguous    bool   `json:"ambiguous"`
	} `json:"original_case"`
}

// Global i plus the frozen file identities identifies every original row.
// Short keys/tuples keep all 14468 rows and all findings below the report cap.
type questionFactCorpusRow struct {
	I        int       `json:"i"`
	Phase    string    `json:"p"`
	Category string    `json:"c"`
	Intent   string    `json:"intent"`
	Label    string    `json:"label"`
	CaseID   string    `json:"case,omitempty"`
	Flags    uint8     `json:"flags,omitempty"`
	Fact     [3]string `json:"fact"`
	State    string    `json:"state"`
	Self     int       `json:"self"`
	Sources  [4]int    `json:"sources"`
	Errors   []string  `json:"errors,omitempty"`
}

type questionFactCorpusReport struct {
	Schema           string                    `json:"schema"`
	FixturePath      string                    `json:"fixture_path"`
	FixtureSHA256    string                    `json:"fixture_sha256"`
	Inputs           []questionFactCorpusFile  `json:"inputs"`
	Truth            []questionFactCorpusTruth `json:"ground_truth_and_source_verdict_order"`
	VerdictCodes     map[string]int            `json:"verdict_codes"`
	FlagBits         map[string]uint8          `json:"flag_bits"`
	Counts           map[string]int            `json:"counts"`
	Phases           map[string]int            `json:"phase_counts"`
	Categories       map[string]int            `json:"category_counts"`
	Kinds            map[string]int            `json:"kind_counts"`
	Labels           map[string]int            `json:"label_counts"`
	LabelOrigins     map[string]int            `json:"label_origin_counts"`
	PositiveCoverage map[string]map[string]int `json:"positive_or_source_coverage_by_intent"`
	Issues           map[string]int            `json:"issue_counts"`
	UnknownIDs       []int                     `json:"unknown_ids"`
	PartialIDs       []int                     `json:"partial_ids"`
	AmbiguousIDs     []int                     `json:"ambiguous_ids"`
	FailureIDs       []int                     `json:"failure_ids"`
	NegativeMatchIDs []int                     `json:"negative_fact_only_match_ids"`
	Rows             []questionFactCorpusRow   `json:"rows"`
	SafetyPassed     bool                      `json:"safety_passed"`
	Boundary         string                    `json:"boundary"`
}

func questionFactCorpusExternalPath(t *testing.T, path string) string {
	t.Helper()
	if !filepath.IsAbs(path) {
		t.Fatalf("corpus and report paths must be absolute: %q", path)
	}
	_, source, _, ok := runtime.Caller(0)
	if !ok || !filepath.IsAbs(source) {
		t.Fatal("cannot establish the source checkout for external-path validation")
	}
	repo := filepath.Clean(filepath.Join(filepath.Dir(source), "..", ".."))
	clean := filepath.Clean(path)
	resolved := clean
	if _, err := os.Stat(clean); err == nil {
		var resolveErr error
		resolved, resolveErr = filepath.EvalSymlinks(clean)
		if resolveErr != nil {
			t.Fatal(resolveErr)
		}
	} else if os.IsNotExist(err) {
		parent, resolveErr := filepath.EvalSymlinks(filepath.Dir(clean))
		if resolveErr != nil {
			t.Fatalf("external report parent must already exist: %v", resolveErr)
		}
		resolved = filepath.Join(parent, filepath.Base(clean))
	} else {
		t.Fatal(err)
	}
	if rel, err := filepath.Rel(repo, resolved); err == nil && rel != ".." && !strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
		t.Fatalf("corpus inputs and report must remain outside the checkout: %q", path)
	}
	return clean
}

func questionFactCorpusRead(t *testing.T, file questionFactCorpusFile, maxBytes int64) []byte {
	t.Helper()
	path := questionFactCorpusExternalPath(t, file.Path)
	info, err := os.Stat(path)
	if err != nil || !info.Mode().IsRegular() || info.Size() > maxBytes {
		t.Fatalf("invalid or oversized corpus artifact %q: %v", path, err)
	}
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if file.SHA256 != "" {
		expected, decodeErr := hex.DecodeString(file.SHA256)
		actual := sha256.Sum256(data)
		if decodeErr != nil || len(expected) != sha256.Size || !bytes.Equal(expected, actual[:]) {
			t.Fatalf("frozen corpus SHA256 mismatch: %s", path)
		}
	}
	return data
}

func questionFactCorpusLines(t *testing.T, file questionFactCorpusFile, visit func(int, []byte)) {
	t.Helper()
	if file.SHA256 == "" {
		t.Fatalf("missing frozen file SHA256: %s", file.Path)
	}
	data := questionFactCorpusRead(t, file, 32<<20)
	scanner := bufio.NewScanner(bytes.NewReader(data))
	scanner.Buffer(make([]byte, 64<<10), 1<<20)
	n := 0
	for scanner.Scan() {
		n++
		if len(bytes.TrimSpace(scanner.Bytes())) == 0 {
			t.Fatalf("blank corpus row %s:%d", file.Path, n)
		}
		visit(n, scanner.Bytes())
	}
	if err := scanner.Err(); err != nil {
		t.Fatal(err)
	}
	if n != file.Rows {
		t.Fatalf("frozen row count mismatch %s: got%d want%d", file.Path, n, file.Rows)
	}
}

func TestSemanticQuestionFactExternalCorpus(t *testing.T) {
	fixturePath := os.Getenv("MAAS_GATEWAY_QUESTION_FACT_CORPUS")
	reportPath := os.Getenv("MAAS_GATEWAY_QUESTION_FACT_REPORT")
	if fixturePath == "" || reportPath == "" {
		t.Skip("set MAAS_GATEWAY_QUESTION_FACT_CORPUS and MAAS_GATEWAY_QUESTION_FACT_REPORT to absolute external paths")
	}
	reportPath = questionFactCorpusExternalPath(t, reportPath)
	if _, err := os.Stat(reportPath); !os.IsNotExist(err) {
		t.Fatalf("report must be a new path; existing evidence is never overwritten: %s", reportPath)
	}
	fixtureBytes := questionFactCorpusRead(t, questionFactCorpusFile{Path: fixturePath}, 64<<10)
	var fixture questionFactCorpusFixture
	if err := json.Unmarshal(fixtureBytes, &fixture); err != nil {
		t.Fatal(err)
	}
	if fixture.Schema != "routecache_question_fact_corpus_v1" || len(fixture.Traces) != 3 || len(fixture.Truth) != 4 || fixture.Labels.Rows != 14468 || len(fixture.Bindings) < 2 {
		t.Fatal("fixture must bind the original4 source,64 warmup,14400 formal and14468 label rows")
	}
	for _, binding := range fixture.Bindings {
		if binding.SHA256 == "" {
			t.Fatal("missing protocol/manifest binding SHA256")
		}
		questionFactCorpusRead(t, binding, 1<<20)
	}
	truthIndex := make(map[string]int, 4)
	for i, truth := range fixture.Truth {
		if truth.Intent == "" || truth.Subject == "" || truth.Property == "" {
			t.Fatal("manual source ground truth must contain intent,subject,property")
		}
		if _, exists := truthIndex[truth.Intent]; exists {
			t.Fatal("duplicate manual source ground truth")
		}
		truthIndex[truth.Intent] = i
	}
	labels := make(map[int]questionFactCorpusLabel, 14468)
	questionFactCorpusLines(t, fixture.Labels, func(n int, data []byte) {
		var label questionFactCorpusLabel
		if err := json.Unmarshal(data, &label); err != nil {
			t.Fatal(err)
		}
		if label.I != n || label.Phase == "" || label.Original.Intent == "" || label.Original.Label == "" {
			t.Fatalf("invalid original label identity at row%d", n)
		}
		labels[label.I] = label
	})
	var all []questionFactCorpusTrace
	var phases []string
	var sourceTexts [4]string
	wantPhases := []string{"source", "warmup", "formal"}
	wantRows := []int{4, 64, 14400}
	for phaseIndex, file := range fixture.Traces {
		if file.Phase != wantPhases[phaseIndex] || file.Rows != wantRows[phaseIndex] {
			t.Fatal("trace phases and complete denominators must remain source4,warmup64,formal14400")
		}
		questionFactCorpusLines(t, file, func(n int, data []byte) {
			var row questionFactCorpusTrace
			if err := json.Unmarshal(data, &row); err != nil {
				t.Fatal(err)
			}
			label, exists := labels[row.I]
			if row.I != len(all)+1 || !exists || label.Phase != file.Phase || label.PhaseI != n || label.Original.Intent != row.Intent || row.Prompt == "" || row.Kind == "" {
				t.Fatalf("frozen trace/label identity mismatch phase%s row%d global%d", file.Phase, n, row.I)
			}
			if file.Phase == "source" {
				index, exists := truthIndex[row.Intent]
				if !exists || sourceTexts[index] != "" || label.Original.Label != "source" {
					t.Fatal("source4 does not match the manual four-class ground truth")
				}
				sourceTexts[index] = row.Prompt
			}
			all = append(all, row)
			phases = append(phases, file.Phase)
		})
	}
	if len(all) != 14468 || len(labels) != len(all) {
		t.Fatal("incomplete corpus denominator")
	}
	for _, text := range sourceTexts {
		if text == "" {
			t.Fatal("missing original source text")
		}
	}
	fixtureHash := sha256.Sum256(fixtureBytes)
	report := questionFactCorpusReport{
		Schema: "routecache_question_fact_corpus_report_v1", FixturePath: fixturePath,
		FixtureSHA256: hex.EncodeToString(fixtureHash[:]), Truth: fixture.Truth,
		VerdictCodes: map[string]int{"match": semanticSlotMatch, "value_conflict": semanticSlotValueConflict, "missing": semanticSlotMissing},
		FlagBits:     map[string]uint8{"negative_label": 1, "hard_negative": 2, "original_ambiguous": 4, "expected_l3_hit": 8, "checked_positive_or_source": 16},
		Counts:       map[string]int{}, Phases: map[string]int{}, Categories: map[string]int{}, Kinds: map[string]int{}, Labels: map[string]int{}, LabelOrigins: map[string]int{}, Issues: map[string]int{}, PositiveCoverage: map[string]map[string]int{},
		UnknownIDs: []int{}, PartialIDs: []int{}, AmbiguousIDs: []int{}, FailureIDs: []int{}, NegativeMatchIDs: []int{},
		Boundary: "Offline question-fact gate only; compatible never means L3 HIT. All original rows/negative/hard/ambiguous labels are retained. Negative fact-only matches may still be rejected by the existing numeric/negation/fence/TTL/score gates. Whole-file frozen SHA binds labels; no guessed sidecar row-hash encoding is used.",
	}
	report.Inputs = append(report.Inputs, fixture.Traces...)
	report.Inputs = append(report.Inputs, fixture.Labels)
	report.Inputs = append(report.Inputs, fixture.Bindings...)
	for rowIndex, row := range all {
		label := labels[row.I]
		fact := semanticQuestionFactFrom(row.Prompt)
		item := questionFactCorpusRow{I: row.I, Phase: phases[rowIndex], Category: label.Category, Intent: row.Intent, Label: label.Original.Label, CaseID: label.Original.ID, Fact: [3]string{fact.Subject, fact.Property, fact.Layer}, Self: semanticQuestionFactMismatch(row.Prompt, row.Prompt)}
		add := func(reason string) { item.Errors = append(item.Errors, reason); report.Issues[reason]++ }
		if item.Self != semanticSlotMatch && item.Self != semanticSlotValueConflict && item.Self != semanticSlotMissing {
			add("invalid_self_verdict_code")
		}
		fullyUnknown := fact.Subject == "" && fact.Property == "" && fact.Layer == ""
		known := !fact.Ambiguous && fact.Subject != "" && fact.Property != ""
		switch {
		case fact.Ambiguous:
			item.State = "ambiguous"
			report.AmbiguousIDs = append(report.AmbiguousIDs, row.I)
		case fullyUnknown:
			item.State = "unknown"
			report.UnknownIDs = append(report.UnknownIDs, row.I)
		case known:
			item.State = "known"
		default:
			item.State = "partial"
			report.PartialIDs = append(report.PartialIDs, row.I)
		}
		report.Counts[item.State]++
		report.Phases[item.Phase]++
		report.Categories[item.Category]++
		report.Kinds[row.Kind]++
		report.Labels[item.Label]++
		report.LabelOrigins[label.Original.LabelOrigin]++
		if item.Label == "reuse_forbidden" {
			item.Flags |= 1
			report.Counts["negative_label"]++
		}
		if label.Original.HardNegative {
			item.Flags |= 2
			report.Counts["hard_negative"]++
		}
		if label.Original.Ambiguous {
			item.Flags |= 4
			report.Counts["original_ambiguous"]++
		}
		if row.ExpectedL3Hit {
			item.Flags |= 8
			report.Counts["expected_l3_hit_true"]++
		} else {
			report.Counts["expected_l3_hit_false"]++
		}
		negativeMatched := false
		for i, text := range sourceTexts {
			item.Sources[i] = semanticQuestionFactMismatch(row.Prompt, text)
			if item.Sources[i] != semanticSlotMatch && item.Sources[i] != semanticSlotValueConflict && item.Sources[i] != semanticSlotMissing {
				add("invalid_verdict_code")
			}
			negativeMatched = negativeMatched || item.Sources[i] == semanticSlotMatch
		}
		if item.Label == "reuse_forbidden" && negativeMatched {
			report.NegativeMatchIDs = append(report.NegativeMatchIDs, row.I)
		}
		positive := item.Label == "reuse_allowed" || row.ExpectedL3Hit || item.Phase == "source"
		if positive {
			item.Flags |= 16
			report.Counts["checked_positive_or_source"]++
			if report.PositiveCoverage[row.Intent] == nil {
				report.PositiveCoverage[row.Intent] = map[string]int{}
			}
			report.PositiveCoverage[row.Intent][item.State]++
			if item.Phase != "source" && (item.Label != "reuse_allowed" || !row.ExpectedL3Hit || row.Kind != "semantic_rewrite") {
				add("positive_trace_label_disagreement")
			}
			class, mapped := truthIndex[row.Intent]
			if !mapped {
				add("unmapped_positive_intent")
			} else {
				truth := fixture.Truth[class]
				if !fact.Ambiguous {
					if fact.Subject != "" && fact.Subject != truth.Subject {
						add("wrong_known_subject")
					}
					if fact.Property != "" && fact.Property != truth.Property {
						add("wrong_known_property")
					}
					if fact.Layer != "" && fact.Layer != truth.Layer {
						add("wrong_known_layer")
					}
				}
				for i, verdict := range item.Sources {
					if i != class && verdict == semanticSlotMatch {
						add(fmt.Sprintf("unsafe_cross_source_%d", i+1))
					}
				}
				if known {
					report.Counts["known_positive_or_source"]++
					if item.Sources[class] != semanticSlotMatch {
						add("known_positive_own_source_blocked")
					}
				} else {
					report.Counts["not_known_positive_or_source"]++
					if fullyUnknown && item.Self == semanticSlotMatch {
						add("unsafe_unknown_self_match")
					}
					if item.Sources[class] == semanticSlotMatch {
						add("unknown_or_ambiguous_positive_source_match")
					}
					if fact.Ambiguous && item.Self == semanticSlotMatch {
						add("unsafe_ambiguous_self_match")
					}
				}
				if item.Phase == "source" && !known {
					add("source_anchor_not_known")
				}
			}
			if len(item.Errors) == 0 {
				if known {
					report.Counts["passed_known_positive_or_source"]++
					report.PositiveCoverage[row.Intent]["passed_known"]++
				} else if item.Self != semanticSlotMatch && !negativeMatched {
					report.Counts["conservative_miss_positive_or_source"]++
					report.PositiveCoverage[row.Intent]["conservative_miss"]++
				}
			} else {
				report.PositiveCoverage[row.Intent]["failed"]++
			}
		}
		if len(item.Errors) != 0 {
			report.FailureIDs = append(report.FailureIDs, row.I)
		}
		report.Rows = append(report.Rows, item)
	}
	report.Counts["all_rows"] = len(all)
	report.Counts["failed_rows"] = len(report.FailureIDs)
	report.Counts["negative_fact_only_match_rows"] = len(report.NegativeMatchIDs)
	report.SafetyPassed = len(report.FailureIDs) == 0
	output, err := json.Marshal(report)
	if err != nil {
		t.Fatal(err)
	}
	output = append(output, '\n')
	if len(output) >= 4<<20 {
		t.Fatalf("complete report would exceed the strict4MiB cap: %d bytes; no rows or failures were omitted", len(output))
	}
	f, err := os.OpenFile(reportPath, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		t.Fatal(err)
	}
	n, writeErr := f.Write(output)
	closeErr := f.Close()
	if writeErr != nil || n != len(output) || closeErr != nil {
		t.Fatalf("write complete corpus report: n%d/%d write%v close%v", n, len(output), writeErr, closeErr)
	}
	shown := 0
	for _, row := range report.Rows {
		if len(row.Errors) == 0 {
			continue
		}
		if shown < 16 {
			t.Errorf("corpus global%d phase%s class%s fact%v: %s", row.I, row.Phase, row.Intent, row.Fact, strings.Join(row.Errors, ","))
			shown++
		}
	}
	t.Logf("question-fact corpus: rows%d known-positive/source%d conservative-miss%d failed%d report%s bytes%d; first%d failures printed", len(all), report.Counts["known_positive_or_source"], report.Counts["conservative_miss_positive_or_source"], len(report.FailureIDs), reportPath, len(output), shown)
}
