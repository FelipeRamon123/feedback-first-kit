"""Independent process, real Node gateway, HTTP contract, persistence and access tests."""
import base64, hashlib, io, json, os, socket, sqlite3, ssl, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        return s.getsockname()[1]

def run():
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp); port=free_port(); proxy=free_port(); origin=f"https://localhost:{proxy}"
        db=d/"data.sqlite"; token="1"*64
        env={**os.environ,"FEEDBACK_PORT":str(port),"FEEDBACK_DB":str(db),"FEEDBACK_SERVICE_MODE":"1","FEEDBACK_BIND":"127.0.0.1","FEEDBACK_PUBLIC_ORIGIN":origin,"FEEDBACK_GATEWAY_TOKEN":token,"FEEDBACK_HOST_ADAPTER":"1","FEEDBACK_LOCAL_ASR":"0","FEEDBACK_REPORT_AI":"0"}
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-keyout",str(d/"key"),"-out",str(d/"cert"),"-subj","/CN=localhost"],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        (d/"gateway.cjs").write_text(r"""
const https=require('https'),http=require('http'),fs=require('fs');
const [port,upstream,origin,token,key,cert]=process.argv.slice(2);
https.createServer({key:fs.readFileSync(key),cert:fs.readFileSync(cert)},(req,res)=>{
 if(req.url==='/'){res.end('Independent Node app');return;}
 if(!/^\/api\/(feedback|report-assist)(\/|$)|^\/src\//.test(req.url)){res.writeHead(404);res.end();return;}
 if(req.headers['authorization']!=='Basic dGVzdDp0ZXN0'){res.writeHead(401);res.end();return;}
 const headers={...req.headers,host:new URL(origin).host,'x-feedback-gateway':token};
 delete headers.authorization;delete headers.cookie;
 const r=http.request({host:'127.0.0.1',port:upstream,method:req.method,path:req.url,headers},out=>{res.writeHead(out.statusCode,out.headers);out.pipe(res)});
 r.on('error',()=>{res.writeHead(502);res.end()});req.pipe(r)
}).listen(+port,'127.0.0.1');
""")
        def start_service():
            p=subprocess.Popen([sys.executable,str(ROOT/"backend/server.py")],env=env,stdout=subprocess.DEVNULL)
            for _ in range(50):
                try:
                    with urlopen(f"http://127.0.0.1:{port}/health",timeout=.4) as r: assert r.status==200;return p
                except OSError:time.sleep(.1)
            p.terminate();p.wait();raise RuntimeError("service not ready")
        p=start_service();g=subprocess.Popen(["node",str(d/"gateway.cjs"),str(proxy),str(port),origin,token,str(d/"key"),str(d/"cert")])
        ctx=ssl._create_unverified_context()
        def request(url,path,data=None,headers=None):
            body=json.dumps(data).encode() if data is not None else None
            h={"Content-Type":"application/json",**(headers or {})}
            try:
                with urlopen(Request(url+path,body,h),context=ctx,timeout=5) as r:return r.status,r.read()
            except HTTPError as e:return e.code,e.read()
        auth={"Authorization":"Basic dGVzdDp0ZXN0","Origin":origin}
        direct=f"http://127.0.0.1:{port}"
        try:
            for _ in range(50):
                try:
                    if request(origin,"/")[0]==200:break
                except OSError:time.sleep(.1)
            else:raise RuntimeError("gateway not ready")
            assert request(origin,"/")[1]==b"Independent Node app"
            assert request(origin,"/api/report-assist")[0]==401
            assert request(direct,"/api/report-assist",headers={"Host":f"localhost:{proxy}"})[0]==403
            assert request(origin,"/api/report-assist",headers=auth)[0]==200
            assert request(origin,"/src/feedback-widget.js",headers=auth)[0]==200
            path="body:nth-of-type(1) > main:nth-of-type(1)"
            view="catalog"
            component="visual:"+hashlib.sha256((view+"\n"+path).encode()).hexdigest()[:32]
            img=io.BytesIO();Image.new("RGB",(160,120),"white").save(img,"PNG")
            obj={"reportId":"a"*32,"componentId":component,"text":"Improve the chart labels.","selection":{"viewId":view,"selector":path,"anchor":None},"image":base64.b64encode(img.getvalue()).decode()}
            assert request(origin,"/api/feedback",obj,{**auth,"Origin":"https://bad.example"})[0]==403
            assert request(origin,"/api/feedback",obj,auth)[0]==201
            assert request(origin,"/api/feedback",obj,auth)[0]==200
            assert request(origin,"/api/feedback",{**obj,"text":"A conflicting report"},auth)[0]==409
            target={"componentId":"full-12","instanceId":"full-12","viewId":"session","revision":"123456abcdef","selection":{"scope":"card","viewId":"session","selector":"self"},"metadata":{"mode":"light","stage":1}}
            legacy={"reportId":"b"*32,"text":"Preserve the card context.","target":target}
            assert request(origin,"/api/feedback/host",legacy,auth)[0]==201
            assert request(origin,"/api/feedback/host",legacy,auth)[0]==200
            assert request(origin,"/api/feedback/host",{**legacy,"target":{**target,"metadata":{"stage":2}}},auth)[0]==409
            p.terminate();p.wait();p=start_service()
            assert request(origin,"/api/feedback",obj,auth)[0]==200
            with sqlite3.connect(db) as c:
                assert c.execute("select count(*) from reports").fetchone()[0]==2
                assert c.execute("select component_id,revision from reports where id=?",("b"*32,)).fetchone()==("full-12","123456abcdef")
                assert json.loads(c.execute("select metadata from report_host_context").fetchone()[0])=={"scope":"card","mode":"light","stage":1}
                assert c.execute("select count(*) from report_images").fetchone()[0]==1
                assert c.execute("pragma integrity_check").fetchone()[0]=="ok"
            print("PASS: Node host, token and origin protection, asset, selection, image, host metadata, idempotency, restart persistence")
        finally:
            g.terminate();g.wait();p.terminate();p.wait()
if __name__=="__main__":run()
