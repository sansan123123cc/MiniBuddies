// MiniBuddies 창작마당 — 팩(.mbpack) 올리기·목록·받기·신고
// R2 바인딩 PACKS 하나만 씀: index.json(목록), packs/<id>.mbpack, previews/<id>.png, rl/<날짜>.json(하루 올리기 횟수)
// 선택: 환경 변수 ADMIN_KEY 를 넣어 두면 /admin/hide, /admin/delete 사용 가능 (없으면 관리자 기능 꺼짐)

const MAX_PACK = 20 * 1024 * 1024;       // 팩 하나 최대 20MB
const MAX_ENTRIES = 3000;
const DAILY_UPLOADS = 10;                 // PC(올리는 사람) 하나당 하루 최대
const HIDE_REPORTS = 3;                   // 신고가 이만큼 쌓이면 자동 숨김
const ID = /^[a-z0-9][a-z0-9_-]{0,47}$/;
const NAME_OK = /^(pack\.json|plugin\.json|preview\.png|character\/(0|[1-9][0-9]{0,3})\.png|character\/meta\.json|character\/name\.txt|character\/lines\.json|assets\/[a-f0-9]{24}\.png|rig\/(rig|bones|clips|behaviors|controls)\.json|rig\/parts\/[a-f0-9]{24}\.png|skins\/[a-z0-9][a-z0-9_-]{0,47}\/((0|[1-9][0-9]{0,3})\.png|meta\.json|name\.txt|lines\.json))$/;
// 앱과 동일하게 뼈 수와 관계없이 rig/parts/ 아래의 PNG 파일 수만 센다.
const RIG_FILE = "rig/rig.json";
const RIG_SECTIONS = new Set(["bones", "clips", "behaviors", "controls"]);
const SECTION_FILES = new Set([...RIG_SECTIONS].map((k) => "rig/" + k + ".json"));
const PART_FILE = /^rig\/parts\/[a-f0-9]{24}\.png$/;
const MAX_PARTS = 128;
const FB_DAILY = 5, FB_DAYS = 90, FB_PIC_DAYS = 30, FB_PIC = 400 * 1024;      // 의견: 하루 한 사람 5번, 90일(그림 30일) 보관
const FB_ID = /^[0-9]{13}-[a-f0-9]{8}$/;
const CORS = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "content-type, x-owner-key, x-author, x-admin-key", "Access-Control-Allow-Methods": "GET, POST, OPTIONS" };

const json = (d, s = 200, extra = {}) => new Response(JSON.stringify(d), { status: s, headers: { "content-type": "application/json; charset=utf-8", ...CORS, ...extra } });
const err = (msg, s = 400) => json({ ok: false, error: msg }, s);

async function sha(text) {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
}

// ── 아주 작은 ZIP 읽기 (중앙 디렉터리만 보고, 필요한 파일만 풂) ──
function zipEntries(buf) {
  const v = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  let eocd = -1;
  for (let i = buf.length - 22; i >= Math.max(0, buf.length - 65557); i--) {
    if (v.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
  }
  if (eocd < 0) throw new Error("ZIP 파일이 아니에요.");
  const count = v.getUint16(eocd + 10, true);
  let p = v.getUint32(eocd + 16, true);
  if (count > MAX_ENTRIES) throw new Error("팩 안의 파일이 너무 많아요.");
  const out = [];
  const dec = new TextDecoder();
  for (let k = 0; k < count; k++) {
    if (p + 46 > buf.length || v.getUint32(p, true) !== 0x02014b50) throw new Error("ZIP 목록이 깨져 있어요.");
    const flags = v.getUint16(p + 8, true), method = v.getUint16(p + 10, true);
    const csize = v.getUint32(p + 20, true), usize = v.getUint32(p + 24, true);
    const nlen = v.getUint16(p + 28, true), xlen = v.getUint16(p + 30, true), clen = v.getUint16(p + 32, true);
    const local = v.getUint32(p + 42, true);
    const name = dec.decode(buf.subarray(p + 46, p + 46 + nlen));
    out.push({ name, flags, method, csize, usize, local });
    p += 46 + nlen + xlen + clen;
  }
  return out;
}

async function zipRead(buf, e) {
  const v = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  if (v.getUint32(e.local, true) !== 0x04034b50) throw new Error("ZIP 파일이 깨져 있어요.");
  const start = e.local + 30 + v.getUint16(e.local + 26, true) + v.getUint16(e.local + 28, true);
  const raw = buf.subarray(start, start + e.csize);
  if (e.method === 0 && raw.byteLength === e.usize) return raw;
  if (e.method !== 8) throw new Error("지원하지 않는 압축 방식이에요.");
  const reader = new Blob([raw]).stream().pipeThrough(new DecompressionStream("deflate-raw")).getReader();
  const out = new Uint8Array(e.usize);
  let offset = 0;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    if (offset + value.length > out.length) {
      await reader.cancel();
      throw new Error("압축 크기가 맞지 않아요.");
    }
    out.set(value, offset);
    offset += value.length;
  }
  if (offset !== out.length) throw new Error("압축 크기가 맞지 않아요.");
  return out;
}

