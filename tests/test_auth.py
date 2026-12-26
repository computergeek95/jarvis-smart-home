import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"code"))
import mobile

class AuthTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.original=mobile.SESSION_FILE
        mobile.SESSION_FILE=Path(self.tmp.name)/"sessions.json"
        mobile.LOGIN_FAILURES.clear()
        self.server=ThreadingHTTPServer(("127.0.0.1",0),mobile.Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        mobile.SESSION_FILE=self.original
        mobile.LOGIN_FAILURES.clear()
        self.tmp.cleanup()
    def post(self,path,data,cookie="",extra=None):
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            headers={"Content-Type":"application/json","Cookie":cookie}
            headers.update(extra or {})
            c.request("POST",path,json.dumps(data),headers)
            r=c.getresponse()
            return r.status,json.loads(r.read()),r.getheader("Set-Cookie","")
        finally:
            c.close()
    def test_session_lifecycle(self):
        self.assertEqual(self.post("/api",{"action":"home"})[0],403)
        self.assertFalse(self.post("/session",{})[1]["ok"])
        status,body,cookie=self.post("/login",{"code":mobile.TOKEN})
        self.assertEqual(status,200)
        self.assertIn("HttpOnly",cookie)
        self.assertIn("Secure",cookie)
        self.assertIn("SameSite=Strict",cookie)
        cookie=cookie.split(";")[0]
        self.assertTrue(self.post("/session",{},cookie)[1]["ok"])
        self.assertEqual(self.post("/api",{"action":"keyboard_test","text":"test"},cookie)[1]["message"],"Unsupported request; use TV Voice or remote buttons")
        self.assertEqual(self.post("/api",{"action":"home"},cookie,{"Origin":"https://example.invalid"})[0],403)
        self.assertEqual(self.post("/logout",{},cookie)[0],200)
        self.assertFalse(self.post("/session",{},cookie)[1]["ok"])
    def test_login_limit(self):
        for _ in range(10):
            self.assertEqual(self.post("/login",{"code":"invalid"})[0],403)
        self.assertEqual(self.post("/login",{"code":mobile.TOKEN})[0],429)
    def test_invalid_json_shape(self):
        self.assertEqual(self.post("/login",[])[0],400)

if __name__=="__main__":
    unittest.main()
