"""펫에게 말하기 (기획안 20탄 ③): 앱 쪽 + 서버(워커)를 node 로"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from PyQt5.QtGui import QPixmap

from appkit import Kit, wait

from minibuddies.ui.dialogs.settings import market

ROOT = Path(__file__).parents[1]
JS = """
import w from '%s';
const M=new Map();const R=v=>({body:v,json:async()=>JSON.parse(typeof v==='string'?v:new TextDecoder().decode(v))});
const env={ADMIN_KEY:'adm',PACKS:{get:async k=>M.has(k)?R(M.get(k)):null,put:async(k,v)=>{M.set(k,v)},delete:async k=>{M.delete(k)},list:async({prefix})=>({objects:[...M.keys()].filter(k=>k.startsWith(prefix)).sort().map(key=>({key})),truncated:false})}};
const q=async(p,o={})=>{const r=await w.fetch(new Request('https://x'+p,o),env,{waitUntil(){}});return [r.status,(r.headers.get('content-type')||'').includes('json')?await r.json():await r.text()]};
const H={'x-owner-key':'k'.repeat(20),'content-type':'application/json'},post=(b,h=H)=>q('/feedback',{method:'POST',headers:h,body:JSON.stringify(b)});const out=[];
out.push(await q('/feedback/ok'));const png=btoa(String.fromCharCode(0x89,0x50,0x4e,0x47,1,2));out.push(await post({face:'bad',text:'설정을 못 찾겠어요\\u0000<b>',ver:'1',os:'Windows 11',pic:png}));
out.push(await post({}));out.push(await post({face:'x'}));for(let i=0;i<5;i++)out.push([(await post({face:'good'}))[0]]);
out.push(await q('/feedback/list'));M.set('fb/1000000000000-aaaaaaaa.json',JSON.stringify({id:'old'}));const l=await q('/feedback/list',{headers:{'x-admin-key':'adm'}});out.push([l[0],l[1].items.length,l[1].items.at(-1),M.has('fb/1000000000000-aaaaaaaa.json')]);
const id=l[1].items.at(-1).id;out.push([(await q('/feedback/pic/'+id))[0],(await q('/feedback/pic/'+id,{headers:{'x-admin-key':'adm'}}))[0]]);out.push(await q('/feedback/delete/'+id,{method:'POST',headers:{'x-admin-key':'adm'}}));out.push([[...M.keys()].filter(k=>k.includes(id)).length,(await q('/feedback/delete/../x',{method:'POST',headers:{'x-admin-key':'adm'}}))[0]]);const pg=await q('/feedback/admin');out.push([pg[0],pg[1].length]);const s=pg[1].split('<script>')[1].split('</'+'script>')[0];new Function(s);out.push(s.includes('\\\\s+/'));
console.log(JSON.stringify(out));
"""


class ServerTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node 없음")
    def test_worker(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(ROOT / "devkit/market_worker.js", d + "/w.mjs"); Path(d, "t.mjs").write_text(JS % "./w.mjs", encoding="utf-8"); r = subprocess.run(["node", d + "/t.mjs"], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-900:]); o = json.loads(r.stdout); self.assertTrue(o[0][1]["feedback"]); self.assertEqual(o[1][0], 200); self.assertEqual((o[2][0], o[3][0]), (400, 400)); self.assertEqual([x[0] for x in o[4:9]], [200, 200, 200, 200, 429]); self.assertEqual(o[9][0], 403)
        st, n, last, old = o[10]; self.assertEqual((st, n, old, last["text"], last["pic"]), (200, 5, False, "설정을 못 찾겠어요<b>", True)); self.assertEqual(o[11], [403, 200]); self.assertEqual(o[12][0], 200); self.assertEqual(o[13], [0, 404]); self.assertEqual(o[14][0], 200); self.assertTrue(o[15])


class AppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit(active=["arisa"], max_on=1, size=120); cls.app = cls.kit.app

    @classmethod
    def tearDownClass(cls):
        cls.kit.stop()

    def go(self, answer):
        sent = []

        def req(path, data=None, headers=None, **k):
            sent.append((path, json.loads(data), headers))
            if isinstance(answer, Exception):
                raise answer
            return json.dumps(answer).encode()
        return sent, patch.object(market, "market_request", req)

    def test_send(self):
        a = self.app; sent, p = self.go({"ok": True, "id": "1-a"})
        with p:
            a.open_feedback(); w = a.fb_win; self.assertFalse(w.ok.isEnabled()); w.fb["bad"].click(); w.ed.setPlainText("불편"); w.send(); wait(400)
        self.assertEqual(sent[0][1]["face"], "bad"); self.assertNotIn("pic", sent[0][1]); self.assertEqual(set(sent[0][1]), {"face", "text", "ver", "os"}); self.assertEqual(a.cfg["fb_sent"][-1], "1-a"); said = []
        with patch.object(a, "force_say", lambda b, t, *k, **kw: said.append(t)):
            a.feedback_thanks([{"fb": ["zz"]}]); a.feedback_thanks([{"fb": ["1-a"]}])
        self.assertEqual(len(said), 1)

    def test_failure_keeps_the_words(self):
        a = self.app; sent, p = self.go(market.MarketError("오늘은 더 보낼 수 없어요."))
        with p:
            a.open_feedback(); w = a.fb_win; w.ed.setPlainText("글"); w.ck.setChecked(True); w.send(); wait(400)
        self.assertIn("더 보낼 수 없어요", w.er.text()); self.assertEqual(w.ed.toPlainText(), "글"); self.assertTrue(w.ok.isEnabled()); self.assertTrue(sent[0][1]["pic"]); w.close()

    def test_hidden_until_server_is_ready(self):
        a = self.app; a.cfg.update(fb_ok=False, fb_at=0)

        def txt():
            self.m = a.menu(a.buddies[0].pos(), a.buddies[0], build_only=True); return [x.text() for m in self.m.actions() if m.menu() for x in m.menu().actions()]
        self.assertFalse([t for t in txt() if "의견" in t])
        with patch.object(market, "market_request", lambda *k, **kw: b'{"ok":true,"feedback":true}'):
            a.feedback_check(); wait(300)
        self.assertTrue([t for t in txt() if "의견" in t]); self.assertFalse(QPixmap().width())


if __name__ == "__main__":
    unittest.main()
