// MiniBuddies 개인 배경 저장소 — 내 PC끼리 배경을 주고받는 곳
// R2 바인딩 WALLS 하나 + 비밀 값 WALL_KEY. /pub/ 두 개 말고는 x-wall-key 헤더가 WALL_KEY 와 같아야 함.
//   (키 없이) GET /pub/list            → {ok, items, titles}  public.json 에 적힌 배경만 (기본 세트)
//   (키 없이) GET /pub/f/<key>         → 기본 세트 배경 파일만
//   POST /pub/set  body {id: 제목}     → 기본 세트 목록 바꾸기
//   GET  /list                         → {ok, items:[{key,size}]}
//   GET  /f/<key>                      → 파일 (Range 지원)
//   PUT  /f/<key>                      → 통째로 올리기 (100MB 미만)
//   POST /mpu/create?key=              → {uploadId}           (큰 파일 나눠 올리기)
//   PUT  /mpu/part?key=&id=&n=         → {partNumber, etag}
//   POST /mpu/complete?key=&id=        body {parts:[{partNumber,etag}]}
//   POST /mpu/abort?key=&id=
//   POST /del?key=                     → 지우기

const KEY_OK = /^walls\/[0-9A-Za-z_.-]{1,64}\/[^\0]{1,400}$/;
const json = (d, s = 200) => new Response(JSON.stringify(d), { status: s, headers: { "content-type": "application/json; charset=utf-8" } });

function same(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length || !a.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

function okKey(k) {
  return k && KEY_OK.test(k) && !k.split("/").some((s) => s === "" || s === "." || s === "..");
}

async function serve(req, env, key) {
  const range = req.headers.get("range");
  const m = range && /^bytes=(\d+)-(\d*)$/.exec(range);
  const opt = m ? { range: m[2] ? { offset: +m[1], length: +m[2] - +m[1] + 1 } : { offset: +m[1] } } : {};
  const o = await env.WALLS.get(key, opt);
  if (!o) return json({ ok: false, error: "none" }, 404);
  const h = new Headers({ "content-type": "application/octet-stream", "accept-ranges": "bytes" });
  if (m) {
    const end = m[2] ? +m[2] : o.size - 1;
    h.set("content-range", `bytes ${m[1]}-${end}/${o.size}`);
    h.set("content-length", String(end - +m[1] + 1));
    return new Response(o.body, { status: 206, headers: h });
  }
  h.set("content-length", String(o.size));
  return new Response(o.body, { headers: h });
}

async function pubIds(env) {
  try { const o = await env.WALLS.get("public.json"); return o ? await o.json() : {}; } catch (e) { return {}; }
}

async function listPrefix(env, prefix) {
  const items = [];
  let cursor;
  do {
    const r = await env.WALLS.list({ prefix, cursor, limit: 1000 });
    for (const o of r.objects) items.push({ key: o.key, size: o.size });
    cursor = r.truncated ? r.cursor : undefined;
  } while (cursor);
  return items;
}

export default {
  async fetch(req, env) {
    const u0 = new URL(req.url);
    if (req.method === "GET" && u0.pathname === "/pub/list") {
      const titles = await pubIds(env);
      let items = [];
      for (const id of Object.keys(titles)) if (/^[0-9A-Za-z_.-]{1,64}$/.test(id)) items = items.concat(await listPrefix(env, "walls/" + id + "/"));
      return json({ ok: true, items, titles });
    }
    if (req.method === "GET" && u0.pathname.startsWith("/pub/f/")) {
      const key = decodeURIComponent(u0.pathname.slice(7));
      if (!okKey(key)) return json({ ok: false, error: "bad key" }, 400);
      const titles = await pubIds(env);
      if (!Object.prototype.hasOwnProperty.call(titles, key.split("/")[1])) return json({ ok: false, error: "key" }, 403);
      return serve(req, env, key);
    }
    if (!env.WALL_KEY || !same(req.headers.get("x-wall-key") || "", env.WALL_KEY)) return json({ ok: false, error: "key" }, 403);
    const url = new URL(req.url);
    const p = url.pathname;
    const q = (n) => url.searchParams.get(n) || "";

    if (req.method === "GET" && p === "/list") return json({ ok: true, items: await listPrefix(env, "walls/") });
    if (req.method === "POST" && p === "/pub/set") {
      const d = await req.json();
      if (!d || typeof d !== "object" || Array.isArray(d)) return json({ ok: false, error: "bad" }, 400);
      await env.WALLS.put("public.json", JSON.stringify(d));
      return json({ ok: true });
    }

    if (p.startsWith("/f/")) {
      const key = decodeURIComponent(p.slice(3));
      if (!okKey(key)) return json({ ok: false, error: "bad key" }, 400);
      if (req.method === "GET") return serve(req, env, key);
      if (req.method === "PUT") {
        await env.WALLS.put(key, req.body);
        return json({ ok: true });
      }
    }

    const key = q("key");
    if (p.startsWith("/mpu/") || p === "/del") {
      if (!okKey(key)) return json({ ok: false, error: "bad key" }, 400);
    }
    if (req.method === "POST" && p === "/mpu/create") {
      const u = await env.WALLS.createMultipartUpload(key);
      return json({ ok: true, uploadId: u.uploadId });
    }
    if (req.method === "PUT" && p === "/mpu/part") {
      const u = env.WALLS.resumeMultipartUpload(key, q("id"));
      const part = await u.uploadPart(parseInt(q("n"), 10), req.body);
      return json({ ok: true, partNumber: part.partNumber, etag: part.etag });
    }
    if (req.method === "POST" && p === "/mpu/complete") {
      const u = env.WALLS.resumeMultipartUpload(key, q("id"));
      const body = await req.json();
      await u.complete(body.parts || []);
      return json({ ok: true });
    }
    if (req.method === "POST" && p === "/mpu/abort") {
      await env.WALLS.resumeMultipartUpload(key, q("id")).abort();
      return json({ ok: true });
    }
    if (req.method === "POST" && p === "/del") {
      await env.WALLS.delete(key);
      return json({ ok: true });
    }
    return json({ ok: false, error: "no route" }, 404);
  },
};