function cleanText(s, max) {
  return typeof s === "string" ? s.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "").slice(0, max) : "";
}

async function inspect(buf) {
  const entries = zipEntries(buf);
  const seen = new Set();
  let total = 0, rigSize = 0;
  const sections = [];
  for (const e of entries) {
    if (!NAME_OK.test(e.name)) throw new Error("지원하지 않는 파일이 들어 있어요: " + e.name.slice(0, 80));
    if (seen.has(e.name)) throw new Error("같은 파일이 두 번 들어 있어요.");
    if (e.flags & 1) throw new Error("암호 걸린 팩은 올릴 수 없어요.");
    const section = SECTION_FILES.has(e.name);
    if (section) sections.push(e);
    if (section || e.name === RIG_FILE) rigSize += e.usize;
    const limit = PART_FILE.test(e.name) ? 4 * 1024 * 1024
      : (section || e.name.endsWith(".png") ? 1024 * 1024 : 64 * 1024);
    if (e.usize > limit) throw new Error("파일이 너무 커요: " + e.name);
    seen.add(e.name);
    total += e.usize;
  }
  if (rigSize > 2 * 1024 * 1024) throw new Error("리깅 설정이 너무 커요.");
  if (total > 128 * 1024 * 1024) throw new Error("압축 해제 크기가 너무 커요.");
  const pj = entries.find((e) => e.name === "pack.json");
  if (!pj) throw new Error("pack.json 이 없어요. MiniBuddies 팩인지 확인해 주세요.");
  let info;
  try { info = JSON.parse(new TextDecoder().decode(await zipRead(buf, pj))); } catch (x) { throw new Error("pack.json 을 읽지 못했어요."); }
  // 버전 1 = 보통 팩(리깅 원본을 같이 넣을 수도 있음), 2 = 경량 리깅 팩(리깅 원본만, 그림은 앱이 만듦)
  if (!info || info.format !== "minibuddies-pack" || (info.version !== 1 && info.version !== 2)) throw new Error("지원하지 않는 팩 버전이에요.");
  if (!ID.test(info.id || "")) throw new Error("팩 ID 형식이 올바르지 않아요.");
  if (!["character", "plugin", "skin"].includes(info.kind)) throw new Error("지원하지 않는 팩 종류예요.");
  const rig = info.rig === undefined ? false : info.rig;
  const parts = [...seen].filter((n) => PART_FILE.test(n)).length;
  if (typeof rig !== "boolean" || rig !== seen.has(RIG_FILE) || (rig && info.kind !== "character") || (!rig && (parts || sections.length)))
    throw new Error("팩의 리깅 정보와 파일이 일치하지 않아요.");
  if (parts > MAX_PARTS) throw new Error("리깅 파츠 이미지는 최대 " + MAX_PARTS + "장이에요.");
  if (info.version === 2 && (!rig || seen.has("character/meta.json"))) throw new Error("경량 팩에는 리깅 원본만 넣어 주세요.");
  if (rig) {
    try {
      const read = async (entry) => JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(await zipRead(buf, entry)));
      const r = await read(entries.find((e) => e.name === RIG_FILE));
      if (!r || typeof r !== "object" || Array.isArray(r)) throw new Error();
      const keys = r.sections === undefined ? [] : r.sections;
      if (!Array.isArray(keys) || keys.length !== sections.length || new Set(keys).size !== keys.length)
        throw new Error();
      for (const key of keys) {
        if (!RIG_SECTIONS.has(key) || !r.source || typeof r.source !== "object"
            || Array.isArray(r.source) || Object.hasOwn(r.source, key)) throw new Error();
        const part = await read(sections.find((e) => e.name === "rig/" + key + ".json"));
        if (!part || typeof part !== "object" || Array.isArray(part) !== (key === "bones" || key === "clips"))
          throw new Error();
      }
    } catch (x) { throw new Error("리깅 정보(rig.json)와 분리한 설정 파일을 확인해 주세요."); }
  }
  const name = cleanText(info.name, 80).trim();
  if (!name) throw new Error("팩 이름이 비어 있어요.");
  let preview = null;
  const pv = entries.find((e) => e.name === "preview.png");
  if (pv) {
    preview = await zipRead(buf, pv);
    if (!(preview[0] === 0x89 && preview[1] === 0x50 && preview[2] === 0x4e && preview[3] === 0x47)) throw new Error("미리보기 그림이 PNG 가 아니에요.");
  }
  return {
    id: info.id, kind: info.kind, name,
    author: cleanText(info.author, 80), description: cleanText(info.description, 500),
    target: info.kind === "skin" ? cleanText(info.target, 48) : "",
    actions: info.actions | 0, frames: info.frames | 0, preview,
    rig, compact: info.version === 2,
  };
}

