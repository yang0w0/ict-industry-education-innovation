from pathlib import Path
import json

OUT=Path(__file__).resolve().parent
ROOT=OUT.parent
BEFORE=ROOT/'v4-slot-overlay'
code=(BEFORE/'v4_slot_external_test.go').read_text(encoding='utf-8')
code=code.replace('"os"','"os"\n "reflect"\n "strings"')
code=code.replace('if semanticQuestionFactMismatch(q.Question, e.Question) != semanticSlotMatch {',
    'qview, eview := semanticEntryQuestionFactSlots(q), semanticEntryQuestionFactSlots(e)\n if semanticQuestionFactSlotMismatch(qview[string(slotFact)], eview[string(slotFact)]) != semanticSlotMatch {')
code+='''
func TestExternalV4LegacyNativeSlots(t *testing.T) {
 raw, err:=os.ReadFile(os.Getenv("RC_V4_LEGACY_SLOTS")); if err!=nil {t.Fatal(err)}
 var old struct{Cases []struct{Profiles []struct{Variant string; View struct{Question string; EntrySlots map[string]string `json:"entry_slots"`}}}}
 if err=json.Unmarshal(raw,&old);err!=nil {t.Fatal(err)}
 count:=0
 for _,c:=range old.Cases { for _,p:=range c.Profiles {
  if !strings.HasPrefix(p.Variant,"native-"){continue}
  current:=externalV4Entry(t,p.View.Question)
  legacy:=current;legacy.ID="legacy";legacy.Slots=cloneStringMap(p.View.EntrySlots)
  for _,absentRelation:=range []bool{false,true} {
   if absentRelation {delete(legacy.Slots,string(slotTaskRelation))}
   before:=cloneStringMap(legacy.Slots)
   if got:=semanticEntryQuestionFactSlots(legacy);!reflect.DeepEqual(got,current.Slots){t.Fatalf("legacy %s not reprojected: got=%v want=%v",p.Variant,got,current.Slots)}
   if !reflect.DeepEqual(before,legacy.Slots){t.Fatal("legacy shared slots were mutated")}
   index:=newSemanticIndex(DefaultStage1Options());index.load([]semanticEntry{legacy})
   if !reflect.DeepEqual(index.entries[legacy.ID].slots,current.Slots){t.Fatal("legacy stage1 view differed")}
   if semanticID(legacy)!=semanticID(current){t.Fatal("slot view changed profile identity")}
   count++
  }
 }}
 t.Logf("verified %d legacy reader/index/identity projections against v3 snapshot slots",count)
}
'''
(OUT/'v4_slot_external_test.go').write_text(code,encoding='utf-8')
virtual=ROOT.parent/'routecache-final-engineering-20261106'/'internal'/'cache'/'v4_slot_external_test.go'
(OUT/'overlay.json').write_text(json.dumps({'Replace':{str(virtual):str(OUT/'v4_slot_external_test.go')}},indent=2),encoding='utf-8')
print('prepared external v4 overlay; original v3 evidence retained')
