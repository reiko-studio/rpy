"""Run with RPY_TEST_ENV and RPY_TEST_BINARY pointing to an existing environment and built rpy."""
import os, subprocess, tempfile, json, urllib.request, urllib.parse, concurrent.futures, socket
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/'.rpy/envs'; p.mkdir(parents=True)
    (p/'exp').symlink_to(os.environ['RPY_TEST_ENV'])
    env=dict(os.environ,HOME=tmp)
    config=Path(tmp)/".jupyter"
    config.mkdir()
    (config/"jupyter_notebook_config.py").write_text("c.NotebookApp.token = ''\n")
    (config/"jupyter_server_config.py").write_text("c.IdentityProvider.token = ''\nc.ServerApp.token = ''\n")
    def run(action,*args,ok=True):
        r=subprocess.run([os.environ['RPY_TEST_BINARY'],'env','jupyter',action,'exp',*args],env=env,capture_output=True,text=True)
        if ok and r.returncode: raise AssertionError(r.stderr)
        return r
    def api(url,path,data=None):
        split=urllib.parse.urlsplit(url)
        token=urllib.parse.parse_qs(split.query)['token'][0]
        req=urllib.request.Request(f'{split.scheme}://{split.netloc}/api/{path}', headers={'Authorization':'token '+token,'Content-Type':'application/json'}, data=json.dumps(data).encode() if data is not None else None)
        with urllib.request.urlopen(req,timeout=10) as res: return json.load(res)
    try:
        with concurrent.futures.ThreadPoolExecutor() as pool:
            results=list(pool.map(lambda _:run('start','--no-browser'),range(2)))
        urls=[r.stdout.split('URL: ',1)[1].splitlines()[0] for r in results]
        assert urls[0]==urls[1]
        url=urls[0]
        state=Path(tmp)/'.local/state/rpy/jupyter/exp'
        rec=json.loads((state/'server.json').read_text())
        assert 'running' in run('status').stdout
        kernel=api(url,'kernels',{'name':'rpy-shared'})
        spec=api(url,'kernelspecs')['kernelspecs']['rpy-shared']['spec']
        assert spec['argv'][0]==str(p/'exp/bin/python'),spec
        # Execute in the live kernel using jupyter_client's connection file.
        runtime=state/rec['nonce']
        check="""import sys
from jupyter_client import BlockingKernelClient
client=BlockingKernelClient(connection_file=sys.argv[1]); client.load_connection_file(); client.start_channels(); client.wait_for_ready(timeout=15)
msg=client.execute('import sys; print(sys.executable)')
while True:
 m=client.get_iopub_msg(timeout=15)
 if m['parent_header'].get('msg_id')==msg and m['msg_type']=='stream':
  print(m['content']['text'].strip()); break
client.stop_channels()
"""
        output=subprocess.check_output([str(p/'exp/bin/python'),'-c',check,str(runtime/f"kernel-{kernel['id']}.json")],text=True)
        assert output.strip()==str(p/'exp/bin/python'),output
        token=urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)['token'][0]
        assert token not in (state/'server.log').read_text()
        assert (state/'server.json').stat().st_mode & 0o077 == 0
        run('stop'); assert 'stopped' in run('status').stdout
        # A stale record pointing at an unrelated live process must never stop it.
        rec['pid']=os.getpid()
        (state/'server.json').write_text(json.dumps(rec))
        run('stop')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0)); sock.listen()
            r=run('start','--no-browser','--port',str(sock.getsockname()[1]),ok=False)
            assert r.returncode != 0
        print('PASS real shared JupyterLab, concurrent duplicate start, live kernel interpreter, private records, redacted logs, stale PID safety, occupied port, stop.')
    finally:
        run('stop',ok=False)