const KEEP_DAYS = 90;
const kstDay = (t = Date.now(), back = 0) => new Date(t + 9 * 3600e3 - back * 86400e3).toISOString().slice(0, 10);

async function readJson(env, key, fallback) {
  const o = await env.PACKS.get(key);
  if (!o) return fallback;
  try { return await o.json(); } catch (x) { return fallback; }
}

async function bump(env, id, slot) {          // slot 0 = 조회, 1 = 받기
  const st = await readJson(env, "stats.json", { days: {}, total: {} });
  st.days = st.days || {}; st.total = st.total || {};
  const today = kstDay();
  const day = st.days[today] = st.days[today] || {};
  const d = day[id] = day[id] || [0, 0];
  d[slot] += 1;
  const t = st.total[id] = st.total[id] || [0, 0];
  t[slot] += 1;
  const oldest = kstDay(Date.now(), KEEP_DAYS);
  for (const k of Object.keys(st.days)) if (k < oldest) delete st.days[k];
  await env.PACKS.put("stats.json", JSON.stringify(st));
}

function periodStats(st, downloads, id) {
  const out = {};
  for (const n of [1, 7, 30]) {
    const from = kstDay(Date.now(), n - 1);
    let v = 0, d = 0;
    for (const [day, ids] of Object.entries(st.days || {})) {
      if (day >= from && ids[id]) { v += ids[id][0]; d += ids[id][1]; }
    }
    out[n] = [v, d];
  }
  out.all = [((st.total || {})[id] || [0, 0])[0], downloads[id] || 0];
  return out;
}

async function getIndex(env) {
  const o = await env.PACKS.get("index.json");
  if (!o) return { packs: {} };
  try { return await o.json(); } catch (x) { return { packs: {} }; }
}
const putIndex = (env, idx) => env.PACKS.put("index.json", JSON.stringify(idx), { httpMetadata: { contentType: "application/json" } });

