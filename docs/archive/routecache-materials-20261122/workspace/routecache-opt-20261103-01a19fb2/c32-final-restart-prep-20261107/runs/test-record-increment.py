"""Pure reply binding checks; never materializes an approval or finance event."""
import json
import unittest
from record_increment import check_reply,NONCE

class ReplyBinding(unittest.TestCase):
    def test_only_actual_approval_for_this_exact_decision_passes(self):
        value=dict(source='actual_user_message',answer='批准本项',session_nonce=NONCE,decision_sha256='a'*64)
        self.assertEqual(check_reply(json.dumps(value).encode(),'a'*64),value)
        for field,replacement in [('source','TEMPLATE'),('answer','不批准本项'),('session_nonce','0'*32),('decision_sha256','b'*64)]:
            with self.subTest(field=field):
                wrong=dict(value);wrong[field]=replacement
                with self.assertRaises(RuntimeError):check_reply(json.dumps(wrong).encode(),'a'*64)

if __name__=='__main__':unittest.main(verbosity=2)
