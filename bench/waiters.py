"""Posts per second from 16 writers while readers wait on other mailboxes, and the server's CPU use.

  python3 bench/waiters.py BOARD READERS [SECONDS]

Each reader holds GET /v1/bus/read?wait=30. idle_cpu is the server's share of one core with nobody posting.
"""
import http.client, json, os, shutil, socket, subprocess, sys, tempfile, threading, time

board,nw,secs=os.path.abspath(sys.argv[1]),int(sys.argv[2]),float(sys.argv[3]) if len(sys.argv)>3 else 8.0
d=tempfile.mkdtemp(prefix='wb'); s=socket.socket(); s.bind(('127.0.0.1',0)); port=s.getsockname()[1]; s.close()
subprocess.run([board,'init','--data-dir',d],check=True,stdout=subprocess.DEVNULL)
p=subprocess.Popen([board,'--db',d+'/board.db','serve','--data-dir',d,'--host','127.0.0.1','--port',str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def cpu():
    f=open('/proc/%d/stat'%p.pid).read().rsplit(')',1)[1].split(); return (int(f[11])+int(f[12]))/os.sysconf('SC_CLK_TCK')
try:
    for _ in range(100):
        try: socket.create_connection(('127.0.0.1',port),1).close(); break
        except OSError: time.sleep(.05)
    tok=open(d+'/operator.token').read().strip(); H={'Authorization':'Bearer '+tok,'Content-Type':'application/json'}
    ws=[]
    for i in range(nw):
        c=socket.create_connection(('127.0.0.1',port)); c.sendall(('GET /v1/bus/read?recipient=w%d&after=0&wait=30 HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer %s\r\n\r\n'%(i,tok)).encode()); ws.append(c)
    time.sleep(1); a=cpu(); time.sleep(4); idle=(cpu()-a)/4
    n=[0]*16; err=[0]; end=time.time()+secs; lat=[]
    def w(k):
        c=http.client.HTTPConnection('127.0.0.1',port); j=0
        while time.time()<end:
            t=time.time(); c.request('POST','/v1/bus/post',json.dumps(dict(sender='s%d'%k,key='k%d-%d'%(k,j),recipient='x',kind='note',summary='y'*200,evidence=[])),H); r=c.getresponse(); r.read(); j+=1
            lat.append(time.time()-t)
            if r.status==201: n[k]+=1
            else: err[0]+=1
    a=cpu(); T=[threading.Thread(target=w,args=(k,)) for k in range(16)]; [t.start() for t in T]; [t.join() for t in T]; load=(cpu()-a)/secs
    lat.sort(); print('%s waiters=%d idle_cpu=%.0f%% posts/s=%.0f load_cpu=%.0f%% p50=%.0fms p99=%.0fms errors=%d loadavg=%s'%(os.path.basename(board),nw,idle*100,sum(n)/secs,load*100,lat[len(lat)//2]*1e3,lat[int(len(lat)*.99)]*1e3,err[0],open('/proc/loadavg').read().split()[0]))
finally:
    p.terminate(); p.wait(); shutil.rmtree(d)