function publicList(idx) {
  return Object.values(idx.packs).filter((p) => !p.hidden).sort((a, b) => b.updated - a.updated)
    .map(({ owner, reporters, ...p }) => ({ ...p, by: owner.slice(0, 16) }));
}

async function upload(req, env) {
  const ownerKey = req.headers.get("x-owner-key") || "";
  if (ownerKey.length < 16 || ownerKey.length > 128) return err("올리는 사람 키가 없어요. 펫을 업데이트해 주세요.");
  const len = +req.headers.get("content-length") || 0;
  if (len > MAX_PACK) return err("팩이 너무 커요. (최대 20MB)", 413);
  const buf = new Uint8Array(await req.arrayBuffer());
  if (buf.length > MAX_PACK) return err("팩이 너무 커요. (최대 20MB)", 413);
  if (buf.length < 22) return err("빈 파일이에요.");
  const owner = await sha("mb-owner:" + ownerKey);
  // 하루 올리기 횟수 제한
  const day = new Date().toISOString().slice(0, 10);
  const rlKey = `rl/${day}.json`;
  const rlo = await env.PACKS.get(rlKey);
  const rl = rlo ? await rlo.json() : {};
  if ((rl[owner] || 0) >= DAILY_UPLOADS) return err(`오늘은 더 올릴 수 없어요. (하루 ${DAILY_UPLOADS}번)`, 429);
  let meta;
  try { meta = await inspect(buf); } catch (x) { return err(String(x.message || x)); }
  const idx = await getIndex(env);
  const old = idx.packs[meta.id];
  if (old && old.owner !== owner) return err("이 팩 ID는 다른 사람이 이미 올렸어요. 팩 ID를 바꿔 주세요.", 409);
  if (old && old.hidden === "admin") return err("관리자가 내린 팩이라 다시 올릴 수 없어요.", 403);
  const now = Date.now();
  await env.PACKS.put(`packs/${meta.id}.mbpack`, buf, { httpMetadata: { contentType: "application/zip" } });
  if (meta.preview) await env.PACKS.put(`previews/${meta.id}.png`, meta.preview, { httpMetadata: { contentType: "image/png" } });
  else await env.PACKS.delete(`previews/${meta.id}.png`);
  const { preview, ...rest } = meta;
  idx.packs[meta.id] = {
    ...rest, size: buf.length, hasPreview: !!preview, owner,
    created: old ? old.created : now, updated: now, version: old ? (old.version || 1) + 1 : 1,
    reports: 0, reporters: [], hidden: false,
  };
  await putIndex(env, idx);
  rl[owner] = (rl[owner] || 0) + 1;
  await env.PACKS.put(rlKey, JSON.stringify(rl));
  return json({ ok: true, id: meta.id, version: idx.packs[meta.id].version, updated: !!old });
}

async function report(id, req, env) {
  const ownerKey = req.headers.get("x-owner-key") || "";
  if (ownerKey.length < 16) return err("신고하려면 펫을 업데이트해 주세요.");
  const who = (await sha("mb-owner:" + ownerKey)).slice(0, 16);
  const idx = await getIndex(env);
  const p = idx.packs[id];
  if (!p) return err("없는 팩이에요.", 404);
  p.reporters = p.reporters || [];
  if (!p.reporters.includes(who)) {
    p.reporters.push(who);
    p.reports = p.reporters.length;
    if (p.reports >= HIDE_REPORTS && !p.hidden) p.hidden = "reports";
    await putIndex(env, idx);
  }
  return json({ ok: true, hidden: !!p.hidden });
}

async function remove(id, req, env) {
  const ownerKey = req.headers.get("x-owner-key") || "";
  if (ownerKey.length < 16) return err("올린 사람 키가 없어요.");
  const owner = await sha("mb-owner:" + ownerKey);
  const idx = await getIndex(env);
  const p = idx.packs[id];
  if (!p) return err("없는 팩이에요.", 404);
  if (p.owner !== owner) return err("내가 올린 팩만 내릴 수 있어요.", 403);
  if (p.hidden === "admin") return err("관리자가 내린 팩이에요.", 403);
  delete idx.packs[id];
  await env.PACKS.delete(`packs/${id}.mbpack`);
  await env.PACKS.delete(`previews/${id}.png`);
  await putIndex(env, idx);
  return json({ ok: true });
}

