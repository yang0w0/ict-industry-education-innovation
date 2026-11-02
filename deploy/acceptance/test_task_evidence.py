import io
import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock
from task_evidence import collect_task_evidence,ERROR_BODY_LIMIT


class Response(io.BytesIO):
    def __init__(self,value,status=200):
        super().__init__(value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode())
        self.code=status


class TaskEvidenceTests(unittest.TestCase):
    def collect(self,error_body):
        scratch=tempfile.TemporaryDirectory();self.addCleanup(scratch.cleanup)
        root=Path(scratch.name);secret='synthetic-ci-management-secret-'+('a'*40)
        config={'listen':'127.0.0.1:43210','server_mode':'dedicated'}
        for key in ('management_token_file','gateway_key_file','gateway_admin_key_file'):
            path=root/key;path.write_text(secret);config[key]=str(path)
        config_path=root/'manager.json';config_path.write_text(json.dumps(config))
        resource=root/'resource.json';resource.write_text(json.dumps({'schema':'dedicated-installed-v1','mode':'mock'}))
        def respond(request,timeout):
            path=urllib.parse.urlparse(request.full_url).path
            if path.endswith('/download'):return Response(error_body.replace(b'SECRET',secret.encode()))
            if path.endswith('/requests/1'):return Response({'sample':{'status':400,'trace_index':1},'input':{'text':'private synthetic input'},'headers':{'Authorization':'Bearer '+secret}})
            if path.endswith('/requests'):return Response({'items':[{'status':400,'trace_index':1}]})
            if path.endswith('/report'):return Response({'code':'report_unavailable'},409)
            if path.endswith('/snapshot'):return Response({'cumulative':{'succeeded':0,'ttft':{'samples':0}}})
            if path.endswith('/health'):return Response({'mock_available':True})
            return Response({'id':'ci-task','mode':'mock','state':'failed'})
        output=root/'out'
        with mock.patch('task_evidence.urllib.request.urlopen',side_effect=respond):
            collect_task_evidence(config_path,resource,output,['ci-task'])
        return output,secret

    def test_failed_task_retains_actual_400_body_and_zero_samples_without_secrets(self):
        output,secret=self.collect(b'{"error":{"code":"invalid_request","message":"model required"},"echo":"Bearer SECRET"}')
        captured=json.loads((output/'ci-task/first-observed-http-error.json').read_text())
        self.assertEqual(captured['observed_http_status'],400)
        self.assertEqual(captured['classification']['message'],'model required')
        self.assertEqual(json.loads((output/'ci-task/snapshot.json').read_text())['value']['cumulative']['ttft']['samples'],0)
        self.assertEqual(json.loads((output/'ci-task/report.json').read_text())['api_status'],409)
        for path in output.rglob('*'):
            if path.is_file():
                self.assertNotIn(secret,path.read_text());self.assertNotIn('private synthetic input',path.read_text())

    def test_raw_error_capture_is_bounded_and_explicitly_truncated(self):
        output,_=self.collect(b'x'*(ERROR_BODY_LIMIT+1000))
        captured=json.loads((output/'ci-task/first-observed-http-error.json').read_text())
        self.assertTrue(captured['truncated'])
        self.assertEqual((output/'ci-task/first-observed-http-error.txt').stat().st_size,ERROR_BODY_LIMIT)


if __name__=='__main__':unittest.main()
