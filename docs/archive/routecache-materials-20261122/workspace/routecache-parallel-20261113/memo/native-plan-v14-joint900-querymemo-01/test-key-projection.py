"""Small source-schema projection controls; never Go/runtime qualification."""
import copy,json,unittest
from audit_key_opportunity import normalized_messages,memo_preimage,trim,go_json

class KeyProjection(unittest.TestCase):
    def setUp(self):self.p={'model':'public-model','messages':[{'role':'user','content':'public question'}],'temperature':0,'max_tokens':512,'stream':True}
    def key(self,p=None,tenant='tenant',revision='r1'):return memo_preimage(p or self.p,tenant,revision,{'max_ctx':'32768'})
    def test_schema_matches_exported_GenerationParams_not_exact_BuildKey_document(self):
        d=json.loads(self.key());self.assertEqual(d['Parameters']['Temperature'],0);self.assertEqual(d['Parameters']['MaxTokens'],512);self.assertIsNone(d['Parameters']['Tools']);self.assertIn('NormalizedMessages',d)
    def test_same_answer_or_fact_does_not_erase_wording(self):
        other=copy.deepcopy(self.p);other['messages'][0]['content']='different wording of public question'
        self.assertNotEqual(self.key(),self.key(other))
    def test_all_roles_and_history_preserved(self):
        for role in ('system','assistant'):
            p=copy.deepcopy(self.p);p['messages'].insert(0,{'role':role,'content':'prior context'})
            self.assertNotEqual(self.key(),self.key(p))
    def test_parameters_model_tenant_and_revision_split(self):
        for k,v in [('temperature',1),('max_tokens',128),('model','other')]:
            p=copy.deepcopy(self.p);p[k]=v;self.assertNotEqual(self.key(),self.key(p))
        self.assertNotEqual(self.key(),self.key(tenant='other'));self.assertNotEqual(self.key(),self.key(revision='r2'))
    def test_stream_and_caller_user_are_not_semantic_generation_fields(self):
        p=copy.deepcopy(self.p);p.update(stream=False,user='caller-metadata',stream_options={'include_usage':True})
        self.assertEqual(self.key(),self.key(p))
    def test_trim_conservative_does_not_merge_internal_spaces_or_case(self):
        self.assertEqual(trim(' \tA  B \r\n C\t\n'),'A  B\n C')
        self.assertNotEqual(trim('A  B'),trim('A B'));self.assertNotEqual(trim('A'),trim('a'))
        self.assertEqual(trim('\u2000A\u3000'),'A');self.assertEqual(trim('\x1cA\x1c'),'\x1cA\x1c')
    def test_Go_JSON_HTML_and_line_separator_escape(self):
        self.assertEqual(go_json('<&>\u2028'),b'"\\u003c\\u0026\\u003e\\u2028"')
    def test_unknown_schema_cannot_silently_approximate(self):
        p=copy.deepcopy(self.p);p['messages'][0]['tool_calls']=[]
        with self.assertRaises(ValueError):normalized_messages(p)
        p=copy.deepcopy(self.p);p['top_p']=.5
        with self.assertRaises(ValueError):self.key(p)
if __name__=='__main__':unittest.main()