async function admin(action, id, req, env) {
  if (!env.ADMIN_KEY || req.headers.get("x-admin-key") !== env.ADMIN_KEY) return err("관리자 키가 맞지 않아요.", 403);
  const idx = await getIndex(env);
  const p = idx.packs[id];
  if (!p) return err("없는 팩이에요.", 404);
  if (action === "delete") {
    delete idx.packs[id];
    await env.PACKS.delete(`packs/${id}.mbpack`);
    await env.PACKS.delete(`previews/${id}.png`);
  } else if (action === "hide") p.hidden = "admin";
  else if (action === "show") { p.hidden = false; p.reports = 0; p.reporters = []; }
  await putIndex(env, idx);
  return json({ ok: true });
}

// ── 의견 (기획안 20탄 ③): fb/<시각>-<번호>.json · fbpic/<같은 이름>.png · fbrl/<날짜>.json ──
// 누구인지는 앱이 만든 임의의 번호를 한 번 더 섞어 앞 8자리만 남김 (하루 횟수 제한용). IP·이름은 안 적음
async function feedback(req, env) {
  const key = req.headers.get("x-owner-key") || "";
  if (key.length < 16 || key.length > 128) return err("펫을 업데이트해 주세요.");
  if ((+req.headers.get("content-length") || 0) > FB_PIC * 2) return err("그림이 너무 커요.", 413);
  let b;
  try { b = await req.json(); } catch (x) { return err("내용을 읽지 못했어요."); }
  const face = ["good", "soso", "bad"].includes(b.face) ? b.face : null;
  const text = cleanText(b.text, 300).trim();
  if (!face && !text) return err("표정을 고르거나 한 줄 적어 주세요.");
  const who = (await sha("mb-fb:" + key)).slice(0, 8), rlKey = `fbrl/${kstDay()}.json`, rl = await readJson(env, rlKey, {});
  if ((rl[who] || 0) >= FB_DAILY) return err(`오늘은 더 보낼 수 없어요. (하루 ${FB_DAILY}번)`, 429);
  const id = `${Date.now()}-${crypto.randomUUID().replace(/-/g, "").slice(0, 8)}`;
  let pic = false;
  if (typeof b.pic === "string" && b.pic.length < FB_PIC * 1.4) {
    const raw = Uint8Array.from(atob(b.pic), (c) => c.charCodeAt(0));
    if (raw.length <= FB_PIC && raw[0] === 0x89 && raw[1] === 0x50 && raw[2] === 0x4e && raw[3] === 0x47) { await env.PACKS.put(`fbpic/${id}.png`, raw, { httpMetadata: { contentType: "image/png" } }); pic = true; }
  }
  await env.PACKS.put(`fb/${id}.json`, JSON.stringify({ id, face, text, ver: cleanText(b.ver, 24), os: cleanText(b.os, 40), who, pic }));
  rl[who] = (rl[who] || 0) + 1;
  await env.PACKS.put(rlKey, JSON.stringify(rl));
  return json({ ok: true, id });
}

const isAdmin = (req, env) => !!env.ADMIN_KEY && req.headers.get("x-admin-key") === env.ADMIN_KEY;

