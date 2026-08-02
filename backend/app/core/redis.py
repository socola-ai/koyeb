from __future__ import annotations
import asyncio, json, os, time
from typing import Any, List, Optional, Tuple
import httpx
from app.config import config
from app.logger import logger

_DTO=5.0
_DR=3
_RD=[0.2,0.5,1.0]

def _ru(): return os.getenv("UPSTASH_REDIS_REST_URL","").rstrip("/")
def _rt(): return os.getenv("UPSTASH_REDIS_REST_TOKEN","")
class UpstashRedisClient:
    _instance=None
    def __new__(cls):
        if cls._instance is None: cls._instance=super().__new__(cls)
        return cls._instance
    def __init__(self):
        if getattr(self,"_i",False): return
        self._i=True
        self._url=_ru()
        self._token=_rt()
        self._prefix=getattr(config,"REDIS_KEY_PREFIX","mingle:")
        self._timeout=float(getattr(config,"REDIS_TIMEOUT",_DTO))
        self._mr=int(getattr(config,"REDIS_MAX_RETRIES",_DR))
        self._http=None
        self._c=False
        self._a=bool(self._url and self._token)
        self._l=None
    @property
    def available(self): return self._a
    @property
    def connected(self): return self._c
    @property
    def latency(self): return self._l
    @property
    def prefix(self): return self._prefix
    def _eh(self):
        if self._http is None or self._http.is_closed:
            self._http=httpx.AsyncClient(timeout=httpx.Timeout(self._timeout,connect=self._timeout),limits=httpx.Limits(max_connections=20,max_keepalive_connections=10))
        return self._http
    async def connect(self):
        if not self._a:
            logger.warning("Upstash Redis REST credentials not configured")
            return False
        try:
            s=time.monotonic()
            await self.execute("PING")
            self._l=round((time.monotonic()-s)*1000,2)
            self._c=True
            logger.info(f"[OK] Upstash Redis REST connected ({self._l}ms)")
            return True
        except Exception as e:
            self._c=False
            logger.warning(f"Upstash connect failed: {e}")
            return False
    async def disconnect(self):
        if self._http and not self._http.is_closed:
            try: await self._http.aclose()
            except Exception as e: logger.warning(f"HTTP close: {e}")
        self._http=None
        self._c=False
    async def check_health(self):
        if not self._a: return False
        try:
            s=time.monotonic()
            await self.execute("PING")
            self._l=round((time.monotonic()-s)*1000,2)
            self._c=True
            return True
        except Exception:
            self._c=False
            return False
    def _k(self,key): return f"{self._prefix}{key}"
    async def execute(self,command,*args):
        if not self._a: return None
        http=self._eh()
        p=[command.upper()]
        for a in args:
            if isinstance(a,bytes): p.append(a.decode("utf-8"))
            elif isinstance(a,(dict,list)): p.append(json.dumps(a))
            else: p.append(str(a))
        h={"Authorization":f"Bearer {self._token}"}
        le=None
        for i in range(self._mr):
            try:
                r=await http.post(f"{self._url}/",headers=h,json=p)
                if r.status_code==200: return r.json().get("result")
                if r.status_code>=500 and i<self._mr-1:
                    await asyncio.sleep(_RD[min(i,len(_RD)-1)]); continue
                logger.error(f"Upstash error {r.status_code}: {r.text[:300]}"); return None
            except (httpx.TimeoutException,httpx.ConnectError) as e:
                le=e
                if i<self._mr-1: await asyncio.sleep(_RD[min(i,len(_RD)-1)])
            except Exception as e:
                le=e; logger.error(f"Upstash execute: {e}"); break
        self._c=False
        if le: logger.error(f"Upstash retries: {le}")
        return None
    async def execute_pipeline(self,cmds):
        if not self._a or not cmds: return []
        http=self._eh()
        pp=[]
        for ct in cmds:
            ps=[ct[0].upper()]
            for a in ct[1:]:
                if isinstance(a,bytes): ps.append(a.decode("utf-8"))
                elif isinstance(a,(dict,list)): ps.append(json.dumps(a))
                else: ps.append(str(a))
            pp.append(ps)
        h={"Authorization":f"Bearer {self._token}"}
        try:
            r=await http.post(f"{self._url}/pipeline",headers=h,json=pp)
            if r.status_code==200:
                return [x.get("result") if isinstance(x,dict) else None for x in r.json()]
            logger.error(f"Upstash pipe {r.status_code}"); return []
        except Exception as e:
            logger.error(f"Upstash pipe: {e}"); self._c=False; return []

def get_redis(): return UpstashRedisClient()
async def get_redis_dep(): return get_redis()
__all__=["UpstashRedisClient","get_redis","get_redis_dep"]
