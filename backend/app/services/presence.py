from __future__ import annotations
import json
from datetime import datetime
from typing import Dict, List, Optional
from app.core.redis import get_redis
from app.config import config

class PresenceService:
    def __init__(self):
        self._redis = get_redis()
        self._pttl = int(getattr(config, "REDIS_PRESENCE_TTL", 120))
        self._tttl = int(getattr(config, "REDIS_TYPING_TTL", 5))
    async def set_user_online(self, uid, sid):
        k = self._redis._k
        now = datetime.utcnow().isoformat()
        await self._redis.execute_pipeline([("SADD",k("online:users"),str(uid)),("SADD",k(f"user:{uid}:sockets"),str(sid)),("SET",k(f"socket:{sid}:user"),str(uid),"EX",str(self._pttl)),("HSET",k(f"user:{uid}:status"),"isOnline","true","lastSeen",now),("EXPIRE",k(f"user:{uid}:status"),str(self._pttl))])
    async def set_user_offline(self, uid, sid):
        k = self._redis._k
        await self._redis.execute_pipeline([("SREM",k(f"user:{uid}:sockets"),str(sid)),("DEL",k(f"socket:{sid}:user"))])
        r = await self._redis.execute("SCARD",k(f"user:{uid}:sockets"))
        if not r or int(r)==0:
            now=datetime.utcnow().isoformat()
            await self._redis.execute_pipeline([("SREM",k("online:users"),str(uid)),("DEL",k(f"user:{uid}:sockets")),("HSET",k(f"user:{uid}:status"),"isOnline","false","lastSeen",now),("EXPIRE",k(f"user:{uid}:status"),"3600")])
    async def refresh_presence(self, uid, sid):
        k = self._redis._k
        await self._redis.execute_pipeline([("EXPIRE",k(f"socket:{sid}:user"),str(self._pttl)),("EXPIRE",k(f"user:{uid}:status"),str(self._pttl))])
    async def is_user_online(self, uid):
        r = await self._redis.execute("SISMEMBER",self._redis._k("online:users"),str(uid))
        return bool(r)
    async def get_online_users(self):
        r = await self._redis.execute("SMEMBERS",self._redis._k("online:users"))
        return list(r) if r else []
    async def get_user_sockets(self, uid):
        r = await self._redis.execute("SMEMBERS",self._redis._k(f"user:{uid}:sockets"))
        return list(r) if r else []
    async def get_user_id_by_socket(self, sid):
        r = await self._redis.execute("GET",self._redis._k(f"socket:{sid}:user"))
        return str(r) if r else None
    async def get_user_status(self, uid):
        r = await self._redis.execute("HGETALL",self._redis._k(f"user:{uid}:status"))
        if not r or not isinstance(r,dict): return {"isOnline":False,"lastSeen":datetime.utcnow().isoformat()}
        return {"isOnline":r.get("isOnline")=="true","lastSeen":r.get("lastSeen",datetime.utcnow().isoformat())}
    async def set_typing(self, cid, uid, ttl=None):
        ttl=ttl or self._tttl
        await self._redis.execute("SET",self._redis._k(f"typing:{cid}:{uid}"),"1","EX",str(ttl))
    async def clear_typing(self, cid, uid):
        await self._redis.execute("DEL",self._redis._k(f"typing:{cid}:{uid}"))
    async def get_typing_users(self, cid):
        users=[]
        cursor="0"
        p=self._redis._k(f"typing:{cid}:*")
        while True:
            r=await self._redis.execute("SCAN",cursor,"MATCH",p,"COUNT","100")
            if not r or not isinstance(r,list) or len(r)<2: break
            cursor=r[0]
            for key in r[1]:
                parts=str(key).split(":")
                if len(parts)>=4: users.append(parts[-1])
            if cursor=="0": break
        return users
    async def set_unread_count(self, uid, cid, count):
        await self._redis.execute("HSET",self._redis._k(f"unread:{uid}"),str(cid),str(count))
    async def get_unread_count(self, uid, cid):
        r=await self._redis.execute("HGET",self._redis._k(f"unread:{uid}"),str(cid))
        return int(r) if r else 0
    async def get_all_unread_counts(self, uid):
        r=await self._redis.execute("HGETALL",self._redis._k(f"unread:{uid}"))
        if not r or not isinstance(r,dict): return {}
        return {k:int(v) for k,v in r.items()}
    async def clear_unread_count(self, uid, cid):
        await self._redis.execute("HDEL",self._redis._k(f"unread:{uid}"),str(cid))
    async def check_and_set_message_dedup(self, cmid, ttl=60):
        r=await self._redis.execute("SET",self._redis._k(f"msg:dedup:{cmid}"),"1","EX",str(ttl),"NX")
        return bool(r)
    async def set_upload_progress(self, uid, prog, ttl=300):
        await self._redis.execute("SET",self._redis._k(f"upload:{uid}:progress"),str(prog),"EX",str(ttl))
    async def get_upload_progress(self, uid):
        r=await self._redis.execute("GET",self._redis._k(f"upload:{uid}:progress"))
        return float(r) if r else 0.0
    async def delete_upload_progress(self, uid):
        await self._redis.execute("DEL",self._redis._k(f"upload:{uid}:progress"))

presence_service = PresenceService()