async function feedbackList(env) {
  const out = [], now = Date.now();
  for (const [pre, days] of [["fb/", FB_DAYS], ["fbpic/", FB_PIC_DAYS]]) {
    let cursor;
    do {
      const l = await env.PACKS.list({ prefix: pre, cursor });
      for (const o of l.objects) {
        const t = +o.key.slice(pre.length, pre.length + 13);
        if (now - t > days * 86400e3) await env.PACKS.delete(o.key);         // 오래된 것은 볼 때 같이 지움
        else if (pre === "fb/") out.push(o.key);
      }
      cursor = l.truncated ? l.cursor : null;
    } while (cursor);
  }
  const items = (await Promise.all(out.slice(-400).map((k) => readJson(env, k, null)))).filter(Boolean).sort((a, b) => (a.id < b.id ? 1 : -1));
  for (const x of items) if (x.pic && now - +x.id.slice(0, 13) > FB_PIC_DAYS * 86400e3) x.pic = false;
  return json({ ok: true, items });
}

// 만드는 사람이 보는 화면: 열쇠(ADMIN_KEY)를 넣으면 목록. 두 낱말 넘게 겹치는 글끼리 묶어서 몇 명인지
const FB_PAGE = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>받은 의견</title><style>body{font:15px/1.6 'Malgun Gothic',sans-serif;background:#fff7fb;color:#4a3a44;max-width:860px;margin:30px auto;padding:0 16px}.c{background:#fff;border:1px solid #f3c6d8;border-radius:12px;padding:12px 16px;margin:10px 0}button,input{font:inherit;padding:6px 12px;border-radius:9px;border:1px solid #f3c6d8}small{color:#7d6573}img{max-height:150px;display:block;margin-top:6px}b.n{color:#cf3f76}</style><h2>받은 의견</h2><p><input id=k type=password placeholder="관리자 열쇠"> <button onclick=go()>보기</button> <span id=s></span></p><div id=l></div><script>
const F={good:'😊',soso:'😐',bad:'😣'},$=i=>document.getElementById(i),H=()=>({'x-admin-key':$('k').value});const el=(t,x,c)=>{const e=document.createElement(t);if(x!=null)e.textContent=x;if(c)e.className=c;return e};
const W=t=>new Set((t||'').replace(/[^가-힣a-z0-9 ]/gi,' ').split(/\\s+/).filter(w=>w.length>1).map(w=>w.slice(0,3)));
async function go(){const r=await(await fetch('/feedback/list',{headers:H()})).json();$('l').innerHTML='';if(!r.ok){$('s').textContent=r.error;return}const c={};r.items.forEach(x=>c[x.face]=(c[x.face]||0)+1);$('s').textContent=Object.entries(c).map(([k,v])=>(F[k]||'글만')+' '+v).join('  ');
const g=[];for(const x of r.items){const w=W(x.text);const m=w.size>1&&g.find(q=>[...w].filter(y=>q.w.has(y)).length>1);if(m)m.i.push(x);else g.push({w,i:[x]})}g.sort((a,b)=>new Set(b.i.map(x=>x.who)).size-new Set(a.i.map(x=>x.who)).size);
for(const q of g){const d=el('div',null,'c'),n=new Set(q.i.map(x=>x.who)).size;if(n>1)d.append(el('b',n+'명이 비슷한 말을 했어요','n'));for(const x of q.i){const p=el('div');p.append(el('span',(F[x.face]||'')+' '+(x.text||'(글 없음)')+' '));p.append(el('small',new Date(+x.id.slice(0,13)).toLocaleString('ko')+' · '+x.ver+' · '+x.os+' · '+x.id+' '));const b=el('button','지우기');b.onclick=async()=>{await fetch('/feedback/delete/'+x.id,{method:'POST',headers:H()});go()};p.append(b);if(x.pic){const i=el('button','그림');i.onclick=async()=>{const m=el('img');m.src=URL.createObjectURL(await(await fetch('/feedback/pic/'+x.id,{headers:H()})).blob());i.replaceWith(m)};p.append(i)}d.append(p)}$('l').append(d)}}
</script>`;

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    const parts = url.pathname.split("/").filter(Boolean);
    if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
    try {
      if (req.method === "GET" && (parts.length === 0 || parts[0] === "list")) {
        const idx = await getIndex(env);
        const counts = await readJson(env, "downloads.json", {});
        const st = await readJson(env, "stats.json", { days: {}, total: {} });
        for (const p of Object.values(idx.packs)) { p.downloads = counts[p.id] || 0; p.stats = periodStats(st, counts, p.id); }
        return json({ ok: true, packs: publicList(idx) }, 200, { "cache-control": "public, max-age=30" });
      }
      if (req.method === "GET" && parts[0] === "preview" && ID.test(parts[1] || "")) {
        const o = await env.PACKS.get(`previews/${parts[1]}.png`);
        if (!o) return err("미리보기가 없어요.", 404);
        return new Response(o.body, { headers: { "content-type": "image/png", "cache-control": "public, max-age=300", ...CORS } });
      }
      if (req.method === "GET" && parts[0] === "pack" && ID.test(parts[1] || "")) {
        const idx = await getIndex(env);
        const p = idx.packs[parts[1]];
        if (!p || p.hidden) return err("없거나 내려간 팩이에요.", 404);
        const o = await env.PACKS.get(`packs/${parts[1]}.mbpack`);
        if (!o) return err("팩 파일이 없어요.", 404);
        if (url.searchParams.get("update") !== "1") ctx.waitUntil((async () => {   // 받은 횟수는 목록과 따로 저장 (자동 업데이트로 받은 건 안 셈)
          const counts = await readJson(env, "downloads.json", {});
          counts[parts[1]] = (counts[parts[1]] || 0) + 1;
          await env.PACKS.put("downloads.json", JSON.stringify(counts));
          await bump(env, parts[1], 1);
        })());
        return new Response(o.body, { headers: { "content-type": "application/zip", "content-disposition": `attachment; filename="${parts[1]}.mbpack"`, ...CORS } });
      }
      if (req.method === "POST" && parts[0] === "view" && ID.test(parts[1] || "")) {   // 목록에서 팩을 눌러 본 횟수
        const idx = await getIndex(env);
        const p = idx.packs[parts[1]];
        if (!p || p.hidden) return err("없거나 내려간 팩이에요.", 404);
        ctx.waitUntil(bump(env, parts[1], 0));
        return json({ ok: true });
      }
      if (parts[0] === "feedback") {
        if (req.method === "GET" && parts[1] === "ok") return json({ ok: true, feedback: true });
        if (req.method === "GET" && parts[1] === "admin") return new Response(FB_PAGE, { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-frame-options": "DENY" } });
        if (req.method === "POST" && parts.length === 1) return await feedback(req, env);
        if (!isAdmin(req, env)) return err("관리자 열쇠가 맞지 않아요.", 403);
        if (req.method === "GET" && parts[1] === "list") return await feedbackList(env);
        if (req.method === "GET" && parts[1] === "pic" && FB_ID.test(parts[2] || "")) {
          const o = await env.PACKS.get(`fbpic/${parts[2]}.png`);
          return o ? new Response(o.body, { headers: { "content-type": "image/png", "cache-control": "no-store" } }) : err("그림이 없어요.", 404);
        }
        if (req.method === "POST" && parts[1] === "delete" && FB_ID.test(parts[2] || "")) {
          await env.PACKS.delete(`fb/${parts[2]}.json`); await env.PACKS.delete(`fbpic/${parts[2]}.png`);
          return json({ ok: true });
        }
        return err("없는 주소예요.", 404);
      }
      if (req.method === "POST" && parts[0] === "upload") return await upload(req, env);
      if (req.method === "POST" && parts[0] === "remove" && ID.test(parts[1] || "")) return await remove(parts[1], req, env);
      if (req.method === "POST" && parts[0] === "report" && ID.test(parts[1] || "")) return await report(parts[1], req, env);
      if (req.method === "POST" && parts[0] === "admin" && ["delete", "hide", "show"].includes(parts[1]) && ID.test(parts[2] || ""))
        return await admin(parts[1], parts[2], req, env);
      return err("없는 주소예요.", 404);
    } catch (x) {
      return err("서버 오류: " + String(x.message || x).slice(0, 200), 500);
    }
  },
};
