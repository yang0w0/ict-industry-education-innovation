import unittest
from unittest.mock import patch
import mps_control as m

class GuardTests(unittest.TestCase):
 def test_off_never_contacts_daemon(self):
  with patch.object(m,'control') as control:
   m.start({});m.terminate_owned({},[]);m.stop({});control.assert_not_called()
 def test_unowned_client_rejected_before_termination(self):
  with patch.object(m,'controller',return_value=object()),patch.object(m,'clients',return_value=[(11,22),(11,33)]),patch.object(m,'owned_pids',return_value={22}),patch.object(m,'control') as control:
   with self.assertRaises(AssertionError):m.terminate_owned({'mps':{'enabled':True}},[])
   control.assert_not_called()
 def test_owned_client_uses_mps_termination(self):
  with patch.object(m,'controller',return_value=object()),patch.object(m,'clients',return_value=[(11,22)]),patch.object(m,'owned_pids',return_value={22}),patch.object(m,'control',return_value='0') as control:
   cfg={'mps':{'enabled':True}};m.terminate_owned(cfg,[]);control.assert_called_once_with(cfg,'terminate_client 11 22')
 def test_shutdown_refuses_active_clients(self):
  with patch.object(m,'controller',return_value=object()),patch.object(m,'clients',return_value=[(11,22)]),patch.object(m,'control') as control:
   with self.assertRaises(AssertionError):m.stop({'mps':{'enabled':True}})
   control.assert_not_called()
 def test_process_list_is_strict(self):
  self.assertEqual(m.pids('12\n34'),[12,34]);self.assertEqual(m.pids(''),[])
  with self.assertRaises(AssertionError):m.pids('PID 12')
if __name__=='__main__':unittest.main()
